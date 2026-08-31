"""07 - 共享上下文（Context）+ 多轮记忆（Session）。

两个常被新手混淆的概念：
  1) Context：一份"本地状态"，传给 Agent，但【不会】发给模型。
     适合放用户画像、数据库连接、配置等"只有代码（工具）才需要"的信息。
  2) 多轮记忆：把上一轮的对话历史拼回下一轮输入，让 Agent "记得"之前聊了啥。

本项目用一个会员助手演示：
  - 用 UserProfile 作为 context，工具才能知道"这是不是 VIP"；
  - 用 result.to_input_list() 把历史接上，做两轮连续对话。
"""

from dataclasses import dataclass

from agents import Agent, Runner, RunContextWrapper, function_tool


# 1) 定义上下文对象：用户的"本地状态"。它可以放任意 Python 对象。
@dataclass
class UserProfile:
    name: str
    is_vip: bool
    birthday: str


# 2) 工具通过 RunContextWrapper[UserProfile] 读取 context（注意：模型看不到它）。
@function_tool
def get_benefits(wrapper: RunContextWrapper[UserProfile]) -> str:
    """根据用户身份返回可享受的会员权益。"""
    user = wrapper.context
    if user.is_vip:
        return f"{user.name} 是 VIP，可享：专属客服、免费包邮、生日礼包。"
    return f"{user.name} 是普通用户，可享：满 99 包邮。"


def main():
    # 3) 创建一份真实的用户状态，传给 Agent。
    profile = UserProfile(name="小明", is_vip=True, birthday="2000-08-31")

    # Agent[UserProfile]：用泛型标注"这个 Agent 配套的是 UserProfile 类型的 context"，
    # 好处是类型检查器能帮你在工具和 Agent 之间保持一致。
    agent = Agent[UserProfile](
        name="会员助手",
        instructions="你根据用户的会员工具查询结果，用中文友好地介绍权益。",
        model="gpt-4o-mini",
        tools=[get_benefits],
    )

    # 4) 第一轮：把 profile 通过 context= 注入。
    result = Runner.run_sync(
        agent,
        "我现在有什么会员权益？",
        context=profile,
    )
    print("第一轮：", result.final_output)

    # 5) 第二轮：把上一轮历史拼回输入，实现"多轮记忆"。
    #    to_input_list() 返回这一轮的全部消息（含模型回复），追加新提问即可续聊。
    follow_up = result.to_input_list() + [
        {"role": "user", "content": "那我生日那天有什么特别活动吗？"}
    ]
    result2 = Runner.run_sync(agent, follow_up, context=profile)
    print("第二轮：", result2.final_output)


if __name__ == "__main__":
    main()
