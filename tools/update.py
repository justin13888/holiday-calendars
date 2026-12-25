#!/usr/bin/env python3
"""Regenerate data/ from the official sources, through the importers in tools/sources/. Standard library only.

  python3 -I tools/update.py [--check] [--only REGION,...] [--today YYYY-MM-DD] [--summary FILE] [--json FILE]
                             [--on-github]

All or nothing: every region is read and checked in memory first, and data/ and calendars/ are written only when
none failed. With --check nothing is written. --on-github, for the monthly check only, passes over a source known to
refuse GitHub's machines (REFUSES_GITHUB in its importer) when it can't be fetched, and says so.

  exit 0  done: updated, or nothing to change (with --check: nothing to change)
  exit 2  --check only: the sources differ from data/
  exit 1  something failed: every failure is listed, and no file was touched

For each data/<region>.tsv, its importer (tools/sources/<region>.py) is asked for this year up to AHEAD years on,
and each year the source publishes replaces that year's rows. Holidays keep their ids, so an unchanged year is
written back byte for byte. Past years are never rewritten; a new data file starts at START. A UID that goes away
is retired in the data file with why.

These are failures, never skipped quietly:
- a source that can't be fetched, or doesn't read as its importer expects (whatever the importer raises);
- a source that no longer lists this year or a later one that data/ has;
- a year with over MAX_DROP fewer holidays than data/ had for it, or than the year before;
- next year still missing once the importer's DUE date has passed (before it, only a note);
- rows tools/check.py refuses.

Nothing here is committed: tools/publish.py runs this, shows the change to a person, and commits, signs and tags.
"""
import concurrent.futures, datetime as dt, importlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "sources")]
import build, check  # noqa: E402
from common import FetchError, NeedsHuman, fetch  # noqa: E402

START = 2026  # the first year of every calendar; no year is ever removed (MAINTENANCE.md)
AHEAD = 4     # years past today's that a calendar extends to, where its source publishes them
MAX_DROP = 2  # China merges two holidays some years; losing more than that is a broken source


def arg(name, default=None):
    if name not in sys.argv[1:]:
        return default
    i = sys.argv.index(name) + 1
    if i >= len(sys.argv):
        sys.exit(f"{name} needs a value")
    return sys.argv[i]


def split(path):
    """(lines before the header row, the header, rows as tuples of strings) of a data file."""
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    at = next(i for i, l in enumerate(lines) if l.strip() and not l.startswith("#"))
    header = lines[at].split("\t")
    rows = [tuple(l.split("\t")) for l in lines[at + 1:] if l.strip()]
    return lines[:at], header, rows


def as_tuple(header, r):
    return tuple(r["start"].isoformat() if k == "start" else str(r[k]) for k in header)


def holidays(rows, header):
    return sum(t[header.index("kind")] == "holiday" for t in rows)


