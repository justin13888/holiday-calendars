"""What every importer shares. Standard library only.

An importer is a module in this directory named after its data file (`hk.py` for `data/hk.tsv`) with:

  SOURCES   [(label, url)]: what it reads, for the pull request and the review log
  SHORT     the sources in a few words, for commit messages (`the 1823 feeds`)
  DUE       (month, day) its next year is expected by, or None when the next year is always out; past it, a missing
            next year is a failure
  REFUSES_GITHUB  optional: True when the source refuses GitHub's machines, so only the owner's own runs can read it
  READ      optional: [(label, url)] load() appends what it read beyond SOURCES (China's notice of each year)
  load(years, fetch) -> {year: [row]}: the rows of each year in `years` its sources publish; a year they don't
            publish yet is left out. A row is a dict with the data file's columns (`row()` below), its id's year
            the key it's filed under.

It raises NeedsHuman, never guesses, when a source can't be fetched or doesn't read as expected: a new holiday,
an unknown name, a date that disagrees with the rules or with a cross-check. tools/update.py checks what every
source has in common: that no year vanished or shrank, and that the next year isn't overdue.
"""
import datetime as dt, http.client, re, time, urllib.error, urllib.request

AGENT = "holiday-calendars update (+https://github.com/justin13888/holiday-calendars)"


class NeedsHuman(Exception):
    """A source a person has to read: the message says which, and what didn't hold."""


class FetchError(NeedsHuman):
    """The source couldn't be fetched at all: it may be down, or refuse the machine asking."""


def fetch(url, tries=3, missing=False):
    """The body of url as bytes; three tries, 10 s apart, on a network error or a 5xx; else FetchError. With
    missing, a 404 returns None (a year not published yet)."""
    last = None
    for i in range(tries):
        if i:
            time.sleep(10)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENT})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404 and missing:
                return None
            last = f"HTTP {e.code}"
            if e.code < 500:
                break
        except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
            last = str(getattr(e, "reason", e)) or type(e).__name__
    raise FetchError(f"couldn't fetch {url} ({last})")


def row(id, start, kind, days=1, **names):
    return {"id": id, "start": start, "days": days, "kind": kind, **names}


def slug(text):
    """`Lunar New Year's Day` -> `lunar-new-years-day`."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower().replace("'", "").replace("\u2019", "")).strip("-")


def plain(text):
    """A typographic apostrophe made plain, as the data has it throughout."""
    return text.replace("\u2019", "'")


def ical_events(text):
    """[{property: value}] of each VEVENT, unfolded and unescaped (first value of each property)."""
    text = re.sub(r"\r?\n[ \t]", "", text)
    out = []
    for block in re.findall(r"BEGIN:VEVENT\r?\n(.*?)END:VEVENT", text, re.S):
        p = {}
        for line in block.splitlines():
            head, _, value = line.partition(":")
            p.setdefault(head.split(";")[0].upper(), re.sub(r"\\([,;\\])", r"\1", value.strip()).replace("\\n", "\n"))
        out.append(p)
    return out


def ical_date(value):
    return dt.date(int(value[:4]), int(value[4:6]), int(value[6:8]))


def easter(year):
    """Gregorian Easter Sunday (the anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    month = (h + l - 7 * m + 90) // 25
    return dt.date(year, month, (h + l - 7 * m + 33 * month + 19) % 32)


def nth_weekday(year, month, weekday, n):
    """The nth (1-based) weekday (Monday 0) of a month."""
    first = dt.date(year, month, 1)
    return first + dt.timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def last_weekday(year, month, weekday):
    nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
    last = nxt - dt.timedelta(days=1)
    return last - dt.timedelta(days=(last.weekday() - weekday) % 7)
