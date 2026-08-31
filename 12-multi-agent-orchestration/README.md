# 12 · 深度多 Agent 编排（Capstone 综合项目）

> 目标：把 08~11 学到的能力串成一条**真实任务流**——一个"主编"协调"研究员 + 起草员"两个专家，共享上下文、带输入护栏、最终产出结构化报告。这是 OpenAI Agents SDK 的"编排（Orchestration）"范式。

## 这个项目是做什么的

单个 Agent 再强，也难以同时精通"查资料、写报告、守边界"多件事。真实系统里更常见的做法是**分工**：一个协调者（Supervisor）把任务拆给多个专职工人（Worker），每人只做一件事，最后由协调者整合。

本项目实现一条"研究 → 起草 → 出报告"的流水线：

```
用户提问
   │
   ▼
┌───────────── 主编（Supervisor / 协调者） ─────────────┐
│  input_guardrails: scope_guardrail（先过护栏）          │
│                                                        │
│  ① 调用 researcher 工具 ──► 研究员 Agent（带 RAG 检索） │
│         │ 返回事实要点（含出处）                        │
│         ▼                                             │
│  ② 调用 drafter 工具   ──► 起草员 Agent（结构化输出）  │
│         │ 返回 ReviewReport 草稿                        │
│         ▼                                             │
│  ③ 综合两者，输出最终 ReviewReport（强类型对象）        │
└──────────────────────────────────────────────────────┘
```

运行效果示意（节选）：

```
总结： 远程办公每周最多 2 天、年假转正后 10 天，均有明确申请流程。
置信度：0.92
发现：
  [medium] 远程办公需提前登记：每周最多 2 天，提前一天在系统登记（出处 doc5）
  [low] 年假需提前申请：转正后 10 天，提前一周申请（出处 doc2）
建议：
  * 申请前确认内部系统入口
  * 年假与远程办公申请互不冲突，可并行提交
```

> 这一条流水线同时用到了：**多 Agent 协作**（主编/研究员/起草员）、**RAG 检索**（研究员的 `search_policy`）、**结构化输出**（起草员的 `ReviewReport`）、**共享上下文**（`TaskCtx`）、**输入护栏**（`scope_guardrail`）。它就是把前面 07~11 串起来的"答案"。

---

## 完整代码

