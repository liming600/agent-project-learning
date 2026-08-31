# 03 · 把 Agent 当工具（Agent-as-Tool）

> 目标：理解"多 Agent 协作"的一种经典模式——**调度者模式（Orchestrator / Manager）**：一个主编 Agent 统筹，把具体任务派给几个专业 Agent，再把它们的结果汇总。

## 这个项目是做什么的

现实生活中写文章通常是流水线：**有人调研 → 有人动笔 → 主编统稿**。我们用三个 Agent 复刻这个分工：

- **研究员 Agent**：负责调研，列出要点；
- **写手 Agent**：负责把要点润色成短文；
- **主编 Agent**：不直接写内容，而是像调用函数一样，先后调用"研究员"和"写手"两个工具，最后交稿。

运行效果示意：

```
$ python main.py
纸质书不伤眼、记忆更牢、还能让人慢下来。在屏幕之外，
翻书的触感与墨香，是数字阅读难替代的仪式感。多读纸质书，
给大脑一处安静的栖身之所。
```

注意：你**没有**告诉主编"第一步调研、第二步润色"，它自己按 `instructions` 编排了两个子 Agent。

---

## 完整代码

```python
from agents import Agent, Runner, function_tool


researcher = Agent(
    name="研究员",
    instructions="你是研究员，擅长把一个问题拆成 3 个关键要点，用中文、每条不超过 20 字。",
    model="gpt-4o-mini",
)

writer = Agent(
    name="写手",
    instructions="你是写手，擅长把零散要点改写成一段通顺、有吸引力的中文短文（80 字内）。",
    model="gpt-4o-mini",
)


@function_tool
def research(topic: str) -> str:
    """针对某个主题做一次研究，返回关键要点。

    Args:
        topic: 需要研究的主题
    """
    result = Runner.run_sync(researcher, f"请列出关于「{topic}」的 3 个关键要点：")
    return result.final_output


@function_tool
def polish(draft: str) -> str:
    """把一段草稿润色成流畅短文。

    Args:
        draft: 需要润色的原始草稿
    """
    result = Runner.run_sync(writer, f"请把下面这段草稿润色成短文：\n{draft}")
    return result.final_output


def main():
    editor = Agent(
        name="主编",
        instructions=(
            "你是主编。流程：先调用 research 调研主题拿到要点，"
            "再调用 polish 把要点润色成短文，最后把成品交给用户。"
        ),
        model="gpt-4o-mini",
        tools=[research, polish],
    )

    result = Runner.run_sync(
        editor,
        "帮我做一篇关于「为什么要多读纸质书」的短文。",
    )
    print(result.final_output)


if __name__ == "__main__":
    main()
```

> **兼容性提示（重要）**：本项目在主编 Agent 内部**嵌套调用**了两次 `Runner.run`（研究员、写手各一次），这是 SDK 官方的 **Agent-as-Tool** 标准写法。在 **OpenAI 官方模型**（默认 Responses API，即 `model="gpt-4o-mini"`）下可正常运行；但当你通过 `OpenAIChatCompletionsModel` 接入**第三方兼容模型**（如 DeepSeek）时，SDK 0.22.0 会在工具转换阶段抛出 `Hosted tools are not supported with the ChatCompletions API`。因此**本例建议用 OpenAI 官方模型运行**。嵌套调用本身没有写错，是 SDK 在 Chat Completions 路径下的限制。

---

## 代码逐行讲解

### 1. 定义两个"专业 Agent"

```python
researcher = Agent(name="研究员", instructions="...拆成 3 个关键要点...", model="gpt-4o-mini")
writer    = Agent(name="写手",    instructions="...润色成短文...",      model="gpt-4o-mini")
```

它们和 01/02 里的 Agent 没有任何区别，只是各有专精的人设。

### 2. 把 Agent 包进 `function_tool`

这是本项目最关键的一步：

```python
@function_tool
def research(topic: str) -> str:
    result = Runner.run_sync(researcher, f"请列出关于「{topic}」的 3 个关键要点：")
    return result.final_output
```

- 我们写了一个普通工具函数 `research`；
- 它的**函数体内部**又调用了一次 `Runner.run_sync(researcher, ...)`——也就是**在一个 Agent 里跑了另一个 Agent**；
- 子 Agent 的回答被当作这个工具的**返回值**交还给主编。

