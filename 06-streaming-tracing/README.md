# 06 · 流式输出（Streaming）+ 链路追踪（Tracing）

> 目标：体验 Agent 两种"看得见"的能力——**流式输出**让你像 ChatGPT 一样逐字看到回答；**链路追踪**让你回看"这次运行到底调了哪些工具、转给了谁、模型怎么想"。这两样是理解 Agent 内部、做调试与上线监控的基础。

## 这个项目是做什么的

- **流式**：让模型边生成边把字"吐"出来，而不是等全部生成完才一次性打印；
- **追踪**：Agents SDK **默认**就把这次运行的每一步自动记录下来，你能在 OpenAI 平台的 Traces 页面看到"运行录像"。

运行效果示意（终端里字是一个个蹦出来的）：

```
$ python main.py
故事开始 ▶

从前有只小花猫，总在雨天蹲在窗台等主人回家。一天主人迟到，它急得喵喵叫，
直到门开，它扑进怀里蹭了蹭——原来它早把主人当作全世界的晴天。

—— 流式结束 ——
完整文本： 从前有只小花猫……
```

---

## 完整代码

```python
import asyncio
from openai.types.responses import ResponseTextDeltaEvent
from agents import Agent, Runner


async def main():
    agent = Agent(
        name="说书人",
        instructions="你是一个会把故事讲得绘声绘色的中文说书人。",
        model="gpt-4o-mini",
    )

    result = Runner.run_streamed(
        agent,
        input="用 100 字讲一个关于小猫的温暖小故事。",
    )

    print("故事开始 ▶\n")
    async for event in result.stream_events():
        if event.type == "raw_response_event":
            if isinstance(event.data, ResponseTextDeltaEvent):
                print(event.data.delta, end="", flush=True)

    print("\n\n—— 流式结束 ——")
    print("完整文本：", result.final_output)


if __name__ == "__main__":
    asyncio.run(main())
```

---

## 代码逐行讲解

### 1. 用 `run_streamed` 代替 `run_sync`

```python
result = Runner.run_streamed(agent, input="用 100 字讲一个关于小猫的温暖小故事。")
```

- `run_sync` / `run`：等全部生成完，一次性给你 `final_output`；
- `run_streamed`：立刻返回一个**流式结果对象**，模型一边生成、一边往这个对象里"推"事件。你必须**持续消费**这些事件，否则这次运行不算真正完成。

### 2. 遍历事件流，抓"文本增量"

```python
async for event in result.stream_events():
    if event.type == "raw_response_event":
        if isinstance(event.data, ResponseTextDeltaEvent):
            print(event.data.delta, end="", flush=True)
```

- `stream_events()` 会产出多种事件：原始响应事件、运行条目事件、Agent 切换事件等；
- 我们关心的是 `raw_response_event`，它的 `data` 可能是 `ResponseTextDeltaEvent`（**一个文本片段/delta**）；
- `event.data.delta` 就是"新蹦出来的那几个字"，`end=""` + `flush=True` 让它们连成一行实时显示。

### 3. 流结束后，`final_output` 才完整可用

```python
print("完整文本：", result.final_output)
```

事件流**消费完**之后，`result` 里才有完整的运行信息（和 `run_sync` 的 `result` 同结构）。所以"流式展示"和"拿到完整结果"并不冲突——先逐字播，最后再用 `final_output`。

> 想看更多事件类型？把 `if event.type == "raw_response_event"` 这层判断去掉，直接 `print(event.type)`，你会看到 `run_item_stream_event`、`agent_updated_stream_event` 等——它们描述了"哪个 Agent 接手、产生了什么条目"，对接下来的 Tracing 概念很有帮助。

---

## 运行机制：事件流与追踪

### 流式是怎么做到的？

大模型本身支持"流式（streaming）"接口：它每生成一个 token 就立刻发一小段回来，而不是憋到最后。SDK 把这层能力包成了 `stream_events()`，让你可以像"听流式广播"一样实时接收。

```
模型 ──token1──▶ ──token2──▶ ──token3──▶ ... ──结束──▶
  │            │            │
  ▼            ▼            ▼
ResponseTextDeltaEvent(d="从")  ("前")  ("有只")
  │
  ▼
你 print(d) 逐字显示 → 用户体验 = "打字机效果"
```

### Tracing（链路追踪）默认就在跑

本例**没有任何追踪相关代码**，但 SDK 已经默默把这次运行记录下来了。一条 Trace 通常包含：

| 层级 | 含义 | 本例会出现 |
|---|---|---|
| **Trace** | 一次完整运行 | 整段讲小猫故事 |
| **Span** | 运行中的一个步骤 | Agent 启动、模型生成、工具调用… |
| **Event** | 更细的节点 | 某次 LLM 输入/输出 |

在带工具的复杂 Agent 里，Tracing 的价值才真正凸显：你能直接看到"模型先调了 `get_weather`，再调了 `add`，最后回答"——和 02 讲的 ReAct 循环一一对应。

**怎么看追踪？**
- 默认：上传到 OpenAI 平台的 **Traces** 页面（需联网且账号开启），打开 `platform.openai.com/traces` 即可回看；
- 关掉：`from agents import set_tracing_disabled; set_tracing_disabled(True)`；
- 自定义后端：接 OpenTelemetry / Langfuse 等，把 trace 落到你自己系统里（生产环境常用）。

---

## 你可以怎么改（小练习）

1. 把本例的 Agent 换成 02 里带 `get_weather` 工具的版本，流式跑一句"北京天气怎样？"，在 Traces 里找找工具调用的 Span。
2. 去掉 `if event.type == "raw_response_event"` 过滤，打印所有事件类型，理解"一次运行由哪些事件组成"。
3. 在代码开头加 `set_tracing_disabled(True)`，观察行为不变，但平台不再记录——理解追踪是可开关的"旁路能力"。

跑起来：

```bash
python main.py
```
