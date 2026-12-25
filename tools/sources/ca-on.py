"""Ontario: the nine public holidays of the Employment Standards Act, 2000, section 1.

Read from the document e-Laws' own page loads (the page itself is empty without scripts); the definition of
"public holiday" must read as EXPECTED. "December 26" is named Boxing Day, as Ontario's guide to the Act names it.
A holiday on a non-working day is made up on a day each employer and employee settle (sections 27 to 30), so there
are no observed rows.
"""
import json, re

import canada
from canada import holiday, on
from common import NeedsHuman

API = "https://www.ontario.ca/laws/api/v2/legislation/en/doc-search/statute/00e41"
SHORT = "Ontario's Employment Standards Act"
DUE = None  # fixed rules: every year is known
SOURCES = [("Employment Standards Act, 2000, s. 1 \"public holiday\", e-Laws", "https://www.ontario.ca/laws/statute/00e41"),
           ("The same document as e-Laws' page loads it (JSON)", API)]
EXPECTED = ("means any of the following: 1. New Year's Day. 1.1 Family Day, being the third Monday in February. "
            "2. Good Friday. 3. Victoria Day. 4. Canada Day. 5. Labour Day. 6. Thanksgiving Day. 7. Christmas Day. "
            "8. December 26. 9. Any day prescribed as a public holiday;")
HOLIDAYS = [
    holiday("new-year", on(1, 1), en="New Year's Day"),
    holiday("family-day", canada.FAMILY_DAY, en="Family Day"),
    holiday("good-friday", canada.GOOD_FRIDAY, en="Good Friday"),
    holiday("victoria-day", canada.MONDAY_BEFORE_25_MAY, en="Victoria Day"),
    holiday("canada-day", on(7, 1), en="Canada Day"),
    holiday("labour-day", canada.LABOUR_DAY, en="Labour Day"),
    holiday("thanksgiving", canada.THANKSGIVING, en="Thanksgiving Day"),
    holiday("christmas", on(12, 25), en="Christmas Day"),
    holiday("boxing-day", on(12, 26), en="Boxing Day"),
]


def definition(body):
    try:
        act = json.loads(body.decode("utf-8"))
        state, content = act["state"], canada.text(act["content"])
    except (KeyError, TypeError, ValueError) as e:
        raise NeedsHuman(f"{API} isn't e-Laws' usual shape ({e!r})")
    if state != "current":
        raise NeedsHuman(f"e-Laws gives the Act as {state!r}, not the current consolidation")
    m = re.search(r"“public holiday” (means .*?;) \(“jour férié”\)", content)
    if not m:
        raise NeedsHuman(f"{API} has no definition of “public holiday”: read section 1 by hand")
    return m[1]


def load(years, fetch):
    canada.same(definition(fetch(API)), EXPECTED, "Ontario's definition of \"public holiday\"", "ca-on.py")
    return {y: canada.year(HOLIDAYS, y) for y in sorted(years)}
