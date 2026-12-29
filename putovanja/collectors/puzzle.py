import json
import re

from ..util import add_days, clean, days_between, resort_of

AGENCY = "Puzzle Group"
API = "https://puzzlegroup.org/api"
KNOWN = {"les2alpes-zimovanje-skijanje", "serre-chevalier-zimovanje", "les-orres-zimovanje-skijanje",
         "la-plagne-paradiski", "jahorina-zimovanje-skijanje"}


def slugs(payload):
    found = set(KNOWN)
    for group in (payload.get("data") or {}).values():
        items = group.values() if isinstance(group, dict) else group if isinstance(group, list) else []
        found |= {x["slug"] for x in items if isinstance(x, dict) and re.search(r"ski|zimov|paradiski", x.get("slug") or "")}
    return sorted(found)


def _transport(value):
    for pattern, kind in ((r"bus", "bus"), (r"avi", "avio"), (r"sopstv", "own")):
        if re.search(pattern, value or "", re.I):
            return kind
    return None


def parse_arrangement(payload):
    data = payload["data"]
    place = resort_of(data["title"])
    if not place:
        return []
    own = next((c for c in json.loads(data.get("city_departures") or "[]") if "sopstveni" in c["name"].lower()), None)
    dest = (data.get("destinations") or [{}])[0]
    continent, country = (dest.get("parent") or {}).get("slug", "evropa"), dest.get("slug", "francuska")
    url = f"https://www.puzzlegroup.org/destinacije/{continent}/{country}/{data['slug']}"
    # "popust na ski pas" nije isto što i uračunat ski pas, zato se traži broj dana.
    skipass = bool(re.search(r"\d+\s*dana?\s+(\S+\s+)?ski\s?-?pas", clean(data.get("price_includes")), re.I))
    offers = []
    for d in data.get("departures") or []:
        if re.search(r"rasprodato|popunjeno", d.get("departure_availability") or "", re.I):
            continue
        kind = _transport(d["transportation"])
        if not kind:
            raise ValueError(f"Puzzle: nepoznat prevoz \"{d['transportation']}\" ({data['slug']})")
        start, end = d["start_date"][:10], d["end_date"][:10]
        if kind == "bus" and days_between(start, end) >= 9:
            start, end = add_days(start, 1), add_days(end, -1)
        for v in d.get("travel_variations") or []:
            price, regular = float(v["discount_price"] or 0), float(v["regular_price"] or 0)
            price = price or regular
            if int(v["reserved"] or 0) == 1 or not price:
                continue
            note = "" if skipass else "Ski pas nije uračunat."
            base = {
                "agency": AGENCY, **place, "hotel": clean((v.get("accommodation") or {}).get("name")).replace("📷", "").strip(),
                "unit": clean(v["accommodation_type"]), "capacity": int(v["accommodation_type_int"] or 0) or None,
                "start": start, "end": end, "price": price, "oldPrice": regular if regular > price else None,
                "transport": kind, "transportExtra": 0, "single": False, "skipass": skipass, "url": url, "note": note,
                "place": (v.get("accommodation") or {}).get("slug"), "image": None, "imageOf": "smestaj", "onSite": None,
            }
            offers.append(base)
            if own and kind != "own":
                less = float(own["price"])
                offers.append({**base, "transport": "own", "price": price + less, "oldPrice": None,
                               "note": f"Umanjeno za {abs(less):.0f} € jer idete svojim prevozom. {note}".strip()})
    return offers


def collect(fetch, start, end):
    offers, errors = [], []
    for slug in slugs(fetch.json(f"{API}/type_travel/zimovanje")):
        try:
            offers += parse_arrangement(fetch.json(f"{API}/arrangements/{slug}"))
        except Exception as e:
            errors.append(f"{type(e).__name__}: {e}")
    add_images(offers, fetch)
    return offers, errors


def add_images(offers, fetch):
    """Slika je dodatak: ako je nema, ponuda i cena i dalje važe."""
    images = {}
    for o in offers:
        slug = o.pop("place", None)
        if slug and slug not in images:
            try:
                images[slug] = fetch.json(f"{API}/accommodations/{slug}")["data"]["image"]
            except Exception as e:
                print(f"Puzzle: nema slike za {slug} ({type(e).__name__})", flush=True)
                images[slug] = None
        o["image"] = images.get(slug)
