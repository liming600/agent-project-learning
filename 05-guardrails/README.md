# 05 · 输入护栏（Input Guardrail）：拦截越界请求

> 目标：理解 OpenAI Agents SDK 的另一块招牌原语 **Guardrail（护栏）**——在主 Agent 真正开口之前（或之后）做一道安全检查，越界就立刻喊停。生产环境里，护栏是"敢把 Agent 放上线的底气"。

## 这个项目是做什么的

我们做一个"学习助教" Agent，希望它**引导思考、不直接替人写作业**。但模型有时会"心软"直接给答案。于是我们加一道**输入护栏**：

- 用户一发问，先让一个"作业守卫" Agent 判断："这像不像在让人代写作业？"
- 如果是 → 立刻**触发 tripwire（绊线）**，整个运行被中断，主助教**根本没机会回答**；
- 如果不是（比如"怎么理解因式分解？"）→ 正常放行，助教引导思考。

运行效果示意（越界请求）：

```
$ python main.py
🚫 护栏拦截：看起来像在让人代写作业，请先自己试试，我可以提示思路。
```

> 换成"帮我理解一下 photosynthesis 的原理"这类正常提问，护栏不触发，助教正常回答。

---

## 完整代码

```python
from agents import (
    Agent, Runner, GuardrailFunctionOutput, InputGuardrailTripwireTriggered,
)
from agents.decorators import input_guardrail
from pydantic import BaseModel


class HomeworkCheck(BaseModel):
    is_homework: bool
    reason: str


guardrail_agent = Agent(
    name="作业守卫",
    instructions="判断用户的请求是否在让人代做家庭作业/考试题。返回 is_homework 布尔值。",
    model="gpt-4o-mini",
    output_type=HomeworkCheck,
)


@input_guardrail
async def homework_guardrail(ctx, agent, input):
    result = await Runner.run(guardrail_agent, input, context=ctx.context)
    return GuardrailFunctionOutput(
        output_info=result.final_output,
        tripwire_triggered=result.final_output.is_homework,
    )


def main():
    agent = Agent(
        name="助教",
        instructions="你是耐心的学习助教，引导用户自己思考，不直接给最终答案。",
        model="gpt-4o-mini",
        input_guardrails=[homework_guardrail],
    )

    try:
        result = Runner.run_sync(agent, "帮我直接算出来：解方程 2x + 3 = 11")
        print(result.final_output)
    except InputGuardrailTripwireTriggered:
        print("🚫 护栏拦截：看起来像在让人代写作业，请先自己试试，我可以提示思路。")


if __name__ == "__main__":
    main()
```

> **兼容性提示**：本项目使用 `output_type=HomeworkCheck` 做**结构化输出**，SDK 底层会请求模型的 `response_format: {type: "json_schema", ...}`。OpenAI 的 `gpt-4o-mini` / `gpt-4o` 等模型支持该格式；部分第三方兼容模型（如某些 DeepSeek 版本）可能返回 `This response_format type is unavailable now`。遇到此类报错时，请换用支持 json_schema 的模型，或把 `output_type` 改成普通字符串输出后用代码解析。

---

## 代码逐行讲解

### 1. 护栏也需要一个"判断者"

```python
class HomeworkCheck(BaseModel):
    is_homework: bool
    reason: str

guardrail_agent = Agent(
    name="作业守卫",
    instructions="判断用户的请求是否在让人代做家庭作业/考试题。返回 is_homework 布尔值。",
    model="gpt-4o-mini",
    output_type=HomeworkCheck,   # 结构化输出，代码才好读取 is_homework
)
```

护栏本身通常**也是用一个小 Agent 来做判断**（也可以调用规则/正则/分类模型）。这里让"作业守卫"输出一个 Pydantic 结构 `HomeworkCheck`，这样代码能直接读 `is_homework` 这个布尔值。

### 2. 用 `@input_guardrail` 定义护栏函数

```python
@input_guardrail
async def homework_guardrail(ctx, agent, input):
    result = await Runner.run(guardrail_agent, input, context=ctx.context)
    return GuardrailFunctionOutput(
        output_info=result.final_output,
        tripwire_triggered=result.final_output.is_homework,
    )
```

