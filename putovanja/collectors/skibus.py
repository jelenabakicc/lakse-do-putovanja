import html
import re
from datetime import date
from urllib.parse import urljoin

from ..util import clean, resort_of

AGENCY = "SkiBus"
BASE = "https://www.skibus.rs/"
INDEX = BASE + "paketi-skijanje/spisak-aranzmana-po-terminima-2026-2/"
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "maj": 5, "jun": 6, "jul": 7, "avg": 8, "sep": 9, "okt": 10, "nov": 11, "dec": 12}
TERM = re.compile(r"-(\d\d)-(\d\d)-mart-(\d{4})")
PRICE = re.compile(r"Smeštaj u (\d+)-krevetn\w+\s+(.*?)\s*\+\s*prevoz\s*\+(.*)[-–]\s*(\d[\d ]*?)\s*ev\s?ra", re.I)
OPTION = re.compile(r"^\W*Opcija(?: smeštaja)?\s*\d\s*[:\-–]\s*(.+)", re.I)
MEMBER = "SkiBus je udruženje, pa godišnja članarina od 15 € po osobi nije uračunata."


def trip_links(page):
    out = {}
    for href, label in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', page):
        label = clean(label)
        if TERM.search(href) and "prevoz bus" in label:
            out[urljoin(INDEX, href).replace("//skibus.rs", "//www.skibus.rs")] = label
    return out


def _lines(page):
    page = re.sub(r"<(script|style)[\s\S]*?</\1>", " ", page)
    page = re.sub(r"</(?:p|div|li|h\d|tr)>|<br[^>]*>", "\n", page)
    return [re.sub(r"\s+", " ", line).strip() for line in html.unescape(re.sub(r"<[^>]+>", " ", page)).split("\n")]


def _hotel(text):
    text = re.sub(r"\(.*?\)|\s[-–]?\s*u (?:mestu|naselju).*", " ", text)
    return re.sub(r"\s+", " ", re.sub(r"^\W*Rezidencij\w\s*[-–]?\s*", "", text)).strip(" :-–")


def _unit(beds, kind):
    kind = re.sub(r"studij\w*", "studio", re.sub(r"apartman\w*", "apartman", kind))
    return f"{beds}-krevetni {kind}"


def _numbers(text):
    return [int(n) for n in text.split("/")]


def _surcharges(line):
    """"7 / 6 osoba u 8-krevetnom apartmanu - 15 / 35 evra" -> 8, {7: 15, 6: 35}"""
    beds = re.search(r"(\d+)-krevetn", line)
    people = re.search(r"(\d+(?:\s*/\s*\d+)*)\s*osob", line)
    money = re.search(r"(\d+(?:\s*/\s*\d+)*)\s*ev\s?ra", line)
    if not (beds and people and money):
        return None
    return int(beds[1]), dict(zip(_numbers(people[1]), _numbers(money[1])))


def _expiry(text, start, today):
    """Vraća (koliko je cena porasla, da li je istekla bez nove cene, napomena)."""
    m = re.search(r"cen[ae] važ[ei]\b.{0,40}?\bdo (\d{1,2})\. ?([a-z]{3})[a-z]*\.? ?(\d{4})?", text, re.I)
    if not m:
        first = re.search(r"first minute cena", text, re.I)
        return 0, False, "„First minute“ cena. Na sajtu ne piše do kada važi." if first else ""
    trip, month = date.fromisoformat(start), MONTHS[m[2].lower()]
    year = int(m[3]) if m[3] else trip.year - (month > trip.month)
    until = date(year, month, int(m[1]))
    if today <= until:
        return 0, False, f"Cena važi do {until:%d.%m.%Y}."
    more = re.search(r"uvećava\w*(?: se)? za (\d+) ev", text[m.end():m.end() + 200], re.I)
    if more:
        return int(more[1]), False, f"„First minute“ je istekao {until:%d.%m.%Y}, pa je dodato {more[1]} €."
    return 0, True, f"Objavljena cena je važila do {until:%d.%m.%Y}."


