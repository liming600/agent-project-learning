# 06 · 流式输出（Streaming）+ 链路追踪（Tracing）

> 目标：体验 Agent 两种"看得见"的能力——**流式输出**让你像 ChatGPT 一样逐字看到回答；**链路追踪**让你回看"这次运行到底调了哪些工具、转给了谁、模型怎么想"。这两样是理解 Agent 内部、做调试与上线监控的基础。

## 这个项目是做什么的

- **流式**：让模型边生成边把字"吐"出来，而不是等全部生成完才一次性打印；
- **追踪**：Agents SDK **默认**就把这次运行的每一步自动记录下来，你能在 OpenAI 平台的 Traces 页面看到"运行录像"。

为了让"追踪"有用武之地，这个例子**给 Agent 注册了一个工具（查天气），并给出会触发它的输入**——工具调不调由模型在运行时自主决定；本例会触发调用，于是后台的 Trace 出现 `FunctionTool` 这一段，你就能直观看到"模型先想、再调工具、最后回答"的完整过程。

运行效果示意（终端里字是一个个蹦出来；天气是工具查到的，故事是流式吐出来的）：

```
$ python main.py
故事开始 ▶

北京今天晴，22℃。小猫趴在晒得暖烘烘的窗台，看楼下梧桐叶被风卷起又落下。
它把脑袋搁在主人的拖鞋上，等那句熟悉的"回来啦"——晴天，就是有人等你回家的日子。

—— 流式结束 ——
完整文本： 北京今天晴，22℃……
```

> 终端只显示"流式吐字"。但这次运行其实偷偷多干了一件事：Agent 先调了 `get_weather("北京")` 这个工具，再把结果写进故事。这件事你在终端看不到，却能在 OpenAI 后台的 Traces 页面回放出来——这正是下一节要讲的链路追踪。

---

## 完整代码

```python
import asyncio
from openai.types.responses import ResponseTextDeltaEvent
from agents import Agent, Runner, function_tool


@function_tool
def get_weather(city: str) -> str:
    """查询指定城市的当前天气（示例用假数据，真实场景可换成天气 API）。"""
    # 用假数据避免联网依赖；真实项目把下面这行换成 requests 调天气接口
    db = {"北京": "晴，22℃", "上海": "多云，25℃", "广州": "小雨，28℃"}
    return db.get(city, f"{city}：天气未知")


async def main():
    agent = Agent(
        name="天气说书人",
        instructions="你是一个会结合实时天气讲故事的中文说书人；当用户的问题涉及某个城市的天气时，先调用 get_weather 查询，再据此讲一个 100 字内的温暖小故事。",
        model="gpt-4o-mini",
        tools=[get_weather],
    )

    result = Runner.run_streamed(
        agent,
        input="北京现在天气怎么样？顺便用 100 字讲个贴合天气的小故事。",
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

### 1. 用 `function_tool` 定义一个工具，再"注册"给 Agent

```python
@function_tool
def get_weather(city: str) -> str:
    """查询指定城市的当前天气（示例用假数据，真实场景可换成天气 API）。"""
    db = {"北京": "晴，22℃", "上海": "多云，25℃", "广州": "小雨，28℃"}
    return db.get(city, f"{city}：天气未知")
