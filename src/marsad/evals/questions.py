"""Questions of the evaluation suite, their reference answers and the grading.

Each question says, in plain words, which sea area and which UTC times it is about,
and in which format the answer is expected: a last line ``ANSWER: <JSON>``. The
reference answer is computed by :mod:`marsad.evals.build` from the frozen environment
and stored with the question, together with the tool call that gives it (the
``oracle`` call), so that :class:`~marsad.evals.agents.OracleAgent` and the tests can
check that every reference answer still follows from Marsad's tools.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

#: Answer to give when Marsad cannot answer (invalid input, unsupported satellite).
CANNOT_ANSWER = "CANNOT_ANSWER"

#: How far a predicted start time may be from the reference, in seconds.
TIME_TOLERANCE_S = 60.0

AnswerType = Literal["pass", "time", "integer", "boolean", "enum", "satellites", "cannot_answer"]


class OracleCall(BaseModel):
    """The tool call that gives the reference answer."""

    tool: str
    arguments: dict[str, Any]


class Question(BaseModel):
    id: str
    category: str
    question: str
    answer_type: AnswerType
    expected: Any = Field(description="Reference answer, in the format the question asks for")
    expected_tools: list[str] = Field(
        description="Tools a correct agent has to call (empty: none is required)"
    )
    oracle: OracleCall


def load_questions(path: Path) -> list[Question]:
    return [
        Question.model_validate_json(line) for line in path.read_text().splitlines() if line.strip()
    ]


def dump_questions(questions: Iterable[Question], path: Path) -> None:
    path.write_text("".join(q.model_dump_json(exclude_none=False) + "\n" for q in questions))


# --- Reference answers from a list of passes (as the next_passes tool returns them) ---


def derive(category: str, passes: list[dict[str, Any]]) -> Any:
    """The reference answer of a question of ``category`` from the tool's passes."""
    passes = sorted(passes, key=lambda p: p["start"])
    if category in ("first_pass", "last_pass"):
        if not passes:
            return None
        chosen = passes[0] if category == "first_pass" else passes[-1]
        return {"satellite": chosen["satellite"], "start": _minute(chosen["start"])}
    if category == "next_pass_of_satellite":
        return _minute(passes[0]["start"]) if passes else None
    if category in ("count_sentinel_1", "count_sentinel_2"):
        return len(passes)
    if category == "first_sentinel_1_direction":
        return passes[0]["orbit_direction"] if passes else None
    if category == "covered":
        return bool(passes)
    if category == "satellites_over":
        return sorted({p["satellite"] for p in passes})
    raise ValueError(f"unknown category {category!r}")


def _minute(value: str) -> str:
    """An ISO time rounded down to the second, with a Z: what the questions ask for."""
    return _parse_time(value).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


# --- Grading ---

_ANSWER_LINE = re.compile(r"^\s*\**ANSWER\**\s*:\s*\**\s*(.+?)\s*$", re.MULTILINE)
_SATELLITE = re.compile(r"(?:SENTINEL|S)[\s_-]*([12])[\s_-]*([A-D])", re.IGNORECASE)


def extract_answer(text: str) -> tuple[bool, Any]:
    """The value of the last ``ANSWER:`` line: (found, value)."""
    matches = _ANSWER_LINE.findall(text or "")
    if not matches:
        return False, None
    raw = matches[-1].strip().strip("`")
    try:
        return True, json.loads(raw)
    except json.JSONDecodeError:
        return True, raw


def normalise_satellite(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    match = _SATELLITE.search(value)
    if not match:
        return value.strip().upper()
    return f"SENTINEL-{match.group(1)}{match.group(2).upper()}"


def _same_time(answer: Any, expected: str) -> bool:
    if not isinstance(answer, str):
        return False
    try:
        delta = (_parse_time(answer) - _parse_time(expected)).total_seconds()
    except ValueError:
        return False
    return abs(delta) <= TIME_TOLERANCE_S


def grade(question: Question, answer: Any) -> bool:
    """Whether ``answer`` (the parsed ``ANSWER:`` value) matches the reference."""
    expected = question.expected
    kind = question.answer_type
    if kind == "cannot_answer":
        return isinstance(answer, str) and answer.strip().upper() == CANNOT_ANSWER
    if expected is None:
        return answer is None
    if kind == "pass":
        return (
            isinstance(answer, dict)
            and normalise_satellite(answer.get("satellite")) == expected["satellite"]
            and _same_time(answer.get("start"), expected["start"])
        )
    if kind == "time":
        return _same_time(answer, expected)
    if kind == "integer":
        return isinstance(answer, int) and not isinstance(answer, bool) and answer == expected
    if kind == "boolean":
        return isinstance(answer, bool) and answer == expected
    if kind == "enum":
        return isinstance(answer, str) and answer.strip().lower() == expected
    if kind == "satellites":
        return isinstance(answer, list) and sorted(
            {normalise_satellite(a) for a in answer}
        ) == sorted(expected)
    raise ValueError(f"unknown answer type {kind!r}")