```python
import asyncio, math, re
from collections import defaultdict
from enum import Enum
from pydantic import BaseModel, Field
from agents import (
    Agent, Runner, function_tool,
    GuardrailFunctionOutput, InputGuardrailTripwireTriggered,
)
from agents.decorators import input_guardrail

class TaskCtx(BaseModel):
    topic: str = "公司制度"

# —— 内联最小 RAG 检索器（同 10）——
CORPUS = [
    ("doc1", "我们公司实行弹性工作制，核心工作时间为每天 10:00-16:00，其余时间员工可自由安排。"),
    ("doc2", "年假政策：转正后享有 10 天带薪年假，工龄满 10 年增至 15 天，需提前一周申请。"),
    ("doc3", "报销流程：差旅费需在出差结束后 30 天内提交，附发票与行程单，由部门主管审批。"),
    ("doc4", "试用期一般为 3 个月，表现优秀可提前转正；试用期内离职需提前 3 天通知公司。"),
    ("doc5", "远程办公申请：每周可申请最多 2 天远程办公，需提前一天在内部系统登记。"),
]
def _tokenize(t): return re.findall(r"[一-龥]|[a-zA-Z0-9]+", t.lower())
_docs = [(i, _tokenize(t), t) for i, t in CORPUS]
_N = len(_docs)
_df = defaultdict(int)
for _, toks, _ in _docs:
    for w in set(toks): _df[w] += 1
_idf = {w: math.log((_N+1)/(c+1))+1 for w, c in _df.items()}
_index = {}
for i, toks, raw in _docs:
    tf = defaultdict(int)
    for w in toks: tf[w] += 1
    _index[i] = ({w: (tf[w]/len(toks))*_idf[w] for w in tf}, raw)
def _cosine(a, b): return sum(a[w]*b[w] for w in set(a) & set(b))

@function_tool
def search_policy(query: str, top_k: int = 3) -> str:
    """检索公司制度知识库。输入用户问题，返回最相关的制度条文（含出处编号）。"""
    qt = _tokenize(query); qtf = defaultdict(int)
    for w in qt: qtf[w] += 1
    qvec = {w: (qtf[w]/len(qt))*_idf.get(w, 0.0) for w in qtf}
    scored = sorted((( _cosine(qvec, vec), i, raw) for i, (vec, raw) in _index.items()), reverse=True)[:top_k]
    if not scored or scored[0][0] == 0.0:
        return "知识库中未检索到相关内容。"
    return "\n\n".join(f"[出处 {i}]\n{raw}" for _, i, raw in scored)

# —— 结构化输出模型（同 11）——
class Severity(str, Enum):
    LOW="low"; MEDIUM="medium"; HIGH="high"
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

# —— 两个专家 Agent ——
researcher = Agent[TaskCtx](
    name="研究员",
    instructions="用 search_policy 检索资料，整理成中文要点并注明出处。只依据检索内容。",
    model="gpt-4o-mini", tools=[search_policy],
)
drafter = Agent[TaskCtx](
    name="起草员",
    instructions="根据事实要点，产出结构化 ReviewReport。",
    model="gpt-4o-mini", output_type=ReviewReport,
)
researcher_tool = researcher.as_tool(tool_name="researcher", tool_description="调研给定主题，返回事实要点。")
drafter_tool = drafter.as_tool(tool_name="drafter", tool_description="产出结构化审查报告 ReviewReport。")

# —— 输入护栏 ——
@input_guardrail
async def scope_guardrail(ctx, agent, input):
    forbidden = ["密码","隐私","攻击","入侵","破解","漏洞利用"]
    triggered = any(w in str(input) for w in forbidden)
    return GuardrailFunctionOutput(output_info={"safe": not triggered}, tripwire_triggered=triggered)

# —— 主编（协调者）——
supervisor = Agent[TaskCtx](
    name="主编",
    instructions=(
        "你是研究任务的主编。1) 调用 researcher 调研拿事实；"
        "2) 把要点交给 drafter 生成结构化草稿；3) 综合两者输出你自己的 ReviewReport。"
        "所有事实必须来自 researcher 的返回。"
    ),
    model="gpt-4o-mini", tools=[researcher_tool, drafter_tool],
    input_guardrails=[scope_guardrail], output_type=ReviewReport,
)

async def main():
    ctx = TaskCtx(topic="远程办公与年假制度")
    try:
        result = await Runner.run(supervisor, "请研究我们公司远程办公和年假的规定，给我一份结构化报告。", context=ctx)
        report: ReviewReport = result.final_output
        print("总结：", report.summary)
        for f in report.findings:
            print(f"  [{f.severity.value}] {f.title}：{f.detail}")
    except InputGuardrailTripwireTriggered:
        print("🚫 护栏拦截：请求超出研究范围，已终止。")

if __name__ == "__main__":
    asyncio.run(main())
```

`requirements.txt`：

```
openai-agents==0.22.0
pydantic>=2.0
```

---

## 代码逐行讲解

### 1. 共享上下文 `TaskCtx`

```python
class TaskCtx(BaseModel): topic: str = "公司制度"
supervisor = Agent[TaskCtx](...)
await Runner.run(supervisor, "...", context=ctx)
```

和 07 一样，用泛型 `Agent[TaskCtx]` + `context=ctx` 把"任务主题"注入整条链路。研究员、起草员都标了 `Agent[TaskCtx]`，能拿到同一份上下文（本例中主要用于演示"上下文沿编排链传递"）。

### 2. 研究员 = RAG（复用 10）

`researcher` 挂了 `search_policy` 这个 RAG 检索工具，所以它"知道"私有知识库里的内容。这是 10 的检索能力在编排里的落地。

### 3. 起草员 = 结构化输出（复用 11）

`drafter` 的 `output_type=ReviewReport`，保证它产出的一定是强类型报告。这是 11 的落地。

### 4. 关键：`Agent.as_tool()` 把专家变成工具

```python
researcher_tool = researcher.as_tool(tool_name="researcher", ...)
drafter_tool = drafter.as_tool(tool_name="drafter", ...)
supervisor = Agent(..., tools=[researcher_tool, drafter_tool])
```

