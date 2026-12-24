"""eval/judge.py, sample.py, score.py and report.py, on made-up logs and a fake OpenAI."""
import json

import pytest

from tests.fake_openai import OUT_OF_CREDITS
from tests.test_eval_run import RUN_SETUP, ask, folder, lines, openai, question, script  # noqa: F401  (fixtures)

import judge
import report
import runlog
import sample
import sample_final
import score

JUDGE_SETUP = 'judge.cq.EVAL = folder; judge.score.HAND = folder / "hand_scores.csv"'


def verdict(stated=(True,), not_stated=(), refused=False, claims=(True,)):
    return judge.Verdict(must_state=[{"reason": "r", "stated": s} for s in stated],
                         must_not_state=[{"reason": "r", "stated": s} for s in not_stated],
                         refused_reason="r", refused=refused,
                         claims=[{"claim": "c", "reason": "r", "supported": s} for s in claims])


ANSWERABLE, REFUSE = {"refuse": False}, {"refuse": True}


@pytest.mark.parametrize("q,v,correct,grounded", [
    (ANSWERABLE, verdict(), True, True),
    (ANSWERABLE, verdict(stated=(True, False)), False, True),
    (ANSWERABLE, verdict(not_stated=(True,)), False, True),
    (ANSWERABLE, verdict(refused=True), False, True),
    (ANSWERABLE, verdict(claims=(True, False)), True, False),
    (REFUSE, verdict(stated=(), refused=True, claims=()), True, True),
    (REFUSE, verdict(stated=(), refused=False), False, True),
])
def test_the_two_marks(q, v, correct, grounded):
    got = judge.marks(q, v)
    assert (got["correct"], got["grounded"]) == (correct, grounded)


def judge_run(folder, openai, *extra, run="trial-a"):
    return script("judge", JUDGE_SETUP, folder, openai, "--run", run, *extra)


def reply(body):
    return verdict().model_dump_json()


def judge_lines(folder):
    return lines(folder, f"judge-trial-a.{judge.rubric_hash()}")


def test_judges_a_run_with_passages_from_the_database(folder, openai):
    assert ask(folder, openai).returncode == 0
    openai.verdict = reply
    done = judge_run(folder, openai)
    assert done.returncode == 0, done.stderr
    header, *rows = judge_lines(folder)
    assert header["finished"] and header["rubric"] == judge.rubric_hash()
    assert sorted(r["id"] for r in rows) == ["q001", "q002"] and all(r["correct"] and r["grounded"] for r in rows)
    # 1,000 in, of which 200 cached and 400 written to the cache at 1.25 times the price; 100 out
    assert rows[0]["cost_usd"] == pytest.approx((800 * 2 + 200 * 0.1 + 400 * 0.5 + 100 * 10) / 1e6)
    sent = openai.requests[-1][1]
    assert "14. Motorcycling" in sent["input"] and "temperature" not in sent and sent["text"]["format"]["strict"]
    assert "finished run" in judge_run(folder, openai).stderr


def test_the_judge_stops_without_credits_and_carries_on(folder, openai):
    assert ask(folder, openai, ids="q001").returncode == 0
    openai.fail = (429, OUT_OF_CREDITS)
    stopped = judge_run(folder, openai)
    assert stopped.returncode != 0 and "no credits left" in stopped.stderr and openai.count("/responses") == 1
    openai.fail, openai.verdict = None, reply
    assert judge_run(folder, openai).returncode == 0 and len(judge_lines(folder)) == 2


def test_a_reply_that_never_fits_is_paid_for_but_not_a_verdict(folder, openai):
    assert ask(folder, openai, ids="q001").returncode == 0
    openai.verdict = verdict(stated=()).model_dump_json()  # the row has one point
    assert judge_run(folder, openai).returncode != 0
    header, row = judge_lines(folder)
    assert row["kind"] == "failed" and row["tokens_in"] == 2000 and not header["finished"]


def test_a_reason_that_quotes_a_passage_is_left_out(openai):
    import openai as sdk

    from app import openai_client as prices

    passage = "we will not pay for any claim that comes from riding a horse in a race or a show"
    v = verdict()
    v.refused_reason = f"it says {passage}"
    openai.verdict = v.model_dump_json()
    row = judge.judge(sdk.OpenAI(base_url=openai.url, api_key="sk-test-fake"), prices, question("q001"), "No.", [], [passage])
    assert "horse" not in json.dumps(row) and row["refused_reason"].startswith("(left out")
    assert row["copied_words"] <= runlog.MAX_QUOTE_WORDS


QUOTE = "This policy does not cover any claims arising from 14. Motorcycling; 15. Manual work"  # the made-up PDF, 14 words


