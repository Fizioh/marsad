"""The frozen environment the evaluation questions are asked in.

The questions are answered by the real Marsad MCP server, with its inputs frozen so
that the reference answers never change:

- orbital elements come from ``evals/elements.tle`` (real element sets of
  10 to 13 December 2026), never from CelesTrak;
- satellite status comes from the built-in catalogue (no SATCAT download);
- the image catalogue, the bathymetry and the maritime zones are not part of this
  version of the suite: their tools answer with an error.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from marsad.images.stac import CatalogueError
from marsad.orbits.celestrak import TLE, CelesTrakError, parse_tle
from marsad.orbits.satcat import SatcatRecord
from marsad.queries import passes_over

#: Directory of the suite's data, at the root of the repository.
EVALS_DIR = Path(__file__).resolve().parents[3] / "evals"
ELEMENTS_FILE = EVALS_DIR / "elements.tle"
QUESTIONS_FILE = EVALS_DIR / "questions.jsonl"

#: Every question is asked about this week, close to the epochs of the elements.
REFERENCE_TIME = datetime(2026, 12, 13, tzinfo=UTC)


@cache
def frozen_elements(path: Path = ELEMENTS_FILE) -> dict[int, TLE]:
    """The element sets of ``evals/elements.tle``, by NORAD id."""
    lines = [
        line for line in path.read_text().splitlines() if line.strip() and not line.startswith("#")
    ]
    elements = {}
    for i in range(0, len(lines), 3):
        tle = parse_tle("\n".join(lines[i : i + 3]))
        elements[tle.norad_id] = tle
    return elements


def frozen_tle_source(norad_id: int) -> TLE:
    try:
        return frozen_elements()[norad_id]
    except KeyError:
        raise CelesTrakError(
            f"no orbital elements for NORAD {norad_id} in the evaluation environment"
        ) from None


def no_satcat(norad_ids: Iterable[int]) -> Mapping[int, SatcatRecord]:
    """No SATCAT status: families follow the built-in mission end dates."""
    return {}


def no_catalogue(*_: Any, **__: Any) -> list[Any]:
    raise CatalogueError("the image catalogue is not part of the evaluation environment")


def frozen_passes(
    zone: dict[str, Any], satellites: list[str], start: datetime, hours: float
) -> list[dict[str, Any]]:
    """Passes over ``zone`` in the frozen environment, as the tool would return them."""
    passes = passes_over(
        zone, satellites, hours / 24, start, tle_source=frozen_tle_source, status_source=no_satcat
    )
    return [p.model_dump(mode="json") for p in passes]


def create_eval_server() -> MCPServer:
    """The Marsad MCP server, wired to the frozen inputs."""
    from marsad.server import create_server

    return create_server(
        tle_source=frozen_tle_source, status_source=no_satcat, image_source=no_catalogue
    )
