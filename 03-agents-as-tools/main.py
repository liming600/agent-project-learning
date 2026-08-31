"""03 - 把 Agent 当工具（Agent-as-Tool）。

场景：一个「主编」Agent 负责统筹，它不直接干活，
而是把两件事分别交给两个专业 Agent：
  - 研究员 Agent：负责调研、列出要点
  - 写手 Agent：负责把草稿润色成短文
通过把 Agent 包进 function_tool，主编就能像调用普通函数一样调度它们。
"""

from agents import Agent, Runner, function_tool


# 1) 两个「专业 Agent」：它们各自只擅长一件事。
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


# 2) 把「研究员 Agent」包装成一个工具，供主编调用。
#    本质：工具函数内部再跑一次 Runner，把子 Agent 的结果当作工具返回值。
@function_tool
def research(topic: str) -> str:
    """针对某个主题做一次研究，返回关键要点。

    Args:
        topic: 需要研究的主题
    """
    result = Runner.run_sync(researcher, f"请列出关于「{topic}」的 3 个关键要点：")
    return result.final_output


# 3) 同样把「写手 Agent」包装成工具。
@function_tool
def polish(draft: str) -> str:
    """把一段草稿润色成流畅短文。

    Args:
        draft: 需要润色的原始草稿
    """
    result = Runner.run_sync(writer, f"请把下面这段草稿润色成短文：\n{draft}")
    return result.final_output


def main():
    # 4) 主编 Agent：自己不写内容，只负责"先调研、再润色、最后交稿"。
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
