import io
import json
from datetime import date
from pathlib import Path

import pytest
from PIL import Image

from putovanja import collect, db as store, images
from putovanja.collectors import SOURCES, go2, puzzle, skibus, skifun, skimanijaci
from putovanja.search import best_rooms, search
from putovanja.server import create_app, needs_reading
from putovanja.util import capacity_of, resort_of
from putovanja.van import own_transport

FIX = Path(__file__).parent / "fixtures"
SERRE = "https://go2travelling.net/putovanja/villeneuve-serre-chevalier/1239/"


def text(name):
    return (FIX / name).read_text(encoding="utf-8")


def offer(**x):
    return {"agency": "A", "resort": "Les 2 Alpes", "country": "Francuska", "hotel": "H", "unit": "u", "capacity": 4,
            "start": "2027-03-06", "end": "2027-03-13", "transport": "bus", "price": 500, "oldPrice": None, "transportExtra": 0,
            "single": False, "skipass": True, "url": "https://x", "note": "", **x}


@pytest.mark.parametrize("name,n", [("Appt 2 pièces - 1/6 - NA", 6), ("OLYMPE 18 (3) - 2P6 (NA)", 6), ("Cote Brune2 F3 - Std4 (NA)", 4),
                                    ("ARTUIK - MONO 2/3 (NA)", 3), ("ARTUIK - BILO 5 (NA)", 5), ("Studio Tyrol 68", None)])
def test_capacity(name, n):
    assert capacity_of(name) == n


def test_resort_names_match():
    assert resort_of("France - Les 2 Alpes") == resort_of("les deux alpes")
    assert resort_of("Nepoznato") is None


def test_go2_free_places_stay_dates_and_unknown_bus():
    offers = go2.parse_trip(text("go2-serre.html"), SERRE)
    march = [o for o in offers if o["start"].startswith("2027-03") and o["transport"] == "bus"]
    assert sorted(o["price"] for o in march) == [419, 479, 489, 529, 559]
    assert {(o["start"], o["end"], o["transportExtra"]) for o in march} == {("2027-03-06", "2027-03-13", None)}
    with pytest.raises(ValueError, match="cenovnika"):
        go2.parse_trip("<p>prazno</p>", SERRE)


def test_go2_bus_price_is_read():
    page = text("go2-serre.html").replace("(ac, tv, dvd) -", "(ac, tv, dvd) - 120€, plaćanje u agenciji -")
    assert {o["transportExtra"] for o in go2.parse_trip(page, SERRE) if o["transport"] == "bus"} == {120}


def test_puzzle_sold_out_own_transport_and_skipass():
    data = json.loads(text("puzzle-l2a.json"))
    offers = puzzle.parse_arrangement(data)
    first = [o for o in offers if o["start"] == "2027-03-06"]
    assert sorted((o["capacity"], o["price"]) for o in first if o["transport"] == "bus") == [(4, 590), (5, 570), (6, 550)]
    assert next(o for o in first if o["transport"] == "own" and o["capacity"] == 4)["price"] == 540
    assert all(o["skipass"] for o in offers)
    data["data"]["departures"][0]["transportation"] = "Autobus"
    data["data"]["price_includes"] = "Prevoz + popust na ski pass"
    assert any(o["transport"] == "bus" and not o["skipass"] for o in puzzle.parse_arrangement(data) if o["start"] == "2027-03-06")
    data["data"]["departures"][0]["transportation"] = "Raketa"
    with pytest.raises(ValueError, match="nepoznat prevoz"):
        puzzle.parse_arrangement(data)


def test_skifun_price_per_person_and_missing_parts():
    period = {"arrangement_id": 67, "destination": 115, "date_from": "2027-03-06", "date_to": "2027-03-13"}
    offers = skifun.parse_products(json.loads(text("skifun-l2a-4.json")), skifun.GROUPS[0], period, 4, "Les 2 Alpes")
    assert next(o for o in offers if "Brune" in o["hotel"])["price"] == 623.9
    assert all(o["transportExtra"] == 0 and o["skipass"] for o in offers)
    bare = {"records": [{"name": "H", "units": [{"name": "u", "total_price_obligatory_on_reservation": 400}]}]}
    o = skifun.parse_products(bare, skifun.GROUPS[0], period, 4, "Les 2 Alpes")[0]
    assert o["transportExtra"] is None and not o["skipass"]


