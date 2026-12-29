from collections import defaultdict

from .util import days_between
from .van import own_transport

MAX_UNITS = 3


def _seat(o):
    return o["price"] + (o["transportExtra"] or 0)


def best_rooms(offers, persons):
    """Najjeftiniji raspored grupe po smeštajima. Prazan krevet se računa kao plaćen."""
    by_cap = defaultdict(list)
    for o in offers:
        if o["capacity"]:
            by_cap[o["capacity"]].append(o)
    # Jedinstven stan može da se uzme jednom, pa ostaju najviše MAX_UNITS najjeftinijih po veličini.
    pool = [o for group in by_cap.values() for o in sorted(group, key=_seat)[:MAX_UNITS]]
    best = None

    def walk(first, left, picked, cost):
        nonlocal best
        if left <= 0:
            if best is None or (round(cost, 2), -left) < (round(best["total"], 2), best["empty"]):
                best = {"rooms": list(picked), "total": cost, "empty": -left}
            return
        if len(picked) == MAX_UNITS:
            return
        for i in range(first, len(pool)):
            o = pool[i]
            price = o["price"] * o["capacity"] + (o["transportExtra"] or 0) * min(left, o["capacity"])
            walk(i + 1 if o["single"] else i, left - o["capacity"], picked + [o], cost + price)

    walk(0, persons, [], 0)
    return best


ROOM_FIELDS = ("hotel", "unit", "capacity", "price", "oldPrice", "transportExtra", "note", "change", "url", "image", "imageOf", "onSite")


def search(offers, persons, date, flex, transport, resort=None, country=None, van=None):
    groups = defaultdict(list)
    for o in offers:
        if ((o["transport"] in transport or o["price"] is None) and (not resort or o["resort"] == resort)
                and (not country or o["country"] == country) and abs(days_between(date, o["start"])) <= flex):
            groups[o["agency"], o["resort"], o["start"], o["end"], o["transport"]].append(o)
    results, skipped, on_request = [], [], []
    for (agency, place, start, end, kind), group in groups.items():
        head = {"agency": agency, "resort": place, "country": group[0]["country"], "start": start, "end": end,
                "nights": days_between(start, end), "transport": kind, "url": group[0]["url"]}
        if group[0]["price"] is None:
            on_request.append({**head, "note": group[0]["note"]})
            continue
        best = best_rooms(group, persons)
        if not best:
            skipped.append(head)
            continue
        ride = own_transport(place, persons, van) if kind == "own" else None
        total, rooms = best["total"] + (ride["total"] if ride else 0), best["rooms"]
        # Kad u ceni nešto nedostaje, iznos nije uporediv i to mora da se vidi.
        missing = [text for text, on in (
            ("Cena prevoza nije objavljena i nije uračunata.", any(r["transportExtra"] is None for r in rooms)),
            ("Ski pas nije uračunat.", any(not r["skipass"] for r in rooms)),
            ("Objavljena cena je istekla, a nova nije navedena.", any(r.get("expired") for r in rooms)),
            ("Putarine za ovo mesto nisu potpune.", kind == "own" and (not ride or ride["partial"])),
        ) if on]
        ride_name = {"bus": "bus", "avio": "avion"}.get(kind) or (" i ".join(n for n, on in (("kombi", ride["vans"]), ("auto", ride["cars"])) if on) if ride else None)
        with_ride = bool(ride_name) and all(r["transportExtra"] is not None for r in rooms)
        includes = ["smeštaj"] + ["ski pas"] * all(r["skipass"] for r in rooms) + [ride_name] * with_ride
        results.append({**head, "includes": includes, "rideName": ride_name, "withTransport": with_ride,
                        "stayPerPerson": best["total"] / persons if kind == "own" else None, "url": rooms[0]["url"], "total": total, "perPerson": total / persons, "empty": best["empty"],
                        "ride": ride, "missing": missing, "rooms": [{k: r.get(k) for k in ROOM_FIELDS} for r in rooms]})
    results.sort(key=lambda r: (bool(r["missing"]), r["total"]))
    on_request.sort(key=lambda r: (r["start"], r["resort"]))
    return {"results": results, "skipped": skipped, "onRequest": on_request}