def _images(page, folder):
    found = re.findall(rf'<img[^>]+src="([^"]*Uploads/{folder}/[^"]+)"', page)
    # Umanjena slika je premala, a original stoji u istom folderu.
    return [urljoin(BASE, re.sub(r"_resampled/[A-Za-z]+\d+-", "", html.unescape(s)).replace(" ", "%20")) for s in found]


def _image_for(hotel, images, only):
    words = {w for w in re.findall(r"\w{5,}", hotel.lower())}
    match = [i for i in images if any(w in i.lower() for w in words)]
    return next(iter(match or (images if only else [])), None)


def parse_trip(page, url, label="", today=None):
    d1, d2, year = TERM.search(url).groups()
    start, end = f"{year}-03-{d1}", f"{year}-03-{d2}"
    place = resort_of(label or url.replace("-", " ")) or {
        "resort": label.split(",")[0], "country": url.split("/aranzmani/")[1].split("/")[0].capitalize()}
    lines = _lines(page)
    first = next((i for i, line in enumerate(lines) if re.search(r"CENA paketa", line)), None)
    if first is None:
        raise ValueError(f"SkiBus: nema cenovnika na {url}")
    last = next((i for i, line in enumerate(lines) if i > first and "Pogledajte smeštaj" in line), len(lines))
    lines = lines[first:last]
    added, expired, note = _expiry(" ".join(lines), start, today or date.today())
    options = [{"hotel": "Smeštaj po rasporedu agencije", "units": [], "extra": {}}]
    for line in lines:
        option, price = OPTION.match(line), PRICE.search(line)
        if option:
            options.append({"hotel": _hotel(option[1]), "units": [], "extra": {}})
        elif price:
            amount = int(price[4].replace(" ", ""))
            if not 150 <= amount <= 3000:
                raise ValueError(f"SkiBus: čudna cena {amount} na {url}")
            options[-1]["units"].append((int(price[1]), price[2], amount, bool(re.search(r"ski\s?pas", price[3], re.I))))
        elif found := _surcharges(line):
            options[-1]["extra"].setdefault(found[0], {}).update(found[1])
    options = [o for o in options if o["units"]]
    if not options:
        raise ValueError(f"SkiBus: cenovnik nije pročitan na {url}")
    images, views, offers = _images(page, "smestaj"), _images(page, "Ski-centri"), []
    for o in options:
        image = _image_for(o["hotel"], images, len(options) == 1)
        for beds, kind, amount, skipass in o["units"]:
            prices, previous = {beds: 0}, 0
            # Doplata raste kad je ljudi manje. Ako ne raste, na sajtu je greška u kucanju i ne koristi se.
            for people, extra in sorted(o["extra"].get(beds, {}).items(), reverse=True):
                if people >= beds:
                    continue
                if extra <= previous:
                    break
                prices[people] = previous = extra
            for people, extra in prices.items():
                offers.append({
                    "agency": AGENCY, **place, "hotel": o["hotel"], "unit": _unit(beds, kind), "capacity": people,
                    "start": start, "end": end, "price": amount + extra + added, "oldPrice": None,
                    "transport": "bus", "transportExtra": 0, "single": False, "skipass": skipass, "expired": expired,
                    "url": url, "note": " ".join(filter(None, (note, MEMBER))), "onSite": None,
                    "image": image or next(iter(views), None), "imageOf": "smestaj" if image else "mesto",
                })
    return offers


def collect(fetch, start, end):
    links = trip_links(fetch.text(INDEX))
    offers, errors = [], [] if links else ["SkiBus: spisak aranžmana je prazan"]
    for url, label in links.items():
        try:
            offers += parse_trip(fetch.text(url), url, label)
        except Exception as e:  # jedna pokvarena stranica ne sme da obori ostale
            errors.append(f"{type(e).__name__}: {e}")
    return offers, errors
