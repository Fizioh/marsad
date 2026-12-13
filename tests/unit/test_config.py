from marsad.config import DEMO_BBOX, data_dir


def test_demo_bbox_is_the_documented_area() -> None:
    assert DEMO_BBOX._asdict() == {"west": 54.0, "south": 22.0, "east": 60.0, "north": 27.0}


def test_bbox_contains_includes_edges() -> None:
    assert DEMO_BBOX.contains(56.3, 25.3)  # Gulf of Oman, off Fujairah
    assert DEMO_BBOX.contains(54.0, 22.0)
    assert not DEMO_BBOX.contains(53.9, 25.0)
    assert not DEMO_BBOX.contains(56.0, 27.1)


def test_data_dir_can_be_overridden(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("MARSAD_DATA_DIR", str(tmp_path))
    assert data_dir() == tmp_path
    monkeypatch.delenv("MARSAD_DATA_DIR")
    assert data_dir().parts[-2:] == ("data", "raw")
