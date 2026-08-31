# 09 · 沙箱执行（Sandbox）：让 Agent 安全地"自己写代码并跑"

> 目标：理解"为什么让模型执行代码必须隔离"，并亲手实现一个最小可用沙箱工具；再认识 SDK 内置的 `SandboxAgent` / `ShellTool` 等原生沙箱能力。

## 这个项目是做什么的

前面的项目里，Agent 只能调用**你预先写死**的工具。但很多任务（数据分析、数学验证、文件批处理）更适合让 Agent **自己生成代码并执行**。问题是：如果让 LLM 直接在你本机跑它生成的命令，等于把电脑钥匙交出去——它可能 `rm -rf`、读你的密钥、连外网。

**沙箱（Sandbox）** 就是用来解决这件事的：把"代码执行"放进一个**受控、隔离、可随时销毁**的环境。本项目先用手写的最小沙箱（独立子进程 + 超时 + 输出捕获）把原理讲透，再介绍 SDK 原生方案。

运行效果示意：

```
$ python main.py
1 到 100 的偶数和为 2550。我用代码验证过：
sum(range(2, 101, 2)) 结果为 2550，且 100 以内最大偶数是 100，公式 n*(n+1)=50*51=2550 一致。
```

> 关键：答案是 Agent **在沙箱里真实跑出来的**，不是它"背"的。我们让模型产出可验证的结果。

---

## 完整代码

```python
import asyncio
import subprocess
import sys

from agents import Agent, Runner, function_tool


@function_tool
def run_python(code: str) -> str:
    """在受控子进程中执行一段 Python 代码，返回其标准输出/错误。
    用于让 Agent 自己写代码并验证计算结果。代码在隔离子进程运行，超时 5 秒自动终止。"""
    try:
        proc = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except subprocess.TimeoutExpired:
        return "⏱️ 执行超时（>5s），沙箱已强制终止。"

    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    if proc.returncode != 0:
        return f"[进程退出码 {proc.returncode}] 错误:\n{err}"
    return out or "（无输出）"


agent = Agent(
    name="数据分析师",
    instructions=(
        "你需要做计算或验证时，先用 run_python 工具写一段 Python 代码并运行，"
        "基于沙箱返回的真实输出回答用户。绝不凭空编造数字或结论。"
    ),
    model="gpt-4o-mini",
    tools=[run_python],
)


async def main():
    result = await Runner.run(
        agent,
        "帮我算一下 1 到 100 所有偶数的和，并写一段代码验证这个结果。",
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

### 1. 手写最小沙箱：`run_python`

```python
@function_tool
def run_python(code: str) -> str:
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True, text=True, timeout=5,
    )
```

- 用 `subprocess.run` 拉起一个**全新的 Python 子进程**来执行模型给的代码；
- 它和主程序完全隔离——子进程里写文件、改环境变量、崩掉，都不会波及主进程；
- `timeout=5`：超过 5 秒直接杀掉，防止死循环把机器拖垮；
- `capture_output=True`：把 stdout / stderr 收回来，作为字符串返回给模型。

这就是沙箱的核心思想：**执行 ≠ 信任**。我们让代码能跑，但不让它碰我们的世界。

### 2. 把沙箱作为工具交给 Agent

```python
agent = Agent(..., tools=[run_python])
```

模型看到一个名为 `run_python` 的工具，描述里写着"在受控子进程中执行代码"。它就会在需要计算/验证时，**自己写出代码并调用**这个工具，再把沙箱返回的真实输出组织成回答。

> 对比 02：那里的工具是"你替模型想好的固定能力"；这里的工具是"给模型一个**受控的执行环境**"，能力边界由模型自己探索——这是 Agent 变得更"自主"的关键一步。

---

## 运行机制：沙箱把"执行"与"宿主"隔离

```
┌──────────── 你的主进程（Agent + 模型） ────────────┐
│  模型生成代码字符串 "print(sum(range(2,101,2)))"    │
│       │ 调用 run_python(code)                      │
│       ▼                                           │
│  subprocess.run([python, -c, code])  ── fork ──▶  │
└──────────────────────────────────────────────────┘
                                          │ 独立子进程（沙箱）
                                          ▼
                                执行代码，只吐出 stdout/stderr
                                           │
                                           ▼
                                    结果回传给模型
