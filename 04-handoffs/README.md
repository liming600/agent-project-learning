# 04 · 多 Agent 交接（Handoff）：智能客服分诊台

> 目标：理解 OpenAI Agents SDK 的招牌原语 **Handoff（交接）**——把"整段对话"连同上下文，整体移交给另一个更专业的 Agent。这是比 03「Agent-as-Tool」更"彻底"的多 Agent 协作方式。

## 这个项目是做什么的

模拟一个客服系统：

- **分诊台 Agent**：前台，判断用户问题属于哪一类；
- **中文客服 / 英文支持 / 退款专员**：三个专家，各自只处理一类问题。

你用一句英文问"怎么退款"，分诊台会**自动把整段对话转给退款专员**，由专员继续把话说完。代码最后还会打印 `result.last_agent.name`，让你亲眼看到"最终是谁在回答"。

运行效果示意：

```
$ python main.py
回答： You can request a refund from your order page under "Orders > Request refund"...
实际由： 退款专员 完成
```

---

## 完整代码

```python
from agents import Agent, Runner, handoff


chinese_agent = Agent(
    name="中文客服",
    handoff_description="处理中文相关的售前与售后咨询",
    instructions="你用简体中文回答用户的售前与售后问题，语气亲切。",
    model="gpt-4o-mini",
)

english_agent = Agent(
    name="English support",
    handoff_description="Handle English-language questions",
    instructions="Answer user questions in English, friendly and concise.",
    model="gpt-4o-mini",
)

refund_agent = Agent(
    name="退款专员",
    handoff_description="处理退款、退货类请求",
    instructions="你负责处理退款退货。先确认订单信息，再给出处理方案。",
    model="gpt-4o-mini",
)

triage = Agent(
    name="分诊台",
    instructions=(
        "你是前台分诊。先判断用户问题，再转给最合适的专员："
        "中文问题转「中文客服」，英文问题转「English support」，"
        "退款退货转「退款专员」。"
    ),
    model="gpt-4o-mini",
    # 中文 Agent name 会被 SDK 自动转成 transfer_to_xxx 的工具名；
    # 直接用中文可能因编码冲突，所以这里用 tool_name_override 显式指定英文工具名。
    handoffs=[
        handoff(chinese_agent, tool_name_override="transfer_to_chinese_support"),
        handoff(english_agent, tool_name_override="transfer_to_english_support"),
        handoff(refund_agent, tool_name_override="transfer_to_refund"),
    ],
)


def main():
    result = Runner.run_sync(
        triage,
        "I want to return my order, how do I get a refund?",
    )
    print("回答：", result.final_output)
    print("实际由：", result.last_agent.name, "完成")


if __name__ == "__main__":
    main()
```

---

## 代码逐行讲解

### 1. 专家 Agent 多了 `handoff_description`

```python
chinese_agent = Agent(
    name="中文客服",
    handoff_description="处理中文相关的售前与售后咨询",
    instructions="你用简体中文回答用户的售前与售后问题，语气亲切。",
    model="gpt-4o-mini",
)
```

`handoff_description` 是"被交接时"才用得上的字段：它会被写进交接工具的说明里，**提示分诊台模型"什么时候该把对话交给这个专家"**。写清楚，模型选人才准。

### 2. 分诊台用 `handoffs=[...]` 声明"我能转给谁"

```python
triage = Agent(
    name="分诊台",
    instructions="你是前台分诊。先判断用户问题，再转给最合适的专员：...",
    model="gpt-4o-mini",
    handoffs=[
        handoff(chinese_agent, tool_name_override="transfer_to_chinese_support"),
        handoff(english_agent, tool_name_override="transfer_to_english_support"),
        handoff(refund_agent, tool_name_override="transfer_to_refund"),
    ],
)
```

- 直接放 `Agent` 实例（如 `chinese_agent`）即可建立默认交接；SDK 会自动生成 `transfer_to_<Agent.name>` 的工具名；
- 用 `handoff(...)` 是"精细模式"，可以显式指定 `tool_name_override`（**非英文 Agent name 强烈建议加**，避免底层 function name 冲突），还能加 `on_handoff` 回调、`input_filter` 输入过滤、`input_type` 携带结构化数据等（进阶，本例不展开）。

