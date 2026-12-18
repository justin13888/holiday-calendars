#!/usr/bin/env python3
"""Compare data/ with the inputs a review reads, and print every difference. Prints; changes nothing.

  uv run --no-project --with holidays python -I tools/compare.py [years...]   (default: every year in data/)

Inputs: the Hong Kong government's 1823 feeds and holiday-cn's feed (fetched live), canada-holidays.ca's federal
list, and python-holidays (CA government, US, HK, CN). OPM's page, canada.ca and the State Council's notice
refuse or don't suit a script: read them by hand (README, Review). A difference isn't an error by itself; the
review log says which side is right.
"""
import datetime as dt, json, os, re, sys, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402

FEEDS = {"hk-en": "https://www.1823.gov.hk/common/ical/en.ics", "hk-zh-hant": "https://www.1823.gov.hk/common/ical/tc.ics",
         "cn-zh-hans": "https://raw.githubusercontent.com/NateScarlet/holiday-cn/master/holiday-cn.ics"}
LIBRARY = {"ca-en": ("CA", ("government",), "en_CA"), "ca-fr": ("CA", ("government",), "fr"),
           "us-en": ("US", ("public",), "en_US"), "hk-en": ("HK", ("public",), "en_HK"),
           "hk-zh-hant": ("HK", ("public",), "zh_HK"), "cn-zh-hans": ("CN", ("public",), "zh_CN")}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "holiday-calendars review"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def ours(years):
    """{calendar: {(date, name)}}, one entry per day an event covers."""
    out = {}
    for name, text in build.outputs().items():
        days = set()
        for e in feed_days(text):
            if e[0].year in years:
                days.add(e)
        out[name[:-4]] = days
    return out


def feed_days(text):
    text = re.sub(r"\r?\n[ \t]", "", text)
    for block in re.findall(r"BEGIN:VEVENT\r?\n(.*?)END:VEVENT", text, re.S):
        p = {}
        for line in block.splitlines():
            head, _, value = line.partition(":")
            p.setdefault(head.split(";")[0], value.strip())
        s = p["DTSTART"][:8]
        start = dt.date(int(s[:4]), int(s[4:6]), int(s[6:8]))
        e = p.get("DTEND", "")[:8]
        end = dt.date(int(e[:4]), int(e[4:6]), int(e[6:8])) if e else start + dt.timedelta(1)
        name = re.sub(r"\\([,;\\])", r"\1", p.get("SUMMARY", "")).replace("\u2019", "'")
        for i in range((end - start).days):
            yield start + dt.timedelta(i), name


def report(label, mine, theirs):
    md, td = {d for d, _ in mine}, {d for d, _ in theirs}
    for d in sorted(md - td):
        print(f"  {label}: only ours   {d} {sorted(n for x, n in mine if x == d)}")
    for d in sorted(td - md):
        print(f"  {label}: only theirs {d} {sorted(n for x, n in theirs if x == d)}")
    for d in sorted(md & td):
        a, b = sorted(n for x, n in mine if x == d), sorted(n for x, n in theirs if x == d)
        if a != b:
            print(f"  {label}: name        {d} ours {a} theirs {b}")


def main():
    years = {int(y) for y in sys.argv[1:]} or {int(r["start"].year) for f in os.listdir(os.path.join(build.ROOT, "data"))
                                                if f.endswith(".tsv") for r in build.read(os.path.join(build.ROOT, "data", f))[1]}
    mine = ours(years)
    for cal, url in FEEDS.items():
        print(f"{cal} against {url}")
        report("feed", mine[cal], {x for x in feed_days(get(url)) if x[0].year in years})
    print("ca-en, ca-fr against canada-holidays.ca (federal)")
    for y in sorted(years):
        api = json.loads(get(f"https://canada-holidays.ca/api/v1/holidays?year={y}&federal=true"))["holidays"]
        for lang, key in (("ca-en", "nameEn"), ("ca-fr", "nameFr")):
            theirs = {(dt.date.fromisoformat(h["date"]), h[key].replace("\u2019", "'")) for h in api}
            report(f"api {y}", {x for x in mine[lang] if x[0].year == y and "(" not in x[1]}, theirs)
    try:
        import holidays
    except ImportError:
        sys.exit("python-holidays not installed: run under `uv run --with holidays`")
    for cal, (cc, cats, lang) in LIBRARY.items():
        print(f"{cal} against python-holidays {holidays.__version__} {cc} {cats} {lang}")
        h = holidays.country_holidays(cc, years=sorted(years), categories=cats, language=lang)
        report("library", mine[cal], {(d, n) for d, names in h.items() for n in names.split("; ")})


if __name__ == "__main__":
    main()
