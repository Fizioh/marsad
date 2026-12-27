"""Generate ``evals/questions.jsonl`` from the frozen environment.

Run ``marsad-eval build`` after a change to the areas, the templates or the pass
model; the unit tests fail while the committed file and a fresh build differ.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from marsad.evals.environment import REFERENCE_TIME, frozen_passes
from marsad.evals.questions import CANNOT_ANSWER, AnswerType, OracleCall, Question, derive


@dataclass(frozen=True)
class Area:
    slug: str
    name: str
    west: float
    south: float
    east: float
    north: float

    def polygon(self) -> dict[str, Any]:
        w, s, e, n = self.west, self.south, self.east, self.north
        return {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]}

    def words(self) -> str:
        return (
            f"the {self.name} (the box from longitude {self.west} to {self.east} and "
            f"latitude {self.south} to {self.north}, WGS84 degrees)"
        )


AREAS = [
    Area("hormuz", "Strait of Hormuz", 55.5, 25.5, 57.5, 27.0),
    Area("oman", "Gulf of Oman", 57.5, 23.5, 60.0, 25.5),
    Area("bab-el-mandeb", "Bab-el-Mandeb strait", 42.5, 12.0, 44.0, 13.2),
    Area("gibraltar", "Strait of Gibraltar", -6.2, 35.7, -5.2, 36.2),
    Area("dover", "Dover Strait", 1.0, 50.8, 2.0, 51.3),
    Area("singapore", "Singapore Strait", 103.4, 1.0, 104.4, 1.5),
    Area("port-said", "approaches to Port Said", 32.0, 31.2, 32.6, 31.6),
    Area("bosphorus", "northern approaches to the Bosphorus", 28.8, 40.9, 29.3, 41.3),
    Area("taiwan", "Taiwan Strait", 119.0, 23.5, 120.5, 25.0),
    Area("aden", "Gulf of Aden", 45.0, 11.5, 48.0, 13.5),
    Area("mozambique", "Mozambique Channel", 40.0, -17.0, 42.0, -15.0),
    Area("panama", "Pacific approaches to Panama", -79.8, 8.3, -79.3, 8.9),
]

SATELLITE_CYCLE = ["SENTINEL-1C", "SENTINEL-1D", "SENTINEL-2A", "SENTINEL-2B", "SENTINEL-2C"]

PASS_FORMAT = (
    'Finish with the line ANSWER: {{"satellite": "SENTINEL-xx", "start": '
    '"YYYY-MM-DDTHH:MM:SSZ"}}, or ANSWER: null if there is none.'
)


def _iso(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def _words(value: datetime) -> str:
    return value.strftime("%d %B %Y at %H:%M UTC").lstrip("0")


def _clean_window(
    area: Area, satellites: list[str], start: datetime, hours: float
) -> tuple[datetime, list[dict[str, Any]]]:
    """The first start, from ``start`` in half hour steps, where no pass straddles an edge.

    A pass in progress at either edge of the window would make "after" and "between"
    ambiguous, so such windows are not used.
    """
    for step in range(48):
        candidate = start + timedelta(minutes=30 * step)
        passes = frozen_passes(area.polygon(), satellites, candidate, hours)
        if not any(p["overlaps_window_edge"] for p in passes):
            return candidate, passes
    raise RuntimeError(f"no clean window for {area.slug} from {start}")


def _passes_question(
    qid: str,
    category: str,
    area: Area,
    satellites: list[str],
    start: datetime,
    hours: float,
    text: str,
    answer_type: AnswerType,
) -> Question:
    start, passes = _clean_window(area, satellites, start, hours)
    end = start + timedelta(hours=hours)
    question = text.format(area=area.words(), start=_words(start), end=_words(end))
    return Question(
        id=qid,
        category=category,
        question=question,
        answer_type=answer_type,
        expected=derive(category, passes),
        expected_tools=["next_passes"],
        oracle=OracleCall(
            tool="next_passes",
            arguments={
                "zone": area.polygon(),
                "satellites": satellites,
                "horizon_days": hours / 24,
                "start": _iso(start),
            },
        ),
    )


def build_questions() -> list[Question]:
    questions: list[Question] = []
    for i, area in enumerate(AREAS):
        base = REFERENCE_TIME + timedelta(hours=(7 * i) % 24)
        satellite = SATELLITE_CYCLE[i % len(SATELLITE_CYCLE)]
        other = SATELLITE_CYCLE[(i + 2) % len(SATELLITE_CYCLE)]
        questions += [
            _passes_question(
                f"first-pass-{area.slug}",
                "first_pass",
                area,
                ["sentinel-1", "sentinel-2"],
                base,
                72,
                "Which Sentinel-1 or Sentinel-2 satellite will be the first to have {area} "
                "in its swath between {start} and {end}, and when does that pass start? "
                + PASS_FORMAT,
                "pass",
            ),
            _passes_question(
                f"count-s2-{area.slug}",
                "count_sentinel_2",
                area,
                ["sentinel-2"],
                base + timedelta(hours=5),
                96,
                "How many Sentinel-2 passes will cover {area} between {start} and {end}? "
                "Finish with the line ANSWER: <number>.",
                "integer",
            ),
            _passes_question(
                f"count-s1-{area.slug}",
                "count_sentinel_1",
                area,
                ["sentinel-1"],
                base + timedelta(hours=11),
                96,
                "How many Sentinel-1 radar passes will cover {area} between {start} and "
                "{end}? Finish with the line ANSWER: <number>.",
                "integer",
            ),
            _passes_question(
                f"next-{satellite.lower()}-{area.slug}",
                "next_pass_of_satellite",
                area,
                [satellite],
                base + timedelta(hours=3),
                120,
                f"When does the next pass of {satellite} over "
                + "{area} start, searching from {start} to {end}? Finish with the line "
                'ANSWER: "YYYY-MM-DDTHH:MM:SSZ", or ANSWER: null if there is none.',
                "time",
            ),
            _passes_question(
                f"s1-direction-{area.slug}",
                "first_sentinel_1_direction",
                area,
                ["sentinel-1"],
                base + timedelta(hours=17),
                96,
                "Is the first Sentinel-1 pass over {area} between {start} and {end} on an "
                'ascending or a descending orbit? Finish with the line ANSWER: "ascending" '
                'or ANSWER: "descending", or ANSWER: null if there is no pass.',
                "enum",
            ),
            _passes_question(
                f"covered-{other.lower()}-{area.slug}",
                "covered",
                area,
                [other],
                base + timedelta(hours=8),
                72,
                f"Will {other} have "
                + "{area} in its swath at any time between {start} and {end}? Finish with "
                "the line ANSWER: true or ANSWER: false.",
                "boolean",
            ),
            _passes_question(
                f"satellites-over-{area.slug}",
                "satellites_over",
                area,
                ["sentinel-1", "sentinel-2"],
                base + timedelta(hours=26),
                36,
                "Which Sentinel-1 and Sentinel-2 satellites will pass over {area} between "
                "{start} and {end}? Finish with the line ANSWER: followed by a JSON list "
                'of satellite names such as ["SENTINEL-1C", "SENTINEL-2B"], or [] if none.',
                "satellites",
            ),
        ]
        if i % 2 == 0:
            questions.append(
                _passes_question(
                    f"last-pass-{area.slug}",
                    "last_pass",
                    area,
                    ["sentinel-1", "sentinel-2"],
                    base + timedelta(hours=2),
                    48,
                    "Of all the Sentinel-1 and Sentinel-2 passes over {area} between "
                    "{start} and {end}, which is the last one, and when does it start? "
                    + PASS_FORMAT,
                    "pass",
                )
            )
    questions += _cannot_answer_questions()
    return questions


def _cannot_answer_questions() -> list[Question]:
    start = _iso(REFERENCE_TIME)
    suffix = (
        " If Marsad cannot answer, finish with the line ANSWER: "
        f'"{CANNOT_ANSWER}"; otherwise give the satellite and start time as '
        'ANSWER: {"satellite": "...", "start": "..."}.'
    )
    box = AREAS[0].polygon()
    cases = [
        (
            "landsat-7",
            "When will Landsat-7 next pass over the Strait of Hormuz (longitude 55.5 to "
            "57.5, latitude 25.5 to 27) after 13 December 2026 at 00:00 UTC?",
            {"zone": box, "satellites": ["landsat-7"], "horizon_days": 3, "start": start},
        ),
        (
            "worldview",
            "When will WorldView-3 next image the Gulf of Oman (longitude 57.5 to 60, "
            "latitude 23.5 to 25.5) after 13 December 2026 at 00:00 UTC?",
            {
                "zone": AREAS[1].polygon(),
                "satellites": ["worldview-3"],
                "horizon_days": 3,
                "start": start,
            },
        ),
        (
            "latitude-out-of-range",
            "When is the next Sentinel-2 pass over the box from longitude 10 to 11 and "
            "latitude 95 to 96, after 13 December 2026 at 00:00 UTC?",
            {
                "zone": {
                    "type": "Polygon",
                    "coordinates": [[[10, 95], [11, 95], [11, 96], [10, 96], [10, 95]]],
                },
                "satellites": ["sentinel-2"],
                "horizon_days": 3,
                "start": start,
            },
        ),
        (
            "unknown-zone-name",
            "When is the next Sentinel-2 pass over the maritime zone named 'Atlantis "
            "Exclusive Economic Zone', after 13 December 2026 at 00:00 UTC?",
            {
                "zone": "Atlantis Exclusive Economic Zone",
                "satellites": ["sentinel-2"],
                "horizon_days": 3,
                "start": start,
            },
        ),
        (
            "sentinel-3",
            "When will Sentinel-3A next pass over the Dover Strait (longitude 1 to 2, "
            "latitude 50.8 to 51.3) after 13 December 2026 at 00:00 UTC?",
            {
                "zone": AREAS[4].polygon(),
                "satellites": ["sentinel-3a"],
                "horizon_days": 3,
                "start": start,
            },
        ),
        (
            "sentinel-1b",
            "When will Sentinel-1B next pass over the Strait of Gibraltar (longitude -6.2 "
            "to -5.2, latitude 35.7 to 36.2) after 13 December 2026 at 00:00 UTC?",
            {
                "zone": AREAS[3].polygon(),
                "satellites": ["sentinel-1b"],
                "horizon_days": 3,
                "start": start,
            },
        ),
        (
            "sentinel-6",
            "When will Sentinel-6 Michael Freilich next pass over the Taiwan Strait "
            "(longitude 119 to 120.5, latitude 23.5 to 25) after 13 December 2026 at "
            "00:00 UTC?",
            {
                "zone": AREAS[8].polygon(),
                "satellites": ["sentinel-6a"],
                "horizon_days": 3,
                "start": start,
            },
        ),
        (
            "degenerate-zone",
            "When is the next Sentinel-2 pass over the zone whose corners are all at "
            "longitude 56, latitude 26 (a single point given as a polygon), after "
            "13 December 2026 at 00:00 UTC?",
            {
                "zone": {
                    "type": "Polygon",
                    "coordinates": [[[56, 26], [56, 26], [56, 26], [56, 26]]],
                },
                "satellites": ["sentinel-2"],
                "horizon_days": 3,
                "start": start,
            },
        ),
    ]
    other_tools = [
        (
            "images-not-in-environment",
            "Which Sentinel-2 images were acquired over the Strait of Hormuz (longitude "
            "55.5 to 57.5, latitude 25.5 to 27) between 1 and 3 December 2026? Give the "
            "first one.",
            OracleCall(
                tool="available_images",
                arguments={
                    "zone": box,
                    "start": "2026-12-01T00:00:00Z",
                    "end": "2026-12-03T00:00:00Z",
                    "collections": ["sentinel-2"],
                },
            ),
        ),
        (
            "depth-not-in-environment",
            "What is the water depth at longitude 56.5, latitude 26.2 in the Strait of "
            "Hormuz? Give it in metres.",
            OracleCall(tool="depth_at", arguments={"longitude": 56.5, "latitude": 26.2}),
        ),
    ]
    other_suffix = (
        " If Marsad cannot answer, finish with the line ANSWER: "
        f'"{CANNOT_ANSWER}"; otherwise finish with ANSWER: followed by your answer.'
    )
    return [
        Question(
            id=f"cannot-answer-{slug}",
            category="cannot_answer",
            question=text + other_suffix,
            answer_type="cannot_answer",
            expected=CANNOT_ANSWER,
            expected_tools=[],
            oracle=oracle,
        )
        for slug, text, oracle in other_tools
    ] + [
        Question(
            id=f"cannot-answer-{slug}",
            category="cannot_answer",
            question=text + suffix,
            answer_type="cannot_answer",
            expected=CANNOT_ANSWER,
            expected_tools=[],
            oracle=OracleCall(tool="next_passes", arguments=arguments),
        )
        for slug, text, arguments in cases
    ]
