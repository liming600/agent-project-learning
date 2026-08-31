"""10 - RAG 检索增强生成（Retrieval-Augmented Generation）。

LLM 的知识是"训练时冻结"的：它不知道你的私有文档、公司内部制度、最新资料。
RAG 的思路是：先根据用户问题，从"知识库"里**检索**出最相关的片段，
再把这些片段作为上下文**喂给模型**，让它基于"有出处的事实"作答。

一条最小 RAG 流水线 = 三件事：
  1) 建索引：把文档切成块，转成可比较的向量/特征；
  2) 检索：用同样的方式表示用户问题，找出最相似的块；
  3) 生成：把"问题 + 检索到的块"交给模型，让它基于检索内容回答。

本项目用**纯 Python 实现的 TF-IDF 检索器**（零额外依赖，永远能跑），
让你看清检索这一步到底在算什么；README 末尾讲生产环境如何升级成
"向量库 + embedding 模型"。
"""

import asyncio
import math
import re
from collections import defaultdict

from agents import Agent, Runner, function_tool


# ---------- 1) 知识库（真实项目里这会是你的文档/数据库） ----------
CORPUS = [
    ("doc1", "我们公司实行弹性工作制，核心工作时间为每天 10:00-16:00，其余时间员工可自由安排。"),
    ("doc2", "年假政策：转正后享有 10 天带薪年假，工龄满 10 年增至 15 天，需提前一周申请。"),
    ("doc3", "报销流程：差旅费需在出差结束后 30 天内提交，附发票与行程单，由部门主管审批。"),
    ("doc4", "试用期一般为 3 个月，表现优秀可提前转正；试用期内离职需提前 3 天通知公司。"),
    ("doc5", "远程办公申请：每周可申请最多 2 天远程办公，需提前一天在内部系统登记。"),
]


def _tokenize(text: str) -> list[str]:
    """极简分词：中文按字切、英文数字按词切。真实场景请用 jieba / 专用 tokenizer。"""
    return re.findall(r"[一-龥]|[a-zA-Z0-9]+", text.lower())


# ---------- 2) 建索引：把语料转成 TF-IDF 向量 ----------
docs = [(doc_id, _tokenize(text), text) for doc_id, text in CORPUS]
N = len(docs)

df: dict[str, int] = defaultdict(int)
for _, tokens, _ in docs:
    for w in set(tokens):
        df[w] += 1
idf = {w: math.log((N + 1) / (c + 1)) + 1 for w, c in df.items()}

doc_index: dict[str, tuple[dict[str, float], str]] = {}
for doc_id, tokens, raw in docs:
    tf = defaultdict(int)
    for w in tokens:
        tf[w] += 1
    vec = {w: (tf[w] / len(tokens)) * idf[w] for w in tf}
    doc_index[doc_id] = (vec, raw)


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    return sum(a[w] * b[w] for w in set(a) & set(b))


# ---------- 3) 检索：把问题转成向量，找最相似的块 ----------
def _retrieve(query: str, top_k: int = 2) -> list[tuple[str, str, float]]:
    q_tokens = _tokenize(query)
    q_tf = defaultdict(int)
    for w in q_tokens:
        q_tf[w] += 1
    q_vec = {w: (q_tf[w] / len(q_tokens)) * idf.get(w, 0.0) for w in q_tf}

    scored = []
    for doc_id, (vec, raw) in doc_index.items():
        scored.append((_cosine(q_vec, vec), doc_id, raw))
    scored.sort(reverse=True)
    return [(doc_id, raw, score) for score, doc_id, raw in scored[:top_k]]


# ---------- 4) 把检索器封装成 function_tool，供 Agent 调用 ----------
@function_tool
def search_policy(query: str, top_k: int = 2) -> str:
    """检索公司制度知识库。输入用户的问题，返回最相关的若干制度条文（含出处编号）。
    当用户问到年假、报销、远程办公、试用期、弹性工作等制度问题时务必先调用本工具。"""
    hits = _retrieve(query, top_k)
    if not hits or hits[0][2] == 0.0:
        return "知识库中未检索到相关内容。"
    return "\n\n".join(f"[出处 {doc_id}]\n{raw}" for doc_id, raw, _ in hits)


# ---------- 5) Agent：只基于检索到的内容作答 ----------
agent = Agent(
    name="HR 助手",
    instructions=(
        "你是公司制度问答助手。回答前必须先调用 search_policy 工具检索相关制度，"
        "只依据检索到的内容作答，并注明出处编号。若检索不到，如实告知用户。"
    ),
    model="gpt-4o-mini",
    tools=[search_policy],
)


async def main():
    result = await Runner.run(
        agent,
        "我想申请远程办公，有什么规定？另外我年假还有几天？",
    )
    print(result.final_output)


if __name__ == "__main__":
    asyncio.run(main())
