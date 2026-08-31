# 01 · 你的第一个 Agent

> 目标：用最少的代码跑通一个会"思考 → 回答"的 Agent，并理解 `Runner` 背后那一轮循环。

## 这个项目是做什么的

它就是"Hello World"级别的 Agent：你定义一个带人设的助手，问它一个问题，它用一句话回答你。

运行效果示意：

```
$ python main.py
Agent 是一个能感知环境、自主决策并调用工具去完成目标的智能程序。
```

没有工具、没有多 Agent，先把"单 Agent 是怎么跑起来的"这条主线看明白，后面所有进阶都建立在这之上。

---

## 完整代码

`main.py`：

```python
from agents import Agent, Runner


def main():
    agent = Agent(
        name="小助手",
        instructions="你是一个热心、简洁的中文助手，回答尽量短，不超过两句话。",
        model="gpt-4o-mini",
    )

    result = Runner.run_sync(agent, "用一句话告诉我，什么是 Agent？")
    print(result.final_output)


if __name__ == "__main__":
    main()
```

---

## 代码逐行讲解

### 1. 定义 Agent

```python
agent = Agent(
    name="小助手",
    instructions="你是一个热心、简洁的中文助手，回答尽量短，不超过两句话。",
    model="gpt-4o-mini",
)
```

- `name`：**必填**，给 Agent 起个名字，方便在日志/追踪里区分（也常用于多 Agent 场景）。
- `instructions`：它的"人设 + 工作守则"，本质就是一段系统提示词（system prompt）。你写越清楚，它表现越稳。
- `model`：用哪个大模型。写死成 `gpt-4o-mini` 是为了 reproducible（结果可复现、便宜）。不写则用 SDK 默认模型。

> 小知识：`Agent` 不是"一个人"，而是一份**配置**：名字 + 指令 + 模型 +（后面会加的）工具 + 交接对象。真正干活的是被 `Runner` 驱动起来的那一轮运行。

### 2. 用 Runner 跑起来

```python
result = Runner.run_sync(agent, "用一句话告诉我，什么是 Agent？")
```

- `Runner` 是 SDK 的"发动机"。`run_sync` 表示**同步**运行（等你这句跑完才返回），对脚本最省心。
- 第二个参数是用户输入（这里是一句问话）。
- 它返回的是一个 `RunResult` 对象，里面装着这一轮运行的全部信息。

### 3. 取出回答

```python
print(result.final_output)
```

- `final_output`：模型最终给你的那句回答（纯文本）。后面项目里你还会见到 `last_agent`、`to_input_list()` 等更丰富的字段。

---

## 运行机制：背后到底发生了什么

你只写了 3 行，但 `Runner.run_sync` 内部其实跑了一轮 **Agent Loop（智能体循环）**，可以简化成下面这张图：

```
        ┌─────────────────────────────────────────┐
        │            Runner.run_sync               │
        └─────────────────────────────────────────┘
                         │
                         ▼
        把 [instructions + 用户输入] 发给模型
                         │
                         ▼
                ┌────────────────┐
                │   大模型思考   │
                └────────────────┘
                         │
            ┌────────────┴────────────┐
            │                         │
      返回纯文本（final answer）   返回"要调用工具"
            │                         │
            ▼                         ▼
       ✅ 循环结束              执行工具 → 把结果塞回上下文
                                        │
                                        └── 再问模型一次（直到给出最终回答或达到轮数上限）
```

这一轮循环的核心逻辑是：

1. 把 **指令 + 历史消息** 组装好，发给大模型；
2. 模型要么**直接给最终答案**，要么**要求调用某个工具**（本例没有工具，所以只会走第一条路）；
3. 如果要求调工具，SDK 替你执行，再把结果喂回模型，让它继续想——如此反复，直到模型给出最终回答或达到 `max_turns` 上限。

在 01 里没有工具，所以这个循环**只转了一圈**就结束了。等到 02 你给它装上"手"，就能亲眼看到循环转第二圈、第三圈的样子。

> 关于同步与异步：本例用 `run_sync`。等你需要**流式输出**（06 项目）或在同一个事件循环里并发跑多个 Agent 时，就要改用 `async` 写法：
> ```python
> import asyncio
> from agents import Agent, Runner
> 
> async def main():
>     agent = Agent(name="小助手", instructions="你很简洁", model="gpt-4o-mini")
>     result = await Runner.run(agent, "你好")
>     print(result.final_output)
> 
> asyncio.run(main())
> ```
> `run_sync` 只是把上面这段异步逻辑帮你包成了一行同步调用，二者本质相同。

---

## 你可以怎么改（小练习）

1. 把 `instructions` 改成"你是一个毒舌但善良的评论家"，再问它同一个问题，看人设如何改变回答风格。
2. 把 `model` 改成 `gpt-4o`，对比回答质量与速度（注意费用会高一些）。
3. 试着把问题换成"帮我写一首关于秋天的五言绝句"，观察 `final_output` 的变化。

跑起来：

```bash
python main.py
```
---

## 扩展阅读

> 想把这个知识点学透？下面按「先建立直觉 → 看权威定义 → 进阶实战」的顺序整理了资料，挑感兴趣的顺藤摸瓜即可。本项目只是"跑通 demo + 懂个概念"，这些资料能帮你把对应主题补成"够用的知识量"。

### 1. 什么是 Agent / Agent Loop
- 📘 **Anthropic《Building effective agents》**（必读基石）：讲清"agent 是什么、workflow 与 agent 的区别、什么时候该用/不该用 agent"，全文几乎就是本仓库所有项目的设计哲学来源。 https://www.anthropic.com/research/building-effective-agents
- 📘 **OpenAI Agents SDK 官方文档 · Quickstart**：用同一个 SDK 从零跑通第一个 Agent。 https://openai.github.io/openai-agents-python/
- 🛠️ **OpenAI Agents SDK GitHub · examples 目录**：对照官方示例，看真实写法。 https://github.com/openai/openai-agents-python

### 2. Runner 与同步/异步、模型调用机制
- 📘 **OpenAI Agents SDK · Running agents**：讲清 `run` / `run_sync` / `run_streamed` 的区别与 Agent Loop 生命周期。 https://openai.github.io/openai-agents-python/running_agents/
- 🚀 **Anthropic《Effective harnesses for long-running agents》**：理解"Agent 如何在多轮、多上下文窗口里持续推进长任务"，为后面"上下文/会话"打基础。 https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents

