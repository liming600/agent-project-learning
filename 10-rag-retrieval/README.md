# 10 · RAG 检索增强生成（Retrieval-Augmented Generation）

> 目标：搞懂 RAG 是什么、为什么需要它，并亲手实现一条"检索 → 喂给模型 → 基于事实作答"的最小流水线（纯 Python，零额外依赖）。

## 这个项目是做什么的

LLM 的知识是**训练时冻结**的：它不知道你的私有文档、公司内部制度、最新资料。你问它"我们公司年假几天"，它只能瞎猜。

**RAG** 的解法很朴素：先根据用户问题，从"知识库"里**检索**出最相关的片段，再把这些片段作为上下文**喂给模型**，让它基于"有出处的事实"作答。等于给模型发了一叠参考资料再去答题。

一条最小 RAG 流水线 = 三件事：
1. **建索引**：把文档切块，转成可比较的特征；
2. **检索**：用同样的方式表示问题，找最相似的块；
3. **生成**：把"问题 + 检索块"交给模型作答。

运行效果示意：

```
$ python main.py
根据公司制度：
· 远程办公：每周最多可申请 2 天，需提前一天在内部系统登记（出处 doc5）。
· 年假：转正后享 10 天带薪年假，工龄满 10 年增至 15 天，需提前一周申请（出处 doc2）。
```

> 注意"出处 doc5 / doc2"——模型答的每一句都能回溯到检索到的原文，这正是 RAG 的价值：**可溯源、不胡编**。

---

## 完整代码

```python
import asyncio
import math
import re
from collections import defaultdict

from agents import Agent, Runner, function_tool

CORPUS = [
    ("doc1", "我们公司实行弹性工作制，核心工作时间为每天 10:00-16:00，其余时间员工可自由安排。"),
    ("doc2", "年假政策：转正后享有 10 天带薪年假，工龄满 10 年增至 15 天，需提前一周申请。"),
    ("doc3", "报销流程：差旅费需在出差结束后 30 天内提交，附发票与行程单，由部门主管审批。"),
    ("doc4", "试用期一般为 3 个月，表现优秀可提前转正；试用期内离职需提前 3 天通知公司。"),
    ("doc5", "远程办公申请：每周可申请最多 2 天远程办公，需提前一天在内部系统登记。"),
]


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[一-龥]|[a-zA-Z0-9]+", text.lower())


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


def _cosine(a, b):
    return sum(a[w] * b[w] for w in set(a) & set(b))


def _retrieve(query: str, top_k: int = 2):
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


@function_tool
def search_policy(query: str, top_k: int = 2) -> str:
    """检索公司制度知识库。输入用户的问题，返回最相关的若干制度条文（含出处编号）。"""
    hits = _retrieve(query, top_k)
    if not hits or hits[0][2] == 0.0:
        return "知识库中未检索到相关内容。"
    return "\n\n".join(f"[出处 {doc_id}]\n{raw}" for doc_id, raw, _ in hits)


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
```

`requirements.txt`：

```
openai-agents==0.22.0
```

---

## 代码逐行讲解

### 1. 分词与建索引（TF-IDF）

```python
def _tokenize(text): return re.findall(r"[一-龥]|[a-zA-Z0-9]+", text.lower())
```

- 中文没有空格，这里用"按字切"的极简方案；真实场景请用 `jieba` 等中文分词器；
- **TF-IDF** 是一种把"一段文本"转成"向量"的经典方法：`tf`（词频）反映这个词在文档里多重要，`idf`（逆文档频率）惩罚"的/了"这类到处都有的词；
- `doc_index` 里存好每篇文档的向量，这就是"索引"。

### 2. 检索：用余弦相似度找最相近的块

```python
def _cosine(a, b): return sum(a[w] * b[w] for w in set(a) & set(b))
```

- 把用户问题也转成同样的 TF-IDF 向量；
- 拿它和每篇文档向量算**余弦相似度**，分数越高越相关；
- 取 `top_k` 最高的几篇返回。这一步就是 RAG 的"R"（Retrieval）。

### 3. 封装成工具 + 强制"先检索再答"

```python
@function_tool
def search_policy(query, top_k=2): ...
agent = Agent(..., tools=[search_policy], instructions="...必须先调用 search_policy...只依据检索内容作答...")
```

