"""eval/check_questions.py, on made-up pages: no PDF needed."""
import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "eval" / "check_questions.py"
spec = importlib.util.spec_from_file_location("check_questions", SCRIPT)
cq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cq)

PAGES = ["Cover", "14.\nMotorcycling;\nLimit $5,000 per person"]


def row(**changes):
    base = {"id": "q001", "split": "dev", "doc": "singtel", "type": "exclusion", "question": "Scooter crash?",
            "must_state": ["excluded"], "must_not_state": [], "gold": [{"page": 2, "terms": ["14. Motorcycling"]}],
            "refuse": False, "source": "own"}
    return {**base, **changes}


def check(r):
    return cq.check_row(r, cq.POLICIES, {"dev", "test"}, pages_of=lambda doc: PAGES)


def refusals():
    questions = [row(id=f"{s}{k}{i}", split=s, type="refuse", refuse=True, gold=[], must_state=[],
                     question=f"{s} {k} {i}") for s in ("dev", "test") for k, n in cq.PER_SPLIT.items() for i in range(n)]
    return questions


def test_term_found_across_a_line_break():
    assert check(row()) == []


@pytest.mark.parametrize("gold", [
    [{"page": 1, "terms": ["14. Motorcycling"]}],
    [{"page": 3, "terms": ["14. Motorcycling"]}],
    [{"page": 2, "terms": ["$5"]}],
    [{"page": 2, "terms": []}],
    [{"page": 2, "terms": ["14. Motorcycling"], "or": [{"page": 1, "terms": ["Motorcycling"]}]}],
    [],
])
def test_wrong_gold_is_an_error(gold):
    assert check(row(gold=gold))


def test_two_place_needs_two_entries():
    assert check(row(type="two-place"))


def test_refuse_row_has_no_gold():
    assert check(row(type="refuse", refuse=True))
    assert check(row(type="refuse", refuse=True, gold=[], must_state=[])) == []


def test_repeated_question_is_an_error():
    assert cq.duplicates([row(), row(id="q002", question="scooter  CRASH")])


def test_counts_name_what_is_missing_and_what_is_over():
    over, short = cq.count_errors([row(id=str(i)) for i in range(9)], [])
    assert over == ["dev exclusion: 9, wanted 8"]
    assert "tax guide: 15 to write" in short


def test_part_written_set_passes_but_does_not_freeze(tmp_path, monkeypatch):
    monkeypatch.setattr(cq, "check_row", lambda *a: [])
    (tmp_path / "questions.jsonl").write_text(json.dumps(row(checked=True)), encoding="utf-8")
    assert cq.main([], tmp_path) == 0
    assert cq.main(["--freeze"], tmp_path) == 1
    assert not (tmp_path / "FROZEN.sha256").exists()


def test_the_question_files_are_still_the_frozen_ones():
    frozen = (cq.EVAL / "FROZEN.sha256").read_text(encoding="utf-8")
    assert cq.digest([cq.EVAL / name for name in cq.FILES]) == frozen


def test_freeze_needs_every_row_checked_and_ignores_line_endings(tmp_path, monkeypatch):
    monkeypatch.setattr(cq, "check_row", lambda *a: [])
    questions = [{**r, "type": k} for r, k in zip(refusals(), 2 * [k for k, n in cq.PER_SPLIT.items() for _ in range(n)])]
    other = [row(id=f"t{i}", question=f"tax {i}") for i in range(cq.OTHER_COUNT)]

    def write(checked, newline):
        for name, rows in zip(cq.FILES, (questions, other)):
            lines = [json.dumps({**r, "checked": checked}) for r in rows]
            (tmp_path / name).write_bytes((newline.join(lines) + newline).encode())

    write(False, "\n")
    assert cq.main(["--freeze"], tmp_path) == 1
    write(True, "\r\n")
    assert cq.main(["--freeze"], tmp_path) == 0
    write(True, "\n")
    assert cq.main([], tmp_path) == 0
    write(False, "\n")
    assert cq.main([], tmp_path) == 1
