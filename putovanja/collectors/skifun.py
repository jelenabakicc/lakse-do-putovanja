from urllib.parse import urlencode

from ..util import clean, resort_of

AGENCY = "Ski&Fun"
BASE = "https://www.skifun.rs"
GROUPS = [
    {"id": 10, "transport": "bus", "arrangement": 61, "slug": "bus-polasci"},
    {"id": 13, "transport": "avio", "arrangement": 60, "slug": "avio-polasci"},
    {"id": 8, "transport": "own", "arrangement": 273, "slug": "prolecno-skijanje-francuska"},
]
SIZES = (4, 5, 6)


def query(group, period, size, name):
    return {
        "where": name, "sales_group_id": group["id"], "destination_id": period["destination"],
        "arrangement_id": period["arrangement_id"], "arrangement": group["arrangement"], "arrangementSlug": group["slug"],
        "from": period["date_from"], "to": period["date_to"], "rooms": 1, "adults": size, "children": 0,
        "childrenAge": "", "numberOfPeople": size,
    }


def parse_products(payload, group, period, size, name):
    offers = []
    url = f"{BASE}/rs/arrangements-search-results?{urlencode(query(group, period, size, name))}"
    for r in payload.get("records") or []:
        place = next((p for p in (resort_of(d.get("name")) for d in r.get("destination_points") or []) if p), None) or resort_of(name)
        if not place:
            continue
        for u in r.get("units") or []:
            total = float(u.get("total_price_obligatory_on_reservation") or 0)
            if not total:
                continue
            parts = {c["component_type"] for c in u.get("arrangement_package_components") or []}
            # Bez stavke za prevoz cena nije uporediva sa ostalima.
            no_ride = group["transport"] != "own" and "transportation" not in parts
            note = " ".join(t for t, on in (("Ski pas nije uračunat.", "ticket" not in parts), ("Cena prevoza nije prikazana.", no_ride)) if on)
            offers.append({
                "agency": AGENCY, **place, "hotel": clean(r["name"]), "unit": clean(u["name"]), "capacity": size,
                "start": period["date_from"], "end": period["date_to"], "transport": group["transport"],
                "price": round(total / size, 2), "oldPrice": None, "transportExtra": None if no_ride else 0,
                "single": False, "skipass": "ticket" in parts, "url": url, "note": note,
                "image": next(iter(r.get("pictures") or u.get("pictures") or []), None), "imageOf": "smestaj",
                "onSite": float(u.get("total_price_obligatory_in_place") or 0) or None,
            })
    return offers


def collect(fetch, start, end):
    offers, errors = [], []
    for group in GROUPS:
        try:
            dests = fetch.json(f"{BASE}/arrangements/get-sales-group-destinations", {"groupId": group["id"]})
        except Exception as e:
            errors.append(f"{type(e).__name__}: {e}")
            continue
        for d in dests:
            name = f"{d.get('destination_point_name') or ''} {d.get('arrangement_name') or ''}".strip()
            periods = {p["arrangement_id"]: p for p in d.get("periods") or [] if start <= p["date_from"] <= end}
            for p in periods.values():
                period = {**p, "destination": d["destination_point_id"]}
                for size in SIZES:
                    try:
                        page = pages = 1
                        while page <= pages:
                            payload = fetch.json(f"{BASE}/arrangements/get-available-products", {**query(group, period, size, name), "page": page})
                            pages = min(int(payload.get("pages") or 1), 5)
                            offers += parse_products(payload, group, period, size, name)
                            page += 1
                    except Exception as e:
                        errors.append(f"{type(e).__name__}: {e}")
    return offers, errors
