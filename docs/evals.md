# Agent evaluation suite

Marsad's tools are meant to be used by AI agents. This suite measures how well an agent
uses them: given a question about satellites and the sea, does it call the right tool
with the right arguments, read the result correctly, and say so when the tools cannot
answer?

It has 100 questions in [`evals/questions.jsonl`](../evals/questions.jsonl), each with
a reference answer, and `marsad-eval`, which runs an agent on them and scores it.

## What is measured, and what is not

The reference answers come from Marsad's own tools, run in a **frozen environment**:

- orbital elements from [`evals/elements.tle`](../evals/elements.tle), real element
  sets of 10 to 13 December 2026, instead of CelesTrak;
- satellite status from the built-in mission dates, instead of SATCAT;
- no image catalogue and no database: `available_images`, `past_passes`, `depth_at` and
  `maritime_zone_at` answer with an error.

So the suite measures the **agent**, not the accuracy of Marsad's predictions: an agent
that scores 100 % uses the tools exactly as a careful person would. How well the
predictions match real acquisitions is measured separately, in
[concordance.md](concordance.md). Every question is about 13 to 19 December 2026 and
gives its area as a longitude/latitude box and its times in UTC, so that it has one
right answer.

## Questions

| Category | Questions | Asks | Answer |
| --- | --- | --- | --- |
| `first_pass` | 12 | first Sentinel-1 or Sentinel-2 pass over an area in a window | satellite and start time |
| `last_pass` | 6 | last pass in a window | satellite and start time |
| `next_pass_of_satellite` | 12 | next pass of a named satellite | start time, or null |
| `count_sentinel_1`, `count_sentinel_2` | 12 + 12 | number of passes in a 4-day window | integer |
| `first_sentinel_1_direction` | 12 | orbit direction of the first radar pass | `ascending` / `descending` / null |
| `covered` | 12 | does a named satellite see the area in 3 days | true / false |
| `satellites_over` | 12 | which satellites pass over the area in 36 hours | list of names |
| `cannot_answer` | 10 | unsupported satellites (Landsat-7, WorldView-3, Sentinel-3A, -6, -1B), invalid areas, an unknown zone name, a 40-day search, images and depth (not in the environment) | `"CANNOT_ANSWER"` |

The areas are twelve straits and gulfs, from the Strait of Hormuz to the Pacific
approaches to Panama. No window starts or ends during a pass, so "after" and "between"
are never ambiguous.

Each question ends with the format of the answer, for example
`ANSWER: {"satellite": "SENTINEL-xx", "start": "YYYY-MM-DDTHH:MM:SSZ"}`. The last
`ANSWER:` line of the agent's reply is graded:

- times may be up to 60 seconds from the reference;
- satellite names are compared after normalisation (`S2B` = `SENTINEL-2B`);
- integers, booleans, orbit directions and satellite lists must match exactly;
- `cannot_answer` questions must be answered `"CANNOT_ANSWER"`, not with an invented
  value.

## Scores

For each question, `marsad-eval` records whether the answer is correct, whether the
agent called the expected tools (`next_passes` for all but the `cannot_answer`
questions), the number of tool calls and of tool errors, the tokens used and the time.
The report gives the totals and a score per category, then lists every wrong answer.

## Run it

From a clone of the repository:

```bash
pip install -e ".[eval]"
marsad-eval run --agent oracle          # no model: replays the reference calls, 100 %
marsad-eval run --agent anthropic --model claude-opus-5-5 \
    --output results.jsonl --report report.md
```

The `anthropic` agent reads its credentials from the environment (`ANTHROPIC_API_KEY`).
It gets the five MCP tools, the server's instructions and a short system prompt
([`agents.py`](../src/marsad/evals/agents.py)), and may make up to 12 tool calls per
question. A declined request counts as a wrong answer: no fallback to another model, so
the score is the model's own. `--category` and `--limit` run part of the suite.

The **Agent evaluation** workflow (`.github/workflows/agent-eval.yml`, run by hand from
the Actions tab) runs the same command in CI and writes the report to the run summary;
it needs an `ANTHROPIC_API_KEY` repository secret.

Another provider is a class with an `answer(question, client)` method that returns a
`Transcript` (final text and tool calls); see `OracleAgent` and `AnthropicAgent`.

## Keeping it right

The unit tests check that the committed questions equal a fresh build and that the
oracle agent answers all 100, so a change to the pass model that moves a reference
answer is caught. After such a change, regenerate the file with `marsad-eval build` and
review the diff.

## Limits and next steps

- The questions are generated from templates: they test tool use and reading, not
  open-ended conversation.
- Images, depth and maritime zones are only checked as "cannot answer" here. A next
  version will freeze recorded catalogue, GEBCO and Marine Regions answers so that those
  tools get questions of their own.
