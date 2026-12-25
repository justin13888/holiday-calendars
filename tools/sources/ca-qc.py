"""Québec : les jours fériés de la Loi sur les normes du travail et de la Loi sur la fête nationale (Quebec).

Read from the list of the CNESST, the body that enforces both laws, on its French page (LégisQuébec refuses
scripts); it must read as EXPECTED. Good Friday or Easter Monday is each employer's choice, so both have a row that
says so. Canada Day on a Sunday is 2 July: an observed row. The national holiday stays on 24 June; the day off that
some workers get instead varies, and has no row.
"""
import re

import canada
from canada import holiday, on
from common import NeedsHuman

PAGE = "https://www.cnesst.gouv.qc.ca/fr/conditions-travail/conges/jours-feries/liste-jours-feries"
SHORT = "the CNESST's list"
DUE = None  # fixed rules: every year is known
REFUSES_GITHUB = True  # HTTP 403 to the update workflow, 2026-12-25; it answers other machines
SOURCES = [("Liste des jours fériés, CNESST", PAGE)]
EXPECTED = [
    "le 1er janvier (jour de l'An)",
    "le Vendredi saint ou le lundi de Pâques, au choix de l'employeur",
    "le lundi qui précède le 25 mai (Journée nationale des patriotes)",
    "le 24 juin (fête nationale du Québec, des règles particulières s'appliquent)",
    "le 1er juillet (fête du Canada) ou, si cette date tombe un dimanche, le 2 juillet",
    "le 1er lundi de septembre (fête du Travail)",
    "le 2e lundi d'octobre (Action de grâces)",
    "le 25 décembre (jour de Noël)",
]
HOLIDAYS = [
    holiday("new-year", on(1, 1), fr="Jour de l'An"),
    holiday("good-friday", canada.GOOD_FRIDAY, fr="Vendredi saint (ou lundi de Pâques, au choix de l'employeur)"),
    holiday("easter-monday", canada.EASTER_MONDAY, fr="Lundi de Pâques (ou Vendredi saint, au choix de l'employeur)"),
    holiday("patriotes", canada.MONDAY_BEFORE_25_MAY, fr="Journée nationale des patriotes"),
    holiday("fete-nationale", on(6, 24), fr="Fête nationale du Québec"),
    holiday("canada-day", on(7, 1), "sunday", fr="Fête du Canada"),
    holiday("labour-day", canada.LABOUR_DAY, fr="Fête du Travail"),
    holiday("thanksgiving", canada.THANKSGIVING, fr="Action de grâces"),
    holiday("christmas", on(12, 25), fr="Jour de Noël"),
]


def listed(body):
    m = re.search(r"Les jours fériés sont(?:&nbsp;|\s)*:</p>\s*<ul>(.*?)</ul>", body.decode("utf-8"), re.S)
    if not m:
        raise NeedsHuman(f"{PAGE} has no list after « Les jours fériés sont : » : read it by hand")
    return [canada.text(li) for li in re.findall(r"<li\b[^>]*>(.*?)</li>", m[1], re.S)]


def load(years, fetch):
    canada.same(listed(fetch(PAGE)), EXPECTED, f"The list on {PAGE}", "ca-qc.py")
    return {y: canada.year(HOLIDAYS, y) for y in sorted(years)}
