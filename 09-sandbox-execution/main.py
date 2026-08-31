"""09 - 沙箱执行（Sandbox）：让 Agent 安全地"自己写代码并运行"。

为什么要沙箱？
  如果让 LLM 直接在你本机执行它生成的命令，等于把电脑钥匙交出去——
  它可能会 `rm -rf`、读你的密码、连外网。所以"让模型执行代码"必须放在
  一个**受控、隔离、可随时销毁**的环境里，这就是"沙箱"。

本项目演示最朴素也最通用的一种沙箱：用一个独立**子进程**运行模型生成的
Python 代码，限时 + 捕获输出，不碰主进程的任何状态。Agent 把代码交给沙箱、
拿回 stdout，再基于真实结果回答——而不是"凭记忆编数字"。

> 更进阶：SDK 还内置了 `agents.sandbox.SandboxAgent`（OpenAI 托管代码沙箱）
> 和 `ShellTool`/`LocalShellTool`（容器/本地 shell 执行）。本项目先用手写子进程
> 沙箱把"原理"讲透，README 末尾再介绍原生方案。
"""

import asyncio
import subprocess
import sys
import textwrap

from agents import Agent, Runner, function_tool


# 1) 手写一个最小沙箱工具：在子进程里跑代码，超时 5 秒，只返回文本输出。
#    它是 function_tool，模型可以像调普通工具一样"请求执行一段代码"。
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


# 2) 给 Agent 装上这个沙箱工具，并明确要求"用真实运行结果说话"。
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
