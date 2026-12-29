import re

from ..util import add_days, clean, days_between, resort_of

AGENCY = "SkiManijaci"
URL = "https://skimanijaci.com/najnovije/najava-za-skijasku-sezonu-2026-2027/"
TERM = re.compile(r"^\s*(\d\d)\.(\d\d)\s*[-–]\s*(\d\d)\.(\d\d)\.(\d{4})\.\s*(.+)$")


def parse_schedule(page):
    """Samo termini i mesta. Cene i prevoz udruženje ne objavljuje, pa ih ni ovde nema."""
    offers = []
    for line in re.split(r"<br[^>]*>|</p>|</li>", page):
        m = TERM.match(clean(line))
        if not m:
            continue
        d1, m1, d2, m2, year, name = m.groups()
        start, end = f"{int(year) - (m1 > m2 == '01' and m1 == '12')}-{m1}-{d1}", f"{year}-{m2}-{d2}"
        note = "Skijanja su samo za članove. Cenu, prevoz i smeštaj pitajte udruženje."
        if not 0 < days_between(start, end) <= 15:
            end = add_days(start, 7)
            note += " Na sajtu je datum povratka pogrešno upisan, pa je računato 7 noći."
        parts = [p.strip() for p in name.split(",")]
        place = resort_of(parts[0]) or {"resort": parts[0], "country": parts[-1]}
        offers.append({"agency": AGENCY, **place, "hotel": "Smeštaj na upit", "unit": "", "capacity": None, "start": start, "end": end,
                       "price": None, "oldPrice": None, "transport": "upit", "transportExtra": None, "single": False, "skipass": False,
                       "url": URL, "note": note, "image": None, "imageOf": "mesto", "onSite": None})
    return offers


def collect(fetch, start, end):
    offers = parse_schedule(fetch.text(URL))
    return offers, [] if offers else ["SkiManijaci: raspored nije pronađen"]
