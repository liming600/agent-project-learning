"""01 - 你的第一个 Agent。

最小可运行示例：定义一个 Agent，把它和一个问题交给 Runner，
拿回最终回答。本文件用「同步写法」run_sync，对脚本最友好。
"""

from agents import Agent, Runner


def main():
    # 1) 定义一个 Agent：只需要一个 name（必填），再给它一句 instructions（人设/指令）。
    #    instructions 本质上就是发给模型的「系统提示词」，决定它怎么说话、做什么。
    #    model 不写时会用 SDK 内置默认模型；这里显式指定 gpt-4o-mini，便宜又够用。
    agent = Agent(
        name="小助手",
        instructions="你是一个热心、简洁的中文助手，回答尽量短，不超过两句话。",
        model="gpt-4o-mini",
    )

    # 2) Runner 是「发动机」：把 Agent + 用户输入交给它，它负责跑完整个循环并返回结果。
    #    run_sync 是同步版本，内部其实也是跑了一遍异步循环，只是帮我们包好了。
    result = Runner.run_sync(agent, "用一句话告诉我，什么是 Agent？")

    # 3) result.final_output 就是模型给出的最终回答（纯文本）。
    print(result.final_output)


if __name__ == "__main__":
    main()