def region(name, today):
    """What data/<name>.tsv should become, writing nothing: its section of the report, with the new `text` when it
    changes. Raises whatever its importer does, and NeedsHuman when the result doesn't hold."""
    path = os.path.join(build.ROOT, "data", f"{name}.tsv")
    meta, _ = build.read(path)
    prefix, header, rows = split(path)
    by_year = {}
    for t in rows:
        by_year.setdefault(int(t[0][:4]), []).append(t)
    first, last = today.year if rows else START, today.year + AHEAD
    mod = importlib.import_module(name)
    if hasattr(mod, "READ"):
        mod.READ.clear()
    got = {y: rs for y, rs in mod.load(set(range(first, last + 1)), fetch).items() if first <= y <= last and rs}
    sec = {"region": name, "sources": mod.SOURCES + list(getattr(mod, "READ", [])), "header": header,
           "lines": [], "notes": [], "tables": [], "added": [], "changed": [], "text": None}

    gone = sorted(y for y in by_year if y >= today.year and y not in got)
    if gone or not got:
        raise NeedsHuman(f"{mod.SHORT} no longer lists {', '.join(map(str, gone)) or 'any year'}: the source moved or "
                         "changed shape; read it by hand")
    cols = [c for c in header if c not in ("id", "start", "days", "kind")]
    new_rows, retired = [], []
    for y in sorted(set(by_year) | set(got)):
        old = by_year.get(y, [])
        if y not in got:
            new_rows += old
            continue
        bad = [r["id"] for r in got[y] if sorted(k for k in r if k not in ("id", "start", "days", "kind")) != sorted(cols)]
        if bad:
            raise NeedsHuman(f"the importer's rows {bad} don't have the columns {cols}")
        new = [as_tuple(header, r) for r in got[y]]
        before = max(holidays(old, header), holidays([t for t in new_rows if t[0][:4] == str(y - 1)], header))
        if holidays(new, header) < before - MAX_DROP:
            raise NeedsHuman(f"{mod.SHORT} lists only {holidays(new, header)} holidays in {y}, against {before} before: "
                             "the source looks incomplete; read it by hand")
        new_rows += new
        if sorted(old) == sorted(new):
            sec["lines"].append(f"{y}: unchanged ({len(new)} rows)")
            continue
        if not old:
            sec["lines"].append(f"{y}: added ({len(new)} rows)")
            sec["added"].append(y)
            sec["tables"] += new
            continue
        sec["changed"].append(y)
        o, n = {t[0]: t for t in old}, {t[0]: t for t in new}
        for id in sorted(set(o) | set(n)):
            if o.get(id) != n.get(id):
                sec["lines"].append(f"{y}: `{id}` {' / '.join(o[id][1:]) if id in o else '(none)'} → "
                                    f"{' / '.join(n[id][1:]) if id in n else '(removed)'}")
            if id in o and (id not in n or n[id][1] != o[id][1]):
                start = dt.date.fromisoformat(o[id][1])
                why = (f"{id} on {start} {'moved to ' + n[id][1] if id in n else 'removed'} per {mod.SHORT} "
                       f"(tools/update.py, {today})")
                for cal in meta["calendars"]:
                    uid = build.uid(f"{name}-{cal['column'].lower()}", {"id": id, "start": start})
                    retired.append(f"# retired\t{uid}\t{why}")

    nxt = today.year + 1
    if nxt not in got:
        due = dt.date(today.year, *mod.DUE) if mod.DUE else dt.date(today.year, 1, 1)
        if today >= due:
            raise NeedsHuman(f"{nxt} isn't published by {mod.SHORT}, and was due by {due}: look for it by hand "
                             "(MAINTENANCE.md, When it fails)")
        sec["notes"].append(f"{nxt} isn't published yet; expected by {due}")

    new_rows.sort(key=lambda t: (t[1], t[0]))
    if new_rows != rows:
        # A date can move back to one retired earlier: its UID is made again, so it's no longer retired.
        made = {build.uid(f"{name}-{c['column'].lower()}", {"id": t[0], "start": dt.date.fromisoformat(t[1])})
                for t in new_rows for c in meta["calendars"]}
        keep = [l for l in prefix + retired if not (l.startswith("# retired\t") and l.split("\t")[1] in made)]
        text = "\n".join(keep + ["\t".join(header)] + ["\t".join(t) for t in new_rows]) + "\n"
        problems = check.check_rows(f"{name}.tsv", build.parse(text, f"{name}.tsv")[1])
        if problems:
            raise NeedsHuman("the imported rows don't pass tools/check.py: " + "; ".join(problems))
        sec["text"] = text
        kind = "fix" if sec["changed"] else "feat"
        span = lambda ys: f"{ys[0]}-{ys[-1]}" if len(ys) > 1 else str(ys[0])  # noqa: E731
        what = f"{span(sec['changed'])} corrected per" if sec["changed"] else f"{span(sec['added'])} from"
        sec["message"] = f"{kind}({name}): {what} {mod.SHORT}"
        sec["paths"] = [f"data/{name}.tsv"] + [f"calendars/{name}-{c['column'].lower()}.ics" for c in meta["calendars"]]
    return sec


