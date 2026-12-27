"""The agent evaluation suite: questions, grading, oracle and model agents."""

import asyncio
from types import SimpleNamespace

import pytest

from marsad.evals.agents import AnthropicAgent, OracleAgent, ToolCall, Transcript
from marsad.evals.build import build_questions
from marsad.evals.environment import QUESTIONS_FILE
from marsad.evals.questions import (
    CANNOT_ANSWER,
    OracleCall,
    Question,
    extract_answer,
    grade,
    load_questions,
    normalise_satellite,
)
from marsad.evals.run import main, run_agent, score, summarise


@pytest.fixture
def frozen_db(monkeypatch):
    # run_agent points the database at a closed port; restore the settings afterwards.
    monkeypatch.setenv("POSTGRES_HOST", "127.0.0.1")
    monkeypatch.setenv("POSTGRES_PORT", "9")


def question(answer_type, expected, category="first_pass", tools=("next_passes",)):
    return Question(
        id="q",
        category=category,
        question="?",
        answer_type=answer_type,
        expected=expected,
        expected_tools=list(tools),
        oracle=OracleCall(tool="next_passes", arguments={}),
    )


def test_suite_has_100_distinct_questions():
    questions = load_questions(QUESTIONS_FILE)
    assert len(questions) == 100
    assert len({q.id for q in questions}) == 100
    assert sum(q.category == "cannot_answer" for q in questions) == 10


@pytest.mark.slow
def test_committed_questions_match_a_fresh_build():
    # Fails when the pass model or the templates change: run `marsad-eval build`.
    assert load_questions(QUESTIONS_FILE) == build_questions()


@pytest.mark.slow
def test_oracle_answers_every_question(frozen_db):
    questions = load_questions(QUESTIONS_FILE)
    results = asyncio.run(run_agent(OracleAgent(), questions))
    wrong = [r.id for r in results if not r.correct or not r.tools_ok]
    assert wrong == []


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ('Some reasoning.\nANSWER: {"a": 1}', {"a": 1}),
        ("ANSWER: 3\nthen\n**ANSWER:** 4", 4),
        ("ANSWER: `true`", True),
        ("ANSWER: descending", "descending"),
    ],
)
def test_extract_answer(text, value):
    assert extract_answer(text) == (True, value)


def test_no_answer_line():
    assert extract_answer("The answer is 3.") == (False, None)


@pytest.mark.parametrize("name", ["S2B", "Sentinel-2B", "SENTINEL 2b", "sentinel_2B"])
def test_satellite_names_are_normalised(name):
    assert normalise_satellite(name) == "SENTINEL-2B"


def test_pass_answers_allow_a_minute():
    q = question("pass", {"satellite": "SENTINEL-1C", "start": "2026-12-14T02:14:15Z"})
    assert grade(q, {"satellite": "S1C", "start": "2026-12-14T02:15:00Z"})
    assert not grade(q, {"satellite": "S1C", "start": "2026-12-14T02:16:00Z"})
    assert not grade(q, {"satellite": "S1D", "start": "2026-12-14T02:14:15Z"})
    assert not grade(q, None)


def test_none_expected_needs_null():
    q = question("time", None, category="next_pass_of_satellite")
    assert grade(q, None)
    assert not grade(q, "2026-12-14T02:14:15Z")


def test_other_answer_types():
    assert grade(question("integer", 3), 3)
    assert not grade(question("integer", 1), True)
    assert grade(question("boolean", False), False)
    assert not grade(question("boolean", False), "false")
    assert grade(question("enum", "descending"), "Descending")
    assert grade(question("satellites", ["SENTINEL-1C", "SENTINEL-2B"]), ["S2B", "S1C"])
    assert not grade(question("satellites", ["SENTINEL-1C"]), ["S1C", "the Sentinel fleet"])
    assert grade(question("satellites", []), [])
    assert grade(question("cannot_answer", CANNOT_ANSWER, tools=()), "cannot_answer")
    assert not grade(question("cannot_answer", CANNOT_ANSWER, tools=()), None)


def test_score_and_report():
    q = question("integer", 2, category="count_sentinel_2")
    good = score(q, Transcript("ANSWER: 2", [ToolCall("next_passes", {}, False)]))
    lazy = score(q, Transcript("ANSWER: 2"))
    failed = score(q, Transcript("ANSWER: 2", error="the model declined to answer"))
    assert (good.correct, good.tools_ok) == (True, True)
    assert (lazy.correct, lazy.tools_ok) == (True, False)
    assert not failed.correct
    report = summarise("test", [good, lazy, failed])
    assert "Correct answers: 2/3 (67 %)" in report
    assert "Expected tools called: 1/3 (33 %)" in report
    assert "declined" in report


class FakeMessages:
    """Answers like the Messages API: first a tool call, then the final text."""

    def __init__(self, arguments):
        self.arguments = arguments
        self.requests = []

    def create(self, **request):
        self.requests.append(request)
        usage = SimpleNamespace(input_tokens=10, output_tokens=5)
        if len(self.requests) == 1:
            use = SimpleNamespace(
                type="tool_use", id="toolu_1", name="next_passes", input=self.arguments
            )
            return SimpleNamespace(content=[use], stop_reason="tool_use", usage=usage)
        text = SimpleNamespace(type="text", text="Two passes.\nANSWER: 2")
        return SimpleNamespace(content=[text], stop_reason="end_turn", usage=usage)


def test_anthropic_agent_loop(monkeypatch, frozen_db):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    questions = load_questions(QUESTIONS_FILE)
    q = next(q for q in questions if q.category == "count_sentinel_2" and q.expected == 2)
    agent = AnthropicAgent("test-model")
    fake = FakeMessages(q.oracle.arguments)
    agent.client = SimpleNamespace(messages=fake)

    (result,) = asyncio.run(run_agent(agent, [q]))

    assert result.correct and result.tools_ok
    assert (result.tool_calls, result.tool_errors) == (1, 0)
    assert result.input_tokens == 20
    first, second = fake.requests
    assert {t["name"] for t in first["tools"]} >= {"next_passes", "depth_at"}
    assert "Marsad" in first["system"]
    # The history is shared between requests: user, assistant tool call, tool result.
    tool_result = second["messages"][2]["content"][0]
    assert tool_result["type"] == "tool_result" and not tool_result["is_error"]


def test_command_outside_a_clone_says_so(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("marsad.evals.run.EVALS_DIR", tmp_path / "evals")
    with pytest.raises(SystemExit) as stop:
        main(["run"])
    assert stop.value.code == 2
    assert "clone" in capsys.readouterr().err
