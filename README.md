# Agent 项目学习

> 一份面向新手的 **OpenAI Agents SDK** 图文教程。一个项目一个独立文件夹，由浅入深、可随时往里加新项目，方便你长期拓展。

OpenAI Agents SDK 是 OpenAI 官方的极简多智能体框架，核心只有 **四个原语**：

| 原语 | 一句话理解 | 在教程里对应 |
|---|---|---|
| **Agent** | 一个"会思考、能干活"的角色（带人设 + 工具） | 01、02、03、04、05、06、07 |
| **Tool（工具）** | 给 Agent 装上的"手"，让它能调用真实函数 | 02、03、07 |
| **Handoff（交接）** | 把对话整体交给另一个更专业的 Agent | 04 |
| **Guardrail（护栏）** | 在跑之前/之后做安全检查，越界就喊停 | 05 |
| **Tracing（追踪）** | 内置的"运行录像"，全程可观测 | 06 |

> 📌 **进阶专题（08–12）**：在四原语之上，本仓库还用 5 个独立项目讲解生产化必备能力——
> **MCP 工具接入（08）**、**沙箱执行（09）**、**RAG 检索（10）**、**结构化输出进阶（11）**、**深度多 Agent 编排（12）**。
> 它们把"工具 / 护栏 / Tracing"升级成"接外部系统 / 安全执行代码 / 接私有知识 / 强类型产出 / 多 Agent 协作"的真实场景。

本仓库不追求一次讲完所有高级特性，而是 **每个项目解决一个核心概念**，让你边读边跑、看懂"背后到底发生了什么"。

> 📚 **想深挖某个专题？** 每个项目的 README 末尾都附有「扩展阅读」板块，按该项目涉及的知识点（如 Agent 原理、ReAct、上下文工程、MCP、沙箱、RAG、结构化输出、多 Agent 编排）分组，给出「先建立直觉 → 权威定义 → 进阶实战」的精选资料（官方文档、奠基论文、一线工程博客），方便把对应主题一次学透。

> 🗺️ **想看全局？** 读 [`生产级Agent全链路设计指南.md`](./生产级Agent全链路设计指南.md)——它把 Agent 开发涉及的零散能力，**串成一条从"用户模糊输入"到"上线运营"的完整生产线**，按「本阶段目标 / 设计动机 / 衔接下一步」展开，并补齐你容易忽略的环节（可观测性、评测、成本、部署、运营闭环）。建议先读这份"装配总图"，再回各项目抠细节。

> 🛠️ **想照着做出来？** 读 [`执行手册/`](./执行手册/README.md)——它是设计指南的**施工版**，不绑定任何框架，用标准 Python + 通用库给出 `00 脚手架 → 10 运营闭环` 的可运行 SOP，每章附最小代码与验证步骤。设计指南讲"为什么"，执行手册讲"怎么做"。

---

## 适合谁看

- 刚接触 Agent / 多智能体，想从**官方标准原语**学起的同学；
- 已经会用 LLM API，想理解"Agent 循环、工具调用、多 Agent 交接"是如何运转的开发者；

如果你还不了解 Agents SDK 的整体定位，建议先读根目录旁的资料《多Agent开源项目学习路径.md》——它把 OpenAI Agents SDK 放在"由小到大"的学习路线第 1 站。

---

## 学习路线图

建议按编号顺序学习，每个项目都**能独立运行**：

| # | 项目文件夹 | 你会学到 | 难度 |
|---|---|---|---|
| 01 | `01-hello-agent` | 最小 Agent + Runner，理解"运行循环" | ★ |
| 02 | `02-function-tools` | 给 Agent 装工具，`function_tool` 与 ReAct 循环 | ★★ |
| 03 | `03-agents-as-tools` | 把 Agent 当工具：研究员 + 写手流水线 | ★★ |
| 04 | `04-handoffs` | 多 Agent 交接：智能客服分诊台 | ★★★ |
| 05 | `05-guardrails` | 输入护栏：拦截越界请求（tripwire） | ★★★ |
| 06 | `06-streaming-tracing` | 流式输出 + 内置链路追踪 | ★★★ |
| 07 | `07-context-session` | 共享上下文 + 多轮记忆（context / history） | ★★★ |
| 08 | `08-mcp-integration` | MCP 工具接入：把外部系统能力接进 Agent | ★★★ |
| 09 | `09-sandbox-execution` | 沙箱执行：让 Agent 安全地自己写代码并运行 | ★★★ |
| 10 | `10-rag-retrieval` | RAG 检索增强：让 Agent 基于私有知识作答 | ★★★★ |
| 11 | `11-structured-output-advanced` | 结构化输出进阶：嵌套强类型、可程序化消费 | ★★★★ |
| 12 | `12-multi-agent-orchestration` | 深度多 Agent 编排：Supervisor 协调专家流水线 | ★★★★★ |

