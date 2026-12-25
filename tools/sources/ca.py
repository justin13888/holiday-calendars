"""Canada: the Canada Labour Code's ten general holidays, every year, named as canada.ca names them.

The list itself is the Code's definition of "general holiday" (section 166), read from Justice Canada's own
consolidated XML of the Code, English and French. It must read word for word as EXPECTED below. The dates follow
from fixed rules (canada.py), so every year is published.

When New Year's Day, Canada Day, the National Day for Truth and Reconciliation, Remembrance Day, Christmas Day or
Boxing Day falls on a weekend, an observed row goes on the next weekday that isn't already a holiday or observed
day (data/ca.tsv's header). canada.ca's pages refuse scripts, so the names are kept here as they were read.
"""
import re

import canada
from canada import holiday, on
from common import NeedsHuman

XML = {"en": "https://raw.githubusercontent.com/justicecanada/laws-lois-xml/main/eng/acts/L-2.xml",
       "fr": "https://raw.githubusercontent.com/justicecanada/laws-lois-xml/main/fra/lois/L-2.xml"}
SHORT = "the Canada Labour Code"
DUE = None  # fixed rules: every year is known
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
HOLIDAYS = [
    holiday("new-year", on(1, 1), "weekend", en="New Year's Day", fr="Jour de l'An"),
    holiday("good-friday", canada.GOOD_FRIDAY, en="Good Friday", fr="Vendredi saint"),
    holiday("victoria-day", canada.MONDAY_BEFORE_25_MAY, en="Victoria Day", fr="Fête de Victoria"),
    holiday("canada-day", on(7, 1), "weekend", en="Canada Day", fr="Fête du Canada"),
    holiday("labour-day", canada.LABOUR_DAY, en="Labour Day", fr="Fête du Travail"),
    holiday("truth-reconciliation", on(9, 30), "weekend", since=2021, en="National Day for Truth and Reconciliation",
            fr="Journée nationale de la vérité et de la réconciliation"),
    holiday("thanksgiving", canada.THANKSGIVING, en="Thanksgiving Day", fr="Jour de l'Action de grâces"),
    holiday("remembrance-day", on(11, 11), "weekend", en="Remembrance Day", fr="Jour du Souvenir"),
    holiday("christmas", on(12, 25), "weekend", en="Christmas Day", fr="Jour de Noël"),
    holiday("boxing-day", on(12, 26), "weekend", en="Boxing Day", fr="Lendemain de Noël"),
]


def definition(body, lang):
    m = re.search(TERM[lang] + r"(.*?)</Text>", body.decode("utf-8"), re.S)
    if not m:
        raise NeedsHuman(f"the Code's XML ({XML[lang]}) has no definition of {TERM[lang]}: read section 166 by hand")
    return canada.text(m[1])


def load(years, fetch):
    for lang in ("en", "fr"):
        canada.same(definition(fetch(XML[lang]), lang), EXPECTED[lang],
                    f"the Canada Labour Code's list of general holidays ({lang})", "ca.py")
    return {y: canada.year(HOLIDAYS, y) for y in sorted(years)}