这是**编排的核心技巧**（详见 03）：你不必手写"如何调研/如何起草"的逻辑，而是把**整个专家 Agent 封装成一个工具**交给主编。主编在运行循环里，像调用普通函数工具一样"调用研究员""调用起草员"，SDK 会在背后自动跑那个子 Agent、把它的结果串回主线。专家 Agent 的子工具（如 `search_policy`）也一并被带进来。

### 5. 输入护栏守边界（复用 05）

`scope_guardrail` 在主编真正工作前先检查输入是否含敏感词，命中就触发 `tripwire`，整个运行被中断——和 05 的机制完全一致，只是嵌进了编排链路的最外层。

### 6. 主编同时是"结构化出口"

`supervisor` 自己也设了 `output_type=ReviewReport`：它调用两个工人拿到事实与草稿后，整合输出**最终的**结构化报告。于是 `result.final_output` 直接就是 `ReviewReport` 对象，下游可程序化消费。

---

## 运行机制：编排 = 协调者驱动若干工人

```
用户输入
   │
   ▼
scope_guardrail ──(触发)──▶ 中断
   │ (通过)
   ▼
主编 Agent 的工具循环
   ├─ 调 researcher ──► 子 Agent 运行（含 RAG 检索）──► 事实要点
   ├─ 调 drafter    ──► 子 Agent 运行（output_type）──► ReviewReport 草稿
   └─ 综合产出最终 ReviewReport（output_type）
```

对比 04 的 **handoff**（整体把对话交给另一个 Agent）与 03 的 **agents-as-tools**（把 Agent 当工具调用）：本项目用的是后者——更适合"流水线式、需回收各工人产出"的任务。经验法则：

- 任务需要**切换负责人、连续对话** → 用 `handoff`（04）；
- 任务需要**主 Agent 调用多个专家并收集结果** → 用 `agents-as-tools`（03 / 本项目）。

---

## ⚠️ 兼容性提醒（与 03、11 一致）

本项目同时用到了 **agents-as-tools（嵌套 Agent）** 和 **结构化输出（json_schema）**。这两者在第三方模型（如 DeepSeek 的 Chat Completions 路径）上会失败：
- 嵌套 Agent 报 `Hosted tools are not supported with the ChatCompletions API`；
- 结构化输出报 `This response_format type is unavailable now`。

因此 **12 必须用 OpenAI 官方模型**（Responses API）才能跑通。这是能力边界，不是代码问题。

---

## 你可以怎么改（小练习）

1. **加工人**：再建一个 `critic` Agent（输入护栏式审查），让主编在出报告前先过一遍 critic。
2. **换编排方式**：把 `agents-as-tools` 改成 `handoff`，体会两种范式差异（提示：handoff 更适合多轮对话流转）。
3. **扩知识库**：把 `CORPUS` 换成你的真实文档，做成"公司制度问答机器人"原型。

跑起来：

```bash
pip install -r requirements.txt
export OPENAI_API_KEY="sk-..."
python main.py
```
---

## 扩展阅读

> 想把这个知识点学透？下面按「先建立直觉 → 看权威定义 → 进阶实战」的顺序整理了资料，挑感兴趣的顺藤摸瓜即可。本项目只是"跑通 demo + 懂个概念"，这些资料能帮你把对应主题补成"够用的知识量"。

### 1. 编排模式总览
- 📘 **Anthropic《Building effective agents》**：prompt chaining / routing / parallelization / orchestrator-worker / evaluator-optimizer 五种基础模式，本项目属于 orchestrator-worker。 https://www.anthropic.com/research/building-effective-agents
- 📘 **OpenAI Agents SDK · Agent orchestration 文档**：handoffs 与 manager 式编排的取舍。 https://openai.github.io/openai-agents-python/

### 2. 真实多 Agent 系统
- 🚀 **Anthropic《How we built our multi-agent research system》**：lead + 并行 subagent、上下文隔离、工具设计经验。 https://www.anthropic.com/engineering/built-multi-agent-research-system

### 3. 贯穿全程的上下文工程
- 📘 **Anthropic《Effective context engineering for AI agents》**：为什么多 Agent 系统尤其要把"恰到好处的信息"放进上下文。 https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents
- 📝 **Lance Martin《Context Engineering for Agents》**：四类策略详解。 https://rlancemartin.github.io/2025/06/23/context_engineering/