```

好处一目了然：**子进程崩溃、死循环、误删文件，都只在它自己那一块，主进程安然无恙**。这就是"沙箱"二字的全部含义。

---

## SDK 原生沙箱能力（进阶）

手写子进程沙箱够直观，但隔离不彻底（仍共享文件系统、能联网）。生产级做法有三种，SDK 都提供了对应原语：

| 方案 | SDK 入口 | 隔离强度 | 适用 |
|---|---|---|---|
| 本例子进程 | `function_tool` + `subprocess` | 弱（同机、共享 FS） | 教学、轻量计算 |
| 容器化 shell | `ShellTool` / `LocalShellTool` | 中（可跑在 Docker 容器） | 需要跑命令/脚本 |
| OpenAI 托管代码沙箱 | `agents.sandbox.SandboxAgent` | 强（独立云端沙箱） | 跑不可信代码 |

`ShellTool` 示例（把"执行 shell 命令"做成工具，可配置容器环境）：

```python
from agents.tool import ShellTool
agent = Agent(name="运维", tools=[ShellTool()])
```

`SandboxAgent`（来自 `agents.sandbox`）则是一个"在沙箱里运行的 Agent"，它生成的代码会在 OpenAI 托管的安全环境里执行，最适合让模型自由发挥又不怕搞破坏。想深挖可参考官方 `sandbox` 模块文档。

> 注意：容器/托管沙箱都有额外的前置条件（Docker、或 OpenAI 沙箱后端配置）。本项目选"手写子进程"是为了**零依赖、随时能跑**，先把原理吃透。

---

## 你可以怎么改（小练习）

1. **加白名单**：在 `run_python` 里检查代码是否含 `import os` / `open(` 等危险调用，含则拒绝——体验"沙箱策略"。
2. **换语言**：让沙箱支持 `node -e` 执行 JS（把 `sys.executable` 换成 `node`）。
3. **持久化结果**：把沙箱输出写入 `result.txt` 再读回，理解"工具如何把产物交还给模型"。

跑起来：

```bash
pip install -r requirements.txt
export OPENAI_API_KEY="sk-..."
python main.py
```
---

## 扩展阅读

> 想把这个知识点学透？下面按「先建立直觉 → 看权威定义 → 进阶实战」的顺序整理了资料，挑感兴趣的顺藤摸瓜即可。本项目只是"跑通 demo + 懂个概念"，这些资料能帮你把对应主题补成"够用的知识量"。

### 1. 为什么 Agent 需要隔离的代码执行环境
- 📘 **AWS 中文博客《Agentic AI 基础设施：专用沙盒环境的必要性与实践方案》**：讲清为什么 Agent 需要隔离执行环境，以及安全隔离、快速启动、状态管理、生命周期等技术诉求。 https://aws.amazon.com/cn/blogs/china/agentic-ai-sandbox-practice/
- 📝 **E2B 介绍**（"AI 生成的代码需要一台专属电脑"，微虚拟机隔离）：官网 https://e2b.dev/ ，文档 https://e2b.dev/docs

### 2. SDK 原生沙箱能力
- 📘 **OpenAI Agents SDK · Sandbox agents 文档**：`SandboxAgent`、`Manifest`、`SandboxRunConfig`、`UnixLocalSandboxClient`、`LocalShellTool`。 https://openai.github.io/openai-agents-python/
- 🛠️ **OpenAI Agents SDK GitHub README** 中的 Sandbox Agent 示例（本地文件系统沙箱起步）： https://github.com/openai/openai-agents-python

### 3. 底层隔离技术
- 🚀 **Firecracker**（AWS 开源微虚拟机，E2B / Lambda 等的底层隔离技术）： https://firecracker-microvm.github.io/
- 🚀 **Anthropic《Effective harnesses for long-running agents》**：沙箱/长任务中如何保留状态、断点续跑。 https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents

