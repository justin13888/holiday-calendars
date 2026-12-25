"""Hong Kong: the general holidays from the government's 1823 feeds, English and Traditional Chinese.

The feeds carry the gazetted years (the current one and the next once it's gazetted, around May). Each event
becomes a row word for word, a typographic apostrophe made plain; its id is the year and the English name as a
slug less a leading "the", so the same holiday keeps its slug from year to year. The two languages must list the
same days.
"""
import json

from common import NeedsHuman, ical_date, plain, row, slug

FEEDS = {"en": "https://www.1823.gov.hk/common/ical/en.json", "zh-Hant": "https://www.1823.gov.hk/common/ical/tc.json"}
SHORT = "the 1823 feeds"  # for commit messages
DUE = (7, 15)  # gazetted around May
SOURCES = [("GovHK 1823 general holidays, English (JSON)", FEEDS["en"]),
           ("GovHK 1823 general holidays, Traditional Chinese (JSON)", FEEDS["zh-Hant"])]


def events(body, url):
    """{start date: (days, name)} from a 1823 JSON feed."""
    try:
        vevents = json.loads(body.decode("utf-8-sig"))["vcalendar"][0]["vevent"]
        out = {}
        for e in vevents:
            start, end = ical_date(e["dtstart"][0]), ical_date(e["dtend"][0])
            if start in out:
                raise NeedsHuman(f"{url}: two events on {start}")
            out[start] = ((end - start).days, e["summary"].strip())
        return out
    except (KeyError, IndexError, TypeError, ValueError) as e:
        raise NeedsHuman(f"{url} isn't the 1823 feed's usual shape ({e!r}): read it by hand")


def load(years, fetch):
    en, zh = (events(fetch(FEEDS[k]), FEEDS[k]) for k in ("en", "zh-Hant"))
    if set(en) != set(zh):
        raise NeedsHuman(f"the 1823 feeds disagree: only in English {sorted(map(str, set(en) - set(zh)))}, only in "
                         f"Chinese {sorted(map(str, set(zh) - set(en)))}")
    out = {}
    for start in sorted(en):
        if start.year not in years:
            continue
        (days, name_en), (days_zh, name_zh) = en[start], zh[start]
        if days != days_zh or days < 1:
            raise NeedsHuman(f"the 1823 feeds disagree on how long {start} ({name_en}) is")
        id = f"{start.year}-{slug(plain(name_en)).removeprefix('the-')}"
        if any(r["id"] == id for r in out.get(start.year, [])):
            raise NeedsHuman(f"two {name_en!r} in {start.year} in the 1823 feed: give them ids by hand")
        out.setdefault(start.year, []).append(row(id, start, "holiday", days, en=plain(name_en), **{"zh-Hant": name_zh}))
    return out
