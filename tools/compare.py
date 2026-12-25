#!/usr/bin/env python3
"""Compare data/ with the inputs a review reads, and print every difference. Prints; changes nothing.

  uv run --no-project --with-requirements tools/compare-requirements.txt python -I tools/compare.py [years...]
      (default: every year in data/)

Inputs: the Hong Kong government's 1823 feeds and holiday-cn's feed (fetched live), canada-holidays.ca's federal
and provincial lists, and python-holidays. None of these is where data/ comes from, except Hong Kong's feeds and
holiday-cn in another format. A difference isn't an error by itself; the review log says which side is right. An
input that can't be read is said so and passed over, and the exit status is then 1.
"""
import datetime as dt, json, os, re, sys, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402

FEEDS = {"hk-en": "https://www.1823.gov.hk/common/ical/en.ics", "hk-zh-hant": "https://www.1823.gov.hk/common/ical/tc.ics",
         "cn-zh-hans": "https://raw.githubusercontent.com/NateScarlet/holiday-cn/master/holiday-cn.ics"}
PROVINCES = {"ca-on-en": ("ON", "nameEn"), "ca-bc-en": ("BC", "nameEn"), "ca-ab-en": ("AB", "nameEn"),
             "ca-qc-fr": ("QC", "nameFr")}
# calendar: (country, province, categories, language)
LIBRARY = {"ca-en": ("CA", None, ("government",), "en_CA"), "ca-fr": ("CA", None, ("government",), "fr"),
           "ca-on-en": ("CA", "ON", ("public",), "en_CA"), "ca-bc-en": ("CA", "BC", ("public",), "en_CA"),
           "ca-ab-en": ("CA", "AB", ("public",), "en_CA"), "ca-qc-fr": ("CA", "QC", ("public",), "fr"),
           "us-en": ("US", None, ("public",), "en_US"), "hk-en": ("HK", None, ("public",), "en_HK"),
           "hk-zh-hant": ("HK", None, ("public",), "zh_HK"), "cn-zh-hans": ("CN", None, ("public",), "zh_CN")}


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


def api(path, key, years):
    """{(date, name)} from canada-holidays.ca: each holiday on its own date, observed or not."""
    out = set()
    for y in sorted(years):
        got = json.loads(get(f"https://canada-holidays.ca/api/v1/{path}year={y}{'&federal=true' if 'holidays' in path else ''}"))
        listed = got["holidays"] if "holidays" in got else got["province"]["holidays"]
        out |= {(dt.date.fromisoformat(h["date"]), h[key].replace("\u2019", "'")) for h in listed}
    return out


def main():
    data = os.path.join(build.ROOT, "data")
    years = {int(y) for y in sys.argv[1:]} or {r["start"].year for f in os.listdir(data) if f.endswith(".tsv")
                                                for r in build.read(os.path.join(data, f))[1]}
    mine, failed = ours(years), []

    def against(cal, what, label, load, own=lambda x: True):
        print(f"{cal} against {what}")
        try:
            theirs = load()
        except Exception as e:  # one list down doesn't hide what the others say
            failed.append(what)
            print(f"  {label}: couldn't be read ({type(e).__name__}: {e})")
            return
        # Only the years this calendar covers: python-holidays computes Hong Kong's and China's before they're published.
        covered = {d.year for d, _ in mine[cal]}
        report(label, {x for x in mine[cal] if own(x)}, {x for x in theirs if x[0].year in covered})

    for cal, url in FEEDS.items():
        against(cal, url, "feed", lambda: {x for x in feed_days(get(url)) if x[0].year in years})
    # Its observed dates aren't compared: ours follow each law, which often sets none.
    plain = lambda x: "(observed)" not in x[1] and "(jour observé)" not in x[1]  # noqa: E731
    for cal, key in (("ca-en", "nameEn"), ("ca-fr", "nameFr")):
        against(cal, "canada-holidays.ca (federal)", "api", lambda: api("holidays?", key, years), plain)
    for cal, (province, key) in PROVINCES.items():
        against(cal, f"canada-holidays.ca ({province})", "api", lambda: api(f"provinces/{province}?", key, years), plain)
    try:
        import holidays
    except ImportError:
        sys.exit("python-holidays not installed: run it as this file's header says")
    for cal, (cc, subdiv, cats, lang) in LIBRARY.items():
        against(cal, f"python-holidays {holidays.__version__} {cc} {subdiv or ''} {cats} {lang}", "library",
                lambda: {(d, n) for d, names in holidays.country_holidays(
                    cc, subdiv=subdiv, years=sorted(years), categories=cats, language=lang).items()
                    for n in names.split("; ")})
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
