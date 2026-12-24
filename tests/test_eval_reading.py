"""eval/reading.py's ranks, on made-up passages."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import reading  # noqa: E402

TEXTS = ["Kayaks are for members.", "We do not cover juggling.", "Bring it back dry."]


def test_passages_are_ordered_by_how_near_they_are():
    assert reading.order_by_vector([1.0, 0.0], [[0.1, 0.9], [0.9, 0.1], [0.5, 0.5]]) == [1, 2, 0]


def test_the_rank_is_the_first_passage_with_every_term():
    gold = [{"terms": ["not cover", "juggling"]}, {"terms": ["paddle"]}]
    assert reading.ranks(gold, TEXTS, [2, 0, 1]) == [3, None]


def test_a_passage_the_keywords_never_matched_has_no_rank():
    assert reading.ranks([{"terms": ["juggling"]}], TEXTS, [0]) == [None]
