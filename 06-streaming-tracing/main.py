"""06 - 流式输出（Streaming）+ 链路追踪（Tracing）。

流式：用 run_streamed + stream_events 逐字把模型输出"吐"出来，
体验像 ChatGPT 那样一个字一个字蹦出来的效果。
追踪：Agents SDK 默认会把这次运行的每一步（调了啥工具、转给谁、模型怎么想）
自动记录下来，可在 OpenAI 平台的 Traces 页面回看。
"""

import asyncio
from openai.types.responses import ResponseTextDeltaEvent
from agents import Agent, Runner


async def main():
    agent = Agent(
        name="说书人",
        instructions="你是一个会把故事讲得绘声绘色的中文说书人。",
        model="gpt-4o-mini",
    )

    # 1) run_streamed 返回「流式结果对象」，模型边生成边把事件推给你。
    result = Runner.run_streamed(
        agent,
        input="用 100 字讲一个关于小猫的温暖小故事。",
    )

    # 2) 遍历事件流：原始响应事件里藏着「文本增量（delta）」。
    print("故事开始 ▶\n")
    async for event in result.stream_events():
        if event.type == "raw_response_event":
            if isinstance(event.data, ResponseTextDeltaEvent):
                print(event.data.delta, end="", flush=True)

    # 3) 事件流消费完后，result 里就有完整结果了。
    print("\n\n—— 流式结束 ——")
    print("完整文本：", result.final_output)


if __name__ == "__main__":
    asyncio.run(main())
