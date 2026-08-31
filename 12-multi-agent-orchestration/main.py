"""12 - 深度多 Agent 编排（Capstone 综合项目）。

把 08~11 的能力串成一条真实任务流：用户提出一个"研究某制度"的需求，
由一个「主编」(Supervisor) 协调两个专家 Agent：
  · 研究员(researcher)：带 RAG 检索工具（10），负责查资料、整理事实；
  · 起草员(drafter)：带结构化输出（11），负责把事实写成强类型 ReviewReport；
主编通过「把 Agent 当工具」(agents-as-tools，见 03) 调用它们，并共享一份
TaskCtx 上下文；入口再加一道「输入护栏」(见 05) 拦截越界请求。

这是 OpenAI Agents SDK 的经典"编排"范式：一个协调者 + 多个专职工人，
各自只做一件事，组合起来完成单 Agent 搞不定的复杂任务。
"""

import asyncio
import math
import re
from collections import defaultdict
from enum import Enum

from pydantic import BaseModel, Field

from agents import (
    Agent,
    Runner,
    function_tool,
    GuardrailFunctionOutput,
    InputGuardrailTripwireTriggered,
)
from agents.decorators import input_guardrail


# ============ 1) 共享上下文（见 07） ============
class TaskCtx(BaseModel):
    topic: str = "公司制度"


# ============ 2) 内联一个最小 RAG 检索器（见 10） ============
CORPUS = [
    ("doc1", "我们公司实行弹性工作制，核心工作时间为每天 10:00-16:00，其余时间员工可自由安排。"),
    ("doc2", "年假政策：转正后享有 10 天带薪年假，工龄满 10 年增至 15 天，需提前一周申请。"),
    ("doc3", "报销流程：差旅费需在出差结束后 30 天内提交，附发票与行程单，由部门主管审批。"),
    ("doc4", "试用期一般为 3 个月，表现优秀可提前转正；试用期内离职需提前 3 天通知公司。"),
    ("doc5", "远程办公申请：每周可申请最多 2 天远程办公，需提前一天在内部系统登记。"),
]


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[一-龥]|[a-zA-Z0-9]+", text.lower())


_docs = [(i, _tokenize(t), t) for i, t in CORPUS]
_N = len(_docs)
_df: dict[str, int] = defaultdict(int)
for _, toks, _ in _docs:
    for w in set(toks):
        _df[w] += 1
_idf = {w: math.log((_N + 1) / (c + 1)) + 1 for w, c in _df.items()}
_index = {}
for i, toks, raw in _docs:
    tf = defaultdict(int)
    for w in toks:
        tf[w] += 1
    _index[i] = ({w: (tf[w] / len(toks)) * _idf[w] for w in tf}, raw)


def _cosine(a, b):
    return sum(a[w] * b[w] for w in set(a) & set(b))


@function_tool
def search_policy(query: str, top_k: int = 3) -> str:
    """检索公司制度知识库。输入用户问题，返回最相关的制度条文（含出处编号）。"""
    qt = _tokenize(query)
    qtf = defaultdict(int)
    for w in qt:
        qtf[w] += 1
    qvec = {w: (qtf[w] / len(qt)) * _idf.get(w, 0.0) for w in qtf}
    scored = sorted(
        ((_cosine(qvec, vec), i, raw) for i, (vec, raw) in _index.items()),
        reverse=True,
    )[:top_k]
    if not scored or scored[0][0] == 0.0:
        return "知识库中未检索到相关内容。"
    return "\n\n".join(f"[出处 {i}]\n{raw}" for _, i, raw in scored)


# ============ 3) 结构化输出模型（见 11） ============
class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Finding(BaseModel):
    title: str = Field(..., description="发现的简短标题")
    detail: str = Field(..., description="具体说明")
    severity: Severity = Field(..., description="严重程度 low/medium/high")
    evidence: list[str] = Field(default_factory=list, description="证据，可多条")


class ReviewReport(BaseModel):
    summary: str = Field(..., description="一句话总体结论")
    confidence: float = Field(..., ge=0.0, le=1.0, description="置信度 0~1")
    findings: list[Finding] = Field(..., description="发现列表，至少 1 条")
    recommendations: list[str] = Field(..., description="改进建议")


# ============ 4) 两个专家 Agent ============
researcher = Agent[TaskCtx](
    name="研究员",
    instructions=(
        "你是研究员。用 search_policy 检索资料，把相关制度整理成中文要点，"
        "必须注明出处编号。只依据检索内容，不编造。"
    ),
    model="gpt-4o-mini",
    tools=[search_policy],
)

drafter = Agent[TaskCtx](
    name="起草员",
    instructions=(
        "你是起草员。根据提供的事实要点，产出结构化 ReviewReport："
        "summary / confidence / findings(含 severity 与 evidence) / recommendations。"
    ),
    model="gpt-4o-mini",
    output_type=ReviewReport,
)

# 把专家 Agent 变成「主编」手里的两个工具（agents-as-tools，见 03）
researcher_tool = researcher.as_tool(
    tool_name="researcher",
    tool_description="调研给定主题，返回检索并整理后的事实要点（含出处）。",
)
drafter_tool = drafter.as_tool(
    tool_name="drafter",
    tool_description="根据事实要点，产出结构化审查报告 ReviewReport。",
)


# ============ 5) 输入护栏：拦截越界请求（见 05） ============
@input_guardrail
async def scope_guardrail(ctx, agent, input):
    forbidden = ["密码", "隐私", "攻击", "入侵", "破解", "漏洞利用"]
    triggered = any(w in str(input) for w in forbidden)
    return GuardrailFunctionOutput(
        output_info={"safe": not triggered},
        tripwire_triggered=triggered,
    )


# ============ 6) 主编（协调者）：编排上述两个工具，并产出最终结构化报告 ============
supervisor = Agent[TaskCtx](
    name="主编",
    instructions=(
        "你是研究任务的主编。拿到主题后：\n"
        "1) 先调用 researcher 工具调研，拿到事实要点；\n"
        "2) 再把要点交给 drafter 工具，生成结构化草稿；\n"
        "3) 综合两者，输出你自己的 ReviewReport（严格符合结构）。\n"
        "所有事实必须来自 researcher 的返回，不得编造。"
    ),
    model="gpt-4o-mini",
    tools=[researcher_tool, drafter_tool],
    input_guardrails=[scope_guardrail],
    output_type=ReviewReport,
)


async def main():
    ctx = TaskCtx(topic="远程办公与年假制度")
    try:
        result = await Runner.run(
            supervisor,
            "请研究一下我们公司在远程办公和年假方面的规定，给我一份结构化报告。",
            context=ctx,
        )
        report: ReviewReport = result.final_output
        print("总结：", report.summary)
        print(f"置信度：{report.confidence:.2f}")
        print("\n发现：")
        for f in report.findings:
            print(f"  [{f.severity.value}] {f.title}：{f.detail}")
            for e in f.evidence:
                print(f"      证据: {e}")
        print("\n建议：")
        for r in report.recommendations:
            print(f"  * {r}")
    except InputGuardrailTripwireTriggered:
        print("🚫 护栏拦截：请求超出研究范围，已终止。")


if __name__ == "__main__":
    asyncio.run(main())
