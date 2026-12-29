"""Računica za sopstveni prevoz od Beograda. Pretpostavke su ovde da bi se lako menjale."""
import math

# Kilometri u jednom pravcu (OSRM, decembar 2026).
ROUTES = {
    "Les 2 Alpes": 1325, "Serre Chevalier": 1263, "Les Orres": 1326, "Vars": 1313, "Alpe d'Huez": 1325,
    "Montgenèvre": 1251, "Orcières": 1375, "Sestriere": 1253, "Les Sybelles": 1308, "Tignes": 1293,
    "Val Thorens": 1406, "Valmeinier": 1286, "Val Cenis": 1248, "La Plagne": 1312, "Les Arcs": 1306,
    "Les Menuires": 1397, "Méribel": 1388, "Châtel": 1318, "Avoriaz": 1335, "Nendaz": 1274,
    "Marilleva": 1032, "Jahorina": 302,
}
# Do ovih mesta najkraći put ide kroz tunel Frejus.
FREJUS = {"Les Sybelles", "Tignes", "Val Thorens", "Valmeinier", "Val Cenis", "La Plagne", "Les Arcs", "Les Menuires", "Méribel"}
# Za ova mesta putarine nisu potpune.
PARTIAL = {"Châtel", "Avoriaz", "Nendaz", "Marilleva", "Jahorina"}
NO_ALPS = {"Jahorina"}

DEFAULTS = {
    "rentPerDay": 70, "days": 9, "freeKmPerDay": 300, "extraKm": 0.10, "localKm": 100,
    "vanLiters": 9.5, "carLiters": 7, "fuel": 1.95, "parking": 0, "chains": 0,
}
# Putarine u oba pravca, u evrima. Srbija i Italija su procena.
TOLLS = {
    "van": {"srbija": 18, "hrvatska": 58.8, "slovenija": 64, "italija": 126.8, "frejus": 93.8},
    "car": {"srbija": 9, "hrvatska": 39.2, "slovenija": 32, "italija": 122.2, "frejus": 70.4},
}
VAN_SEATS = 9  # B kategorija: vozač i najviše 8 putnika


def _tolls(kind, resort):
    if resort in NO_ALPS:
        return 0
    return sum(v for k, v in TOLLS[kind].items() if k != "frejus" or resort in FREJUS)


def own_transport(resort, persons, settings=None):
    s = {**DEFAULTS, **(settings or {})}
    if resort not in ROUTES or persons < 1:
        return None
    km = 2 * ROUTES[resort] + s["localKm"]
    vans = max(1, persons // VAN_SEATS) if persons > 5 else 0
    cars = math.ceil(max(0, persons - vans * VAN_SEATS) / 5)
    lines = []
    if vans:
        lines.append(["Najam kombija", vans * s["rentPerDay"] * s["days"]])
        over = max(0, km - s["freeKmPerDay"] * s["days"])
        if over:
            lines.append([f"Doplata za {over:.0f} km preko limita", vans * over * s["extraKm"]])
        lines += [["Gorivo za kombi", vans * km * s["vanLiters"] / 100 * s["fuel"]],
                  ["Putarine i vinjete za kombi", vans * _tolls("van", resort)]]
    if cars:
        lines += [["Gorivo za svoj auto", cars * km * s["carLiters"] / 100 * s["fuel"]],
                  ["Putarine i vinjete za auto", cars * _tolls("car", resort)]]
    if s["parking"]:
        lines.append(["Parking", s["parking"] * (vans + cars)])
    if s["chains"]:
        lines.append(["Lanci i oprema", s["chains"] * (vans + cars)])
    total = sum(x for _, x in lines)
    return {"km": km, "vans": vans, "cars": cars, "lines": lines, "total": total,
            "perPerson": total / persons, "partial": resort in PARTIAL}