> 学完 01–02 你已经掌握"单 Agent 怎么跑"；03–04 是多 Agent 协作；05–07 是生产化必备的安全、体验与状态。**08–12 是把这些能力用于真实系统的进阶专题**：从"接外部工具(MCP)"到"安全执行代码(沙箱)"、从"接私有知识(RAG)"到"强类型产出(结构化)"，最后用"多 Agent 编排"把前面全部串成一条流水线。

---

## 环境准备

### 1. 安装 Python

需要 **Python 3.10+**。终端里确认：

```bash
python --version
```

### 2. 安装 SDK

```bash
pip install "openai-agents==0.22.0"
```

> 本教程所有示例均基于 **openai-agents 0.22.0** 校验。SDK 仍处快速迭代期，新版可能改动 API；若运行报错，请先锁定该版本再排查。
> 建议新建一个虚拟环境再装：`python -m venv .venv && source .venv/bin/activate`（Windows 用 `.venv\Scripts\activate`）。

### 3. 配置 API Key

Agents SDK 默认调用 OpenAI 的模型，需要一个 API Key。在终端设置环境变量（**不要把 Key 写进代码**）：

```bash
# macOS / Linux
export OPENAI_API_KEY="sk-..."

# Windows (PowerShell)
$env:OPENAI_API_KEY="sk-..."
```

也可以在项目根目录放一个 `.env` 文件（已被 `.gitignore` 忽略，不会上传）：

```ini
OPENAI_API_KEY=sk-...
```

### 4. 关于模型

本教程示例统一使用 `gpt-4o-mini`（便宜、快、够用）。想换更强的模型，把代码里的 `model="gpt-4o-mini"` 改成例如 `gpt-4o`、`gpt-4.1` 等即可。

> **模型兼容性**：教程代码已用 OpenAI 官方 API 接口语义校验，并用 DeepSeek 等第三方兼容接口做过部分实测。第三方模型通常能跑通 01/02/04/06/07/09/10，但 **05 与 11（结构化输出 `output_type`）可能因不支持 `json_schema` 而报错**、**03 与 12（嵌套 Agent / agents-as-tools）在 Chat Completions 路径下会抛 `Hosted tools are not supported` 错误**——后两者都需改用 OpenAI 官方模型。最稳的教程体验仍建议用 OpenAI 官方模型。

---

## 模型是怎么被调用的（核心机制）

环境准备好之后，你可能还想知道：**代码里从没写过 OpenAI 调用，模型到底是怎么被调起来的？** 这一节把黑盒拆开。

> 调用模型的三要素（装包 `openai-agents`、设好 `OPENAI_API_KEY`、在 `Agent(model="gpt-4o-mini")` 指定模型）已在上方「环境准备」讲过。SDK 的默认提供方会**自动读取** `OPENAI_API_KEY` 去鉴权——你不必在 `Agent`/`Runner` 里再传一遍 key，这也是新手常疑惑的"我明明没写 API 调用，它怎么就联网了"的原因。

### 1. 底层：SDK 到底调了 OpenAI 的哪个接口？

这是黑盒的核心。`Runner` 并不是自己写了一个大模型，它只是在**循环地**调用 OpenAI 的服务：

- **默认（推荐）**：`OpenAIResponsesModel` → 调 **Responses API**（`POST /v1/responses`）。
- **备选**：`OpenAIChatCompletionsModel` → 调 **Chat Completions API**（`POST /v1/chat/completions`），适合很多还不支持 Responses API 的第三方兼容端点。

换句话说，`Agent + Runner` 本质是对"反复调 OpenAI 接口 + 自己执行工具 + 把结果塞回去"这段流程的**封装**。

### 2. 拆开黑盒：把那一行等价代码写出来

为了让你看清"模型调用"长什么样，下面用**裸 OpenAI SDK** 写出 `Runner.run_sync` 在 01 这个最简单场景下"约等于"做的事：