```

- `@function_tool` 把普通函数变成 Agent 能调用的工具；**函数名 + 参数类型 + 文档字符串** 会自动变成工具说明交给模型；
- 这里用假数据避免联网依赖（和 02 的写法一致）；真实项目把那行 `return` 换成 `requests` 调天气 API 即可；
- 通过 `Agent(tools=[get_weather])` 把工具**注册**到 Agent 上——注意是"提供 / 挂上去"，不是"调用"。

> **关键认知：工具是"交给模型"的，不是代码里写死调用的。**
> 你在这段代码里**从没有写过 `get_weather("北京")` 这样的直接调用**。真正发生的顺序是：模型读到你的输入"北京现在天气怎么样"和指令 → **自己判断**需要先查天气 → 自己生成工具调用 `get_weather(city="北京")`（参数"北京"也是模型从你的问题里提取的）→ SDK 替它执行函数 → 把结果喂回模型 → 模型再讲故事。
> 所以"调用哪个工具、传什么参数、要不要调"是**模型在运行时决定的**，作者只负责"把工具放进菜单"和"写一句使用建议"。这正是 Agent 和"写死的脚本"最根本的区别。
> *亲手验证*：把 `instructions` 改成"你是一个纯说书人，绝不查天气"，再问"讲个关于猫的故事"，你会发现 Trace 里**根本没有 FunctionTool Span**——工具调不调，是模型按指令和输入判断的，不是代码锁死的。

### 2. 用 `run_streamed` 代替 `run_sync`

```python
result = Runner.run_streamed(agent, input="北京现在天气怎么样？顺便用 100 字讲个贴合天气的小故事。")
```

- `run_sync` / `run`：等全部生成完，一次性给你 `final_output`；
- `run_streamed`：立刻返回一个**流式结果对象**，模型一边生成、一边往这个对象里"推"事件。你必须**持续消费**这些事件，否则这次运行不算真正完成；
- 注意 `Agent(tools=[get_weather])`：把工具挂上去，模型在需要时就会调用它（先查天气，再讲故事）。

### 3. 遍历事件流，抓"文本增量"

```python
async for event in result.stream_events():
    if event.type == "raw_response_event":
        if isinstance(event.data, ResponseTextDeltaEvent):
            print(event.data.delta, end="", flush=True)
```

- `stream_events()` 会产出多种事件：原始响应事件、运行条目事件、Agent 切换事件等；
- 我们关心的是 `raw_response_event`，它的 `data` 可能是 `ResponseTextDeltaEvent`（**一个文本片段/delta**）；
- `event.data.delta` 就是"新蹦出来的那几个字"，`end=""` + `flush=True` 让它们连成一行实时显示；
- **工具调用期间不会吐字**：模型先"想"完（决定调 `get_weather`、拿到结果），才开始流式讲故事，所以你会先看到一段短暂停顿，再看到字一个个蹦出来。

### 4. 流结束后，`final_output` 才完整可用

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
ResponseTextDeltaEvent(d="北京")  ("今天")  ("晴")
  │
  ▼
你 print(d) 逐字显示 → 用户体验 = "打字机效果"
```

### Tracing（链路追踪）默认就在跑

你可能疑惑："我代码里一行追踪相关的都没写，它怎么追踪的？" 答案：**追踪是 SDK 的默认行为，不是你要主动调的功能。**

只要调用 `Runner.run` / `run_sync` / `run_streamed` 中的任意一个，SDK 内部都会自动做三件事：

1. 给这次运行开一个 **Trace**（"一次完整运行"的容器）；
2. 把运行中的每个关键动作包成 **Span**（"一个步骤"），例如：Agent 启动、模型生成、工具调用、交接；
3. 运行结束后，把这些 Span **自动上传到 OpenAI 后台**（用你设的同一个 `OPENAI_API_KEY` 鉴权）。

换句话说，**追踪就"长"在 `Runner` 里面**。你没写任何 `trace.xxx()` 代码，是因为 SDK 已经替你埋好点了——这点和 `Agent` 默认读 `OPENAI_API_KEY`、默认走 `gpt-4o-mini` 是同一个道理：**默认帮你做了，你不用管**。所以"本例没有任何追踪代码，但 SDK 已经默默把这次运行记录下来了"说的就是：你只管跑，记录是 SDK 顺手干的。

**记录到哪了？** 默认上传到 OpenAI 平台的 **Traces 页面**。你本地的 `python main.py` 跑完，后台就多了一条记录：

