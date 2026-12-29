import html
import re
import time
from datetime import date, timedelta

import requests

UA = "Mozilla/5.0 (compatible; LakseDoPutovanja/1.0; licno poredjenje cena)"


class Fetcher:
    """Jedan po jedan zahtev po sajtu, sa pauzom između zahteva."""

    def __init__(self, gap=0.7, timeout=45):
        self.gap, self.timeout, self._next = gap, timeout, 0.0
        self.session = requests.Session()
        self.session.headers["User-Agent"] = UA

    def _get(self, url, params):
        for attempt in (0, 1):
            time.sleep(max(0.0, self._next - time.monotonic()))
            try:
                res = self.session.get(url, params=params, timeout=self.timeout)
                res.raise_for_status()
                return res
            except requests.RequestException as e:
                status = e.response.status_code if e.response is not None else 500
                if attempt or status < 500:
                    raise
                time.sleep(2)
            finally:
                self._next = time.monotonic() + self.gap

    def text(self, url, params=None):
        res = self._get(url, params)
        res.encoding = "utf-8"
        return res.text

    def bytes(self, url, limit):
        data = self._get(url, None).content
        if len(data) > limit:
            raise ValueError("Prevelik fajl")
        return data

    def json(self, url, params=None):
        return self._get(url, params).json()


def clean(value):
    text = html.unescape(re.sub(r"<[^>]+>", " ", str(value or "")))
    return re.sub(r"\s+", " ", text).strip()


def add_days(iso, n):
    return (date.fromisoformat(iso) + timedelta(days=n)).isoformat()


def days_between(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


# Sajtovi isto mesto pišu različito. Ovo ih svodi na jedno ime.
RESORTS = [(re.compile(p, re.I), name, country) for p, name, country in [
    (r"orelle", "Orelle", "Francuska"),
    (r"arc\s*1800", "Les Arcs", "Francuska"),
    (r"isola", "Isola 2000", "Francuska"),
    (r"longchamp", "Saint François Longchamp", "Francuska"),
    (r"les\s*(2|deux)\s*alpes", "Les 2 Alpes", "Francuska"),
    (r"serre.?chevalier", "Serre Chevalier", "Francuska"),
    (r"les\s*orres", "Les Orres", "Francuska"),
    (r"corbi|sybelles|sorlin", "Les Sybelles", "Francuska"),
    (r"tignes", "Tignes", "Francuska"),
    (r"val\s*thorens", "Val Thorens", "Francuska"),
    (r"auris|huez|vaujany", "Alpe d'Huez", "Francuska"),
    (r"ch[aâ]tel", "Châtel", "Francuska"),
    (r"avoriaz", "Avoriaz", "Francuska"),
    (r"valmeinier", "Valmeinier", "Francuska"),
    (r"val\s*cenis", "Val Cenis", "Francuska"),
    (r"plagne", "La Plagne", "Francuska"),
    (r"les\s*arcs", "Les Arcs", "Francuska"),
    (r"montgen", "Montgenèvre", "Francuska"),
    (r"menuires", "Les Menuires", "Francuska"),
    (r"m[eé]ribel", "Méribel", "Francuska"),
    (r"orci[eè]res", "Orcières", "Francuska"),
    (r"\bvars\b", "Vars", "Francuska"),
    (r"sestri", "Sestriere", "Italija"),
    (r"marilleva|val di sole", "Marilleva", "Italija"),
    (r"nendaz", "Nendaz", "Švajcarska"),
    (r"jahorin", "Jahorina", "Bosna i Hercegovina"),
]]


def resort_of(text):
    for pattern, name, country in RESORTS:
        if pattern.search(text or ""):
            return {"resort": name, "country": country}
    return None


CAPACITY = [re.compile(p, re.I) for p in (
    r"\b1\s*/\s*(\d{1,2})\b", r"\bMONO\s*\d/(\d)", r"\bBILO\s*(\d)\b", r"\b\dP(\d{1,2})\b",
    r"\bST[DU]?\.?\s?(\d)\b", r"za\s*(\d{1,2})\s*osob")]


def capacity_of(name):
    """Broj mesta iz naziva: "1/4", "2P6", "Std4", "MONO 2/3", "BILO 5". Inače None."""
    for pattern in CAPACITY:
        m = pattern.search(name)
        if m:
            n = int(m[1])
            return n if 1 <= n <= 14 else None
    return None
