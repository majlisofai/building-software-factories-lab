from pathlib import Path

from factory import lint

REC = Path(__file__).resolve().parents[2] / "recordings" / "NIM-1"


def test_recorded_artefacts_lint():
    assert lint.intent((REC / "intake/intent.md").read_text()) == []
    specs = (REC / "specs/specs.md").read_text()
    assert lint.specs(specs) == []
    assert lint.architecture((REC / "plan/architecture.md").read_text()) == []
    rids = lint.requirement_ids(specs)
    for story in ("1.1", "1.2", "2.1", "2.2", "3.1", "3.2"):
        assert lint.plan((REC / f"plan/plans/{story}.md").read_text(), story) == []
        assert lint.plan((REC / f"review/plans-1/{story}.md").read_text(), story) == []
    for name in ("review-1.md", "review-2.md", "review.md"):
        assert lint.review((REC / f"review/{name}").read_text(), rids) == []
    assert lint.verdict((REC / "review/review-1.md").read_text()) == "revise"
    assert lint.verdict((REC / "review/review.md").read_text()) == "approve"


def test_intent_problems():
    text = "# T\n\n## Problem\nTODO\n\n## Requirements\n- fast\n\n## Assumptions\n- untagged\n"
    problems = lint.intent(text)
    assert any("Users" in p for p in problems)
    assert any("at least 4 bullets" in p for p in problems)
    assert any("no concrete value" in p for p in problems)
    assert any("not tagged" in p for p in problems)
    assert any("placeholder 'TODO'" in p for p in problems)


def test_specs_problems():
    text = (REC / "specs/specs.md").read_text()
    broken = text.replace("- covers: R4", "- covers: R42").replace("(source: intent Requirements 2)", "")
    problems = lint.specs(broken)
    assert any("unknown requirement R42" in p for p in problems)
    assert any("R4 is covered by no story" in p for p in problems)
    assert any("R3 has no '(source" in p for p in problems)


def test_stories_and_build_order():
    items = lint.stories((REC / "specs/specs.md").read_text())
    assert [s.id for s in items] == ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2"]
    assert items[0].after == [] and items[0].test == "tests/acceptance/test_story_1_1.py"
    order = [s.id for s in lint.build_order(list(reversed(items)))]
    assert order.index("1.1") < order.index("1.2") < order.index("2.1") < order.index("3.1") < order.index("3.2")
    assert order.index("2.2") < order.index("3.2")


def test_plan_status_and_review_verdict():
    plan = (REC / "plan/plans/1.1.md").read_text()
    assert lint.plan(lint.set_status(plan, "blocked"), "1.1")[0].startswith("plan 1.1: status is 'blocked'")
    review = "# R\n\nVerdict: revise\n\n## Findings\n- [R2] (high) misses roaming\n- vague finding\n"
    assert lint.verdict(review) == "revise"
    assert lint.findings(review)[0].startswith("[R2]")
    assert any("not tied" in p for p in lint.review(review, ["R1", "R2"]))


SPECS = (REC / "specs/specs.md").read_text()


def test_specs_done_when_needs_a_value():
    broken = SPECS.replace("`python -m pytest tests/unit` passes and lint is clean on changed files",
                           "Unit tests pass and lint is clean.")
    assert any("done-when check" in p for p in lint.specs(broken))


def test_blocking_open_question_and_unknown_fail_the_lint():
    blocked = SPECS + "\n## Notes\n- Open question: what is a day for roaming? (blocks 2.1)\n- Assumption: UTC\n"
    problems = lint.specs(blocked)
    assert any("open question blocks story 2.1" in p for p in problems)
    base = lint.open_items(SPECS)  # the real specs carry two non-blocking open questions and three assumptions
    items = lint.open_items(blocked)
    assert items.assumptions == [*base.assumptions, "UTC"] and items.questions == base.questions
    unknown = SPECS.replace("- unknown: none\n", "- unknown: which plans exist?\n", 1)
    assert any("blocks story 1.1: which plans exist?" in p for p in lint.specs(unknown))
    open_only = SPECS + "\n## Notes\n- Open question: should alerts be resent?\n"
    assert lint.specs(open_only) == []
    assert lint.open_items(open_only).questions == [*base.questions, "should alerts be resent?"]


def test_evidence_scenarios():
    text = SPECS + ("\n## Evidence scenarios\n"
                    "- **E1** Subscriber at the roaming cap (R6) — path: `/subscribers/sub_1` — look for: 500 cents\n"
                    "- **E2** bad line\n"
                    "- **E3** Ghost (R99) — path: `/` — look for: nothing\n")
    found, errors = lint.scenarios(text)
    assert [s.id for s in found] == ["E1", "E3"] and found[0].requirements == ["R6"]
    problems = lint.specs(text)
    assert any("evidence scenario 2" in p for p in problems)
    assert any("E3 names unknown requirement R99" in p for p in problems)


def test_evidence_scenario_must_name_a_subscriber_in_the_sample_data():
    text = SPECS + ("\n## Evidence scenarios\n"
                    "- **E1** Roaming day at the cap (R1) — path: `/subscribers/sub_bf40ef395` — look for: 500 cents\n"
                    "- **E2** Index (R1) — path: `/` — look for: masked tokens\n")
    problems = lint.specs(text, subscribers={"sub_bf40ef3935"})
    assert [p for p in problems if "sample data" in p] == [
        "evidence scenario E1 names subscriber sub_bf40ef395, which is not in the sample data (seed 42)"]
    assert not any("sample data" in p for p in lint.specs(text.replace("sub_bf40ef395", "sub_bf40ef3935"),
                                                          subscribers={"sub_bf40ef3935"}))
    assert not any("sample data" in p for p in lint.specs(text))  # no data given: not checked


def test_earlier_real_specs_run_mistyped_a_subscriber(tmp_path):
    """An earlier real specs run (GLM-5.3) wrote `sub_bf40ef395` for the feed's `sub_bf40ef3935`."""
    from factory import stages

    text = (Path(__file__).parent / "data/specs-earlier-real-run.md").read_text()
    subs = stages.sample_subscribers(stages.sample_data(tmp_path))
    assert len(subs) == 500 and "sub_bf40ef3935" in subs
    assert lint.specs(text, subscribers=subs) == [
        "evidence scenario E4 names subscriber sub_bf40ef395, which is not in the sample data (seed 42)"]


def test_oneshot_plan_has_no_code_map():
    """The real plan job's story 2.2 came back on BMad's oneshot route: Intent, Implementation Notes,
    Verification, and no Code Map or Tasks & Acceptance."""
    oneshot = ("---\nstatus: ready-for-dev\nroute: oneshot\n---\n\n## Intent\nx\n\n## Implementation Notes\ny\n\n"
               "## Verification\nz\n")
    assert lint.plan(oneshot, "2.2") == []
    assert any("Code Map" in p for p in lint.plan(oneshot.replace("route: oneshot", "route: full"), "2.2"))
