"""eval/searching.py's counts and its table in the report, on a made-up log."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import report  # noqa: E402
import searching  # noqa: E402
from run import SEARCHING  # noqa: E402
from runlog import ROOT, Log  # noqa: E402


def row(variant, id, *ranks, ms=100, cost=0.0):
    return {"kind": "search", "variant": variant, "id": id, "doc": "x", "ranks": list(ranks), "ms": ms, "steps": [],
            "cost_usd": cost}


def made_up(tmp_path, name="search-x"):
    scooters = [row(v, f"scooter-{doc}", 4) for v in ("vector only", "+ fill") for doc in searching.SCOOTER_RULE]
    scooters[-1]["ranks"] = [None]  # etiqa, with fill
    return Log(tmp_path / f"{name}.jsonl", {"kind": "searching", "name": name, "commit": "c" * 40, "finished": "now"}, [
        row("vector only", "q1", 1), row("vector only", "q2", 3, None), row("vector only", "q3", 5),
        row("+ fill", "q1", 1), row("+ fill", "q2", 3, 5, ms=300, cost=0.003), row("+ fill", "q3", 6), *scooters])


def test_every_place_has_to_be_in_the_top():
    assert searching.found({"ranks": [1, 5]}) and searching.found({"ranks": [6]}, 6)
    assert not searching.found({"ranks": [1, 6]}) and not searching.found({"ranks": [1, None]})


def test_the_table_counts_dev_questions_and_keeps_the_scooter_apart(tmp_path):
    lines = report.searching_section([made_up(tmp_path)])
    first, second = [line for line in lines if line.startswith("| ") and "passage" in line or "nearest by vector" in line]
    assert "| 2 of 3 | 2 of 3 | – | – | 4, 4, 4 | 100 | 100 | 0.00 |" in first
    assert "| 2 of 3 | 3 of 3 | 1 (q2) | 1 (q3) | 4, not found, 4 | 100 | 300 | 1.00 |" in second


def test_a_trial_is_left_out(tmp_path):
    assert report.searching_section([made_up(tmp_path, "trial-search-x")]) == []


def test_every_variant_is_described_and_every_search_file_exists():
    assert report.SEARCHES.keys() == searching.VARIANTS.keys()
    assert all((ROOT / "app" / "processing" / name).exists() for name in SEARCHING)
