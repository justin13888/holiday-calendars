"""What Canada's importers share: the federal calendar (ca.py) and the provinces' (ca-<province>.py).

Each reads its official list of holidays, which must say word for word what the importer expects (`same()`), and
gives the dates by rule. A holiday added, renamed or moved changes the text, so a person reads it and updates the
importer; `since` then keeps a new holiday out of the years before it.
"""
import datetime as dt, html, re

from common import NeedsHuman, easter, nth_weekday, plain, row

MON = 0
# Rules several lists share: the date in a given year.
GOOD_FRIDAY = lambda y: easter(y) - dt.timedelta(days=2)  # noqa: E731
EASTER_MONDAY = lambda y: easter(y) + dt.timedelta(days=1)  # noqa: E731
FAMILY_DAY = lambda y: nth_weekday(y, 2, MON, 3)  # noqa: E731
MONDAY_BEFORE_25_MAY = lambda y: dt.date(y, 5, 24) - dt.timedelta(days=dt.date(y, 5, 24).weekday())  # noqa: E731
CIVIC_MONDAY = lambda y: nth_weekday(y, 8, MON, 1)  # noqa: E731
LABOUR_DAY = lambda y: nth_weekday(y, 9, MON, 1)  # noqa: E731
THANKSGIVING = lambda y: nth_weekday(y, 10, MON, 2)  # noqa: E731
OBSERVED = {"en": " (observed)", "fr": " (jour observé)"}


def on(month, day):
    return lambda y: dt.date(y, month, day)


def holiday(slug, rule, moves=None, since=0, **names):
    """One holiday. moves: None (never), "weekend" (off a weekend, to the next weekday that isn't already a holiday
    or observed day) or "sunday" (a Sunday's is the Monday after). since: the first year it applies."""
    return {"slug": slug, "rule": rule, "moves": moves, "since": since, "names": names}


def year(holidays, y):
    """The rows of one year: each holiday on its own date, and an observed row where its list moves it."""
    current = [h for h in holidays if y >= h["since"]]
    rows = [row(f"{y}-{h['slug']}", h["rule"](y), "holiday", **h["names"]) for h in current]
    taken = {r["start"] for r in rows}
    for h in sorted(current, key=lambda h: h["rule"](y)):
        day = h["rule"](y)
        if not h["moves"] or day.weekday() < (6 if h["moves"] == "sunday" else 5):
            continue
        while day.weekday() >= 5 or day in taken:
            day += dt.timedelta(days=1)
        taken.add(day)
        rows.append(row(f"{y}-{h['slug']}-observed", day, "observed",
                        **{k: name + OBSERVED[k] for k, name in h["names"].items()}))
    return rows


def text(markup):
    """Markup as plain words: tags dropped, spaces single, apostrophes plain."""
    return " ".join(plain(html.unescape(re.sub(r"<[^>]+>", "", markup))).split())


def same(got, expected, what, importer):
    if got != expected:
        raise NeedsHuman(f"{what} now reads {got!r}, not {expected!r}: read it and update tools/sources/{importer}")
