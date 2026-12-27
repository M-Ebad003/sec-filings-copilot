"""Ask the client brief's example questions with the real agent and write a report to check.

Run from backend/ (reads the database, calls Gemini, saves no chats):
  uv run python -m evals.example_questions            # all 10
  uv run python -m evals.example_questions 2 10       # only these

Uses Gemini's daily limits: one embedding request per search, several model calls per question.
"""

import argparse
import asyncio
import re
import time
from datetime import datetime
from pathlib import Path

import structlog
from pydantic_ai.usage import RunUsage

from app.assistant.agent import RUN_TIMEOUT_SECONDS, USAGE_LIMITS, get_agent
from app.assistant.outputs import GroundedAnswer
from app.assistant.tools import AgentDeps, SearchFn
from app.chat.orchestrator import (
    MAX_LOGGED_ERROR_LENGTH,
    logged_search,
    search_corpus,
    turn_stats,
)
from app.config import BACKEND_DIR, settings
from app.log import configure_logging

CLIENT_BRIEF = BACKEND_DIR.parent / "docs" / "client-brief.md"
REPORTS_DIR = BACKEND_DIR / "evals" / "reports"


def example_questions(brief: str) -> dict[int, str]:
    """The brief's numbered list: {1: "Across Apple's ...", 2: ...}."""
    numbered = re.findall(r"^(\d+)\. (.+)$", brief, re.MULTILINE)
    return {int(number): question.strip() for number, question in numbered}


async def ask(number: int, question: str, search: SearchFn) -> str:
    """One question's section of the report. A failure is a result too, so it's reported."""
    log = structlog.get_logger().bind(question=number)
    deps = AgentDeps(search=logged_search(search, log))
    usage = RunUsage()
    started = time.perf_counter()
    try:
        result = await get_agent().run(
            question,
            deps=deps,
            usage_limits=USAGE_LIMITS,
            usage=usage,
            timeout=RUN_TIMEOUT_SECONDS,
        )
        body = describe_answer(result.output, deps)
    except Exception as exc:  # noqa: BLE001 - one bad question must not stop the rest
        body = f"**FAILED** {type(exc).__name__}: {str(exc)[:MAX_LOGGED_ERROR_LENGTH]}"

    stats = turn_stats(started, usage)
    log.info("question_finished", failed=body.startswith("**FAILED**"), **stats)
    summary = ", ".join(f"{name} {value}" for name, value in stats.items())
    return f"## {number}. {question}\n\n_{summary}_\n\n{body}\n"


def describe_answer(answer: GroundedAnswer, deps: AgentDeps) -> str:
    lines = [answer.answer, ""]
    if answer.insufficient_evidence:
        lines += ["**The model says the evidence is incomplete.**", ""]
    for citation in answer.citations:
        source = deps.retrieved[citation.chunk_id]
        lines.append(
            f"- [{citation.index}] {source.ticker} FY{source.fiscal_year}, "
            f"p.{source.page or '?'}: “{' '.join(citation.quote.split())}”"
        )
    return "\n".join(lines)


async def run(numbers: list[int]) -> Path:
    questions = example_questions(CLIENT_BRIEF.read_text(encoding="utf-8"))
    REPORTS_DIR.mkdir(exist_ok=True)
    report = REPORTS_DIR / f"{datetime.now():%Y-%m-%d-%H%M}.md"
    report.write_text(f"# Example questions, {settings.chat_model}\n", encoding="utf-8")
    # One at a time for the free tier's limits; each is written at once, so a stop loses nothing.
    for number in numbers or questions:
        section = await ask(number, questions[number], search_corpus)
        with report.open("a", encoding="utf-8") as file:
            file.write(f"\n{section}")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("numbers", nargs="*", type=int, choices=range(1, 11))
    configure_logging()
    print(f"Report: {asyncio.run(run(parser.parse_args().numbers))}")
