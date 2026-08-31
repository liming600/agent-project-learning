"""08 - MCP 工具接入（Model Context Protocol）。

前面 02~07 里的工具都是"写在同一个 Python 文件里"的函数。
但真实系统里，工具往往来自别的服务：数据库、内部 API、云上的 SaaS……
MCP 就是 OpenAI（及社区）推动的一套"工具接线标准"：
  任何系统只要按 MCP 协议暴露能力，Agent 就能像用本地工具一样调用它，
  而无需为每个系统单独写对接代码。

本项目演示：
  1) 一个本地 MCP Server（mcp_server.py）暴露 query_knowledge_base 工具；
  2) 我们的 Agent 通过 MCPServerStdio 以 stdio 方式连上它，
     自动"发现"对方提供的工具，然后像普通 function_tool 一样调用。

运行：把 OPENAI_API_KEY 设好，然后 `python main.py`
"""

import asyncio
import sys

from agents import Agent, Runner
from agents.mcp import MCPServerStdio, MCPServerStdioParams


async def main():
    # 1) 声明要连接的 MCP Server。
    #    params.command / params.args 决定"怎么启动这个 server 进程"。
    #    这里让它用当前 Python 解释器跑 mcp_server.py（同目录）。
    #    cache_tools_list=True 表示连上后先把工具列表缓存下来，省得每次重新枚举。
    server = MCPServerStdio(
        params=MCPServerStdioParams(
            command=sys.executable,
            args=["mcp_server.py"],
        ),
        cache_tools_list=True,
        name="company-kb",
    )

    # 2) 先建立到 server 的连接（握手、拉取工具清单）。
    await server.connect()
    try:
        # 3) 把 MCP Server 挂到 Agent 上。SDK 会自动把远程工具"翻译"成
        #    Agent 能调用的工具，模型完全感知不到"这是远程来的"。
        agent = Agent(
            name="客服助手",
            instructions=(
                "你是电商客服。当用户问到退货、发票、运费、保修等政策时，"
                "必须先调用 query_knowledge_base 工具查询，再基于返回内容用中文简洁回答，"
                "不要凭记忆编造。"
            ),
            model="gpt-4o-mini",
            mcp_servers=[server],
        )

        # 4) 跑一次。模型会自己决定何时调用 MCP 工具。
        result = await Runner.run(
            agent,
            "我买的东西不太满意，能退货吗？如果要退，运费谁出？",
        )
        print("回答：", result.final_output)

        # 顺手看看：这次运行里到底调用了哪些 MCP 工具（用于理解机制）
        mcp_calls = [
            item
            for item in result.new_items
            if getattr(item, "type", "") == "tool_call_item"
        ]
        print(f"\n（本次通过 MCP 调用的工具次数：{len(mcp_calls)}）")
    finally:
        # 5) 用完断开连接，回收子进程。
        await server.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
