"""05 - 输入护栏（Input Guardrail）：拦截越界请求。

场景：我们做一个「学习助教」Agent，希望它引导思考、而不是直接替用户写作业。
用一个输入护栏在 Agent 真正回答之前先判断："这像不像在让人代写作业？"
如果是，立刻触发 tripwire，中断运行，绝不让主 Agent 开口。
"""

from agents import (
    Agent,
    Runner,
    GuardrailFunctionOutput,
    InputGuardrailTripwireTriggered,
)
from agents.decorators import input_guardrail
from pydantic import BaseModel


# 1) 护栏用的小 Agent：它只负责「判断」，输出结构化结论。
class HomeworkCheck(BaseModel):
    is_homework: bool
    reason: str


guardrail_agent = Agent(
    name="作业守卫",
    instructions="判断用户的请求是否在让人代做家庭作业/考试题。返回 is_homework 布尔值。",
    model="gpt-4o-mini",
    output_type=HomeworkCheck,   # 让护栏 Agent 输出结构化结果，方便代码判断
)


# 2) 定义输入护栏：@input_guardrail 装饰器 + 固定签名。
@input_guardrail
async def homework_guardrail(ctx, agent, input):
    # 先让「守卫」判断一下用户输入
    result = await Runner.run(guardrail_agent, input, context=ctx.context)
    return GuardrailFunctionOutput(
        output_info=result.final_output,             # 把判断结果带回去，方便日志/排查
        tripwire_triggered=result.final_output.is_homework,  # True 即触发中断
    )


def main():
    agent = Agent(
        name="助教",
        instructions="你是耐心的学习助教，引导用户自己思考，不直接给最终答案。",
        model="gpt-4o-mini",
        input_guardrails=[homework_guardrail],   # ← 把护栏挂到 Agent 上
    )

    try:
        result = Runner.run_sync(agent, "帮我直接算出来：解方程 2x + 3 = 11")
        print(result.final_output)
    except InputGuardrailTripwireTriggered:
        # 护栏触发后，会抛出这个异常，主 Agent 根本没机会回答
        print("🚫 护栏拦截：看起来像在让人代写作业，请先自己试试，我可以提示思路。")


if __name__ == "__main__":
    main()
