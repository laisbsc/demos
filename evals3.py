from dataclasses import dataclass

from agent3 import support_agent
from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import Evaluator, EvaluatorContext, LLMJudge

import logfire

# Send the eval run to Logfire so it appears on the
# Evals: Datasets & Experiments page. Omit this to keep results local.
logfire.configure()
logfire.instrument_pydantic_ai()  # so each case's agent run is traced too


@dataclass
class Question:
    question: str


# A code scorer: passes if the answer contains an expected substring.
# Returns a bool, which pydantic-evals treats as a pass/fail assertion.
@dataclass
class MentionsFact(Evaluator[Question, str]):
    def evaluate(self, ctx: EvaluatorContext[Question, str]) -> bool:
        if not ctx.expected_output:  # no fact to check (the refund case), leave it to the judge
            return True
        return ctx.expected_output.lower() in ctx.output.lower()


dataset = Dataset[Question, str, None](
    name='support-agent_no_tool',  # the dataset's identity; required in pydantic-evals
    cases=[
        Case(
            name='order_shipped',
            inputs=Question(question='Where is my order A100?'),
            expected_output='Friday',  # the answer should mention it arrives Friday
        ),
        Case(
            name='order_processing',
            inputs=Question(question='Has order A200 shipped yet?'),
            expected_output='processing',
        ),
        Case(
            name='refund_policy',
            inputs=Question(question='What is your refund policy?'),
            expected_output='',  # no fact to match; the judge alone scores tone
        ),
    ],
    evaluators=[
        MentionsFact(),
        # An LLM-as-a-judge scorer. One extra model call per case, so it costs
        # money. It grades tone and helpfulness, things code can't check.
        LLMJudge(
            rubric='The reply is polite, concise, and genuinely helpful to a customer.',
            model='gateway/google-vertex:gemini-3.5-pro',
        ),
    ],
)


async def task(inputs: Question) -> str:
    """The agent under test: run it and return the plain-text answer."""
    result = await support_agent.run(inputs.question)
    return result.output


async def main():
    report = await dataset.evaluate(task, name='support-agent-no-tools')
    report.print(include_input=True, include_output=True)


if __name__ == '__main__':
    import asyncio

    asyncio.run(main())
