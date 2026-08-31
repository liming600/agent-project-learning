"""08 配套的本地 MCP Server（用官方 mcp 包实现）。

它模拟一个「公司内部知识库」，对外暴露一个工具 query_knowledge_base。
Agent 不需要知道知识库长什么样，只要会"叫这个名字的工具"就行——
这正是 MCP（Model Context Protocol）的价值：把"外部系统能力"标准化成工具。

运行方式（被 Agent 通过 stdio 拉起，你一般不直接跑它）：
    python mcp_server.py
"""

from mcp.server.fastmcp import FastMCP

# 创建一个 MCP Server 实例，名字任意
mcp = FastMCP("company-kb")


# 用 @mcp.tool() 装饰一个普通函数，它就变成了"对模型可用的工具"。
# 函数的文档字符串 = 工具描述；类型注解 = 入参 schema。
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
    # 通过标准 stdio 与"宿主"（也就是我们的 Agent 进程）通信。
    mcp.run(transport="stdio")
