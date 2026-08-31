# 02 · 给 Agent 装上「手」：自定义工具（Function Tools）

> 目标：理解 `function_tool` 怎么把 Python 函数变成 Agent 的工具，并看懂 **ReAct 工具调用循环**——Agent 真正"动起来"的关键。

## 这个项目是做什么的

单纯靠 `instructions` 的 Agent 只会"嘴上说说"。给它装上工具后，它就能**真实地查数据、做计算**：

- `get_weather(city)`：查天气（教程里用假数据，但流程与真实 API 一致）；
- `add(a, b)`：做整数加法。

你问"北京天气怎样？再算一下 38+64"，Agent 会**自己决定**先调天气工具、再调加法工具，最后把两件事组织成一句人话回答你。

运行效果示意：

```
$ python main.py
北京今天晴，22℃，微风，适合出门。另外，38 加 64 等于 102。
```

---

## 完整代码

```python
from agents import Agent, Runner, function_tool


@function_tool
def get_weather(city: str) -> str:
    """查询指定城市的天气。

    Args:
        city: 城市名称，例如 "北京"
    """
    return f"{city}今天晴，22℃，微风，适合出门。"


@function_tool
def add(a: int, b: int) -> int:
    """把两个整数相加，返回它们的和。"""
    return a + b


def main():
    agent = Agent(
        name="全能小秘书",
        instructions="你需要使用工具来获取准确信息。能用工具就别靠记忆瞎编。",
        model="gpt-4o-mini",
        tools=[get_weather, add],
    )

    result = Runner.run_sync(
        agent,
        "北京天气怎么样？另外帮我算一下 38 加 64 等于多少？",
    )
    print(result.final_output)


if __name__ == "__main__":
    main()
```

---

## 代码逐行讲解

### 1. `@function_tool`：把函数变成工具

```python
@function_tool
def get_weather(city: str) -> str:
    """查询指定城市的天气。

    Args:
        city: 城市名称，例如 "北京"
    """
    return f"{city}今天晴，22℃，微风，适合出门。"
```

SDK 会**自动**从你的函数里提取三样东西，组成一个"工具说明书"交给模型：

| 来自函数哪里 | 变成 | 作用 |
|---|---|---|
| 函数名 `get_weather` | 工具名 | 模型调用时用的名字 |
| docstring（含 `Args:`） | 工具描述 + 参数说明 | 让模型知道"这工具干嘛用、参数怎么填" |
| 类型注解 `city: str` / 返回值 | 参数 JSON Schema | 保证模型传参格式正确 |

> 关键认知：**你写的 docstring 质量，直接决定模型会不会、准不准确地用这个工具。** 这是业界常说的 ACI（Agent-Computer Interface）工程——把工具当"产品界面"一样精心设计。

### 2. 把工具列表交给 Agent

```python
agent = Agent(
    name="全能小秘书",
    instructions="你需要使用工具来获取准确信息。能用工具就别靠记忆瞎编。",
    model="gpt-4o-mini",
    tools=[get_weather, add],   # ← 工具挂在这里
)
```

`tools=[...]` 让 Agent 在思考时"看得见"这两个工具。注意 `instructions` 里特意叮嘱它"能用工具就别瞎编"——这种引导能显著提高模型正确调用工具的意愿。

### 3. 一句话提问，Agent 自动编排工具

```python
result = Runner.run_sync(
    agent,
    "北京天气怎么样？另外帮我算一下 38 加 64 等于多少？",
)
```

你**没有**告诉它"先调天气、再调加法"，全靠模型自己判断。这正是 Agent 比普通"函数调用"聪明的地方。

---

## 运行机制：ReAct 循环（本期重点）

有了工具之后，01 里那"只转一圈"的循环，现在会变成 **多圈循环**。这就是著名的 **ReAct（Reasoning + Acting）** 模式：

```
用户: "北京天气怎样？38+64 等于多少？"
        │
        ▼
   ┌──────────── 第 1 圈：模型思考 ────────────┐
   │ 模型: 我需要先查天气、再算加法。           │
   │ 动作: 调用 get_weather("北京")             │
   └──────────────────────────────────────────┘
        │ SDK 执行函数，拿到 "北京今天晴，22℃"
        ▼
   ┌──────────── 第 2 圈：模型继续 ────────────┐
   │ 模型: 天气有了，还差 38+64。               │
   │ 动作: 调用 add(38, 64)                    │
   └──────────────────────────────────────────┘
        │ SDK 执行函数，拿到 102
        ▼
   ┌──────────── 第 3 圈：模型总结 ────────────┐
   │ 模型: 两件事都齐了，组织成一句回答。        │
   │ 输出: "北京今天晴... 38+64=102"  ← final answer
   └──────────────────────────────────────────┘
        │
        ▼
   循环结束，返回 result.final_output
```

要点：

- 模型**不会**直接帮你算 38+64，它知道自己"算不准/不该算"，于是**主动发起工具调用**；
- SDK 在本地**真跑**了你的 Python 函数，把结果（`"北京今天晴，22℃"`、`102`）塞回对话历史；
- 模型看到新结果后**再思考一轮**，直到能给出最终答案；
- 这个"思考 → 行动 → 观察 → 再思考"的循环会一直转，直到模型不再调用工具（或达到 `max_turns` 上限，默认 10+ 轮，可用 `Runner.run(agent, input, max_turns=N)` 调整）。

> 这就是"Agent"与"普通聊天机器人"的本质区别：**Agent 能主动调用外部能力来逼近目标，而不是只靠一次生成。**

---

## 你可以怎么改（小练习）

1. 加一个 `get_time()` 工具，返回当前时间，问 Agent "现在几点，适合出门吗？" 看它如何组合工具。
2. 故意把 `add` 的 docstring 写得很含糊，观察模型是否还会正确调用——体会"工具文档很重要"。
3. 在 `get_weather` 里加一句 `print("【工具被调用了】")`，运行时你会看到函数确实在本地执行了，能验证 ReAct 循环真的在转。

跑起来：

```bash
python main.py
```
---

## 扩展阅读

> 想把这个知识点学透？下面按「先建立直觉 → 看权威定义 → 进阶实战」的顺序整理了资料，挑感兴趣的顺藤摸瓜即可。本项目只是"跑通 demo + 懂个概念"，这些资料能帮你把对应主题补成"够用的知识量"。

### 1. Function Tool 与 ReAct 循环
- 📘 **OpenAI Function Calling 官方指南**：理解"模型返回函数调用、由你的代码执行"这一核心契约——本项目的 ReAct 就是它的具体落地。 https://platform.openai.com/docs/guides/function-calling
- 📘 **OpenAI Agents SDK · Tools 文档**：`function_tool`、hosted tools、MCP 工具的统一接口。 https://openai.github.io/openai-agents-python/

### 2. ACI（Agent-Computer Interface）工程
- 📘 **Anthropic《Building effective agents》"Designing agent-computer interfaces" 一节**：把工具当成"产品界面"一样精心设计——docstring/参数说明写得好不好，直接决定模型会不会用、用得准不准。 https://www.anthropic.com/research/building-effective-agents

### 3. 工具调用 vs 结构化输出（别混淆）
- 🚀 **《Function Calling vs Structured Outputs》**：理清"让模型选工具"和"让模型产出固定结构"分别解决什么问题。 https://servicesground.com/blog/function-calling-structured-outputs/

