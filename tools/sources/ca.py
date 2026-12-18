"""Canada: the Canada Labour Code's ten general holidays, every year, named as canada.ca names them.

The list itself is the Code's definition of "general holiday" (section 166), read from Justice Canada's own
consolidated XML of the Code, English and French. It must read word for word as EXPECTED below: a holiday added
or renamed needs a person, who updates this file. The dates follow from fixed rules (Easter's for Good Friday, the
Monday before 25 May for Victoria Day, the first Monday of September for Labour Day, the second Monday of October
for Thanksgiving), so every year is published; years go up to two past today's (tools/update.py).

When New Year's Day, Canada Day, the National Day for Truth and Reconciliation, Remembrance Day, Christmas Day or
Boxing Day falls on a weekend, an observed row goes on the next weekday that isn't already a holiday or observed
day (data/ca.tsv's header). canada.ca's pages refuse scripts, so the names are kept here as they were read.
"""
import datetime as dt, re

from common import NeedsHuman, easter, nth_weekday, plain, row

XML = {"en": "https://raw.githubusercontent.com/justicecanada/laws-lois-xml/main/eng/acts/L-2.xml",
       "fr": "https://raw.githubusercontent.com/justicecanada/laws-lois-xml/main/fra/lois/L-2.xml"}
SHORT = "the Canada Labour Code"
SOURCES = [("Canada Labour Code, s. 166 \"general holiday\", Justice Canada's consolidated XML (English)", XML["en"]),
           ("Code canadien du travail, art. 166 « jours fériés », XML codifié de Justice Canada (français)", XML["fr"])]
TERM = {"en": r"<DefinedTermEn>general holiday</DefinedTermEn>", "fr": r"<DefinedTermFr>jours fériés</DefinedTermFr>"}
EXPECTED = {
    "en": "means New Year's Day, Good Friday, Victoria Day, Canada Day, Labour Day, National Day for Truth and "
          "Reconciliation, which is observed on September 30, Thanksgiving Day, Remembrance Day, Christmas Day and "
          "Boxing Day and includes any day substituted for any such holiday under section 195; (jours fériés)",
    "fr": "Le 1er janvier, le vendredi saint, la fête de Victoria, la fête du Canada, la fête du Travail, la Journée "
          "nationale de la vérité et de la réconciliation, qui a lieu le 30 septembre, le jour de l'Action de grâces, "
          "le jour du Souvenir, le jour de Noël et le lendemain de Noël; s'entend également de tout jour de "
          "substitution fixé dans le cadre de l'article 195. (general holiday)",
}
MON = 0
# slug -> (the date in a year, English, French, moved off a weekend)
HOLIDAYS = {
    "new-year": (lambda y: dt.date(y, 1, 1), "New Year's Day", "Jour de l'An", True),
    "good-friday": (lambda y: easter(y) - dt.timedelta(days=2), "Good Friday", "Vendredi saint", False),
    "victoria-day": (lambda y: dt.date(y, 5, 24) - dt.timedelta(days=dt.date(y, 5, 24).weekday()), "Victoria Day",
                     "Fête de Victoria", False),
    "canada-day": (lambda y: dt.date(y, 7, 1), "Canada Day", "Fête du Canada", True),
    "labour-day": (lambda y: nth_weekday(y, 9, MON, 1), "Labour Day", "Fête du Travail", False),
    "truth-reconciliation": (lambda y: dt.date(y, 9, 30), "National Day for Truth and Reconciliation",
                             "Journée nationale de la vérité et de la réconciliation", True),
    "thanksgiving": (lambda y: nth_weekday(y, 10, MON, 2), "Thanksgiving Day", "Jour de l'Action de grâces", False),
    "remembrance-day": (lambda y: dt.date(y, 11, 11), "Remembrance Day", "Jour du Souvenir", True),
    "christmas": (lambda y: dt.date(y, 12, 25), "Christmas Day", "Jour de Noël", True),
    "boxing-day": (lambda y: dt.date(y, 12, 26), "Boxing Day", "Lendemain de Noël", True),
}


def definition(body, lang):
    text = body.decode("utf-8")
    m = re.search(TERM[lang] + r"(.*?)</Text>", text, re.S)
    if not m:
        raise NeedsHuman(f"the Code's XML ({XML[lang]}) has no definition of {TERM[lang]}: read section 166 by hand")
    return " ".join(plain(re.sub(r"<[^>]+>", "", m[1])).split())


def year(y):
    rows, taken = [], set()
    for slug, (rule, en, fr, moves) in HOLIDAYS.items():
        rows.append(row(f"{y}-{slug}", rule(y), "holiday", en=en, fr=fr))
        taken.add(rule(y))
    for slug, (rule, en, fr, moves) in sorted(HOLIDAYS.items(), key=lambda kv: kv[1][0](y)):
        day = rule(y)
        if not moves or day.weekday() < 5:
            continue
        while day.weekday() >= 5 or day in taken:
            day += dt.timedelta(days=1)
        taken.add(day)
        rows.append(row(f"{y}-{slug}-observed", day, "observed", en=f"{en} (observed)", fr=f"{fr} (jour observé)"))
    return rows


def load(years, fetch):
    for lang in ("en", "fr"):
        got = definition(fetch(XML[lang]), lang)
        if got != EXPECTED[lang]:
            raise NeedsHuman(f"the Canada Labour Code's list of general holidays ({lang}) now reads {got!r}, not "
                             f"{EXPECTED[lang]!r}: read section 166 and update tools/sources/ca.py")
    return {y: year(y) for y in sorted(years)}
