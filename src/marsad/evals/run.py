"""``marsad-eval``: build the evaluation questions, or run an agent on them.

    marsad-eval build                       # regenerate evals/questions.jsonl
    marsad-eval run --agent oracle          # check the suite (no model, 100 %)
    marsad-eval run --agent anthropic --model claude-opus-5-5 --output results.jsonl

See docs/evals.md.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from mcp import Client

from marsad.evals.agents import Agent, AnthropicAgent, OracleAgent, Transcript
from marsad.evals.environment import EVALS_DIR, QUESTIONS_FILE, create_eval_server
from marsad.evals.questions import Question, dump_questions, extract_answer, grade, load_questions

DEFAULT_MODEL = "claude-opus-5-5"


@dataclass
class Result:
    id: str
    category: str
    correct: bool
    tools_ok: bool
    answered: bool
    answer: Any
    expected: Any
    tool_calls: int
    tool_errors: int
    error: str | None
    input_tokens: int
    output_tokens: int
    seconds: float


def score(question: Question, transcript: Transcript) -> Result:
    answered, answer = extract_answer(transcript.final_text)
    called = {call.name for call in transcript.tool_calls}
    return Result(
        id=question.id,
        category=question.category,
        correct=answered and transcript.error is None and grade(question, answer),
        tools_ok=set(question.expected_tools) <= called,
        answered=answered,
        answer=answer,
        expected=question.expected,
        tool_calls=len(transcript.tool_calls),
        tool_errors=sum(call.is_error for call in transcript.tool_calls),
        error=transcript.error,
        input_tokens=transcript.input_tokens,
        output_tokens=transcript.output_tokens,
        seconds=round(transcript.seconds, 2),
    )


def _freeze_database() -> None:
    """Point the database settings at a closed port: depth and zones stay out of the run."""
    os.environ["POSTGRES_HOST"] = "127.0.0.1"
    os.environ["POSTGRES_PORT"] = "9"


async def run_agent(agent: Agent, questions: list[Question], echo: bool = False) -> list[Result]:
    _freeze_database()
    results = []
    async with Client(create_eval_server(), read_timeout_seconds=120) as client:
        for question in questions:
            result = score(question, await agent.answer(question, client))
            results.append(result)
            if echo:
                mark = "ok  " if result.correct else "FAIL"
                print(f"{mark} {question.id}: {result.answer!r}", file=sys.stderr)
    return results


def summarise(agent_name: str, results: list[Result]) -> str:
    """A Markdown report: overall and per category scores."""
    total = len(results)

    def pct(n: int, d: int) -> str:
        return f"{n}/{d} ({100 * n / d:.0f} %)" if d else "-"

    by_category: dict[str, list[Result]] = defaultdict(list)
    for r in results:
        by_category[r.category].append(r)
    lines = [
        f"# Marsad agent evaluation: {agent_name}",
        "",
        f"- Correct answers: {pct(sum(r.correct for r in results), total)}",
        f"- Expected tools called: {pct(sum(r.tools_ok for r in results), total)}",
        f"- ANSWER line given: {pct(sum(r.answered for r in results), total)}",
        f"- Tool calls: {sum(r.tool_calls for r in results)} "
        f"({sum(r.tool_errors for r in results)} returned an error)",
        f"- Tokens: {sum(r.input_tokens for r in results)} in, "
        f"{sum(r.output_tokens for r in results)} out",
        "",
        "| Category | Correct | Expected tools called |",
        "| --- | --- | --- |",
    ]
    for category, rows in sorted(by_category.items()):
        lines.append(
            f"| {category} | {pct(sum(r.correct for r in rows), len(rows))} "
            f"| {pct(sum(r.tools_ok for r in rows), len(rows))} |"
        )
    failures = [r for r in results if not r.correct]
    if failures:
        lines += ["", "## Wrong answers", ""]
        for r in failures:
            why = f" ({r.error})" if r.error else ""
            lines.append(
                f"- `{r.id}`: answered {json.dumps(r.answer)}, expected "
                f"{json.dumps(r.expected)}{why}"
            )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="marsad-eval", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser("build", help="regenerate the questions file")
    build.add_argument("--output", type=Path, default=QUESTIONS_FILE)

    run = commands.add_parser("run", help="run an agent on the questions")
    run.add_argument("--agent", choices=["oracle", "anthropic"], default="oracle")
    run.add_argument("--model", default=DEFAULT_MODEL, help="model of the anthropic agent")
    run.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    run.add_argument("--questions", type=Path, default=QUESTIONS_FILE)
    run.add_argument("--category", action="append", help="only these categories")
    run.add_argument("--limit", type=int, help="only the first N questions")
    run.add_argument("--output", type=Path, help="write one JSON result per line")
    run.add_argument("--report", type=Path, help="write the Markdown report here too")
    run.add_argument(
        "--min-accuracy", type=float, help="exit with 1 below this share of correct answers"
    )
    args = parser.parse_args(argv)

    if not EVALS_DIR.is_dir():
        parser.error(
            "the evaluation suite is not part of the installed package: run marsad-eval from "
            "a clone of https://github.com/Fizioh/marsad installed with pip install -e '.[eval]'"
        )
    if args.command == "build":
        from marsad.evals.build import build_questions

        questions = build_questions()
        dump_questions(questions, args.output)
        print(f"{len(questions)} questions written to {args.output}")
        return

    questions = load_questions(args.questions)
    if args.category:
        questions = [q for q in questions if q.category in args.category]
    if args.limit:
        questions = questions[: args.limit]
    agent: Agent = (
        OracleAgent() if args.agent == "oracle" else AnthropicAgent(args.model, args.effort)
    )
    results = asyncio.run(run_agent(agent, questions, echo=True))
    report = summarise(agent.name, results)
    print(report)
    if args.output:
        args.output.write_text("".join(json.dumps(asdict(r)) + "\n" for r in results))
    if args.report:
        args.report.write_text(report)
    if args.min_accuracy is not None and results:
        accuracy = sum(r.correct for r in results) / len(results)
        if accuracy < args.min_accuracy:
            sys.exit(1)


if __name__ == "__main__":
    main()
