"""Gate: every verb and field named in the issue and LLD has a recorded decision.

`/feature-core` Step 3e writes a `## Spec checklist` table into the session log before any
code is written, and Step 7 runs this gate before the first commit. The table carries one
row per verb and per field named in the issue's acceptance criteria and the LLD's contract
section, so that a sentence of specification cannot go untranscribed by oversight.

Usage:
  py bin/check-spec-checklist.py --issue <ref>
  py bin/check-spec-checklist.py --session-log <path>

The table is `| Spec item | Source | Done at |`. A `Done at` cell passes when it is one of:

  <path>:<line>          implemented as specified
  reuse: <helper>        implemented by the existing helper named — not new code
  deviation: <reason>    deliberately built differently — the reason names the
                         `## Design deviations` entry it belongs to
  dropped: <reason>      consciously not done — the reason names the Concerns & Deferred
                         Items bullet it belongs to

The gate judges that a decision exists, never that the decision matches the LLD: a
deliberate deviation is a filled cell, not a failure. `dropped:` is refused on a row whose
Source is an acceptance criterion — dropping an AC is a contract change, which Step 3b
routes to the user, not a session-log bullet.

Output (one line per finding):
  spec: ok — <N> items traced
  spec: <N> untraced — <item> (<empty | unrecognised: <cell>>); ...
  spec: AC item dropped — <item>
  missing: spec checklist

Exit 0 when nothing is flagged, 1 otherwise.
"""

from __future__ import annotations

import argparse
import importlib.util
import pathlib
import re
import sys
from typing import NamedTuple

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from _tracker_contract import TrackerError

_HEADING = "## Spec checklist"
_CELL_SEPARATOR = "|"
_LOCATION = re.compile(r"^\S+:\d+$")
_PREFIXED = ("deviation:", "dropped:", "reuse:")
_HEADER_CELL = "Spec item"


class Row(NamedTuple):
    item: str
    source: str
    done_at: str


# Justification: tested contract surface — the three accepted cell forms in isolation.
def classify(cell: str) -> str | None:
    """None for a recognised `Done at` cell; 'empty' or 'unrecognised: <cell>' otherwise."""
    cell = cell.strip()
    if not cell:
        return "empty"
    if _LOCATION.match(cell) or cell.lower().startswith(_PREFIXED):
        return None
    return f"unrecognised: {cell}"


# Justification: tested contract surface — dropping an AC is the one rule beyond "filled".
def is_dropped_ac(row: Row) -> bool:
    """True when a row sourced from an acceptance criterion is marked `dropped:`."""
    return row.source.lower().startswith("ac") and row.done_at.lower().startswith("dropped:")


# Justification: tested contract surface — a data row in isolation from the table scan.
def _is_data_row(cells: list[str]) -> bool:
    """A pipe-delimited line with a real first cell: not the header, separator or a short row."""
    return len(cells) >= 3 and cells[0] != _HEADER_CELL and bool(cells[0].strip("-: "))


# Justification: tested contract surface — the table parse, shared by every caller.
def parse_checklist(text: str) -> list[Row] | None:
    """The `## Spec checklist` table's data rows, in file order.

    None when the log has no such section; rows with fewer than three cells are skipped.
    """
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip().startswith(_HEADING)), None)
    if start is None:
        return None
    return [row for line in _section_lines(lines, start) if (row := _to_row(line))]


def _section_lines(lines: list[str], start: int):
    """Lines after `start` up to the next `## ` heading."""
    for line in lines[start + 1:]:
        if line.strip().startswith("## "):
            return
        yield line


def _to_row(line: str) -> Row | None:
    """The Row a table line carries, or None when it is not a data row."""
    stripped = line.strip()
    if not stripped.startswith(_CELL_SEPARATOR):
        return None
    cells = [c.strip() for c in stripped.strip(_CELL_SEPARATOR).split(_CELL_SEPARATOR)]
    return Row(cells[0], cells[1], cells[2]) if _is_data_row(cells) else None


# Justification: tested contract surface — the pass/fail split, independent of printing.
def findings(rows: list[Row]) -> tuple[list[tuple[str, str]], list[str]]:
    """(item, reason) for each untraced row, and each item sourced from an AC marked dropped."""
    untraced = [(row.item, why) for row in rows if (why := classify(row.done_at))]
    dropped = [row.item for row in rows if is_dropped_ac(row)]
    return untraced, dropped


# Justification: tested contract surface — the report and exit code, independent of the file.
def report(total: int, untraced: list[tuple[str, str]], dropped: list[str]) -> int:
    """Print one line per finding class and return the exit code."""
    for item in dropped:
        print(f"spec: AC item dropped — {item}")
    if untraced:
        detail = "; ".join(f"{item} ({why})" for item, why in untraced)
        print(f"spec: {len(untraced)} untraced — {detail}")
    if not dropped and not untraced:
        print(f"spec: ok — {total} items traced")
    return 1 if (dropped or untraced) else 0


# Justification: --issue lookup reuses check-checkpoints' find_log so both gates resolve
# the same session log (hyphenated module, loaded by path — same pattern it uses itself).
def _find_log(issue: str) -> pathlib.Path | None:
    spec = importlib.util.spec_from_file_location(
        "check_checkpoints", pathlib.Path(__file__).resolve().parent / "check-checkpoints.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.find_log(issue)


def _resolve_log(args: argparse.Namespace) -> pathlib.Path | None:
    if args.session_log:
        return pathlib.Path(args.session_log)
    try:
        return _find_log(args.issue)
    except TrackerError as e:
        print(f"Error: {e}", file=sys.stderr)
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--issue", help="Issue ref (number or Jira key)")
    source.add_argument("--session-log", help="Path to the session log .md file")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    log = _resolve_log(args)
    rows = parse_checklist(log.read_text(encoding="utf-8")) if log and log.is_file() else None
    if not rows:
        print("missing: spec checklist")
        return 1
    return report(len(rows), *findings(rows))


if __name__ == "__main__":
    sys.exit(main())
