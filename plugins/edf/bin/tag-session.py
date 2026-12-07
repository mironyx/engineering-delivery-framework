"""Tag the current Claude Code session with a feature or task ID.

Usage:
  py bin/tag-session.py <issue-number> [--cont]
  py bin/tag-session.py --skill <skill-name> [--cont]

The first form is for issue-driven work (feature/feature-team/feature-end):
tag is "<PREFIX>-<issue>", e.g. EDF-87.

The second form is for skills with no GitHub issue (requirements, architect,
kickoff, discovery, retro, etc.): tag is "<SKILL-TAG>-<short-id>", e.g.
REQ-a3f1p, where the short id is a base36-encoded timestamp.

What it does:
  1. Derives the Claude project key from git root (works on Windows and WSL)
  2. Finds the newest session JSONL and writes a custom-title entry
  3. Appends a session->feature mapping to the Prometheus textfile
  4. Records the task start timestamp (skipped if already present)

The --cont flag appends " (cont)" to the session title.
"""

import argparse
import datetime
import json
import os
import pathlib
import sys
import time

import _edf_env
import _feature_id
from _tracker_contract import TrackerError


def derive_project_key(root: pathlib.Path) -> str:
    """Convert a git root path to a Claude project key.

    Windows: C:\\projects\\my-project -> c--projects-my-project
    WSL:     /home/user/projects/my-project -> -home-user-projects-my-project
    """
    path_str = str(root).lower()
    # On Windows, "c:\projects\foo" must become "c--projects-foo".
    # The drive-letter "c:\" maps to "c--", so replace ":\\" first.
    path_str = path_str.replace(":\\", "--")
    return path_str.replace("\\", "-").replace("/", "-").replace(":", "")


# Shortened tags for skills with no GitHub issue to key off. Unlisted skills
# fall back to an uppercased, hyphen-stripped truncation in derive_skill_tag.
SKILL_TAGS = {
    "discovery": "DISC",
    "requirements": "REQ",
    "kickoff": "KICK",
    "architect": "ARCH",
    "retro": "RETRO",
    "backlog": "BKLG",
    "baseline": "BASE",
    "bug": "BUG",
    "drift-scan": "DRIFT",
    "refactor-architect": "RFARCH",
    "frontend-architect": "FEARCH",
    "setup": "SETUP",
    "create-plan": "PLAN",
}


def derive_skill_tag(skill_name: str) -> str:
    """Shorten a skill name to a session-title tag."""
    return SKILL_TAGS.get(skill_name, skill_name.replace("-", "").upper()[:8])


def short_task_id() -> str:
    """Base36-encode the current epoch second, keeping the last 5 chars.

    No shared counter file needed: two invocations would have to start in the
    same second to collide, which doesn't happen for sequential skill runs.
    """
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    n = int(time.time())
    out = ""
    while n:
        n, r = divmod(n, 36)
        out = digits[r] + out
    return (out or "0")[-5:]


def write_custom_title(jsonl_path: pathlib.Path, session_id: str, title: str) -> None:
    with open(jsonl_path, "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "type": "custom-title",
            "sessionId": session_id,
            "customTitle": title,
        }) + "\n")


def update_prom_file(prom_file: pathlib.Path, session_id: str, feature_id: str) -> None:
    existing = prom_file.read_text(encoding="utf-8") if prom_file.exists() else ""
    new_line = f'claude_session_feature{{session_id="{session_id}",feature_id="{feature_id}"}} 1\n'

    if new_line in existing:
        return

    # A session_id maps to exactly one feature at a time. Drop any prior mapping
    # for this session_id before appending — otherwise a retagged session (e.g.
    # /drift-scan then /retro in one session) ends up with two feature_id rows,
    # breaking the session_id join in the Grafana dashboard (many-to-many).
    session_prefix = f'claude_session_feature{{session_id="{session_id}",'

    # The overwrite is deliberate, but replacing a mapping to a *different*
    # feature is usually the symptom of a wrong session_id upstream (e.g. a
    # teammate resolving to the lead's session). Make it loud instead of silent.
    prior = next(
        (line for line in existing.splitlines() if line.startswith(session_prefix)),
        None,
    )
    if prior is not None:
        old_feature = prior.split('feature_id="', 1)[1].split('"', 1)[0]
        if old_feature != feature_id:
            print(
                f"[tag-session] session {session_id} is already tagged {old_feature}; "
                f"replacing with {feature_id}",
                file=sys.stderr,
            )

    data_lines = [
        line for line in existing.splitlines(keepends=True)
        if line.startswith("claude_session_feature{") and not line.startswith(session_prefix)
    ]
    data_lines = [line if line.endswith("\n") else line + "\n" for line in data_lines]

    header = (
        "# HELP claude_session_feature Maps Claude Code session ID to feature ID\n"
        "# TYPE claude_session_feature gauge\n"
    )
    content = header + "".join(data_lines) + new_line

    prom_file.write_text(content, encoding="utf-8", newline="\n")


def record_feature_start(timing_file: pathlib.Path, feature_id: str) -> None:
    timing = json.loads(timing_file.read_text(encoding="utf-8")) if timing_file.exists() else {}
    if feature_id in timing:
        return
    timing[feature_id] = {
        "start_iso": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    timing_file.write_text(json.dumps(timing, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("issue", nargs="?", help="Issue number (e.g. 55). Omit when using --skill.")
    parser.add_argument("--skill", help="Skill name for non-issue tasks (e.g. requirements, architect)")
    parser.add_argument("--cont", action="store_true", help="Continuation session — appends (cont) to title")
    args = parser.parse_args()

    if bool(args.issue) == bool(args.skill):
        parser.error("provide exactly one of: issue number, or --skill <name>")

    root = _feature_id.main_checkout_root()
    project_key = derive_project_key(root)

    if args.skill:
        feature_id = f"{derive_skill_tag(args.skill)}-{short_task_id()}"
    else:
        try:
            feature_id = _feature_id.resolve_feature_id(args.issue, root)
        except TrackerError as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)

    claude_dir = pathlib.Path.home() / ".claude" / "projects" / project_key
    session_id = os.environ.get("CLAUDE_CODE_SESSION_ID")

    # Never guess the session. The env var is the only reliable source of the
    # caller's own session id; the old /proc + newest-JSONL fallback picked the
    # wrong file when several sessions share a project dir (e.g. after a resume),
    # silently overwriting another session's tag.
    if not session_id:
        print(
            "[tag-session] CLAUDE_CODE_SESSION_ID is not set — refusing to guess a session. "
            "Run from within a Claude Code session and retry.",
            file=sys.stderr,
        )
        sys.exit(1)

    jsonl_path = claude_dir / f"{session_id}.jsonl"
    if not jsonl_path.exists():
        print(
            f"[tag-session] No session JSONL found for {session_id} — refusing to tag.",
            file=sys.stderr,
        )
        sys.exit(1)

    title = f"{feature_id} (cont)" if args.cont else feature_id

    # 1. Tag session in JSONL
    write_custom_title(jsonl_path, session_id, title)

    # 2. Update Prometheus textfile
    textfile_dir = _edf_env.prom_dir(root)
    textfile_dir.mkdir(parents=True, exist_ok=True)
    update_prom_file(textfile_dir / "session_feature.prom", session_id, feature_id)

    # 3. Record feature start timestamp
    record_feature_start(textfile_dir / "feature_timing.json", feature_id)

    print(f"Session tagged: {title}")
    print(f"Prom file: {textfile_dir / 'session_feature.prom'}")


if __name__ == "__main__":
    main()
