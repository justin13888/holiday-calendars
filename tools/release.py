#!/usr/bin/env python3
"""What a release holds and what it says. Standard library only; tools/publish.py and the release workflow use it.

  python3 -I tools/release.py notes TAG         the release's notes, as Markdown: every event that changed since the
                                                release before it
  python3 -I tools/release.py assets TAG DIR    its files: every calendar, every data file, and SHA256SUMS

Both read TAG's own files from git, never the working tree. Releases are tags `vYYYY.MM.DD`, with `.2`, `.3`... for
another on the same day.
"""
import datetime as dt, hashlib, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build, check  # noqa: E402

TAG = re.compile(r"v(\d{4})\.(\d{2})\.(\d{2})(?:\.(\d+))?")


def git(*args):
    return subprocess.run(["git", "-C", build.ROOT, *args], capture_output=True, check=True).stdout


def order(tag):
    return tuple(int(x or 1) for x in TAG.fullmatch(tag).groups())


def tags(rev="HEAD"):
    """Every release tag rev contains, the newest first."""
    names = git("tag", "--merged", rev, "--list", "v*").decode().split()
    return sorted(filter(TAG.fullmatch, names), key=order, reverse=True)


def files_at(rev, folder, suffix):
    """{file name: bytes} of a folder at rev."""
    names = git("ls-tree", "--name-only", f"{rev}:{folder}").decode().split()
    return {n: git("cat-file", "blob", f"{rev}:{folder}/{n}") for n in sorted(names) if n.endswith(suffix)}


def event_map(text):
    """{uid: (first day, last day, category, title)} of a calendar."""
    out = {}
    for e in check.events(text):
        title = re.sub(r"\\([,;\\])", r"\1", e["SUMMARY"])
        last = check.date(e["DTEND"]) - dt.timedelta(days=1)
        out[e["UID"]] = (check.date(e["DTSTART"]), last, e["CATEGORIES"].lower(), title)
    return out


def show(e):
    first, last, kind, title = e
    return f"{first}{f' to {last}' if last != first else ''} {title}" + (f" [{kind}]" if kind == "workday" else "")


def changes(old, new):
    """[(calendar, [line])]: what changed from one {name: text} of calendars to another, event by event. A whole
    added year is one line; anything removed or corrected is spelled out."""
    out = []
    for name in sorted(set(old) | set(new)):
        if name not in new:
            out.append((name, ["**calendar removed**"]))
            continue
        a, b = event_map(old.get(name, "")), event_map(new[name])
        years = {e[0].year for e in a.values()}
        lines, whole = [], {}
        for uid in sorted(set(a) | set(b), key=lambda u: b.get(u) or a[u]):
            if uid not in a:
                if b[uid][0].year in years:
                    lines.append(f"added: {show(b[uid])}")
                else:
                    whole[b[uid][0].year] = whole.get(b[uid][0].year, 0) + 1
            elif uid not in b:
                lines.append(f"**removed:** {show(a[uid])}")
            elif a[uid] != b[uid]:
                lines.append(f"**changed:** {show(a[uid])} → {show(b[uid])}")
        lines = [f"{y} added: {n} events" for y, n in sorted(whole.items())] + lines
        if not lines and old.get(name) != new[name]:
            lines = ["no event changed; only the file's own properties"]
        if lines:
            out.append((name, ([] if name in old else ["**new calendar**"]) + lines))
    return out


def calendars_at(rev):
    return {n: b.decode("utf-8") for n, b in files_at(rev, "calendars", ".ics").items()} if rev else {}


def markdown(changed):
    return "\n".join(f"**{name}**\n\n" + "\n".join(f"- {l}" for l in lines) + "\n" for name, lines in changed)


def coverage(texts):
    out = []
    for name, text in sorted(texts.items()):
        years = [e[0].year for e in event_map(text).values()]
        out.append(f"| `{name}` | {min(years)}-{max(years)} |")
    return "\n".join(["| Calendar | Years |", "| --- | --- |"] + out)


def notes(tag):
    earlier = [t for t in tags(tag) if order(t) < order(tag)]
    before = earlier[0] if earlier else None
    texts = calendars_at(tag)
    since = f"Changes since {before}" if before else "The first release"
    return f"""## {since}

{markdown(changes(calendars_at(before), texts)) or "No calendar changed."}
## Coverage

{coverage(texts)}

## Check it

The tag is signed by the owner; README, Verify it yourself, has the commands. `SHA256SUMS` lists every file here,
and each is byte for byte the one in the repository at this tag.
"""


def assets(tag, folder):
    os.makedirs(folder)
    files = {**files_at(tag, "calendars", ".ics"), **files_at(tag, "data", ".tsv")}
    sums = "".join(f"{hashlib.sha256(b).hexdigest()}  {n}\n" for n, b in sorted(files.items()))
    for name, body in {**files, "SHA256SUMS": sums.encode()}.items():
        with open(os.path.join(folder, name), "wb") as f:
            f.write(body)


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) not in (2, 3) or not TAG.fullmatch(args[1]):
        sys.exit(__doc__)
    if args[0] == "notes" and len(args) == 2:
        print(notes(args[1]))
    elif args[0] == "assets" and len(args) == 3:
        assets(args[1], args[2])
    else:
        sys.exit(__doc__)
