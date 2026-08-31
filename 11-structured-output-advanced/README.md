# 11 · 结构化输出进阶（Structured Output）

> 目标：从"一个布尔值"升级到"嵌套、强类型、可程序化消费"的输出，并理解它底层依赖的 `json_schema` 与模型兼容性边界。

## 这个项目是做什么的

05 里你已经用 `output_type` 让模型输出过一个 `HomeworkCheck`（是否作业 + 理由）。但真实业务里的结构化输出往往**嵌套且复杂**：比如一份"代码审查报告"，要有多条发现、每条带严重程度和证据列表、还要有总体结论和置信度。

如果不做结构化，模型吐的是一大段自然语言，下游系统想取"严重程度=high 的发现有几条"就得写正则去抠——脆弱又难维护。本项目演示如何用 **Pydantic + `output_type`** 让模型直接产出**强类型 Python 对象**，下游当普通对象用即可。

运行效果示意（节选）：

```
总结： 函数未处理除零，且缺少类型注解与文档。
置信度：0.95

发现：
  [high] 未处理除零
      除零时抛 ZeroDivisionError，应显式校验 b==0
      证据: return a / b
  [low] 缺少类型注解
      ...

建议：
  * 在函数开头校验 b 是否为 0
  * 为参数和返回值添加类型注解
```

> 关键点：`report.findings` 是一个 `list[Finding]`，每个 `Finding.severity` 是枚举——全是类型安全的，不是字符串拼接。

---

## 完整代码

```python
import asyncio
from enum import Enum

from pydantic import BaseModel, Field

from agents import Agent, Runner


class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Finding(BaseModel):
    title: str = Field(..., description="这条发现的简短标题，不超过 15 字")
    detail: str = Field(..., description="具体说明，指出问题在哪")
    severity: Severity = Field(..., description="严重程度，从 low/medium/high 中选")
    evidence: list[str] = Field(
        default_factory=list, description="支撑该发现的代码片段或现象，可多条"
    )


class ReviewReport(BaseModel):
    summary: str = Field(..., description="一句话总体结论")
    confidence: float = Field(
        ..., ge=0.0, le=1.0, description="对结论的置信度，0 到 1 之间的小数"
    )
    findings: list[Finding] = Field(..., description="发现列表，至少 1 条")
    recommendations: list[str] = Field(..., description="改进建议，按优先级排序")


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
    code = "def divide(a, b):\n    return a / b\n"
    result = await Runner.run(agent, f"请审查这段代码：\n{code}")

    report: ReviewReport = result.final_output
    print("总结：", report.summary)
    print(f"置信度：{report.confidence:.2f}")
    for f in report.findings:
        print(f"  [{f.severity.value}] {f.title}")
        for e in f.evidence:
            print(f"      证据: {e}")
    for r in report.recommendations:
        print(f"  * {r}")

    import json
    print(json.dumps(report.model_dump(), ensure_ascii=False, indent=2))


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

### 1. 用枚举锁定取值

```python
class Severity(str, Enum):
    LOW = "low"; MEDIUM = "medium"; HIGH = "high"
```

- 模型输出 `severity` 时**只能**是这三个值之一，不会出现"严重"/"高"这种自由文本；
- `str, Enum` 让序列化后既是字符串又能当枚举用，下游 `if f.severity == Severity.HIGH` 直接比较。

### 2. 嵌套模型 + `Field` 说明与校验

```python
class Finding(BaseModel):
    title: str = Field(..., description="...")
    severity: Severity = Field(...)
    evidence: list[str] = Field(default_factory=list, ...)

class ReviewReport(BaseModel):
    confidence: float = Field(..., ge=0.0, le=1.0, ...)
    findings: list[Finding] = Field(...)
