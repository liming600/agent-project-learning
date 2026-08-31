# 07 · 共享上下文（Context）+ 多轮记忆（Session）

> 目标：厘清两个新手最容易混的概念——**Context（本地共享状态）** 和 **多轮记忆（对话历史）**，并各写一个最小示例：用 context 把"用户画像"喂给工具，用 `to_input_list()` 让 Agent "记得"上一轮聊了什么。

## 这个项目是做什么的

做一个"会员助手"，演示两件独立的事：

1. **Context（上下文）**：定义一个 `UserProfile`（姓名、是否 VIP、生日），把它传给 Agent。工具靠它判断"该给什么权益"——但这段信息**不会**发给模型，只有你的代码（工具）能读。
2. **多轮记忆**：先问"我有什么权益"，再追问"生日那天有活动吗？"。第二轮把第一轮的历史接上，助手才能"记得"你是 VIP、生日是 8/31。

运行效果示意：

```
$ python main.py
第一轮： 小明 是 VIP，可享：专属客服、免费包邮、生日礼包。
第二轮： 作为 VIP，你生日（8 月 31 日）当天可额外领取专属生日礼包一份哦！
```

---

## 完整代码

```python
from dataclasses import dataclass

from agents import Agent, Runner, RunContextWrapper, function_tool


@dataclass
class UserProfile:
    name: str
    is_vip: bool
    birthday: str


@function_tool
def get_benefits(wrapper: RunContextWrapper[UserProfile]) -> str:
    """根据用户身份返回可享受的会员权益。"""
    user = wrapper.context
    if user.is_vip:
        return f"{user.name} 是 VIP，可享：专属客服、免费包邮、生日礼包。"
    return f"{user.name} 是普通用户，可享：满 99 包邮。"


def main():
    profile = UserProfile(name="小明", is_vip=True, birthday="2000-08-31")

    agent = Agent[UserProfile](
        name="会员助手",
        instructions="你根据用户的会员工具查询结果，用中文友好地介绍权益。",
        model="gpt-4o-mini",
        tools=[get_benefits],
    )

    result = Runner.run_sync(
        agent,
        "我现在有什么会员权益？",
        context=profile,
    )
    print("第一轮：", result.final_output)

    follow_up = result.to_input_list() + [
        {"role": "user", "content": "那我生日那天有什么特别活动吗？"}
    ]
    result2 = Runner.run_sync(agent, follow_up, context=profile)
    print("第二轮：", result2.final_output)


if __name__ == "__main__":
    main()
```

---

## 代码逐行讲解

### 1. 定义上下文（本地状态）

```python
@dataclass
class UserProfile:
    name: str
    is_vip: bool
    birthday: str
```

`UserProfile` 就是一个普通的 Python 数据类，用来装"这次对话相关的状态"。它可以放任何东西：用户画像、数据库连接、配置、计数器等。

### 2. 工具通过 `RunContextWrapper` 读 context

```python
@function_tool
def get_benefits(wrapper: RunContextWrapper[UserProfile]) -> str:
    user = wrapper.context
    if user.is_vip:
        return f"{user.name} 是 VIP，可享：..."
```

- 工具第一个参数不是普通参数，而是 `RunContextWrapper[UserProfile]`；
- 通过 `wrapper.context` 拿到我们传入的 `profile`；
- **关键点**：`UserProfile` 里的字段**不会**出现在发给模型的提示词里。模型只知道"有个工具能查权益"，但看不到"小明是 VIP、生日 8/31"——这些只有你的代码（工具）读得到。这避免了敏感信息泄露给模型，也省 token。

### 3. 用泛型标注 `Agent[UserProfile]`

```python
agent = Agent[UserProfile](name="会员助手", ...)
```

`Agent[UserProfile]` 只是**类型提示**，告诉类型检查器"这个 Agent 配套的 context 是 UserProfile 类型"。写错工具签名时编辑器能提前报错，运行时行为和普通 `Agent(...)` 一样。

### 4. 注入 context

```python
result = Runner.run_sync(agent, "我现在有什么会员权益？", context=profile)
```

