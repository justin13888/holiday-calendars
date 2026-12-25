#!/usr/bin/env python3
"""Check commit messages against CONTRIBUTING.md. Standard library only; the commit-msg hook and CI run it.

  python3 -I tools/commit_msg.py FILE           one message (the commit-msg hook passes its file)
  python3 -I tools/commit_msg.py --range A..B   every commit in a range (CI); a merge commit fails: history is linear

A subject is `type(scope): subject`, at most 72 characters, with no trailing period; a body, if any, follows one
blank line. Scopes are a region (a data/<region>.tsv) or one of SCOPES.
"""
import os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TYPES = ("build", "chore", "ci", "docs", "feat", "fix", "refactor", "revert", "style", "test")
SCOPES = {"actions", "build", "check", "compare", "contributing", "hooks", "maintenance", "publish", "readme", "repo", "reviews",
          "site", "update"}
HEADER = re.compile(r"(?P<type>[a-z]+)\((?P<scope>[a-z0-9-]+)\)!?: (?P<subject>\S.*)")


def scopes():
    data = os.path.join(ROOT, "data")
    regions = {n[:-4] for n in os.listdir(data) if n.endswith(".tsv")} if os.path.isdir(data) else set()
    return SCOPES | regions


def problems(message):
    lines = [l for l in message.split("\n") if not l.startswith("#")]
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines or not lines[0].strip():
        return ["empty message"]
    header, out = lines[0], []
    m = HEADER.fullmatch(header)
    if not m:
        return [f"{header!r}: not `type(scope): subject`"]
    if m["type"] not in TYPES:
        out.append(f"type {m['type']!r}: one of {', '.join(TYPES)}")
    if m["scope"] not in scopes():
        out.append(f"scope {m['scope']!r}: a region ({', '.join(sorted(scopes() - SCOPES))}) or one of {', '.join(sorted(SCOPES))}")
    if len(header) > 72:
        out.append(f"subject line is {len(header)} characters; at most 72")
    if header.endswith("."):
        out.append("subject ends with a period")
    if re.match(r"(fixup|squash|amend)! ", m["subject"]):
        out.append("a fixup or squash commit: fold it into the commit it fixes")
    if len(lines) > 1 and lines[1].strip():
        out.append("no blank line between subject and body")
    return out


def git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True, check=True).stdout


def main():
    args = sys.argv[1:]
    if args[:1] == ["--range"] and len(args) == 2:
        bad = 0
        for sha in git("rev-list", "--reverse", args[1]).split():
            parents = git("rev-list", "--parents", "-n", "1", sha).split()[1:]
            found = problems(git("log", "-1", "--format=%B", sha))
            if len(parents) > 1:
                found.append("a merge commit: rebase instead (history is linear)")
            for p in found:
                print(f"{sha[:12]}: {p}", file=sys.stderr)
            bad += bool(found)
        sys.exit(1 if bad else 0)
    if len(args) != 1:
        sys.exit(__doc__)
    found = problems(open(args[0], encoding="utf-8").read())
    for p in found:
        print(f"commit-msg: {p}", file=sys.stderr)
    if found:
        print("commit-msg: see CONTRIBUTING.md, Commits", file=sys.stderr)
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
