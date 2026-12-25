"""Alberta: the nine general holidays every employer must recognize, from alberta.ca's Alberta general holidays.

The page's first table names each holiday, says how it's dated, and prints its date for about three years. The
names, and Canada Day's rule (a Sunday's is 2 July), must read as expected, and every printed date in the years
asked for must be the one the rules give, this year's among them. Its second table, the optional holidays an
employer may add (Easter Monday, Heritage Day, Truth and Reconciliation, Boxing Day), is left out.
"""
import datetime as dt, re

import canada
from canada import holiday, on
from common import NeedsHuman

PAGE = "https://www.alberta.ca/alberta-general-holidays"
SHORT = "Alberta's general holidays page"
DUE = None  # fixed rules: every year is known
SOURCES = [("Alberta general holidays, alberta.ca", PAGE)]
CANADA_DAY = "July 1, except when it falls on a Sunday, then it is July 2"
HOLIDAYS = [
    holiday("new-year", on(1, 1), en="New Year's Day"),
    holiday("family-day", canada.FAMILY_DAY, en="Alberta Family Day"),
    holiday("good-friday", canada.GOOD_FRIDAY, en="Good Friday"),
    holiday("victoria-day", canada.MONDAY_BEFORE_25_MAY, en="Victoria Day"),
    holiday("canada-day", on(7, 1), "sunday", en="Canada Day"),
    holiday("labour-day", canada.LABOUR_DAY, en="Labour Day"),
    holiday("thanksgiving", canada.THANKSGIVING, en="Thanksgiving Day"),
    holiday("remembrance-day", on(11, 11), en="Remembrance Day"),
    holiday("christmas", on(12, 25), en="Christmas Day"),
]


def table(body):
    """(header cells, rows of cells) of the table under the page's heading `General holidays in Alberta`."""
    m = re.search(r"General holidays in Alberta</h2>.*?<table\b.*?</table>", body.decode("utf-8"), re.S)
    rows = [[canada.text(c) for c in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", r, re.S)]
            for r in re.findall(r"<tr\b[^>]*>(.*?)</tr>", m[0], re.S)] if m else []
    if len(rows) < 2 or rows[0][:2] != ["General holiday", "Date"] or any(len(r) != len(rows[0]) for r in rows):
        raise NeedsHuman(f"{PAGE} has no table of general holidays like the one expected: read it by hand")
    return rows[0], rows[1:]


def load(years, fetch):
    head, rows = table(fetch(PAGE))
    canada.same([r[0] for r in rows], [h["names"]["en"] for h in HOLIDAYS], f"The list on {PAGE}", "ca-ab.py")
    canada.same(next(r[1] for r in rows if r[0] == "Canada Day"), CANADA_DAY, f"Canada Day's rule on {PAGE}", "ca-ab.py")
    out = {y: canada.year(HOLIDAYS, y) for y in sorted(years)}
    printed = [(i, int(c)) for i, c in enumerate(head) if re.fullmatch(r"\d{4}", c) and int(c) in years]
    if min(years) not in [y for _, y in printed]:
        raise NeedsHuman(f"{PAGE} doesn't print {min(years)}'s dates: read it by hand")
    for i, y in printed:
        ours = {r["id"].removesuffix("-observed"): r["start"] for r in out[y]}  # the observed day, where there is one
        for h, r in zip(HOLIDAYS, rows):
            day = ours[f"{y}-{h['slug']}"]
            if r[i] != f"{dt.date(2000, day.month, 1):%B} {day.day}":
                raise NeedsHuman(f"{PAGE} prints {r[0]} {y} as {r[i]}; the rules give {day}: read it by hand")
    return out
