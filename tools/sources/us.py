"""United States: the eleven federal holidays of 5 U.S.C. 6103(a), on the dates OPM's holidays feed lists.

OPM lists each holiday once, on the day it's observed. A fixed-date holiday (New Year's Day, Juneteenth,
Independence Day, Veterans Day, Christmas Day) that OPM lists on another day falls on a weekend: it becomes the
holiday on its own date and an observed row on OPM's (Saturday to the Friday before, Sunday to the Monday after,
so New Year's Day 2028 is observed 2027-12-31, filed under 2028). Every date is checked against the law's rule;
a name OPM adds, or a date that breaks the rule, needs a person. Inauguration Day (6103(c), the Washington area
only) is left out.
"""
import datetime as dt, re

from common import NeedsHuman, ical_date, ical_events, last_weekday, nth_weekday, plain, row

FEED = "https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/holidays.ics"
SHORT = "OPM's holidays feed"
DUE = None  # OPM lists several years ahead
SOURCES = [("OPM, Federal Holidays (iCalendar feed of https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/)",
            FEED)]
MON, THU = 0, 3
# Name as the law and OPM give it -> (slug, the rule: a fixed (month, day), or the date in a given year).
HOLIDAYS = {
    "New Year's Day": ("new-year", (1, 1)),
    "Birthday of Martin Luther King, Jr.": ("king-birthday", lambda y: nth_weekday(y, 1, MON, 3)),
    "Washington's Birthday": ("washington-birthday", lambda y: nth_weekday(y, 2, MON, 3)),
    "Memorial Day": ("memorial-day", lambda y: last_weekday(y, 5, MON)),
    "Juneteenth National Independence Day": ("juneteenth", (6, 19)),
    "Independence Day": ("independence-day", (7, 4)),
    "Labor Day": ("labor-day", lambda y: nth_weekday(y, 9, MON, 1)),
    "Columbus Day": ("columbus-day", lambda y: nth_weekday(y, 10, MON, 2)),
    "Veterans Day": ("veterans-day", (11, 11)),
    "Thanksgiving Day": ("thanksgiving", lambda y: nth_weekday(y, 11, THU, 4)),
    "Christmas Day": ("christmas", (12, 25)),
}
SKIP = {"Inauguration Day"}


def observed(day):
    """The weekday a fixed-date holiday is observed on (5 U.S.C. 6103(b), Executive Order 11582)."""
    return day + dt.timedelta(days={5: -1, 6: 1}.get(day.weekday(), 0))


def load(years, fetch):
    found = {}
    for e in ical_events(fetch(FEED).decode("utf-8")):
        name = plain(e.get("SUMMARY", ""))
        if not re.fullmatch(r"\d{8}.*", e.get("DTSTART", "")):
            raise NeedsHuman(f"OPM's feed has an event without a date ({name!r}): it changed shape")
        day = ical_date(e["DTSTART"])
        if name in SKIP:
            continue
        if name not in HOLIDAYS:
            raise NeedsHuman(f"OPM's feed lists {name!r} on {day}, which isn't one of the eleven of 5 U.S.C. "
                             "6103(a) this importer knows: read OPM's page and the law")
        slug, rule = HOLIDAYS[name]
        if callable(rule):
            holiday = rule(day.year)
            if day != holiday:
                raise NeedsHuman(f"OPM's feed has {name} on {day}; the law's rule gives {holiday}")
        else:
            holiday = min((dt.date(y, *rule) for y in (day.year - 1, day.year, day.year + 1)), key=lambda d: abs(d - day))
            if day != observed(holiday):
                raise NeedsHuman(f"OPM's feed has {name} on {day}; {holiday} is observed on {observed(holiday)}")
        rows = found.setdefault(holiday.year, {})
        if slug in rows:
            raise NeedsHuman(f"OPM's feed lists {name} twice for {holiday.year}")
        rows[slug] = [row(f"{holiday.year}-{slug}", holiday, "holiday", en=name)]
        if day != holiday:
            rows[slug].append(row(f"{holiday.year}-{slug}-observed", day, "observed", en=f"{name} (observed)"))
    out = {}
    for year in sorted(years):
        rows = found.get(year, {})
        # A year OPM hasn't published may still have its New Year's Day observed the December before.
        if not any(r["start"].year == year for rs in rows.values() for r in rs):
            continue
        if len(rows) != len(HOLIDAYS):
            missing = sorted(set(s for s, _ in HOLIDAYS.values()) - set(rows))
            raise NeedsHuman(f"OPM's feed lacks {missing} in {year}: read OPM's page for {year}")
        out[year] = [r for rs in rows.values() for r in rs]
    return out
