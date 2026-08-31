"""02 - 给 Agent 装上「手」：自定义工具。

演示 function_tool 装饰器，以及 Agent 在需要时会自动调用工具、
SDK 执行函数并把结果喂回模型，最终给出带真实数据的回答。
"""

from agents import Agent, Runner, function_tool


# 1) 用 function_tool 把一个普通 Python 函数变成 Agent 能调用的「工具」。
#    函数的【名字】会变成工具名，【docstring】会变成工具说明，
#    【参数类型注解】会自动生成给模型的参数格式（JSON Schema）。
@function_tool
def get_weather(city: str) -> str:
    """查询指定城市的天气。

    Args:
        city: 城市名称，例如 "北京"
    """
    # 真实项目这里会调用天气 API；教程先用假数据演示流程。
    return f"{city}今天晴，22℃，微风，适合出门。"


@function_tool
def add(a: int, b: int) -> int:
    """把两个整数相加，返回它们的和。"""
    return a + b


def main():
    # 2) 把工具交给 Agent：它现在既会"想"，也会"查/算"。
    agent = Agent(
        name="全能小秘书",
        instructions="你需要使用工具来获取准确信息。能用工具就别靠记忆瞎编。",
        model="gpt-4o-mini",
        tools=[get_weather, add],
    )

    # 3) 同一个问题里，模型会自己决定：先调 get_weather，再调 add，最后组织语言回答。
    result = Runner.run_sync(
        agent,
        "北京天气怎么样？另外帮我算一下 38 加 64 等于多少？",
    )
    print(result.final_output)


if __name__ == "__main__":
    main()
