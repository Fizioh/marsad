"""Concordance report between predicted passes and catalogue images."""

from datetime import UTC, datetime, timedelta

from marsad.acquisitions import concordance
from marsad.images import Image
from marsad.validation.concordance import render_markdown, summary, totals

from .conftest import DEMO_ZONE, T0
from .test_next_passes import _all_operational


def test_passes_and_images_are_checked_both_ways(tle_source, monkeypatch):
    start, end = T0, T0 + timedelta(days=10)

    def search(bbox, begin, stop, collections, *, limit, max_cloud_cover):
        return images

    probe = concordance(
        DEMO_ZONE,
        start,
        end,
        ["sentinel-2"],
        now=end + timedelta(days=5),
        tle_source=tle_source,
        status_source=_all_operational,
        image_source=lambda *a, **k: [],
    )
    first = probe.passes[0].passage
    images = [
        # Taken during the first pass: explains it.
        Image(
            id="MATCH",
            collection="sentinel-2-l2a",
            satellite=first.satellite,
            acquired=first.start + timedelta(seconds=10),
        ),
        # Same satellite, far from any pass: a missed prediction.
        Image(
            id="ORPHAN",
            collection="sentinel-2-l2a",
            satellite=first.satellite,
            acquired=first.start + timedelta(hours=12),
        ),
        # Before the period (the search reaches back for Sentinel-2 datatakes): ignored.
        Image(
            id="BEFORE",
            collection="sentinel-2-l2a",
            satellite=first.satellite,
            acquired=start - timedelta(minutes=30),
        ),
    ]
    result = concordance(
        DEMO_ZONE,
        start,
        end,
        ["sentinel-2"],
        now=end + timedelta(days=5),
        tle_source=tle_source,
        status_source=_all_operational,
        image_source=search,
    )
    assert result.passes[0].image_ids == ["MATCH"]
    assert result.unexplained_image_ids == ["ORPHAN"]
    checked, found = totals(result)
    assert found == 1 and checked == len(result.passes)

    report = render_markdown(result)
    assert f"**1 of {checked} predicted passes" in report
    assert "1 of 3 catalogue images are not accounted for" in report
    assert f"Images not accounted for: {first.satellite} 1." in report
    names = [row[0] for row in summary(result)]
    assert names == sorted(names)


def test_main_writes_the_report(tmp_path, monkeypatch):
    from marsad.validation import concordance as module

    seen = {}

    def fake(zone, start, end, satellites):
        seen.update(start=start, end=end, satellites=satellites)
        return module.Concordance(
            zone="x",
            start=start,
            end=end,
            checked_at=datetime(2026, 12, 13, tzinfo=UTC),
            passes=[],
            images=[],
            unexplained_image_ids=[],
        )

    monkeypatch.setattr(module, "concordance", fake)
    out = tmp_path / "report.md"
    assert module.main(["--days", "7", "--output", str(out)]) == 0
    assert "demonstration area" in out.read_text()
    assert seen["end"] - seen["start"] == timedelta(days=7)
