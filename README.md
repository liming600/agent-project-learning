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

本仓库不追求一次讲完所有高级特性，而是 **每个项目解决一个核心概念**，让你边读边跑、看懂"背后到底发生了什么"。

---

## 适合谁看

- 刚接触 Agent / 多智能体，想从**官方标准原语**学起的同学；
- 已经会用 LLM API，想理解"Agent 循环、工具调用、多 Agent 交接"是如何运转的开发者；
- 想攒一个**自己的 Agent 学习仓库**，后续不断往里加项目的人。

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

> 学完 01–02 你已经掌握"单 Agent 怎么跑"；03–04 是多 Agent 协作；05–07 是生产化必备的安全、体验与状态。

---

## 环境准备

### 1. 安装 Python

需要 **Python 3.10+**。终端里确认：

```bash
python --version
```

### 2. 安装 SDK

```bash
pip install openai-agents
```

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
- `requirements.txt` —— 依赖（其实就是 `openai-agents`）。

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

## 如何往仓库里加新项目（拓展）

本仓库采用 **"一个项目一个独立文件夹"** 的结构，正是为了方便你不断积累：

1. 复制任意一个项目文件夹，改名为 `08-your-topic`；
2. 改里面的 `main.py` 和 `README.md`；
3. 在本 README 的"学习路线图"表格里加一行；
4. （可选）在 GitHub 上提交 PR 或开新分支。

推荐你后续可以尝试的主题：
- MCP 工具接入（`mcp_servers`）
- 结构化输出（`output_type` + Pydantic）
- 会话持久化（Session / `previous_response_id`）
- 多 Agent 监督者模式（Supervisor）
- 接 Langfuse / OpenTelemetry 做自定义追踪

---

## 许可证

本项目以 **MIT License** 发布，可自由学习、修改、转载，注明出处即可。
