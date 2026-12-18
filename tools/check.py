#!/usr/bin/env python3
"""Check data/ and calendars/. Standard library only; the pre-commit hook and CI run it, and so can you:

  python3 -I tools/check.py [--base REV] [--today YYYY-MM-DD]
      REV defaults to HEAD, the commit the removed-UID check compares with ('' for none); --today sets the date
      the coverage warning counts from (default: today).

Fails on:
- a calendar that differs from what data/ gives (run tools/build.py), or one data/ doesn't give;
- a line over 75 octets or not ending CRLF; an event without UID, DTSTART, DTEND or SUMMARY;
- a UID that isn't the UUIDv5 tools/build.py derives (lowercase, version 5, RFC 9562 variant), or one used twice;
- a row whose id isn't `<year>-<slug>`, an id used twice, an end not after its start;
- an observed day on a weekend, or more than four days from its holiday (the row its id names, less
  `-observed`), which must fall on a weekend; a make-up working day (workday) on a weekday;
- a UID REV had that's gone, unless data/ retires it (`# retired<TAB><UID><TAB><why>`), and a retired UID that
  is still made.

Warns, without failing, when a calendar's coverage ends within WARN_DAYS of today: it covers up to 31 December
of the last year any of its events starts in, and the next year should be added before then (README, Review).
"""
import datetime as dt, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402

UID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-5[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
ID = re.compile(r"(\d{4})-[a-z0-9]+(?:-[a-z0-9]+)*")
errors = []
# About six months: Hong Kong gazettes its next year around May and China in November, so a calendar ending on
# 31 December is warned about from early July, when Hong Kong's next year is due.
WARN_DAYS = 183


def date(v):
    return dt.date(int(v[:4]), int(v[4:6]), int(v[6:8]))


def events(text):
    unfolded = re.sub(r"\r\n[ \t]", "", text)
    for block in re.findall(r"BEGIN:VEVENT\r\n(.*?)END:VEVENT", unfolded, re.S):
        props = {}
        for line in block.split("\r\n"):
            if line:
                head, _, value = line.partition(":")
                props[head.split(";")[0]] = value
        yield props


def git(*args):
    return subprocess.run(["git", "-C", build.ROOT, *args], capture_output=True, text=True, check=True).stdout


def uids_at(rev):
    """Every UID in calendars/ at rev; none when rev is empty or doesn't exist (a first commit)."""
    if not rev:
        return set()
    try:
        names = git("ls-tree", "--name-only", f"{rev}:calendars").split()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return set()
    out = set()
    for name in names:
        text = git("cat-file", "blob", f"{rev}:calendars/{name}")
        out |= {e["UID"] for e in events(text.replace("\r\n", "\n").replace("\n", "\r\n")) if "UID" in e}
    return out


def check_data():
    """Rows: ids, spans, observed and make-up days. Returns every retired UID."""
    retired = {}
    for name in sorted(os.listdir(os.path.join(build.ROOT, "data"))):
        if not name.endswith(".tsv"):
            continue
        meta, rows = build.read(os.path.join(build.ROOT, "data", name))
        retired.update(meta["retired"])
        by_id = {}
        for r in rows:
            m = ID.fullmatch(r["id"])
            if not m or abs(int(m[1]) - r["start"].year) > 1:
                errors.append(f"{name}: id {r['id']!r} isn't <year>-<slug> for a day in {r['start']}")
            if r["id"] in by_id:
                errors.append(f"{name}: id {r['id']} used twice")
            by_id[r["id"]] = r
            if r["days"] < 1:
                errors.append(f"{name}: {r['id']} ends before it starts")
        for r in rows:
            start = r["start"]
            if r["kind"] == "observed":
                holiday = by_id.get(r["id"].removesuffix("-observed"))
                if start.weekday() >= 5:
                    errors.append(f"{name}: {r['id']} observed on a weekend")
                if holiday is None or holiday["start"].weekday() < 5 or abs((start - holiday["start"]).days) > 4:
                    errors.append(f"{name}: {r['id']} has no weekend holiday within four days")
            if r["kind"] == "workday" and start.weekday() < 5:
                errors.append(f"{name}: {r['id']} make-up working day on a weekday")
    for u in retired:
        if not UID.fullmatch(u):
            errors.append(f"retired {u!r} isn't a UID")
    return retired


def coverage():
    """{calendar file: the last day it covers}: 31 December of the last year any of its events starts in."""
    out = {}
    for name in sorted(os.listdir(os.path.join(build.ROOT, "data"))):
        if not name.endswith(".tsv"):
            continue
        meta, rows = build.read(os.path.join(build.ROOT, "data", name))
        if not rows:
            continue
        end = dt.date(max(r["start"].year for r in rows), 12, 31)
        for cal in meta["calendars"]:
            out[f"{meta['region'].lower()}-{cal['column'].lower()}.ics"] = end
    return out


def ending(today):
    """[(calendar, last day)] for each calendar whose coverage ends within WARN_DAYS of today."""
    return [(name, end) for name, end in sorted(coverage().items()) if (end - today).days < WARN_DAYS]


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv[1:] else default


def main():
    base = arg("--base", "HEAD")
    today = dt.date.fromisoformat(arg("--today", dt.date.today().isoformat()))
    retired = check_data()
    built = build.outputs()
    on_disk = sorted(n for n in os.listdir(os.path.join(build.ROOT, "calendars")) if n.endswith(".ics"))
    if on_disk != sorted(built):
        errors.append(f"calendars/ has {on_disk}, data/ gives {sorted(built)}")
    seen = {}
    for name in on_disk:
        text = open(os.path.join(build.ROOT, "calendars", name), encoding="utf-8", newline="").read()
        if text != built.get(name):
            errors.append(f"{name}: differs from data/ (run tools/build.py)")
        for n, line in enumerate(text.split("\r\n")[:-1], 1):
            if "\n" in line or len(line.encode()) > 75:
                errors.append(f"{name}:{n}: not CRLF or over 75 octets")
        count = 0
        for e in events(text):
            missing = [k for k in ("UID", "DTSTART", "DTEND", "SUMMARY") if not e.get(k)]
            if missing:
                errors.append(f"{name}: event {e.get('UID')} lacks {missing}")
                continue
            uid, start, end = e["UID"], date(e["DTSTART"]), date(e["DTEND"])
            if not UID.fullmatch(uid):
                errors.append(f"{name}: UID {uid} isn't a lowercase UUIDv5")
            if uid in seen:
                errors.append(f"{name}: UID {uid} also in {seen[uid]}")
            if uid in retired:
                errors.append(f"{name}: UID {uid} is retired in data/ but still made")
            if end <= start:
                errors.append(f"{name}: {uid} ends before it starts")
            seen[uid] = name
            count += 1
        print(f"{name}: {count} events")
    for uid in sorted(uids_at(base) - set(seen) - set(retired)):
        errors.append(f"UID {uid} was in {base} and is gone: if that's meant, add `# retired<TAB>{uid}<TAB><why>` "
                      "to its data/ file and say why in the review log")
    for name, end in ending(today):
        text = (f"{name} covers up to {end}, {(end - today).days} days from {today}: add {end.year + 1} once its "
                "source publishes it (README, Review)")
        # GitHub Actions shows a line in this form as a warning on the run.
        print(f"::warning title=coverage::{text}" if os.environ.get("GITHUB_ACTIONS") == "true" else f"warning: {text}",
              file=sys.stderr)
    for e in errors:
        print("error:", e, file=sys.stderr)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
