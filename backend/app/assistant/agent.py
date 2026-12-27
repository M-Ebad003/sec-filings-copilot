"""The PydanticAI agent: Gemini, the rules, the search tool and the citation check."""

from functools import cache
from pathlib import Path

from google import genai
from google.genai import types
from pydantic_ai import Agent, ModelRetry, RunContext, UsageLimits
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.providers.google import GoogleProvider

from app.assistant.outputs import GroundedAnswer
from app.assistant.tools import AgentDeps, search_filings
from app.config import settings
from app.database.models.message_role import MessageRole
from app.grounding.validator import grounding_errors

INSTRUCTIONS = Path(__file__).with_name("instructions.md").read_text(encoding="utf-8")
# Model calls per question: a few searches, the answer, a fix or two. Caps cost and wait.
USAGE_LIMITS = UsageLimits(request_limit=8)
# Times the model may fix an answer that fails the citation check before we give up.
OUTPUT_RETRIES = 2
# Earlier messages sent along, so follow-ups like "and in 2023?" make sense.
HISTORY_MESSAGES = 10
# Long enough for several searches on a slow free tier; the user is waiting.
RUN_TIMEOUT_SECONDS = 120
# The free tier often answers 503 "high demand" or 429; a retry usually gets through.
MODEL_RETRY_ATTEMPTS = 3


def build_agent(model: Model | str) -> Agent[AgentDeps, GroundedAnswer]:
    agent = Agent(
        model,
        deps_type=AgentDeps,
        output_type=GroundedAnswer,
        instructions=INSTRUCTIONS,
        tools=[search_filings],
        retries={"output": OUTPUT_RETRIES},
    )
    agent.output_validator(check_citations)
    return agent


@cache
def get_agent() -> Agent[AgentDeps, GroundedAnswer]:
    client = genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(attempts=MODEL_RETRY_ATTEMPTS)
        ),
    )
    provider = GoogleProvider(client=client)
    return build_agent(GoogleModel(settings.chat_model, provider=provider))


def check_citations(
    ctx: RunContext[AgentDeps], answer: GroundedAnswer
) -> GroundedAnswer:
    """Fail closed: an answer with a bad citation goes back to the model, never to the user."""
    errors = grounding_errors(answer, ctx.deps.retrieved)
    if errors:
        problems = "\n".join(f"- {error}" for error in errors)
        raise ModelRetry(
            f"The citation check failed. Fix these and answer again:\n{problems}"
        )
    return answer


def history_messages(earlier: list[tuple[MessageRole, str]]) -> list[ModelMessage]:
    """The last few turns as plain text; old searches aren't resent, each turn searches fresh."""
    window = earlier[-HISTORY_MESSAGES:]
    # Gemini expects a conversation to open with the user.
    while window and window[0][0] != MessageRole.USER:
        window = window[1:]

    history: list[ModelMessage] = []
    for role, text in window:
        if role == MessageRole.USER:
            history.append(ModelRequest(parts=[UserPromptPart(text)]))
        elif role == MessageRole.ASSISTANT:
            history.append(ModelResponse(parts=[TextPart(text)]))
    return history