```python
# 这只是为了让你看懂"SDK 在替你调什么"，并不是 agents 库的真实源码
from openai import OpenAI

client = OpenAI()  # 自动读取 OPENAI_API_KEY 环境变量

response = client.responses.create(
    model="gpt-4o-mini",
    instructions="你是一个热心、简洁的中文助手，回答尽量短，不超过两句话。",
    input="用一句话告诉我，什么是 Agent？",
)

print(response.output_text)  # 这就是 final_output 的来源
```

对比一下你会发现，`agents` 库帮你多做/封装了这些：

| 裸 OpenAI 调用 | agents 库的 `Runner.run_sync` |
|---|---|
| 一次性请求-响应 | **循环**：自动处理"模型要调工具 → 执行工具 → 再问模型" |
| 要自己写 `instructions` | `Agent.instructions` 自动带上 |
| 要自己管理多轮对话 | `to_input_list()` 自动维护历史 |
| 没有交接/护栏概念 | 内置 `handoffs` / `guardrails` |

所以一句话总结：**`Runner.run_sync(agent, 输入)` 就是"带循环、带工具、带状态的增强版 OpenAI 接口调用"。**

### 3. 想用非 OpenAI 的模型（Azure / 本地 / 国产大模型）？

只要对方提供 OpenAI 兼容接口，把"客户端"换掉即可：

```python
from agents import Agent, AsyncOpenAI, OpenAIChatCompletionsModel, set_tracing_disabled

set_tracing_disabled(disabled=True)  # 非 OpenAI 模型通常关掉官方 tracing
client = AsyncOpenAI(api_key="你的key", base_url="https://你的兼容端点/v1")
model = OpenAIChatCompletionsModel(model="模型名", openai_client=client)

agent = Agent(name="助手", instructions="你很简洁", model=model)
```

> 路由规则：第三方兼容端点大多只支持 Chat Completions，所以这里用 `OpenAIChatCompletionsModel`；若仍报 404，可再 `set_default_openai_api("chat_completions")` 强制走该协议。

---

## 怎么运行每个项目

进入任意项目文件夹，直接跑：

```bash
cd 01-hello-agent
python main.py
```

每个文件夹里都有：

- `main.py` —— 完整可运行代码；
- `README.md` —— 这个项目做什么、代码逐行讲解、运行机制图解、课后小练习；
- `requirements.txt` —— 依赖（已锁定 `openai-agents==0.22.0`，保证可复现）。

> 第一次跑会真实调用 OpenAI 接口并产生少量费用，请确认已配置好 Key。

---

## 常见问题（FAQ）

**Q1：运行时报 `OPENAI_API_KEY` 相关错误？**
确认环境变量已设置，或项目根目录有 `.env`。Key 应以 `sk-` 开头。

**Q2：想换成国产模型 / 本地模型可以吗？**
可以。Agents SDK 兼容任意 OpenAI 兼容接口。只需设置：
```bash
export OPENAI_BASE_URL="https://你的兼容端点/v1"
export OPENAI_API_KEY="你的 key"
```
部分兼容端点对 `streaming`、结构化输出等支持度不同，06 项目若出错可先关掉流式。

**Q3：为什么有的项目用 `run_sync`，有的用 `async`？**
`run_sync` 是"同步写法"，最省心，适合脚本；需要**流式输出**（06）或在一个事件循环里并发时，就改用 `async` + `await Runner.run(...)`。两者本质一样，只是写法不同。

**Q4：每个 Agent 都要单独付费吗？**
不是。一次 `Runner.run` 是一次完整"运行"，内部可能有多次模型调用（工具循环、交接），按 token 计费。简单示例一次也就几毛钱以内。

---

## 推荐后续主题

以下专题本仓库已用独立项目讲解，可直接进对应文件夹：

- ✅ MCP 工具接入 → `08-mcp-integration`
- ✅ 沙箱执行 → `09-sandbox-execution`
- ✅ RAG 检索增强 → `10-rag-retrieval`
- ✅ 结构化输出进阶 → `11-structured-output-advanced`
- ✅ 多 Agent 监督者模式（Supervisor）→ `12-multi-agent-orchestration`

继续深入可探索这些方向：

- 会话持久化（Session / `previous_response_id` / `OpenAIConversationsSession`）
- 接 Langfuse / OpenTelemetry 做自定义追踪与可观测
- 计算机操作（`ComputerTool`）、代码解释器（`CodeInterpreterTool`）
- 评测与回归（eval / datasets，保证改动不退化）
- 生产部署：并发、限速、超时重试、优雅降级

---

## 许可证

本项目以 **MIT License** 发布，可自由学习、修改、转载，注明出处即可。