def test_a_long_quote_is_cut_from_the_log_and_the_judge_still_gets_it_all(folder, openai, monkeypatch):
    monkeypatch.setattr(runlog, "MAX_QUOTE_WORDS", 9)
    openai.answer, openai.verdict = f"No. {QUOTE} [1].", reply
    setup = "runlog.MAX_QUOTE_WORDS = 9; "
    assert script("run", setup + RUN_SETUP, folder, openai, "--name", "trial-a", "--split", "dev", "--ids", "q001").returncode == 0
    row = lines(folder)[-1]
    assert row["answer"] == "No. [14 words quoted from the document] [1]."
    assert row["copied_words"] <= 9 and row["quotes_cut"] == {"words": [14], "answer_sha": runlog.sha(openai.answer)}
    full = folder / "runs" / "full" / "trial-a.json"
    kept = full.read_text(encoding="utf-8")
    full.unlink()
    assert "full answer isn't in" in judge_run(folder, openai).stderr and not openai.count("/responses")
    full.write_text(kept, encoding="utf-8")
    assert judge_run(folder, openai).returncode == 0
    assert f"<answer>\n{openai.answer}\n</answer>" in openai.requests[-1][1]["input"]


def test_every_long_quote_goes_and_every_citation_stays():
    first, second = " ".join(f"a{i}" for i in range(20)), " ".join(f"b{i}" for i in range(15))
    answer = f"Yes: {first} [1, 2]. Also “{second[:20]}{second[20:]}” [3]\n\nSources:\nx.pdf"
    public, cut = runlog.cut_quotes(answer, [first.upper(), f"see {second} end"])
    assert runlog.cited(public) == [1, 2, 3] and "Sources:\nx.pdf" in public
    assert cut[0] == 20 and runlog.copied_words(public, [first, second]) <= runlog.MAX_QUOTE_WORDS
    assert runlog.cut_quotes("short [1].", [first]) == ("short [1].", [])


# Judged before a verdict counted its copied words. Checked against the passages on 24 Dec 2026: none over 14.
UNCOUNTED = {"judge-trial-baseline.a1f1dac0.jsonl", "judge-trial-now.a1f1dac0.jsonl"}


def test_no_log_in_runs_quotes_a_document_at_length():
    logs = sorted((runlog.ROOT / "runs").glob("*.jsonl"))
    assert logs
    for path in logs:
        for r in runlog.Log.read(path).rows:
            if r["kind"] in ("question", "verdict") and path.name not in UNCOUNTED:
                assert r["copied_words"] <= runlog.MAX_QUOTE_WORDS, f"{path.name}: {r['id']}"


def test_baseline_is_not_judged_before_the_authors_marks(folder, openai):
    (folder / "runs").mkdir()
    (folder / "runs" / "baseline-dev.jsonl").write_text(json.dumps({"kind": "run", "finished": "x"}) + "\n", encoding="utf-8")
    assert "author's marks come before" in judge_run(folder, openai, run="baseline-dev").stderr
    (folder / "hand_scores.csv").write_text("id,run,correct,grounded,note\nq001,baseline-dev,1,,\n", encoding="utf-8")
    assert "author's marks come before" in judge_run(folder, openai, run="baseline-dev").stderr
    assert not openai.requests


# made-up logs in a folder of their own

def row(id, *, found=(True,), refuse=False, type="exclusion", answer="No [1].", pages=None, ms=100):
    return {"kind": "question", "id": id, "doc": "singtel", "type": type, "refuse": refuse, "answer": answer, "ms": ms,
            "passages": [{"id": 1, "index": 0, "pages": pages, "sha": "x"}], "cost_usd": 0.004,
            "gold": [{"found": f, "rank": 1 if f else None} for f in found]}


