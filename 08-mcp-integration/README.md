# 08 · MCP 工具接入（Model Context Protocol）

> 目标：搞懂 MCP 是什么、为什么需要它，并用 OpenAI Agents SDK 把一个"外部服务暴露的工具"接进 Agent，让模型像用本地函数一样调用它。

## 这个项目是做什么的

前面的 02~07 里，工具（`function_tool`）都是**写在同一个 Python 文件里**的函数。但真实世界里，工具往往来自别的地方：公司数据库、内部 API、云上的 SaaS 产品……如果每个系统都要单独写对接代码，会非常碎片化。

**MCP（Model Context Protocol）** 就是来解决这件事的：它是一套"工具接线标准"。任何系统只要按 MCP 协议把自己的能力暴露出来，Agent 就能像调用本地工具一样使用它，不用为每个系统单独适配。

本项目分两头：

1. `mcp_server.py` —— 一个**最小 MCP Server**，模拟"公司内部制度知识库"，对外暴露 `query_knowledge_base` 工具；
2. `main.py` —— 一个 Agent 通过 `MCPServerStdio` 以 **stdio（标准输入输出）** 方式连上这个 Server，自动"发现"对方的工具，然后像普通工具一样调用。

运行效果示意：

```
$ python main.py
回答： 您可以享受 7 天无理由退货，商品需保持完好不影响二次销售；
      关于运费，单笔订单满 99 元即可包邮（偏远地区除外），退货的运费政策建议咨询客服确认。

（本次通过 MCP 调用的工具次数：1）
```

> 注意：真正"智能"的部分是模型**自己决定何时调用** `query_knowledge_base`——你没在代码里写"如果问题含退货就调工具"，模型读了工具描述和用户问题后自主判断。

---

## 完整代码

`mcp_server.py`：

```python
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("company-kb")

@mcp.tool()
def query_knowledge_base(query: str) -> str:
    """查询公司内部制度知识库。输入用户的关键词（如"退货"、"发票"、"运费"），
    返回最相关的制度条目；查不到时返回提示语。"""
    kb = {
        "退货": "支持 7 天无理由退货，商品需保持完好、不影响二次销售。",
        "发票": "下单后可自助开具电子发票，纸质发票需额外 3 个工作日寄出。",
        "运费": "单笔订单满 99 元包邮，偏远地区（新疆/西藏等）除外。",
        "保修": "电子类商品享一年质保，需保留购买凭证。",
    }
    for key, value in kb.items():
        if key in query:
            return f"[知识库命中：{key}]\n{value}"
    return "知识库中未找到相关条目，建议转人工客服。"

if __name__ == "__main__":
    mcp.run(transport="stdio")
```

`main.py`：

```python
import asyncio
import sys

from agents import Agent, Runner
from agents.mcp import MCPServerStdio, MCPServerStdioParams


async def main():
    server = MCPServerStdio(
        params=MCPServerStdioParams(
            command=sys.executable,
            args=["mcp_server.py"],
        ),
        cache_tools_list=True,
        name="company-kb",
    )

    await server.connect()
    try:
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

        result = await Runner.run(
            agent,
            "我买的东西不太满意，能退货吗？如果要退，运费谁出？",
        )
        print("回答：", result.final_output)

        mcp_calls = [
            item
            for item in result.new_items
            if getattr(item, "type", "") == "tool_call_item"
        ]
        print(f"\n（本次通过 MCP 调用的工具次数：{len(mcp_calls)}）")
    finally:
        await server.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
```

`requirements.txt`：

```
openai-agents==0.22.0
mcp>=1.2.0
```

---

## 代码逐行讲解

### 1. MCP Server 端：`@mcp.tool()` 把一个函数变成"对模型可用的工具"

```python
mcp = FastMCP("company-kb")

@mcp.tool()
def query_knowledge_base(query: str) -> str:
    """查询公司内部制度知识库……"""
    ...
```

- `FastMCP` 是官方 `mcp` 包提供的"快速建 Server"助手；
- 用 `@mcp.tool()` 装饰的普通函数，会自动获得：工具名（函数名）、工具描述（docstring）、入参 schema（类型注解）；
- 最后 `mcp.run(transport="stdio")` 表示通过**标准输入输出**和宿主通信——这就是它能和 Agent 跑在同一个进程树里、用管道交换消息的原因。

### 2. Agent 端：声明要连哪个 MCP Server

```python
server = MCPServerStdio(
    params=MCPServerStdioParams(
        command=sys.executable,
        args=["mcp_server.py"],
    ),
    cache_tools_list=True,
    name="company-kb",
)
```

