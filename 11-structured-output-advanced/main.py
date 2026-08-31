"""11 - 结构化输出进阶（Structured Output）。

前面的 05 已经用过 output_type 做"一问一答式"的结构化判断。
真实业务里，我们要的远不止一个布尔值：一份"代码审查报告"应该有
多条发现，每条带严重程度、证据列表、改进建议……这种**嵌套、有类型、
可程序化消费**的输出，才是结构化输出的主战场。

本项目演示：
  · 用 Pydantic 定义"嵌套模型"（报告 → 多条发现 → 证据列表）；
  · 用枚举（Enum）约束取值，用 Field 写字段说明、做范围校验；
  · Agent 的 output_type 指向这个模型，模型产出**强类型对象**而非自由文本；
  · 下游代码直接当 Python 对象用（取字段、遍历、存库），不用正则去抠文本。

> 兼容性提醒：结构化输出底层依赖 response_format=json_schema。
> DeepSeek 等部分第三方模型不支持 json_schema，会报类似
> "This response_format type is unavailable now" 的错误——此时请改用 OpenAI 官方模型。
"""

import asyncio
from enum import Enum

from pydantic import BaseModel, Field

from agents import Agent, Runner


# 1) 枚举：把"严重程度"锁定成几个固定值，模型不能乱写。
class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


# 2) 嵌套模型：一条"发现"里有标题、说明、严重程度、证据列表。
class Finding(BaseModel):
    title: str = Field(..., description="这条发现的简短标题，不超过 15 字")
    detail: str = Field(..., description="具体说明，指出问题在哪")
    severity: Severity = Field(..., description="严重程度，从 low/medium/high 中选")
    evidence: list[str] = Field(
        default_factory=list, description="支撑该发现的代码片段或现象，可多条"
    )


# 3) 顶层模型：一份完整审查报告。
class ReviewReport(BaseModel):
    summary: str = Field(..., description="一句话总体结论")
    confidence: float = Field(
        ..., ge=0.0, le=1.0, description="对结论的置信度，0 到 1 之间的小数"
    )
    findings: list[Finding] = Field(..., description="发现列表，至少 1 条")
    recommendations: list[str] = Field(..., description="改进建议，按优先级排序")


# 4) Agent：output_type 指向 ReviewReport，模型必须按这个 schema 输出。
agent = Agent(
    name="代码审查员",
    instructions=(
        "你是一名资深 Python 代码审查员。针对用户给出的代码片段，"
        "输出结构化审查报告：先给一句话总结，再列出具体发现（含严重程度与证据），"
        "最后给改进建议。严格遵循字段说明，不要遗漏 evidence。"
    ),
    model="gpt-4o-mini",
    output_type=ReviewReport,
)


async def main():
    code = """
def divide(a, b):
    return a / b
"""
    result = await Runner.run(agent, f"请审查这段代码：\n{code}")

    # 5) result.final_output 已经是 ReviewReport 实例，而非字符串！
    report: ReviewReport = result.final_output

    print("总结：", report.summary)
    print(f"置信度：{report.confidence:.2f}")
    print("\n发现：")
    for f in report.findings:
        print(f"  [{f.severity.value}] {f.title}")
        print(f"      {f.detail}")
        for e in f.evidence:
            print(f"      证据: {e}")
    print("\n建议：")
    for r in report.recommendations:
        print(f"  * {r}")

    # 6) 下游可直接当对象消费——比如转 JSON 存库、或喂给下一个 Agent。
    import json
    print("\n→ 可直接 json.dumps 给下游系统：")
    print(json.dumps(report.model_dump(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