def test_rooms_for_group():
    four, five, six = offer(unit="4", price=600), offer(unit="5", capacity=5), offer(unit="6", capacity=6, price=550)
    assert best_rooms([four, five, six], 9)["total"] == 4 * 600 + 5 * 500
    assert best_rooms([four, five, six], 10)["total"] == 5000
    assert [r["unit"] for r in best_rooms([{**five, "single": True}, four, six], 10)["rooms"]] != ["5", "5"]
    assert best_rooms([offer(capacity=6)], 9)["empty"] == 3
    assert best_rooms([offer(capacity=2)], 9) is None
    assert best_rooms([offer(capacity=None)], 4) is None
    assert best_rooms([offer(capacity=6, price=100, transportExtra=10)], 5)["total"] == 650  # prazan krevet ne plaća bus


def test_van_nine_fit_ten_need_a_car():
    nine, ten = own_transport("Les 2 Alpes", 9), own_transport("Les 2 Alpes", 10)
    assert (nine["vans"], nine["cars"], ten["vans"], ten["cars"]) == (1, 0, 1, 1)
    assert nine["total"] == pytest.approx(630 + 5 + 2750 * 0.095 * 1.95 + 267.6)
    assert own_transport("Nepoznato", 9) is None


def test_search_puts_incomplete_last_and_filters():
    offers = [offer(agency="B", price=100, transportExtra=None), offer(agency="C", price=90, skipass=False), offer(), offer(start="2027-03-20", end="2027-03-27")]
    q = {"persons": 8, "date": "2027-03-06", "flex": 2, "transport": ["bus"]}
    assert [(r["agency"], len(r["missing"])) for r in search(offers, **q)["results"]] == [("A", 0), ("C", 1), ("B", 1)]
    assert search(offers, **{**q, "transport": ["avio"]})["results"] == []


def test_history_sold_out_and_failed_read(tmp_path):
    db = store.connect(tmp_path / "a.db")
    store.save_run(db, "A", [offer(), offer(unit="v")], [], "2027-01-01T00:00:00Z")
    store.save_run(db, "A", [offer(price=410)], [], "2027-01-02T00:00:00Z")
    assert [(o["unit"], o["change"]["by"]) for o in store.active_offers(db)] == [("u", -90)]
    store.save_run(db, "A", [], ["HTTP 500"], "2027-01-03T00:00:00Z")
    assert len(store.active_offers(db)) == 1 and store.status(db)[0]["ok"] is False


def test_broken_source_does_not_stop_others(tmp_path):
    class Good:
        AGENCY = "A"
        collect = staticmethod(lambda f, s, e: ([offer()], []))

    class Bad:
        AGENCY = "B"
        collect = staticmethod(lambda f, s, e: 1 / 0)

    collect.collect_all(tmp_path / "a.db", [Bad, Good], log=lambda *a, **k: None)
    assert [(s["agency"], s["ok"]) for s in store.status(store.connect(tmp_path / "a.db"))] == [("A", True), ("B", False)]


def test_api_password_search_and_lockout(tmp_path):
    path = tmp_path / "a.db"
    store.save_run(store.connect(path), "A", [offer()], [])
    client = create_app(path, "tajna").test_client()
    assert client.get("/api/search").status_code == 401
    assert client.get("/static/app.js").status_code == 401
    assert client.get("/style.css").status_code == 200
    assert client.post("/login", data={"password": "x"}).status_code == 401
    assert client.post("/login", data={"password": "tajna"}).status_code == 303
    res = client.get("/api/search?persons=8&date=2027-03-06")
    assert res.json["results"][0]["total"] == 4000 and "default-src 'self'" in res.headers["Content-Security-Policy"]
    assert client.get("/api/search?persons=abc&date=2027-99-99&flex=x").status_code == 200
    assert client.get("/api/meta").json["van"]["rentPerDay"] == 70
    other = create_app(path, "tajna").test_client()
    assert [other.post("/login", data={"password": "x"}).status_code for _ in range(9)] == [401] * 8 + [429]
    assert other.post("/login", data={"password": "tajna"}).status_code == 429


def test_needs_reading():
    assert needs_reading([])
    assert needs_reading([{"at": "2020-01-01T00:00:00Z"}] * len(SOURCES))
    assert not needs_reading([{"at": store.now()}] * len(SOURCES))


def test_price_says_what_it_includes():
    q = {"persons": 4, "date": "2027-03-06", "flex": 0}
    one = lambda kind, **x: search([offer(transport=kind, **x)], transport=[kind], **q)["results"][0]
    assert one("bus")["includes"] == ["smeštaj", "ski pas", "bus"] and one("bus")["withTransport"]
    unknown = one("bus", transportExtra=None, skipass=False)
    assert unknown["includes"] == ["smeštaj"] and not unknown["withTransport"]
    own = one("own")
    assert own["includes"][-1] == "auto" and own["stayPerPerson"] == 500 and own["perPerson"] > 500