```
你本地跑 python main.py
        │  Runner 自动采集本次运行的 Span
        ▼
OpenAI 后台 platform.openai.com/traces   ← 用同一个 API Key 登录就能看到
        │
        ▼
一条 Trace：  查北京天气 + 讲一个故事
  ├─ Span: Agent「天气说书人」启动
  ├─ Span: 模型生成（LLM 思考：我要先调 get_weather）
  ├─ Span: FunctionTool「get_weather("北京")」→ 返回 "晴，22℃"
  └─ Span: 模型生成（流式吐出最终故事）
```

**这次 Trace 里能看到什么？** 因为例子里加了 `get_weather` 工具，Trace 不再是"无聊的两段"，而是能回放出完整的 ReAct 过程：

1. Agent「天气说书人」启动；
2. 模型生成 → 决定调用 `get_weather("北京")`（这一步就是 02 讲的"模型要调工具"）；
3. `FunctionTool` Span 记录这次工具调用与返回值 `"晴，22℃"`；
4. 模型再生成 → 流式吐出最终故事。

调试时，如果哪一步卡住（比如工具报错、模型没调用工具），你打开 Traces 页面一眼就能定位——这就是链路追踪存在的意义。更复杂的**多 Agent 交接（04）**、**护栏（05）** 也会在 Trace 里留下对应的 Handoff / Guardrail Span。

**怎么看 / 怎么关？**
- 看：默认上传到 OpenAI **Traces** 页面（需联网且账号正常），打开 `platform.openai.com/traces` 回看；
- 关：`from agents import set_tracing_disabled; set_tracing_disabled(True)`；
- 换后端：接 OpenTelemetry / Langfuse 等，把 Trace 落到你自己系统（生产环境常用）。

> 注意：默认开启意味着**你的输入 / 输出会被发到 OpenAI**（和模型调用走的是同一个通道）。用本地模型或处理敏感数据时，记得 `set_tracing_disabled(True)` 关掉，避免数据外泄。

---

## 你可以怎么改（小练习）

1. 打开 `platform.openai.com/traces`，找到刚才这条 Trace，确认能看到 `get_weather` 的 FunctionTool Span，并看看模型"决定调工具"的那次生成长什么样。
2. 去掉 `if event.type == "raw_response_event"` 过滤，打印所有事件类型，理解"一次运行由哪些事件组成"（你会看到工具调用对应的 `run_item_stream_event`）。
3. 在代码开头加 `set_tracing_disabled(True)`，观察行为不变，但平台不再记录——理解追踪是可开关的"旁路能力"。
4. 把 `instructions` 改成"你是一个纯说书人，绝不查天气"，输入换成"讲个关于猫的故事"，再跑一次——观察 Trace 里**不再出现 FunctionTool Span**。这步最关键：它证明"调不调工具"是模型自己决定的，不是你写死的。

跑起来：

```bash
python main.py
```
---

## 扩展阅读

> 想把这个知识点学透？下面按「先建立直觉 → 看权威定义 → 进阶实战」的顺序整理了资料，挑感兴趣的顺藤摸瓜即可。本项目只是"跑通 demo + 懂个概念"，这些资料能帮你把对应主题补成"够用的知识量"。

### 1. 流式输出（Streaming）
- 📘 **OpenAI Agents SDK · Streaming 文档**：`run_streamed` / `stream_events()`、各类事件（raw_response_event、run_item_stream_event、agent_updated_stream_event）。 https://openai.github.io/openai-agents-python/

### 2. 链路追踪（Tracing）
- 📘 **OpenAI Agents SDK · Tracing 文档**：Trace / Span 概念、默认开启、`custom_span`、自定义 trace processor。 https://github.com/openai/openai-agents-python/blob/main/docs/tracing.md
- 📘 **OpenAI Agents SDK · Integrations & observability**：如何把 Trace 接到外部后端。 https://openai.github.io/openai-agents-python/

### 3. 生产级可观测性
- 🚀 **OpenTelemetry 官方**：把 Trace 落到你自己系统（生产常用）。 https://opentelemetry.io/
- 🚀 **Langfuse**（开源 LLM 可观测平台，可接 Agents SDK tracing）： https://langfuse.com/

