#!/usr/bin/env python3
"""Update root STATE.md snapshot fields (UTC). Location: scripts/update_state.py.

Usage:
  python scripts/update_state.py --task "mono iteration" --next "re-run real_benchmark"
  python scripts/update_state.py --note "benchmark running" --progress "- [ ] mono rebench"
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "STATE.md"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def git_head() -> str:
    try:
        return (
            subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, stderr=subprocess.DEVNULL
            )
            .decode()
            .strip()
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def git_branch() -> str:
    try:
        return (
            subprocess.check_output(
                ["git", "branch", "--show-current"], cwd=ROOT, stderr=subprocess.DEVNULL
            )
            .decode()
            .strip()
            or "unknown"
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def replace_table_field(text: str, field: str, value: str) -> str:
    lines = text.splitlines(keepends=True)
    out = []
    for line in lines:
        if line.startswith(f"| {field} |"):
            out.append(f"| {field} | {value} |\n")
        else:
            out.append(line)
    return "".join(out)


def append_sync_log(text: str, note: str) -> str:
    stamp = utc_now()
    row = f"| {stamp} | {note} |\n"
    marker = "## Push / sync log"
    if marker not in text:
        return text.rstrip() + f"\n\n{marker}\n\n| UTC | Event |\n|---|---|\n{row}"
    # Insert after header row of the sync table
    parts = text.split(marker, 1)
    head, tail = parts[0], parts[1]
    lines = tail.splitlines(keepends=True)
    # find first data row after |---|---|
    inserted = False
    new_tail = []
    for i, line in enumerate(lines):
        new_tail.append(line)
        if not inserted and line.startswith("|---"):
            new_tail.append(row)
            inserted = True
    if not inserted:
        new_tail.append("\n| UTC | Event |\n|---|---|\n" + row)
    return head + marker + "".join(new_tail)


def main() -> int:
    p = argparse.ArgumentParser(description="Patch STATE.md snapshot (UTC).")
    p.add_argument("--task", help="Replace ## Current task body (single paragraph).")
    p.add_argument("--next", help="Replace ## Next step body (single paragraph).")
    p.add_argument("--note", help="Append to Push / sync log.")
    p.add_argument("--progress", help="Replace ## Progress section body.")
    p.add_argument("--errors", help="Replace ## Errors section body.")
    p.add_argument("--blockers", help="Replace ## Blockers section body.")
    args = p.parse_args()

    if not STATE.exists():
        print(f"missing {STATE}", file=sys.stderr)
        return 1

    text = STATE.read_text(encoding="utf-8")
    now = utc_now()
    text = replace_table_field(text, "Updated (UTC)", now)
    text = replace_table_field(text, "Branch", f"`{git_branch()}`")
    text = replace_table_field(text, "HEAD", f"`{git_head()}`")

    def set_section(title: str, body: str) -> None:
        nonlocal text
        needle = f"## {title}\n"
        if needle not in text:
            text = text.rstrip() + f"\n\n{needle}\n{body.rstrip()}\n"
            return
        before, rest = text.split(needle, 1)
        # next ## starts next section
        idx = rest.find("\n## ")
        if idx == -1:
            text = before + needle + "\n" + body.rstrip() + "\n"
        else:
            text = before + needle + "\n" + body.rstrip() + "\n" + rest[idx + 1 :]

    if args.task:
        set_section("Current task", args.task)
    if args.next:
        set_section("Next step", args.next)
    if args.progress:
        set_section("Progress", args.progress)
    if args.errors:
        set_section("Errors", args.errors)
    if args.blockers:
        set_section("Blockers", args.blockers)
    if args.note:
        text = append_sync_log(text, args.note)
    else:
        text = append_sync_log(text, "STATE.md snapshot refreshed")

    STATE.write_text(text, encoding="utf-8")
    print(f"updated {STATE} @ {now}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