@pytest.fixture
def results(tmp_path, monkeypatch):
    questions = [question("q001"), question("q002"), question("q003", type="refuse", refuse=True, gold=[], must_state=[])]
    (tmp_path / "questions.jsonl").write_text("".join(json.dumps(q) + "\n" for q in questions), encoding="utf-8")
    monkeypatch.setattr(runlog, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(score.cq, "EVAL", tmp_path)
    monkeypatch.setattr(score, "HAND", tmp_path / "hand_scores.csv")
    monkeypatch.setattr(score, "HAND_FINAL", tmp_path / "hand_scores_final.csv")
    monkeypatch.setattr(report, "RESULTS", tmp_path / "RESULTS.md")

    def add(name, started, rows, right, refused):
        header = {"kind": "run", "name": name, "split": "dev", "commit": "c" * 40, "code_hash": "h" * 64,
                  "models": ["gpt-4o"], "started": started, "finished": "x"}
        log = runlog.Log(tmp_path / "runs" / f"{name}.jsonl", header, rows)
        log.save()
        verdicts = [{"kind": "verdict", "id": r["id"], "correct": r["id"] in right, "grounded": True,
                     "refused": r["id"] in refused, "cost_usd": 0.01} for r in rows]
        runlog.Log(judge.judge_log(name), {"kind": "judge", "run_sha": runlog.file_sha(log.path), "finished": "x"}, verdicts).save()

    add("baseline-dev", "1", [row("q001"), row("q002", found=(False,)), row("q003", refuse=True, type="refuse", found=())],
        right={"q001"}, refused={"q002"})
    add("next-dev", "2", [row("q001", pages=[2, 2]), row("q002", pages=[1, 1]), row("q003", refuse=True, type="refuse", found=())],
        right={"q002", "q003"}, refused={"q003"})
    return tmp_path


def test_report_counts_fixed_broken_and_money(results):
    text = report.render()
    assert "| baseline-dev | 1 of 3 | 1 of 2 | 1 of 1 | 1 of 2 | 3 of 3 | 1 of 2 | – | – |" in text
    assert "| next-dev | 2 of 3 | 1 of 2 | 0 of 1 | 0 of 2 | 3 of 3 | 2 of 2 | – | 1 of 2 |" in text
    assert "| next-dev | baseline-dev | 2 (q002, q003) | 1 (q001) | 1 (q002) | 0 |" in text
    assert "not a refusal:** baseline-dev 0 of 2; next-dev 1 of 2 (q001)." in text
    assert "| **All runs** | **0.0840** of 5.00 |" in text


def test_correct_is_counted_for_each_document():
    rows = [{"id": "a", "doc": "x"}, {"id": "b", "doc": "x"}, {"id": "c", "doc": "y"}]
    verdicts = {"a": {"correct": True}, "b": {"correct": False}, "c": {"correct": True}}
    assert report.correct_by_document(rows, verdicts) == {"x": (1, 2), "y": (1, 1)}
    assert "| r | 1 of 2 | 1 of 1 |" in report.by_document([("r", report.correct_by_document(rows, verdicts))])


def test_verify_fails_on_a_changed_number(results):
    assert report.main([]) == 0 and report.main(["--verify"]) == 0
    page = results / "RESULTS.md"
    page.write_text(page.read_text(encoding="utf-8").replace("1 of 3", "2 of 3"), encoding="utf-8")
    assert report.main(["--verify"]) == 1


def test_a_trial_is_counted_as_money_only(results):
    runlog.Log(results / "runs" / "trial-x.jsonl", {"kind": "run", "name": "trial-x", "finished": "x"}, [row("q001")]).save()
    text = report.render()
    assert text.count("trial-x") == 1 and "**0.0880**" in text


def test_agreement_needs_both_marks(results):
    assert score.hand_agreement() is None
    score.HAND.write_text("id,run,correct,grounded,note\nq001,baseline-dev,1,1,\nq002,baseline-dev,0,0,\n", encoding="utf-8")
    assert score.hand_agreement() == {"n": 2, "both": 1, "correct": 2, "grounded": 1, "differ": ["q002"]}
    assert "**1 of 2**. It needs 18, so it fails" in report.render()
    assert "One version of the rubric was tried." in report.render()


def test_an_earlier_rubric_is_reported_too(results):
    score.HAND.write_text("id,run,correct,grounded,note\nq001,baseline-dev,1,1,\nq002,baseline-dev,0,0,\n", encoding="utf-8")
    old = runlog.Log(results / "runs" / "judge-baseline-dev.0ldrub1c.jsonl", {"kind": "judge", "started": "", "finished": None},
                     [{"kind": "verdict", "id": i, "correct": False, "grounded": False, "cost_usd": 0} for i in ("q001", "q002")])
    old.save()
    text = report.render()
    assert "2 versions of the rubric" in text and "| `0ldrub1c` | 1 of 2 | 1 of 2 | 1 of 2 | 1 (q001) |" in text
    assert "**1 of 2**" in text and text.index("0ldrub1c` | 1") < text.index(f"`{judge.rubric_hash()}` |")


def test_a_mark_that_is_not_0_or_1_is_an_error(results):
    score.HAND.write_text("id,run,correct,grounded,note\nq001,baseline-dev,yes,1,\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        score.hand_marks()


def answered(real):
    """Both splits in full; an answer is the fixed refusal unless real(row)."""
    rows = [{"id": f"{run}{kind}{i}", "run": run, "type": kind, "refuse": kind == "refuse"} for run in ("dev", "test")
            for kind, n in score.cq.PER_SPLIT.items() for i in range(n)]
    return [{**r, "answer": "Up to $500 [3]." if real(r) else sample.FIXED_REFUSAL} for r in rows]


def test_over_20_real_answers_are_drawn_evenly_over_types():
    rows = answered(lambda r: True)
    first = sample.pick(rows, 20)
    assert first == sample.pick(list(reversed(rows)), 20) and len({r["id"] for r in first}) == 20
    assert all(sum(r["type"] == kind for r in first) == 4 for kind in score.cq.PER_SPLIT)


@pytest.mark.parametrize("more", [(), ("devexclusion0", "devexclusion1", "testrefuse0", "testrefuse1")])
def test_every_real_answer_is_in_and_fixed_refusals_fill_up(more):
    rows = answered(lambda r: r["type"] == "table" or r["id"] in more)
    first = sample.pick(rows, 20)
    assert first == sample.pick(list(reversed(rows)), 20) and len({r["id"] for r in first}) == 20
    assert {r["id"] for r in rows if r["answer"] != sample.FIXED_REFUSAL} <= {r["id"] for r in first}
    assert {r["refuse"] for r in first if r["answer"] == sample.FIXED_REFUSAL} == {True, False}


def test_the_grading_page_holds_what_is_needed_and_no_hint():
    doc = {"title": "Singtel Trip Protect", "url": "https://example.com/p.pdf"}
    page = sample.card(1, row("q001"), question("q001"), doc, [(1, "14. Motorcycling")])
    assert all(part in page for part in ("scooter crash?", "excluded", "#page=2", "> No [1].", "> 14. Motorcycling"))
    assert not any(word in page.lower() for word in ("judge", "recall", "found", "rank", "refused"))


def test_spending_no_log_holds_is_an_estimate_and_in_the_total(results):
    (results / "runs" / "unlogged.csv").write_text("what,usd\nScratch checks,0.14\n", encoding="utf-8")
    text = report.render()
    assert "| Scratch checks | about 0.14, estimate |" in text
    assert "| **All runs and the estimates** | **0.2240** of 5.00 |" in text


def test_the_final_ten_are_two_of_each_type_and_leave_out_what_the_prompt_was_reworded_for():
    kinds = ("exclusion", "condition", "table", "two-place", "refuse")
    rows = [{"id": f"q{100 + i}", "run": "final-dev", "type": kinds[i % 5], "answer": "Excluded [3]."} for i in range(25)]
    never = [{"id": i, "run": "final-dev", "type": "table", "answer": "Excluded [3]."} for i in sample_final.REWORDED_FOR]
    bare = [{"id": "q200", "run": "final-dev", "type": "refuse", "answer": "It isn't mentioned."}]
    picked = sample_final.pick(rows + never + bare)
    assert picked == sample_final.pick(rows + never + bare)
    assert sorted(r["type"] for r in picked) == sorted(kinds * 2)
    assert {r["id"] for r in picked} <= {r["id"] for r in rows}


def test_the_flag_is_counted_beside_the_judge(results):
    from app.processing.search import REFUSAL

    assert report.REFUSED == REFUSAL
    rows = [row("q001"), row("q002"), row("q003", refuse=True, type="refuse", found=())]
    rows[1]["answer"] = f"{REFUSAL} It isn't listed [1]."
    log = runlog.Log(results / "runs" / "flag-dev.jsonl", {
        "kind": "run", "name": "flag-dev", "split": "dev", "commit": "c" * 40, "code_hash": "h" * 64, "models": ["m"],
        "started": "3", "finished": "x"}, rows)
    log.save()
    runlog.Log(judge.judge_log("flag-dev"), {"kind": "judge", "run_sha": runlog.file_sha(log.path), "finished": "x"}, [
        {"kind": "verdict", "id": r["id"], "correct": True, "grounded": True, "refused": r["id"] != "q001", "cost_usd": 0}
        for r in rows]).save()
    assert "| flag-dev | 0 of 1 | 1 of 1 | 1 of 3 |" in report.render()


def test_the_final_marks_are_reported_once_they_are_all_in(results):
    score.HAND_FINAL.write_text("id,run,correct,grounded,note\nq001,baseline-dev,,,\n", encoding="utf-8")
    assert "Ten more" not in report.render()
    score.HAND_FINAL.write_text("id,run,correct,grounded,note\nq001,baseline-dev,1,0,\n", encoding="utf-8")
    text = report.render()
    assert "match on **0 of 1**: correct on 1, grounded on 0" in text and "isn't a blind check" in text


def test_every_wrong_tax_answer_needs_a_cause(results):
    log = runlog.Log(results / "runs" / "x-tax.jsonl", {"kind": "run", "name": "x-tax"}, [])
    verdicts = {"t01": {"correct": False}, "t02": {"correct": True}}
    causes = results / "runs" / "causes.csv"
    causes.write_text("run,id,cause\nx-tax,t01,the table was cut\n", encoding="utf-8")
    assert "| x-tax | t01 | the table was cut |" in report.causes_section([(log, verdicts)])
    causes.write_text("run,id,cause\nx-tax,t02,no\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        report.causes_section([(log, verdicts)])
