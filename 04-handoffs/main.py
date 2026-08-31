"""04 - 多 Agent 交接（Handoff）：智能客服分诊台。

一个「分诊台」Agent 先判断用户问题，再把整段对话交给最合适的
专家 Agent（中文客服 / 英文支持 / 退款专员）继续处理。
handoff 的本质：模型调用一个名为 transfer_to_xxx 的"交接工具"，
SDK 据此把对话控制权整体移交给目标 Agent，并保留完整历史。
"""

from agents import Agent, Runner, handoff


# 1) 三个专家 Agent：各自只负责一类问题。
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


# 2) 分诊台 Agent：它自己不答细节，而是把对话「交接」给合适的专家。
#    handoffs=[...] 里既可以直接放 Agent 实例，也可以用 handoff() 做更精细的控制。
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
    # 3) 一次 run 内，分诊台可能先思考、再交接；交接后由专家 Agent 继续把对话聊完。
    result = Runner.run_sync(
        triage,
        "I want to return my order, how do I get a refund?",
    )

    print("回答：", result.final_output)
    print("实际由：", result.last_agent.name, "完成")  # 看看最终是谁在回答


if __name__ == "__main__":
    main()
