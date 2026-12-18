#!/usr/bin/env python3
"""Regenerate data/ from the official sources, through the importers in tools/sources/. Standard library only.

  python3 -I tools/update.py [--today YYYY-MM-DD] [--only REGION,...] [--summary FILE] [--json FILE]

For each data/<region>.tsv with an importer (tools/sources/<region>.py), the years from its first to two after
today's: each year the sources publish replaces that year's rows. The importers give a holiday the same id every
time, so a year that hasn't changed is written back byte for byte; a year the sources don't publish (yet, or any
more) is left as it is. A UID that goes away is retired in the data file with why. Then the calendars are rebuilt.

It prints, and writes to --summary as Markdown, what changed per region, the sources read, and what needs a person:
a source that couldn't be read or didn't hold (the importer says what), and a calendar whose coverage ends within
six months (tools/check.py) with its next year not published yet. --json writes the same for the workflow
(.github/workflows/update.yml), with one commit message per changed region. Exits 0 whatever the sources said;
the summary says it. Nothing here is committed: a person reads the pull request and signs (CONTRIBUTING.md).
"""
import datetime as dt, importlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "sources")]
import build, check  # noqa: E402
from common import NeedsHuman, fetch  # noqa: E402

AHEAD = 2  # years past today's that a region is extended to once its sources publish them (README, Review)


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv[1:] else default


def split(path):
    """(lines before the header row, the header, rows as tuples of strings) of a data file."""
    lines = open(path, encoding="utf-8").read().split("\n")
    at = next(i for i, l in enumerate(lines) if l.strip() and not l.startswith("#"))
    header = lines[at].split("\t")
    rows = [tuple(l.split("\t")) for l in lines[at + 1:] if l.strip()]
    return lines[:at], header, rows


def as_tuple(header, r):
    return tuple(r["start"].isoformat() if k == "start" else str(r[k]) for k in header)


def region(name, today, out):
    """Update data/<name>.tsv from its importer; returns its section of the report."""
    path = os.path.join(build.ROOT, "data", f"{name}.tsv")
    meta, parsed = build.read(path)
    prefix, header, rows = split(path)
    first, last = min(r["start"].year for r in parsed), today.year + AHEAD
    mod = importlib.import_module(name)
    sec = {"region": name, "years": [first, last], "sources": mod.SOURCES, "lines": [], "added": [], "changed": []}
    try:
        got = {y: rs for y, rs in mod.load(set(range(first, last + 1)), fetch).items() if first <= y <= last}
    except NeedsHuman as e:
        out["needs_human"].append(f"{name}: {e}")
        sec["lines"].append(f"not updated: {e}")
        return sec
    finally:
        sec["sources"] = mod.SOURCES + list(getattr(mod, "READ", []))
    cols = [c for c in header if c not in ("id", "start", "days", "kind")]
    by_year = {}
    for t in rows:
        by_year.setdefault(int(t[0][:4]), []).append(t)
    new_rows, retired = [], []
    for y in sorted(set(by_year) | set(got)):
        old = by_year.get(y, [])
        if y not in got:
            new_rows += old
            continue
        bad = [r["id"] for r in got[y] if sorted(k for k in r if k not in ("id", "start", "days", "kind")) != sorted(cols)]
        if bad:
            raise SystemExit(f"{name}: the importer's rows {bad} don't have the columns {cols}")
        new = [as_tuple(header, r) for r in got[y]]
        new_rows += new
        if sorted(old) == sorted(new):
            sec["lines"].append(f"{y}: unchanged ({len(new)} rows)")
            continue
        if not old:
            sec["lines"].append(f"{y}: added ({len(new)} rows)")
            sec["added"].append(y)
            sec.setdefault("tables", []).extend(new)
            continue
        sec["changed"].append(y)
        o, n = {t[0]: t for t in old}, {t[0]: t for t in new}
        for id in sorted(set(o) | set(n)):
            if o.get(id) != n.get(id):
                sec["lines"].append(f"{y}: `{id}` {'|'.join(o[id][1:]) if id in o else '(none)'} → "
                                    f"{'|'.join(n[id][1:]) if id in n else '(removed)'}")
            if id in o and (id not in n or n[id][1] != o[id][1]):
                start = dt.date.fromisoformat(o[id][1])
                why = (f"{id} on {start} {'moved to ' + n[id][1] if id in n else 'removed'} per {mod.SHORT} "
                       f"(tools/update.py, {today})")
                for cal in meta["calendars"]:
                    uid = build.uid(f"{name}-{cal['column'].lower()}", {"id": id, "start": start})
                    retired.append(f"# retired\t{uid}\t{why}")
    new_rows.sort(key=lambda t: (t[1], t[0]))
    if new_rows != rows:
        text = "\n".join(prefix + retired + ["\t".join(header)] + ["\t".join(t) for t in new_rows]) + "\n"
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        years = ", ".join(map(str, sec["added"] + sec["changed"]))
        kind = "fix" if sec["changed"] else "feat"
        verb = f"{years} from" if not sec["changed"] else f"{years} corrected per"
        out["commits"].append({"region": name, "message": f"{kind}({name}): {verb} {mod.SHORT}",
                               "paths": [f"data/{name}.tsv"] + [f"calendars/{name}-{c['column'].lower()}.ics"
                                                                 for c in meta["calendars"]]})
    end = dt.date(max(int(t[1][:4]) for t in new_rows), 12, 31)
    if (end - today).days < check.WARN_DAYS and end.year + 1 not in got:
        out["needs_human"].append(f"{name}: {end.year + 1} isn't published by {mod.SHORT} yet, and the calendars end "
                                  f"{end}: add it once it is (README, Review)")
    return sec