`context=profile` 把状态注入这一次运行；之后所有工具、生命周期钩子都能拿到它。

### 5. 多轮记忆：`to_input_list()`

```python
follow_up = result.to_input_list() + [
    {"role": "user", "content": "那我生日那天有什么特别活动吗？"}
]
result2 = Runner.run_sync(agent, follow_up, context=profile)
```

- `result.to_input_list()`：把**第一轮的全部消息**（用户问 + 模型答 + 工具调用与结果）整理成一个列表；
- 我们往后面**追加**新的用户提问，再作为 `input` 传给第二轮；
- 这样模型在第二轮就能"看到"第一轮发生了什么，自然就"记得"你是 VIP、生日 8/31。

---

## 运行机制：Context ≠ 对话历史

这两个东西经常被混为一谈，其实职责完全不同：

```
┌──────────────────────────────────────────────────────────────┐
│  Context（本地状态）                │ 多轮记忆（对话历史）        │
├──────────────────────────────────────────────────────────────┤
│ • 你创建的任意 Python 对象        │ • 模型输入里的一串消息       │
│ • 只给代码（工具/钩子）用          │ • 由 SDK 自动累积           │
│ • 绝不上送模型                     │ • 会发给模型，让它"记得"     │
│ • 适合：用户画像/DB 连接/配置      │ • 适合：连续对话             │
│ • 通过 context= 注入               │ • 通过 to_input_list() 续接 │
└──────────────────────────────────────────────────────────────┘
```

为什么"多轮记忆"要手动拼历史？因为**模型本身是无状态的**——它每次调用都只看到你这次传给它的消息列表。所谓"记得上一轮"，本质上是你把上一轮的消息又发了一遍给它（这正是 ChatGPT 网页版在后台做的事）。`to_input_list()` 就是 SDK 帮你把"这一轮产生的所有消息"打包好，方便你接上下一轮。

> 进阶：SDK 还提供 **Session** 机制（`session` / `conversation_id`），可以帮你自动把历史存到后端（内存、文件、数据库），不用每次手动 `to_input_list()`。新手先用手动方式理解原理，再上 Session 会更顺。

---

## 你可以怎么改（小练习）

1. 给 `UserProfile` 加一个 `points: int` 积分字段，新增 `get_points` 工具读取它，体会"context 给工具喂数据"。
2. 把 `is_vip` 改成 `False` 再跑，观察工具输出和助手回答的变化——理解"状态驱动行为"。
3. 故意**不**用 `to_input_list()`，第二轮直接问"那我生日呢？"，看助手是否还能答对——验证"记忆确实来自历史拼接"。

跑起来：

```bash
python main.py
```
---

## 扩展阅读

> 想把这个知识点学透？下面按「先建立直觉 → 看权威定义 → 进阶实战」的顺序整理了资料，挑感兴趣的顺藤摸瓜即可。本项目只是"跑通 demo + 懂个概念"，这些资料能帮你把对应主题补成"够用的知识量"。

### 1. 上下文工程（Context Engineering）
- 📘 **Anthropic《Effective context engineering for AI agents》**（强烈推荐）：系统讲清"上下文工程"——write / select / compress / isolate 四类策略，以及为什么 Agent 必须精心管理上下文窗口。 https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents
- 📝 **Lance Martin《Context Engineering for Agents》**（Karpathy "上下文工程是门艺术"名言出处，四类策略详解）： https://rlancemartin.github.io/2025/06/23/context_engineering/

### 2. Context（本地状态）与多轮记忆
- 📘 **OpenAI Agents SDK · Running agents / Sessions**：`to_input_list()` 手动拼历史、Session 自动存历史（内存/文件/数据库）。 https://openai.github.io/openai-agents-python/running_agents/

### 3. 真实系统中的上下文工程
- 🚀 **《Context Engineering in Manus》**（Lance Martin 与 Manus 联创对谈笔记）：reduce / offload / isolate 三类真实策略，以及多 Agent 如何用 sub-agent 隔离上下文。 https://rlancemartin.github.io/2025/10/15/manus/

