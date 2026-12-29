import html
import re

from ..util import add_days, capacity_of, clean, days_between, resort_of

AGENCY = "Go2 Travelling"
BASE = "https://go2travelling.net"
LINK = re.compile(r'href="(?:https?://go2travelling\.net)?(/putovanja/[^"#?]+?/\d+)/?"')


def trip_links(page):
    return {p + "/" for p in LINK.findall(page) if resort_of(p.replace("-", " "))}


def _term(cell):
    d = [f"20{y}-{m}-{day}" for day, m, y in re.findall(r"(\d\d)\.(\d\d)\.(\d\d)\.", clean(cell))]
    if len(d) < 2:
        return None
    # Bus polazi dan ranije i vraća se dan kasnije, pa se poredi boravak, a ne polazak.
    return (add_days(d[0], 1), add_days(d[1], -1)) if days_between(d[0], d[1]) >= 9 else (d[0], d[1])


def parse_trip(page, url):
    place = resort_of(url.replace("-", " "))
    if not place:
        return []
    table = next((t for t in re.findall(r"<table[\s\S]*?</table>", page) if "TERMIN" in t), None)
    if table is None:
        # Bez cenovnika ne znamo ništa o ponudi, a to nije isto što i "nema mesta".
        raise ValueError(f"Go2: nema cenovnika na {url}")
    text = clean(re.sub(r"<(script|style)[\s\S]*?</\1>", " ", page))
    by_air = re.search(r"uključuje[^.]{0,80}avio prevoz iz Beograda", text, re.I)
    bus = re.search(r"Autobuski prevoz na relacijama prema programu[^€]{0,90}?\)\s*-?\s*(\d{2,3})\s*€", text, re.I)
    bus_extra = int(bus[1]) if bus else None
    skipass = bool(re.search(r"Cena uključuje[\s\S]{0,400}?ski pass", text, re.I))
    hero = re.search(r'<img class="cover-image ozad"[^>]*src="(https://[^"]+)"', page)
    rows = [[c for _, c in re.findall(r"<t([hd])\b[^>]*>([\s\S]*?)</t\1>", r)] for r in re.findall(r"<tr[\s\S]*?</tr>", table)]
    terms = [_term(c) for c in rows[0][1:]]
    offers = []
    for row in rows[1:]:
        if not row:
            continue
        unit = clean(row[0])
        for term, cell in zip(terms, row[1:]):
            prices = [int(p.replace(".", "")) for p in re.findall(r"€\s*(\d[\d.]*)", clean(cell))]
            if not term or not prices or "RASPRODATO" in cell.upper():
                continue
            base = {
                "agency": AGENCY, **place, "hotel": unit, "unit": unit, "capacity": capacity_of(unit),
                "start": term[0], "end": term[1], "price": prices[-1], "oldPrice": prices[0] if len(prices) > 1 else None,
                "single": True, "skipass": skipass, "url": url,
                # Go2 uz smeštaj nema sliku u cenovniku, pa se prikazuje mesto.
                "image": html.unescape(hero[1]) if hero else None, "imageOf": "mesto", "onSite": None,
            }
            if by_air:
                offers.append({**base, "transport": "avio", "transportExtra": 0, "note": "Prevoz skija avionom se doplaćuje."})
                continue
            offers.append({**base, "transport": "bus", "transportExtra": bus_extra,
                           "note": f"Uračunat bus {bus_extra} €." if bus_extra else "Cena busa nije objavljena na sajtu."})
            offers.append({**base, "transport": "own", "transportExtra": 0,
                           "note": "Cena bez busa. Proveriti sa agencijom da primaju i bez busa."})
    return offers


def collect(fetch, start, end):
    links, offers, errors = set(), [], []
    for path in ("/skijanje-mart/", "/skijanje/", "/skijanje-avionom/"):
        links |= trip_links(fetch.text(BASE + path))
    for link in sorted(links):
        try:
            offers += parse_trip(fetch.text(BASE + link), BASE + link)
        except Exception as e:  # jedna pokvarena stranica ne sme da obori ostale
            errors.append(f"{type(e).__name__}: {e}")
    return offers, errors
