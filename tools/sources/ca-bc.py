"""British Columbia: the eleven statutory holidays of the Employment Standards Act, section 1.

Read from BC Laws' XML of the Act; the definition of "statutory holiday" must read as EXPECTED. Boxing Day isn't
one. A holiday on a non-working day is made up with pay or another day off that varies by employer, so there are no
observed rows. The Act names the days only; Family Day is the third Monday of February (since 2019) and British
Columbia Day the first Monday of August, as the government's Statutory holidays page dates them.
"""
import re

import canada
from canada import holiday, on
from common import NeedsHuman

XML = "https://www.bclaws.gov.bc.ca/civix/document/id/complete/statreg/96113_01/xml"
SHORT = "B.C.'s Employment Standards Act"
DUE = None  # fixed rules: every year is known
SOURCES = [("Employment Standards Act, s. 1 \"statutory holiday\", BC Laws (XML)", XML)]
EXPECTED = ("means New Year's Day, Family Day, Good Friday, Victoria Day, Canada Day, British Columbia Day, Labour "
            "Day, National Day for Truth and Reconciliation, Thanksgiving Day, Remembrance Day, Christmas Day and any "
            "other holiday prescribed by regulation;")
HOLIDAYS = [
    holiday("new-year", on(1, 1), en="New Year's Day"),
    holiday("family-day", canada.FAMILY_DAY, since=2019, en="Family Day"),
    holiday("good-friday", canada.GOOD_FRIDAY, en="Good Friday"),
    holiday("victoria-day", canada.MONDAY_BEFORE_25_MAY, en="Victoria Day"),
    holiday("canada-day", on(7, 1), en="Canada Day"),
    holiday("british-columbia-day", canada.CIVIC_MONDAY, en="British Columbia Day"),
    holiday("labour-day", canada.LABOUR_DAY, en="Labour Day"),
    holiday("truth-reconciliation", on(9, 30), since=2023, en="National Day for Truth and Reconciliation"),
    holiday("thanksgiving", canada.THANKSGIVING, en="Thanksgiving Day"),
    holiday("remembrance-day", on(11, 11), en="Remembrance Day"),
    holiday("christmas", on(12, 25), en="Christmas Day"),
]


def definition(body):
    m = re.search(r"<in:term>statutory holiday</in:term>(.*?)</bcl:text>", body.decode("utf-8"), re.S)
    if not m:
        raise NeedsHuman(f"{XML} has no definition of \"statutory holiday\": read section 1 by hand")
    return canada.text(m[1])


def load(years, fetch):
    canada.same(definition(fetch(XML)), EXPECTED, "B.C.'s definition of \"statutory holiday\"", "ca-bc.py")
    return {y: canada.year(HOLIDAYS, y) for y in sorted(years)}
