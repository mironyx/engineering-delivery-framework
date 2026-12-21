"""Read the FCS fidelity ledger comment on a PR head in one line.

FCS assesses a ready pull request and posts one PR comment carrying the fidelity
ledger: the claims in the recorded intent that were not fully realised, and the
"Unrequested behaviour" (reverse) section — what the code does that no claim asks
for. The comment is edited in place each time a new head commit is assessed, so it
must be matched to the current head commit or a stale ledger can be read.

Usage:
  py bin/fidelity-ledger.py --pr <number> [--wait <minutes>]

--wait polls every 30 s while the ledger is not ready for the head, so callers
never hand-roll a sleep loop. Keep it under the caller's command timeout (9 min
fits a 10 min cap).

First output line is the verdict; the comment body follows when it is ready.

Exit codes:
  0  ready    ledger assessed against the head commit; reverse ledger finished
  3  pending  a comment for an earlier commit, or the reverse ledger is still
              running ("Still running. This comment is edited...")
  4  none     no fidelity ledger comment on the PR yet — --wait keeps polling
  5  unknown  gh query failed — not retried by --wait
"""

import argparse
import json
import pathlib
import re
import subprocess
import sys
import time

REVERSE_PENDING = "Still running. This comment is edited when it finishes."
SHA_RE = re.compile(r"`([0-9a-f]{7,40})`")


def read_marker(root: pathlib.Path) -> str:
    """`fidelity-comment-marker` from kb/conventions.md (blank = gate off)."""
    path = root / "kb" / "conventions.md"
    if not path.is_file():
        return ""
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and cells[0] == "fidelity-comment-marker":
            value = re.sub(r"<!--.*?-->", "", cells[1]).replace("`", "").strip()
            return value
    return ""


def classify(head_sha: str, marker: str, comments: list[str]) -> tuple[int, list[str]]:
    """Return (exit code, output lines). Pure — all gh data is passed in."""
    if not marker:
        return 0, ["ledger: off — fidelity-comment-marker is not set in kb/conventions.md"]

    body = next((c for c in comments if marker in c), None)
    if body is None:
        return 4, ["ledger: none — no fidelity ledger comment on the PR"]

    status_text = "\n".join(body.splitlines()[:6])
    sha = SHA_RE.search(status_text)
    if sha and not (head_sha.startswith(sha.group(1)) or sha.group(1).startswith(head_sha)):
        return 3, [f"ledger: pending — comment was assessed against {sha.group(1)[:8]}, "
                   f"head is {head_sha[:8]}"]
    # A status line with no commit id (no_code_change, no_intent, extraction_timed_out)
    # carries no verdicts to triage, so it is accepted as ready for the current head.

    if REVERSE_PENDING in body:
        # The forward ledger is complete; only the reverse section is still running.
        # Print what exists so the forward rows can be triaged now.
        return 3, [f"ledger: pending — reverse ledger still running for head {head_sha[:8]}",
                   "", body]

    short = head_sha[:8]
    return 0, [f"ledger: ready — head {short}", "", body]


def _repo_root() -> pathlib.Path:
    out = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True
    ).stdout.strip()
    return pathlib.Path(out)


def check_once(pr: str) -> tuple[int, list[str]]:
    try:
        root = _repo_root()
        marker = read_marker(root)
        if not marker:
            return 0, ["ledger: off — fidelity-comment-marker is not set in kb/conventions.md"]
        out = subprocess.run(
            ["gh", "pr", "view", pr, "--json", "headRefOid,comments"],
            capture_output=True, text=True, check=True,
        ).stdout
        data = json.loads(out)
        head = data["headRefOid"]
        comments = [c.get("body") or "" for c in data.get("comments") or []]
    except (subprocess.CalledProcessError, FileNotFoundError, json.JSONDecodeError, KeyError) as e:
        return 5, [f"ledger: unknown — gh query failed ({type(e).__name__})"]
    return classify(head, marker, comments)


def retryable(code: int) -> bool:
    """Verdicts that mean 'not ready yet' — a missing or stale ledger is worth polling for;
    a failed gh query (5) is not."""
    return code in (3, 4)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pr", required=True)
    parser.add_argument("--wait", type=int, metavar="MINUTES", default=0,
                        help="poll every 30 s while not ready, for up to MINUTES (keep under the caller's command timeout)")
    args = parser.parse_args()

    deadline = time.monotonic() + args.wait * 60
    code, lines = check_once(args.pr)
    while retryable(code) and time.monotonic() + 30 < deadline:
        time.sleep(30)
        code, lines = check_once(args.pr)
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