- 检索器本身和 Agent 无关——它只是个函数；
- 我们把它包成 `function_tool`，模型才能在运行循环里调用；
- `instructions` 里强调"必须先检索、只依据检索内容"，是为了**约束模型别偷懒凭记忆答**，保证答案可溯源。

> 对比 02：那里的工具是"算数/查天气"这类确定性函数；这里的工具是"从知识库取证据"——区别在于 RAG 工具让模型**接入了它原本不知道的私有知识**。

---

## 运行机制：RAG 把"检索"塞进生成循环

```
用户问题
   │
   ▼
┌─────────── Agent 的工具循环 ───────────┐
│ ① 模型决定调用 search_policy(问题)      │
│ ② 检索器：问题向量 ↔ 文档向量 → top_k  │
│ ③ 把 top_k 原文拼回提示词              │
│ ④ 模型基于"带出处的事实"生成答案       │
└────────────────────────────────────────┘
```

一句话：**RAG = 让模型在回答前先"查资料"**。它的优势是不用重新训练模型就能接入新/私有知识，且每条答案都能指向原文。

---

## 生产环境怎么升级

本项目的 TF-IDF 检索是为了**教学零依赖**。真正上生产，通常换成：

| 环节 | 本项目（教学） | 生产推荐 |
|---|---|---|
| 切分 | 整段文档 | 按语义/长度切片（chunking） |
| 向量化 | 手写 TF-IDF | embedding 模型（如 `text-embedding-3-small`） |
| 存储/检索 | 内存字典 + 余弦 | 向量数据库（FAISS / Milvus / pgvector / Qdrant） |
| 取回 | top_k 原文 | 重排序（rerank）+ 引用标注 |

SDK 也内置了托管式 RAG 工具 **`FileSearchTool`**（基于 OpenAI 向量库）：

```python
from agents.tool import FileSearchTool
agent = Agent(tools=[FileSearchTool(vector_store_ids=["vs_xxx"])])
```

它把"建索引 + 检索"全托管了，适合不想自己运维向量库的场景。但理解底层检索原理（如上），你才能用得明白、调得动。

---

## 你可以怎么改（小练习）

1. **换 embedding**：用 `openai` 的 embedding 接口把 `_tokenize`/`_cosine` 换成真实向量相似度（需联网 + key）。
2. **多文档**：把 `CORPUS` 换成你自己的几段文本，看检索是否准确。
3. **去掉约束**：删掉 instructions 里"必须先检索"，观察模型是否会"编造"——体会 RAG 对"幻觉"的抑制。

跑起来：

```bash
pip install -r requirements.txt
export OPENAI_API_KEY="sk-..."
python main.py
```
---

## 扩展阅读

> 想把这个知识点学透？下面按「先建立直觉 → 看权威定义 → 进阶实战」的顺序整理了资料，挑感兴趣的顺藤摸瓜即可。本项目只是"跑通 demo + 懂个概念"，这些资料能帮你把对应主题补成"够用的知识量"。

### 1. RAG 是什么（先建立直觉）
- 📝 **CMU《What is a RAG?》**（"一个聪明但停更的朋友，先 Google 再回答你"——最易懂的比喻）： https://www.andrew.cmu.edu/user/icaoberg/post/2026-07-10-what-is-a-rag

### 2. 奠基论文
- 📄 **原论文《Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks》(Lewis et al., 2020)**：RAG 的奠基文献，必读。 https://arxiv.org/abs/2005.11401

### 3. 框架与官方工具
- 📘 **LangChain RAG 概念文档**：chunking、retrieval、rerank 全流程。 https://python.langchain.com/docs/concepts/rag/
- 📘 **LlamaIndex 文档**（另一主流 RAG 框架）： https://docs.llamaindex.ai/
- 📘 **OpenAI Embeddings 指南 + FileSearchTool**（本项目升级方向：用真实 embedding 与托管向量库）： https://platform.openai.com/docs/guides/embeddings

### 4. 进阶：高级 RAG
- 🚀 **Pinecone《What is RAG?》/ 高级 RAG 系列**（混合检索、重排序、评估等）： https://www.pinecone.io/learn/retrieval-augmented-generation/