- `MCPServerStdio`：通过 **stdio** 启动并连接一个本地（或本机）MCP Server 进程；
- `params.command` / `params.args`：怎么启动这个 Server——这里让它用"当前 Python 解释器"跑 `mcp_server.py`；
- 如果你要连的是**远程** Server，用 `MCPServerSse(url="https://...")`（SSE 长连接）即可，Agent 侧写法几乎一样；
- `cache_tools_list=True`：连上后把工具清单缓存下来，避免每次对话都重新枚举。

### 3. 连接、挂载、运行

```python
await server.connect()          # 握手 + 拉取工具清单
agent = Agent(..., mcp_servers=[server])   # 把远程工具"翻译"成 Agent 可用工具
result = await Runner.run(agent, "...")
await server.cleanup()          # 用完回收子进程
```

关键点：**模型完全感知不到"这个工具是远程来的"**。`mcp_servers=[server]` 让 SDK 在运行前自动把对方暴露的工具并入 Agent 的工具集；之后 `Runner.run` 的循环里，模型该调就调，和 02 里的本地 `function_tool` 没有任何区别。

---

## 运行机制：MCP 在 SDK 里处于哪一层

```
┌─────────────── main.py（你的 Agent） ───────────────┐
│  Agent(mcp_servers=[server])                        │
│     │  Runner.run 的工具循环                         │
│     │   ① 模型决定调用 query_knowledge_base         │
│     ▼                                              │
│  MCPServerStdio（SDK 内置的 MCP 客户端）            │
│     │   通过 stdio 发 JSON-RPC 请求                 │
└─────┼──────────────────────────────────────────────┘
      │  stdin/stdout（管道）
┌─────┴──────── mcp_server.py（独立子进程） ──────────┐
│  FastMCP Server                                    │
│     └─ query_knowledge_base() 真正执行业务逻辑      │
│        把结果以 JSON-RPC 回传给 SDK                 │
└───────────────────────────────────────────────────┘
```

一句话：**MCP 把"工具提供方"和"Agent 框架"解耦了**。你的 Agent 不用关心知识库是怎么存的、用什么语言写的；只要对方讲 MCP，就能即插即用。这也是它比"每个系统写一个 SDK 适配"更优雅的地方。

> 真实场景里，你大概率会直接连现成的 MCP Server（如文件系统、GitHub、数据库、各种 SaaS），而不是自己写 Server。本项目的 `mcp_server.py` 只是为了让你**看清两端**，明白"工具是怎么被接进来的"。

---

## 你可以怎么改（小练习）

1. **换传输方式**：把 `MCPServerStdio` 换成 `MCPServerSse`，并让 `mcp_server.py` 用 `mcp.run(transport="sse")` 启动，体会"远程 Server"的接法。
2. **加一个工具**：在 Server 里再写一个 `@mcp.tool()`（比如 `check_order_status(order_id)`），重跑 `main.py`，看 Agent 能否在新工具里自动选型。
3. **观察工具调用**：把 `instructions` 里"必须先调用工具"这句话删掉，看模型是否会"偷懒凭记忆答"——理解指令对工具使用的引导作用。

跑起来：

```bash
pip install -r requirements.txt
export OPENAI_API_KEY="sk-..."
python main.py
```

（MCP Server 由 SDK 自动拉起，你**不需要**单独运行 `mcp_server.py`。）
---

## 扩展阅读

> 想把这个知识点学透？下面按「先建立直觉 → 看权威定义 → 进阶实战」的顺序整理了资料，挑感兴趣的顺藤摸瓜即可。本项目只是"跑通 demo + 懂个概念"，这些资料能帮你把对应主题补成"够用的知识量"。

### 1. MCP 是什么、为什么需要它
- 📘 **MCP 官方介绍 "What is MCP"**：用"AI 应用的 USB-C 接口"这个比喻一眼懂。 https://modelcontextprotocol.io/
- 📝 **Anthropic 发布 MCP 的博客**：为什么需要这套开放标准来连接工具/数据。 https://www.anthropic.com/news/model-context-protocol

### 2. 权威文档与 SDK
- 📘 **MCP 官方文档**（architecture / transports / tools / resources / prompts / SDK）： https://modelcontextprotocol.io/docs/learn/architecture
- 📘 **MCP Specification**（最新版）： https://modelcontextprotocol.io/specification/2025-11-25
- 🛠️ **MCP GitHub**（官方 servers 列表、Python SDK）： https://github.com/modelcontextprotocol

### 3. 直接连现成 Server（不用自己写）
- 🚀 **awesome-mcp-servers**（社区维护的现成 MCP Server 合集：文件系统、GitHub、数据库、各种 SaaS）： https://github.com/punkpeye/awesome-mcp-servers

