"""Tests for bin/fidelity-ledger.py — the FCS fidelity ledger verdict is read by script.

FCS edits its fidelity ledger comment in place on every assessed head commit, so a
read that does not check which commit the comment was assessed against can triage a
stale ledger. The script classifies the comment as ready / pending / none / off.
"""

import importlib.util
import pathlib

BIN_DIR = pathlib.Path(__file__).resolve().parent.parent / "plugins" / "edf" / "bin"

MARKER = "fcs-fidelity-ledger"
HEAD = "abcdef1234567890abcdef1234567890abcdef12"


def _mod():
    spec = importlib.util.spec_from_file_location("fidelity_ledger", BIN_DIR / "fidelity-ledger.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _comment(status_line, extra=""):
    return (
        f"<!-- {MARKER} -->\n"
        "### Fidelity ledger — 10 realised of 12 claims\n\n"
        f"{status_line}\n\n"
        f"{extra}"
    )


def test_off_when_marker_not_configured():
    code, lines = _mod().classify(HEAD, "", [])
    assert code == 0
    assert lines[0].startswith("ledger: off")


def test_none_when_no_comment():
    code, lines = _mod().classify(HEAD, MARKER, ["a normal review comment"])
    assert code == 4
    assert lines[0].startswith("ledger: none")


def test_pending_when_comment_is_for_an_earlier_commit():
    other = "1111111111111111111111111111111111111111"
    body = _comment(f"Assessed against `{other}`. Diagnostic only — does not block merge.")
    code, lines = _mod().classify(HEAD, MARKER, [body])
    assert code == 3
    assert lines[0].startswith("ledger: pending")
    assert "11111111" in lines[0]


def test_ready_when_assessed_against_head():
    body = _comment(f"Assessed against `{HEAD}`. Diagnostic only — does not block merge.",
                    "✅ **10 realised**\n\n**Unrequested behaviour (0)**\n\nEvery behaviour found matches a claim.")
    code, lines = _mod().classify(HEAD, MARKER, [body])
    assert code == 0
    assert lines[0].startswith("ledger: ready")
    assert "Unrequested behaviour (0)" in "\n".join(lines)


def test_ready_matches_short_sha_in_comment():
    body = _comment("Assessed against `abcdef12`. Diagnostic only.")
    code, _ = _mod().classify(HEAD, MARKER, [body])
    assert code == 0


def test_pending_when_reverse_ledger_still_running():
    body = _comment(f"Assessed against `{HEAD}`. Diagnostic only.",
                    "**Unrequested behaviour**\nStill running. This comment is edited when it finishes.")
    code, lines = _mod().classify(HEAD, MARKER, [body])
    assert code == 3
    assert "reverse ledger still running" in lines[0]
    # the forward ledger is already usable and is printed with the pending verdict
    assert "Unrequested behaviour" in "\n".join(lines)


def test_ready_when_status_line_carries_no_sha():
    # statuses like no_code_change / no_intent / extraction_timed_out carry no commit id
    body = _comment("No code changed in this assessment — documentation only.")
    code, lines = _mod().classify(HEAD, MARKER, [body])
    assert code == 0
    assert lines[0].startswith("ledger: ready")


def test_retryable_only_polls_pending_and_none():
    mod = _mod()
    assert mod.retryable(3) and mod.retryable(4)
    assert not mod.retryable(0) and not mod.retryable(5)


def test_read_marker_strips_backticks_and_html_comment(tmp_path):
    kb = tmp_path / "kb"
    kb.mkdir()
    (kb / "conventions.md").write_text(
        "| Concept | Pattern |\n|---|---|\n"
        "| fidelity-comment-marker | `fcs-fidelity-ledger` |\n",
        encoding="utf-8",
    )
    assert _mod().read_marker(tmp_path) == MARKER


def test_read_marker_blank_when_only_placeholder(tmp_path):
    kb = tmp_path / "kb"
    kb.mkdir()
    (kb / "conventions.md").write_text(
        "| Concept | Pattern |\n|---|---|\n"
        "| fidelity-comment-marker | <!-- e.g. `fcs-fidelity-ledger` --> |\n",
        encoding="utf-8",
    )
    assert _mod().read_marker(tmp_path) == ""