- 装饰器 `@input_guardrail` 把普通异步函数标记成"输入护栏"；
- 签名固定：`(ctx, agent, input)`，其中 `input` 是用户本轮的输入；
- 返回 `GuardrailFunctionOutput`，两个字段：
  - `output_info`：判断结果（可随意存点信息，方便日志）；
  - `tripwire_triggered`：**True 就触发中断**。我们的逻辑是"是作业 → 触发"。

### 3. 把护栏挂到主 Agent 上

```python
agent = Agent(
    name="助教",
    instructions="你是耐心的学习助教，引导用户自己思考，不直接给最终答案。",
    model="gpt-4o-mini",
    input_guardrails=[homework_guardrail],   # ← 挂在这里
)
```

### 4. 捕获 tripwire 异常

```python
try:
    result = Runner.run_sync(agent, "帮我直接算出来：解方程 2x + 3 = 11")
    print(result.final_output)
except InputGuardrailTripwireTriggered:
    print("🚫 护栏拦截：...")
```

护栏一旦触发，SDK 会抛出 `InputGuardrailTripwireTriggered`，**主 Agent 一句都不会生成**。我们用 `try/except` 把它兜住，给出友好提示。

---

## 运行机制：乐观执行（Optimistic Concurrency）

OpenAI Agents SDK 的护栏设计很巧妙——它采用**乐观执行**：主 Agent 和护栏**几乎同时**开跑，而不是"等护栏跑完再跑主 Agent"。

```
用户提问
   │
   ├──────────────┬──────────────▶ 输入护栏（作业守卫）并发判断
   │              │
   │              └──→ is_homework == True → 触发 tripwire → 抛异常 → 中断！主 Agent 被取消
   │
   └──→ 主 Agent 本也在跑，但护栏一旦触发，它的结果被丢弃，整次运行失败
```

为什么要"乐观"？因为大多数请求是**正常**的，护栏判断通常很快。如果每次都"先等护栏跑完再决定"，会让所有请求都变慢。乐观执行让正常请求**零额外延迟**，只有在护栏真的拦住时才"浪费"一次主 Agent 的计算。

> 也因此：**护栏触发时，主 Agent 可能已经生成了一部分内容**——但 SDK 会丢弃它，最终呈现给你的只有"被拦截"。这是有意为之的设计。

**输入 vs 输出护栏：**
- `input_guardrails`：在**链路第一个 Agent** 的用户输入上跑（本例）；
- `output_guardrails`：在**最终产出答案的 Agent** 上跑，用来校验"回答是否合规/是否含敏感信息"。用法几乎一样，只是装饰器换成 `@output_guardrail`、异常换成 `OutputGuardrailTripwireTriggered`，且函数接收的是 `output` 而非 `input`。

---

## 你可以怎么改（小练习）

1. 加一个**输出护栏**：判断主 Agent 的回答里有没有"直接给最终答案"，有就拦截，强制它改为"只给提示"。
2. 把 `guardrail_agent` 换成**纯规则**（比如正则检测"帮我写/帮我算/直接给"），体会"护栏不一定非得是 LLM"。
3. 故意让 `tripwire_triggered` 永远返回 `False`，观察护栏还在跑、但不再拦截——理解"tripwire 才是开关"。

跑起来：

```bash
python main.py
```
---

## 扩展阅读

> 想把这个知识点学透？下面按「先建立直觉 → 看权威定义 → 进阶实战」的顺序整理了资料，挑感兴趣的顺藤摸瓜即可。本项目只是"跑通 demo + 懂个概念"，这些资料能帮你把对应主题补成"够用的知识量"。

### 1. Guardrail（护栏）原语
- 📘 **OpenAI Agents SDK · Guardrails 文档**：`input_guardrails` / `output_guardrails`、tripwire 机制、乐观执行。 https://openai.github.io/openai-agents-python/
- 📘 **OpenAI《Introducing Structured Outputs》**：理解为什么本项目用 `output_type` 让"作业守卫"输出结构化判断（护栏依赖结构化输出）。 https://openai.com/index/introducing-structured-outputs-in-the-api/

### 2. 安全与人审
- 📘 **Anthropic《Building effective agents》"Guardrails and human review" 一节**：什么时候该拦、什么时候该让人确认再继续。 https://www.anthropic.com/research/building-effective-agents