def markdown(out):
    md = [f"Holiday data from the official sources, {out['today']} (`tools/update.py`).", ""]
    if out["needs_human"]:
        md += ["**Needs a person:**", ""] + [f"- {n}" for n in out["needs_human"]] + [""]
    for sec in out["regions"]:
        md += [f"### {sec['region']}, {sec['years'][0]}-{sec['years'][1]}", ""]
        md += [f"- {l}" for l in sec["lines"]] + [""]
        if sec.get("tables"):
            md += ["Added rows:", "", "| " + " | ".join(sec["header"]) + " |", "|" + " --- |" * len(sec["header"])]
            md += ["| " + " | ".join(t) + " |" for t in sec["tables"]] + [""]
        md += ["Sources read:"] + [f"- [{label}]({url})" for label, url in sec["sources"]] + [""]
    return "\n".join(md)


def main():
    today = dt.date.fromisoformat(arg("--today", dt.date.today().isoformat()))
    only = set(filter(None, arg("--only", "").split(",")))
    out = {"today": today.isoformat(), "regions": [], "commits": [], "needs_human": []}
    for f in sorted(os.listdir(os.path.join(build.ROOT, "data"))):
        name = f[:-4]
        if not f.endswith(".tsv") or (only and name not in only):
            continue
        if not os.path.exists(os.path.join(HERE, "sources", f"{name}.py")):
            out["needs_human"].append(f"{name}: no importer in tools/sources/; review it by hand")
            continue
        sec = region(name, today, out)
        sec["header"] = split(os.path.join(build.ROOT, "data", f))[1]
        out["regions"].append(sec)
    for name, text in build.outputs().items():
        p = os.path.join(build.ROOT, "calendars", name)
        if not os.path.exists(p) or open(p, encoding="utf-8", newline="").read() != text:
            with open(p, "w", encoding="utf-8", newline="") as fh:
                fh.write(text)
    out["changed"] = bool(out["commits"])
    out["summary"] = markdown(out)
    print(out["summary"])
    if arg("--summary"):
        open(arg("--summary"), "w", encoding="utf-8").write(out["summary"])
    if arg("--json"):
        open(arg("--json"), "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
