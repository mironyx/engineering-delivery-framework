"""bin/check-spec-checklist.py — the spec-traceability gate run before the first commit.

Contract:
- Every `## Spec checklist` row must carry a `Done at` cell in one of four forms:
  `<path>:<line>`, `reuse: <helper>`, `deviation: <reason>`, `dropped: <reason>`.
- An empty or unrecognised cell is "untraced" -> one `spec: N untraced — ...` line, exit 1.
- A row sourced from an acceptance criterion marked `dropped:` is refused separately:
  dropping an AC is a contract change, not a session-log bullet.
- No session log, or no `## Spec checklist` section -> `missing: spec checklist`, exit 1.
- Nothing flagged -> `spec: ok — <N> items traced`, exit 0.
"""

from __future__ import annotations

import importlib.util
import pathlib
import subprocess
import sys

import pytest

BIN_DIR = pathlib.Path(__file__).resolve().parent.parent / "plugins" / "edf" / "bin"
SCRIPT = BIN_DIR / "check-spec-checklist.py"
sys.path.insert(0, str(BIN_DIR))


def _load_module():
    spec = importlib.util.spec_from_file_location("check_spec_checklist", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


csc = _load_module()

HEADER = (
    "| Spec item | Source | Done at |\n"
    "|-----------|--------|----------|\n"
)


def _row(item: str, source: str, done_at: str) -> str:
    return f"| {item} | {source} | {done_at} |\n"


def _log(rows: list[tuple[str, str, str]] | None, tail: bool = True) -> str:
    """A session log shaped like the real ones: the checklist section, then later sections."""
    text = "# Session log — EDF-200\n\n## Approach rationale\n- **Pressure:** standard\n\n"
    if rows is not None:
        text += "## Spec checklist\n" + HEADER + "".join(_row(*r) for r in rows)
    if tail:
        text += "\n## Concerns & Deferred Items\n- none\n"
    return text


TRACED = [
    ("parse claims on write with the §4 schemas", "LLD §6", "src/comment.ts:42"),
    ("returns trigger, head, times, tokens", "AC 3", "deviation: IntentCommentState extended"),
    ("persist the run row", "LLD §6", "dropped: covered by #41"),
    ("list the epic's sub-issues", "LLD §6", "reuse: discoverChildIssues"),
]


def _run(log_path: pathlib.Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--session-log", str(log_path)],
        capture_output=True, text=True, encoding="utf-8", timeout=30, check=False,
    )


def _write(tmp_path: pathlib.Path, text: str) -> pathlib.Path:
    path = tmp_path / "2026-12-02-session-1-x-EDF-200.md"
    path.write_text(text, encoding="utf-8")
    return path


def _lines(result: subprocess.CompletedProcess[str]) -> list[str]:
    return [ln.strip() for ln in result.stdout.splitlines() if ln.strip()]


# ── classify ─────────────────────────────────────────────────────────────────


class TestClassify:
    @pytest.mark.parametrize("cell", [
        "src/comment.ts:42", "plugins/edf/bin/x.py:7", "deviation: extended the type",
        "dropped: covered by #41", "Deviation: capitals are fine",
        "reuse: discoverChildIssues", "Reuse: discoverChildIssues",
    ])
    def test_accepted_forms(self, cell):
        assert csc.classify(cell) is None

    def test_empty_cell_is_untraced(self):
        assert csc.classify("   ") == "empty"

    @pytest.mark.parametrize("cell", ["done", "yes", "src/comment.ts", "TODO"])
    def test_unrecognised_cell_names_itself(self, cell):
        assert csc.classify(cell) == f"unrecognised: {cell}"


class TestIsDroppedAc:
    @pytest.mark.parametrize("source", ["AC 3", "ac", "AC-12"])
    def test_ac_source_with_dropped_is_refused(self, source):
        assert csc.is_dropped_ac(csc.Row("item", source, "dropped: not now"))

    def test_lld_source_with_dropped_is_allowed(self):
        assert not csc.is_dropped_ac(csc.Row("item", "LLD §6", "dropped: not now"))

    def test_ac_source_with_deviation_is_allowed(self):
        assert not csc.is_dropped_ac(csc.Row("item", "AC 3", "deviation: built differently"))


# ── parse_checklist ──────────────────────────────────────────────────────────


class TestParseChecklist:
    def test_rows_in_file_order(self):
        rows = csc.parse_checklist(_log(TRACED))
        assert [r.item for r in rows] == [r[0] for r in TRACED]
        assert rows[0] == csc.Row(*TRACED[0])

    def test_header_and_separator_are_not_rows(self):
        rows = csc.parse_checklist(_log([TRACED[0]]))
        assert len(rows) == 1

    def test_stops_at_the_next_heading(self):
        rows = csc.parse_checklist(_log(TRACED))
        assert all(r.item != "none" for r in rows)

    def test_no_section_is_none(self):
        assert csc.parse_checklist(_log(None)) is None

    def test_section_with_only_a_header_is_empty_list(self):
        assert csc.parse_checklist(_log([])) == []


# ── findings / report ────────────────────────────────────────────────────────


class TestFindings:
    def test_traced_rows_produce_nothing(self):
        assert csc.findings(csc.parse_checklist(_log(TRACED))) == ([], [])

    def test_empty_cell_is_untraced_with_reason(self):
        untraced, _ = csc.findings(csc.parse_checklist(_log([("field name", "AC 3", "")])))
        assert untraced == [("field name", "empty")]

    def test_unrecognised_cell_is_untraced_with_its_value(self):
        untraced, _ = csc.findings(csc.parse_checklist(_log([("field name", "AC 3", "done")])))
        assert untraced == [("field name", "unrecognised: done")]

    def test_dropped_ac_is_reported_separately(self):
        untraced, dropped = csc.findings(
            csc.parse_checklist(_log([("field name", "AC 3", "dropped: not now")])))
        assert (untraced, dropped) == ([], ["field name"])


class TestReport:
    def test_ok_reports_the_traced_count(self, capsys):
        assert csc.report(3, [], []) == 0
        assert capsys.readouterr().out.strip() == "spec: ok — 3 items traced"

    def test_untraced_exits_1(self, capsys):
        assert csc.report(3, [("a", "empty"), ("b", "unrecognised: x")], []) == 1
        assert capsys.readouterr().out.strip() == "spec: 2 untraced — a (empty); b (unrecognised: x)"

    def test_dropped_ac_exits_1(self, capsys):
        assert csc.report(3, [], ["field name"]) == 1
        assert capsys.readouterr().out.strip() == "spec: AC item dropped — field name"


# ── CLI ──────────────────────────────────────────────────────────────────────


class TestCli:
    def test_fully_traced_log_exits_0(self, tmp_path):
        result = _run(_write(tmp_path, _log(TRACED)))
        assert result.returncode == 0, result.stderr
        assert _lines(result) == ["spec: ok — 4 items traced"]

    def test_untraced_row_exits_1(self, tmp_path):
        rows = TRACED + [("trigger, times, tokens", "AC 3", "")]
        result = _run(_write(tmp_path, _log(rows)))
        assert result.returncode == 1
        assert "spec: 1 untraced — trigger, times, tokens (empty)" in _lines(result)

    def test_dropped_ac_exits_1(self, tmp_path):
        result = _run(_write(tmp_path, _log([("head sha", "AC 3", "dropped: not now")])))
        assert result.returncode == 1
        assert "spec: AC item dropped — head sha" in _lines(result)

    def test_no_section_reports_missing(self, tmp_path):
        result = _run(_write(tmp_path, _log(None)))
        assert result.returncode == 1
        assert _lines(result) == ["missing: spec checklist"]

    def test_header_only_section_reports_missing(self, tmp_path):
        result = _run(_write(tmp_path, _log([])))
        assert result.returncode == 1
        assert _lines(result) == ["missing: spec checklist"]

    def test_nonexistent_session_log_path(self, tmp_path):
        result = _run(tmp_path / "nope.md")
        assert result.returncode == 1
        assert _lines(result) == ["missing: spec checklist"]


def test_main_accepts_argv(tmp_path, capsys):
    path = _write(tmp_path, _log(TRACED))
    assert csc.main(["--session-log", str(path)]) == 0
    assert capsys.readouterr().out.strip() == "spec: ok — 4 items traced"


class TestIssueLookup:
    """--issue finds the log via check-checkpoints.find_log: <docs-dir>/sessions/**/*-<ID>.md."""

    def _repo(self, tmp_path):
        repo = tmp_path / "proj"
        (repo / "docs" / "sessions" / "2026-12").mkdir(parents=True)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        (repo / ".env").write_text("EDF_FEATURE_PREFIX=MP\n", encoding="utf-8")
        return repo

    def _run_issue(self, repo, ref):
        return subprocess.run([sys.executable, str(SCRIPT), "--issue", ref],
                              capture_output=True, text=True, encoding="utf-8",
                              timeout=30, cwd=repo, check=False)

    def test_issue_resolves_to_its_session_log(self, tmp_path, monkeypatch):
        monkeypatch.delenv("EDF_DOCS_DIR", raising=False)
        monkeypatch.delenv("EDF_FEATURE_PREFIX", raising=False)
        repo = self._repo(tmp_path)
        sessions = repo / "docs" / "sessions" / "2026-12"
        (sessions / "2026-12-03-session-1-foo-MP-42.md").write_text(
            _log(TRACED), encoding="utf-8")
        # A different issue whose ID shares a prefix must not be picked.
        (sessions / "2026-12-03-session-1-bar-MP-421.md").write_text(
            _log([("blank", "AC 1", "")]), encoding="utf-8")
        result = self._run_issue(repo, "42")
        assert result.returncode == 0, result.stderr
        assert "spec: ok — 4 items traced" in result.stdout

    def test_no_session_log_for_issue(self, tmp_path, monkeypatch):
        monkeypatch.delenv("EDF_DOCS_DIR", raising=False)
        monkeypatch.delenv("EDF_FEATURE_PREFIX", raising=False)
        repo = self._repo(tmp_path)
        result = self._run_issue(repo, "7")
        assert result.returncode == 1
        assert "missing: spec checklist" in result.stdout
