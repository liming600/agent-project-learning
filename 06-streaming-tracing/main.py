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