> 于是"研究员 Agent"对主编来说，就**表现得和一个普通函数工具完全一样**：传入主题、返回要点。这就是 "Agent-as-Tool" 名字的由来。

### 3. 主编 Agent 只负责调度

```python
editor = Agent(
    name="主编",
    instructions="你是主编。流程：先调用 research ... 再调用 polish ... 最后把成品交给用户。",
    model="gpt-4o-mini",
    tools=[research, polish],   # 它用的"工具"其实是另外两个 Agent
)
```

主编自己不写内容，只根据指令**决定先调哪个、后调哪个工具**，并把上一个工具的结果喂给下一个。这就是"调度者/管理者模式"。

---

## 运行机制：嵌套运行与调度循环

```
                     ┌─────────────── 主编 Agent 的运行循环 ───────────────┐
                     │                                                      │
  用户问题 ─────────▶│  模型思考：我要先调研，再润色                        │
                     │     │                                                │
                     │     ▼ 调用 research("为什么要多读纸质书")            │
                     │  ┌──────────────────────────────────────────────┐   │
                     │  │  内层：Runner.run_sync(researcher, ...)        │   │
                     │  │   研究员 Agent 跑一轮 → 返回 3 个要点          │   │
                     │  └──────────────────────────────────────────────┘   │
                     │     │ 要点作为工具返回值回到主编上下文              │
                     │     ▼ 调用 polish(要点)                             │
                     │  ┌──────────────────────────────────────────────┐   │
                     │  │  内层：Runner.run_sync(writer, ...)            │   │
                     │  │   写手 Agent 跑一轮 → 返回润色后的短文         │   │
                     │  └──────────────────────────────────────────────┘   │
                     │     │ 短文作为工具返回值回到主编上下文              │
                     │     ▼ 模型：信息齐了，输出最终成品  ← final answer  │
                     └──────────────────────────────────────────────────────┘
```

要点：

- **嵌套执行**：主编的一次 `run` 内部，触发了研究员、写手两次"子 run"。每次 `Runner.run` 都是一次独立的 Agent 循环（见 02 的 ReAct）。
- **主编全程掌控**：和 04 的"交接（handoff）"不同——交接是把**对话权整个让出去**；而这里主编始终是"总指挥"，子 Agent 只是它调用的"工具"，结果都汇总回主编手里。
- **何时用哪种**：
  - 想要"一个大脑统一决策、多个专家当工具" → 用 **Agent-as-Tool**（本例）；
  - 想要"把整段对话移交给另一专家继续聊" → 用 **Handoff**（见 04）。

> SDK 也内置了把 Agent 批量转成工具的便利函数（`agents.extensions` 里的 `agents_as_tools`），但**手动包一层 `function_tool`** 更直观，也最能让你看清"Agent 是怎么被当作工具调用的"。

---

## 你可以怎么改（小练习）

1. 再加一个 `fact_check` 工具（包一个"审核 Agent"），让主编在交稿前先过一遍事实核查，体会"流水线可无限加环节"。
2. 把 `research` 改成异步（`async def` + `await Runner.run(...)`），再用 `Runner.run`（异步版）驱动主编，看看嵌套异步怎么写。
3. 让主编的 `instructions` 更"懒"一点（比如不告诉它顺序），观察它能否自己推理出"先调研再润色"的依赖关系。

跑起来：

```bash
python main.py
```
---

## 扩展阅读

> 想把这个知识点学透？下面按「先建立直觉 → 看权威定义 → 进阶实战」的顺序整理了资料，挑感兴趣的顺藤摸瓜即可。本项目只是"跑通 demo + 懂个概念"，这些资料能帮你把对应主题补成"够用的知识量"。

### 1. 多 Agent 编排：Orchestrator / Manager 模式
- 📘 **Anthropic《Building effective agents》"Orchestrator-worker" 一节**：本项目就是这一模式的迷你版——一个中枢把任务派给多个专家、汇总结果。 https://www.anthropic.com/research/building-effective-agents
- 📘 **OpenAI Agents SDK · Agent orchestration 文档**：讲清 `handoffs` 与 `agents-as-tools` 各自的取舍。 https://openai.github.io/openai-agents-python/

### 2. 真实生产里的多 Agent 系统
- 🚀 **Anthropic《How we built our multi-agent research system》**：看真实系统里 lead/subagent 怎么分工、上下文怎么隔离、工具描述怎么写才不把模型带偏。 https://www.anthropic.com/engineering/built-multi-agent-research-system