def test_images_are_shrunk_and_failures_keep_offer(tmp_path):
    raw = io.BytesIO()
    Image.new("RGB", (1500, 1500), "red").save(raw, "PNG")

    class Fetch:
        def bytes(self, url, limit):
            if "lose" in url:
                raise ValueError
            return raw.getvalue()

    ok = "https://mcdn.pro/a.png"
    offers = [offer(image=u) for u in (ok, "https://mcdn.pro/lose.png", "https://drugde.example/a.png", None)]
    images.localize(offers, Fetch(), tmp_path)
    assert [bool(o["image"]) for o in offers] == [True, False, False, False]
    with Image.open(tmp_path / offers[0]["image"]) as im:
        assert im.size == images.SIZE
    path = tmp_path / "a.db"
    store.connect(path)
    client = create_app(path, "tajna", tmp_path).test_client()
    assert client.get("/slike/" + offers[0]["image"]).status_code == 401
    client.post("/login", data={"password": "tajna"})
    assert client.get("/slike/" + offers[0]["image"]).mimetype == "image/webp"
    assert client.get("/slike/..%2fa.db").status_code == 404


def test_puzzle_images_come_from_accommodation():
    class Fetch:
        def json(self, url):
            if url.endswith("/nema"):
                raise ValueError
            return {"data": {"image": "data:image/jpeg;base64,AAAA"}}

    offers = [offer(place="ima"), offer(place="nema"), offer(place=None)]
    puzzle.add_images(offers, Fetch())
    assert [bool(o["image"]) for o in offers] == [True, False, False]


ORCIERES = "https://www.skibus.rs/aranzmani/francuska/orcieres/orcieres-13-20-mart-2027/"
LONGCHAMP = "https://www.skibus.rs/aranzmani/francuska/x/le-grand-domain-saint-francois-longchamp-i-valmorel-13-20-mart-2027/"


def test_skibus_prices_empty_beds_and_photos():
    offers = skibus.parse_trip(text("skibus-orcieres.html"), ORCIERES, today=date(2026, 12, 29))
    orion = {(o["unit"], o["capacity"]): o["price"] for o in offers if "Orion" in o["hotel"]}
    assert orion["10-krevetni 3P apartman", 10] == 399 and orion["10-krevetni 3P apartman", 9] == 409
    assert orion["8-krevetni 3P apartman", 6] == 464
    assert {(o["resort"], o["start"], o["end"], o["skipass"]) for o in offers} == {("Orcières", "2027-03-13", "2027-03-20", True)}
    assert all(("Orion" in o["hotel"]) == ("Orion" in o["image"]) for o in offers)
    best = search(offers, persons=9, date="2027-03-13", flex=0, transport=["bus"])["results"][0]
    assert best["total"] == 9 * 409 and best["empty"] == 0


def test_skibus_expired_first_minute():
    def cheapest(day):
        return min(o["price"] for o in skibus.parse_trip(text("skibus-longchamp.html"), LONGCHAMP, today=day))

    assert cheapest(date(2026, 12, 20)) == 419 and cheapest(date(2026, 12, 29)) == 459
    offers = skibus.parse_trip(text("skibus-longchamp.html").replace("40 evra", ""), LONGCHAMP, today=date(2026, 12, 29))
    result = search(offers, persons=9, date="2027-03-13", flex=0, transport=["bus"])["results"][0]
    assert "istekla" in result["missing"][0]
    with pytest.raises(ValueError, match="cenovnika"):
        skibus.parse_trip("<p>prazno</p>", ORCIERES)


def test_offers_without_price_are_listed_separately(tmp_path):
    offers = skimanijaci.parse_schedule(text("skimanijaci.html"))
    march = [o for o in offers if o["start"].startswith("2027-03")]
    assert [(o["resort"], o["start"], o["end"]) for o in march] == [
        ("Thyon", "2027-03-06", "2027-03-13"), ("Val Gardena", "2027-03-06", "2027-03-13"),
        ("Serre Chevalier", "2027-03-13", "2027-03-20"), ("Les 2 Alpes", "2027-03-20", "2027-03-27")]
    db = store.connect(tmp_path / "a.db")
    assert store.save_run(db, "SkiManijaci", march, []) == (True, 4)
    found = search(store.active_offers(db) + [offer()], persons=4, date="2027-03-10", flex=7, transport=["bus"])
    assert len(found["results"]) == 1 and len(found["onRequest"]) == 3
