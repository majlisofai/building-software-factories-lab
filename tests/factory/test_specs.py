from forge import specs


def test_feat_101_passes_lint(repo):
    assert specs.lint(repo, "FEAT-101").errors == []


def test_todo_is_flagged(repo, tmp_path):
    (tmp_path / "specs").mkdir()
    text = (repo / "specs" / "FEAT-101.md").read_text()
    text = text.replace("## Constraints\n", "## Constraints\n\n- TODO\n")
    (tmp_path / "specs" / "FEAT-101.md").write_text(text)
    errors = specs.lint(tmp_path, "FEAT-101").errors
    assert len(errors) == 1 and "unresolved TODO" in errors[0]


def test_lint_rules(tmp_path):
    (tmp_path / "specs").mkdir()
    (tmp_path / "specs" / "FEAT-900.md").write_text(
        "# FEAT-900: Thing\n\nStatus: ready\n\n## Intent\n\nDo it.\n\n"
        "## Acceptance criteria\n\n- Given a, when b, then c.\n- Given 1 MB, when 2, then 3.\n\n"
        "## Constraints\n\n## Out of scope\n\n- x\n\n## Tasks\n\n- FEAT-901-T1: wrong spec\n"
    )
    errors = "\n".join(specs.lint(tmp_path, "FEAT-900").errors)
    assert "at least 3" in errors
    assert "criterion 1 has no concrete number" in errors
    assert "Constraints" in errors
    assert "FEAT-901-T1 does not belong" in errors


def test_plan_writes_task_skeletons(tmp_path):
    (tmp_path / "specs").mkdir()
    (tmp_path / "specs" / "FEAT-900.md").write_text(
        "# FEAT-900: Thing\n\n## Tasks\n\n"
        "- FEAT-900-T1: Build a. Files: rating/a.py, tests/unit/test_a.py\n"
        "- FEAT-900-T2: Build b. Files: rating/b.py\n"
    )
    written = specs.plan(tmp_path, "FEAT-900")
    assert sorted(p.name for p, ok in written if ok) == ["FEAT-900-T1.md", "FEAT-900-T2.md"]
    text = (tmp_path / "tasks" / "FEAT-900-T1.md").read_text()
    assert text.startswith("# FEAT-900-T1: Build a\n")
    assert "Spec: FEAT-900" in text and "Files: rating/a.py, tests/unit/test_a.py" in text
    assert all(not ok for _, ok in specs.plan(tmp_path, "FEAT-900"))


def test_context_check(cfg):
    assert specs.context_check(cfg.root, cfg.forbidden_paths) == []
    assert specs.context_check(cfg.root, (*cfg.forbidden_paths, "secret/**"))


def test_context_check_missing_section(tmp_path):
    (tmp_path / "AGENTS.md").write_text("# x\n\n## Commands\n\nmake test\n")
    errors = specs.context_check(tmp_path, ())
    assert len(errors) == 3