def attempt(name, today):
    """region(), with any exception as a failure that names the region and where to look."""
    try:
        return region(name, today), None
    except NeedsHuman as e:
        text = str(e)
        fetching = isinstance(e, FetchError)
    except Exception as e:  # an importer that breaks is a source that changed: say where, never a bare traceback
        tb = e.__traceback__
        while tb.tb_next:
            tb = tb.tb_next
        where = f"{os.path.basename(tb.tb_frame.f_code.co_filename)}:{tb.tb_lineno}"
        text, fetching = f"the importer broke at {where} ({type(e).__name__}: {e}): its source may have changed shape", False
    return None, {"region": name, "error": text, "importer": f"tools/sources/{name}.py", "fetch": fetching}


def markdown(out):
    md = [f"Holiday data from the official sources, {out['today']} (`tools/update.py`).", ""]
    if out["failures"]:
        md += ["**Failed, so nothing was written:**", ""]
        md += [f"- **{f['region']}** (`{f['importer']}`): {f['error']}" for f in out["failures"]] + [""]
    if out["skipped"]:
        md += ["**Not checked from here:** these sources refuse GitHub's machines. tools/publish.py checks them.", ""]
        md += [f"- **{f['region']}**: {f['error']}" for f in out["skipped"]] + [""]
    for sec in out["regions"]:
        md += [f"### {sec['region']}", ""] + [f"- {l}" for l in sec["lines"] + sec["notes"]] + [""]
        if sec["tables"]:
            md += ["Added rows:", "", "| " + " | ".join(sec["header"]) + " |", "|" + " --- |" * len(sec["header"])]
            md += ["| " + " | ".join(t) + " |" for t in sec["tables"]] + [""]
        md += ["Sources read:", ""] + [f"- [{label}]({url})" for label, url in sec["sources"]] + [""]
    return "\n".join(md)


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def run(today, only=(), dry=False, on_github=False):
    """Read every region; write the change unless dry or something failed. Returns the report."""
    if on_github and not dry:
        sys.exit("--on-github is for --check: an update reads every source")
    names = sorted(f[:-4] for f in os.listdir(os.path.join(build.ROOT, "data")) if f.endswith(".tsv"))
    unknown = sorted(set(only) - set(names))
    if unknown:
        sys.exit(f"--only {','.join(unknown)}: no such data file; there are {', '.join(names)}")
    names = [n for n in names if not only or n in only]
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda n: attempt(n, today), names))
    out = {"today": today.isoformat(), "regions": [s for s, _ in results if s], "failures": [f for _, f in results if f]}
    out["skipped"] = [f for f in out["failures"] if on_github and f["fetch"]
                      and getattr(importlib.import_module(f["region"]), "REFUSES_GITHUB", False)]
    out["failures"] = [f for f in out["failures"] if f not in out["skipped"]]
    out["commits"] = [{"region": s["region"], "message": s["message"], "paths": s["paths"]}
                      for s in out["regions"] if s["text"] is not None]
    out["changed"] = bool(out["commits"])
    if not dry and not out["failures"]:
        for s in out["regions"]:
            if s["text"] is not None:
                write(os.path.join(build.ROOT, "data", f"{s['region']}.tsv"), s["text"])
        build.write()
    out["summary"] = markdown(out)
    return out


def main():
    dry = "--check" in sys.argv[1:]
    out = run(dt.date.fromisoformat(arg("--today", dt.date.today().isoformat())),
              list(filter(None, arg("--only", "").split(","))), dry, "--on-github" in sys.argv[1:])
    print(out["summary"])
    if arg("--summary"):
        write(arg("--summary"), out["summary"])
    if arg("--json"):
        write(arg("--json"), json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    if out["failures"]:
        for f in out["failures"]:
            print(f"FAILED {f['region']}: {f['error']}", file=sys.stderr)
        print("Nothing was written. MAINTENANCE.md, When it fails, says what to do.", file=sys.stderr)
        sys.exit(1)
    changed = ", ".join(c["region"] for c in out["commits"])
    print(f"The sources differ: {changed}" if dry and changed else f"Updated: {changed}" if changed else "Nothing to change.")
    sys.exit(2 if dry and changed else 0)


if __name__ == "__main__":
    main()
