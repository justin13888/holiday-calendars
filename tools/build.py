#!/usr/bin/env python3
"""Write calendars/<region>-<language>.ics from data/<region>.tsv. Standard library only; the output depends on
nothing but the data, so a rebuild with unchanged data is byte for byte the same.

  python3 -I tools/build.py          write every calendar
  python3 -I tools/build.py --check  exit 1 if any calendar differs from what the data gives

data/<region>.tsv: `# region <CC>` and one `# calendar <column> <LANGUAGE tag> <calendar name>` per language
(tab-separated), then a header row `id start days kind <column>...` and one row per event. `id` is
`<year>-<slug>`, chosen once and never reused. `kind` is holiday, observed or workday (a make-up working day).
A `# retired <UID> <why>` line records an event's UID that was removed on purpose (tools/check.py).

Each event's UID is a name-based UUID (version 5, RFC 9562) in the fixed NAMESPACE below, over
`<region>-<language>/<start date>/<id>` (`ca-en/2026-07-01/2026-canada-day`): it names no host, domain or
account, so it never has to change, and a client that imports a file again, or a server that syncs it, updates
the event in place instead of adding a copy. A corrected date is a new UID; the old one is retired.
"""
import datetime as dt, os, sys, uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRODID = "-//holiday-calendars//EN"
# Generated once (uuid4, 2026-12-18) and never changed: every UID depends on it.
NAMESPACE = uuid.UUID("6a74f28c-b93f-4ffe-8145-ab3a6d411210")
DTSTAMP = "20261218T000000Z"  # fixed, so an unchanged event stays byte for byte the same
KINDS = {"holiday", "observed", "workday"}


def read(path):
    with open(path, encoding="utf-8") as f:
        return parse(f.read(), path)


def parse(text, path):
    meta = {"calendars": [], "retired": {}}
    rows, header = [], None
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        if line.startswith("#"):
            f = line[1:].strip().split("\t")
            if f[0] == "region":
                meta["region"] = f[1]
            elif f[0] == "calendar":
                meta["calendars"].append({"column": f[1], "lang": f[2], "name": f[3]})
            elif f[0] == "retired":
                meta["retired"][f[1]] = f[2] if len(f) > 2 else ""
            continue
        f = line.split("\t")
        if header is None:
            header = f
            continue
        if len(f) != len(header):
            sys.exit(f"{path}:{n}: {len(f)} fields, header has {len(header)}")
        row = dict(zip(header, f))
        row["start"] = dt.date.fromisoformat(row["start"])
        row["days"] = int(row["days"])
        if row["kind"] not in KINDS:
            sys.exit(f"{path}:{n}: kind {row['kind']!r}")
        rows.append(row)
    return meta, rows


def escape(text):
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line):  # RFC 5545 3.1: at most 75 octets a line, never splitting a character
    out, cur = [], b""
    for ch in line:
        b = ch.encode()
        if len(cur) + len(b) > (75 if not out else 74):
            out.append(cur.decode())
            cur = b""
        cur += b
    return "\r\n ".join(out + [cur.decode()])


def uid(calendar, row):
    """The event's UID: UUIDv5 over `<region>-<language>/<YYYY-MM-DD>/<id>` in NAMESPACE."""
    return str(uuid.uuid5(NAMESPACE, f"{calendar}/{row['start'].isoformat()}/{row['id']}"))


def calendar(meta, cal, rows):
    region, lang = meta["region"].lower(), cal["column"].lower()
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:" + PRODID, "CALSCALE:GREGORIAN",
             "NAME:" + escape(cal["name"]), "X-WR-CALNAME:" + escape(cal["name"]),
             # A subscribed app should look again weekly (RFC 7986 5.7, and the older name Outlook reads).
             "REFRESH-INTERVAL;VALUE=DURATION:P1W", "X-PUBLISHED-TTL:P1W"]
    for r in sorted(rows, key=lambda r: (r["start"], r["id"])):
        lines += ["BEGIN:VEVENT",
                  "UID:" + uid(f"{region}-{lang}", r),
                  "DTSTAMP:" + DTSTAMP,
                  "DTSTART;VALUE=DATE:" + r["start"].strftime("%Y%m%d"),
                  "DTEND;VALUE=DATE:" + (r["start"] + dt.timedelta(days=r["days"])).strftime("%Y%m%d"),
                  f"SUMMARY;LANGUAGE={cal['lang']}:" + escape(r[cal["column"]]),
                  "CATEGORIES:" + r["kind"].upper(),
                  "TRANSP:TRANSPARENT", "CLASS:PUBLIC", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "".join(fold(l) + "\r\n" for l in lines)


def outputs():
    out = {}
    for name in sorted(os.listdir(os.path.join(ROOT, "data"))):
        if not name.endswith(".tsv"):
            continue
        meta, rows = read(os.path.join(ROOT, "data", name))
        for cal in meta["calendars"]:
            out[f"{meta['region'].lower()}-{cal['column'].lower()}.ics"] = calendar(meta, cal, rows)
    return out


def write(check=False):
    """Write every calendar that differs from data/ (with check, write nothing); returns their names."""
    stale = []
    for name, text in outputs().items():
        path = os.path.join(ROOT, "calendars", name)
        old = None
        if os.path.exists(path):
            with open(path, encoding="utf-8", newline="") as f:
                old = f.read()
        if old == text:
            continue
        stale.append(name)
        if not check:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)
    return stale


if __name__ == "__main__":
    check = "--check" in sys.argv[1:]
    stale = write(check)
    if check and stale:
        sys.exit("stale: " + ", ".join(stale) + " (run tools/build.py)")
    print(("stale: " if check else "written: ") + (", ".join(stale) or "none"))