```

- `Field(..., description=...)` 的 `...` 表示必填，`description` 会原样传给模型，**告诉它这个字段该填什么**——描述写得好，输出质量直接提升；
- `ge=0.0, le=1.0` 是范围校验，模型给出越界值会被 SDK 要求重答；
- `findings: list[Finding]` 演示**嵌套**：模型要按 `Finding` 的结构，产出一条或多条发现。

### 3. `output_type` 指向顶层模型

```python
agent = Agent(..., output_type=ReviewReport)
```

- SDK 会把 `ReviewReport` 的 schema 转成 `response_format: {type: "json_schema"}` 发给模型；
- 模型被强制按 schema 输出 JSON，SDK 再帮你 `pydantic` 反序列化成对象。

### 4. 下游直接消费，不用抠文本

```python
report: ReviewReport = result.final_output
for f in report.findings:        # 直接遍历，类型是 Finding
    if f.severity == Severity.HIGH: ...
print(json.dumps(report.model_dump()))
```

`result.final_output` 已经是 `ReviewReport` 实例，不是字符串。这就是"结构化"的全部意义：**让模型的输出成为你程序的一等公民数据**。

---

## 运行机制：结构化输出 = 给模型一份"填空模板"

```
你定义的 Pydantic 模型
        │  SDK 自动转成 JSON Schema
        ▼
response_format = { "type": "json_schema", "schema": {...} }
        │  发给模型
        ▼
模型按 schema 填 JSON
        │  SDK 反序列化
        ▼
result.final_output  →  Python 对象（强类型）
```

> 进阶：需要极致严格时，可在 `Agent` 上设置 `model_settings={"strict_json_schema": True}` 开启"严格模式"，要求模型**每个字段都产出**、不允许多余字段。但严格模式对字段类型有更苛刻的限制（如必须用枚举/字面量），新手先用默认即可。

---

## ⚠️ 模型兼容性（重要）

结构化输出底层是 `json_schema`。**并非所有模型都支持**：

| 模型 | 是否支持结构化输出 | 备注 |
|---|---|---|
| OpenAI 官方（gpt-4o-mini 等） | ✅ | 首选，行为最稳 |
| DeepSeek（Chat Completions 路径） | ❌ | 仅支持 `json_object`，会报 `This response_format type is unavailable now` |
| 其他第三方兼容端点 | 视实现 | 多数不支持 `json_schema` |

所以本项目（以及 05）若用 DeepSeek 等第三方模型跑，会直接报错——**这不是代码问题，是模型能力边界**。最稳的体验是用 OpenAI 官方模型；若必须用第三方，可退而求其次让模型输出 JSON 文本、再用 `json.loads` 自己解析（牺牲了 SDK 的自动校验与重试）。

---

## 你可以怎么改（小练习）

1. **加字段**：给 `Finding` 加 `suggested_fix: str`，让模型同时给出修复代码示例。
2. **开严格模式**：在 Agent 上设 `model_settings=ModelSettings(strict_json_schema=True)`，观察对模型的要求变化（提示：枚举更稳）。
3. **接下游**：把 `report.model_dump()` 写进一个 `report.json` 文件，模拟"存库"流程。

跑起来：

```bash
pip install -r requirements.txt
export OPENAI_API_KEY="sk-..."
python main.py
```
---

## 扩展阅读

> 想把这个知识点学透？下面按「先建立直觉 → 看权威定义 → 进阶实战」的顺序整理了资料，挑感兴趣的顺藤摸瓜即可。本项目只是"跑通 demo + 懂个概念"，这些资料能帮你把对应主题补成"够用的知识量"。

### 1. 结构化输出官方文档
- 📘 **OpenAI《Structured Outputs》指南**：`json_schema`、`strict` 模式、function calling vs response_format 的区别。 https://platform.openai.com/docs/guides/structured-outputs
- 📘 **OpenAI《Introducing Structured Outputs》**：为什么需要它、为什么能达到 100% schema 遵循。 https://openai.com/index/introducing-structured-outputs-in-the-api/
- 📘 **Pydantic 官方文档**（`BaseModel` / `Field` / 校验，本项目所有模型的基础）： https://docs.pydantic.dev/

### 2. 对比与进阶
- 🚀 **《Function Calling vs Structured Outputs》**（何时用哪个）： https://servicesground.com/blog/function-calling-structured-outputs/
- 🚀 **《The guide to structured outputs and function calling with LLMs》**（生产级全景：Pydantic / Instructor / Outlines，含多模型示例）： https://agenta.ai/blog/the-guide-to-structured-outputs-and-function-calling-with-llms