### 3. 打印"最终是谁在回答"

```python
print("实际由：", result.last_agent.name, "完成")
```

`result.last_agent` 是这一轮运行里**最后接手对话的 Agent**。交接发生后，它就不再是分诊台，而是被移交过去的专家——这个字段能帮你验证交接真的发生了。

---

## 运行机制：交接 ≠ 普通工具调用

很多人会误以为 handoff 就是"调了个工具"。其实它和 03 的 Agent-as-Tool 有本质区别：

```
        ┌──────── 一次 run_sync 内的对话流 ─────────┐
        │                                           │
 用户 ─▶│  分诊台思考：这是英文退款问题              │
        │     │ 调用 transfer_to_refund（交接工具）    │
        │     ▼                                      │
        │  【SDK 把对话控制权整体移交给 退款专员】     │
        │     │ 退款专员看到完整历史（含用户原话）     │
        │     ▼                                      │
        │  退款专员继续聊，直到给出最终回答           │
        │                                           │
        └───────────────────────────────────────────┘
                  result.last_agent == 退款专员
```

对照 03 的"调度者模式"，区别一目了然：

| 维度 | 03 Agent-as-Tool（主编模式） | 04 Handoff（交接模式） |
|---|---|---|
| 控制权 | 主编**始终掌控**，子 Agent 只是工具 | 对话权**整体让出**给专家 |
| 谁在收尾 | 主编（调度者） | 被交接的**专家**（`last_agent` 变了） |
| 上下文 | 工具结果汇总回主编 | **整段对话历史**随交接一起带走 |
| 适用场景 | 一个大脑统一决策、分步调用专家 | 话题/语言/职责切换，需要专家接着聊 |

> 直白比喻：Agent-as-Tool 像"老板把活派给下属、下属交差回来"；Handoff 像"前台把客人直接领到对应柜台，由那个柜台的员工接着服务"。

**关键规则（务必记住）：**
- Handoff 发生在**同一次 `run` 内部**，不会开新会话；
- 输入护栏（`input_guardrails`）**只跑在链路上第一个 Agent**（本例即分诊台）上；
- 输出护栏（`output_guardrails`）**只跑在最终产出答案的那个 Agent** 上。

---

## 你可以怎么改（小练习）

1. 把问题换成中文"我的订单什么时候发货？"，再跑一次，看 `last_agent` 是否变成"中文客服"。
2. 给 `refund_agent` 加一个 `on_handoff` 回调（打印"已转接退款专员"），体会交接触发的副作用。
3. 试试用 `handoff(chinese_agent, input_filter=...)` 在交接时"抹掉"之前的工具调用记录，理解输入过滤的作用。

跑起来：

```bash
python main.py
```
---

## 扩展阅读

> 想把这个知识点学透？下面按「先建立直觉 → 看权威定义 → 进阶实战」的顺序整理了资料，挑感兴趣的顺藤摸瓜即可。本项目只是"跑通 demo + 懂个概念"，这些资料能帮你把对应主题补成"够用的知识量"。

### 1. Handoff（交接）原语
- 📘 **OpenAI Agents SDK · Handoffs 文档**：含 `tool_name_override`、`input_filter`、`on_handoff` 等进阶用法（本项目用到的中文名冲突解决就在这里）。 https://openai.github.io/openai-agents-python/
- 📘 **OpenAI Agents SDK · Agent orchestration 文档**：何时用 handoff、何时用 agents-as-tools。 https://openai.github.io/openai-agents-python/

### 2. 何时"交接/路由"而非硬编码流程
- 📘 **Anthropic《Building effective agents》**：理解"路由（routing）"与"交接"在什么场景比写死流程更优。 https://www.anthropic.com/research/building-effective-agents

### 3. 真实多 Agent 系统参考
- 🚀 **Anthropic《How we built our multi-agent research system》**：lead Agent 分解任务、派发给并行 subagent 的真实工程经验。 https://www.anthropic.com/engineering/built-multi-agent-research-system

