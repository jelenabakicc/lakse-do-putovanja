"""Slike se umanjuju i čuvaju lokalno, da stranica bude brza i da se tuđi sajtovi ne opterećuju pri svakom otvaranju."""
import base64
import hashlib
import io
from urllib.parse import urlsplit

from PIL import Image, ImageOps

from .db import DEFAULT_PATH

FOLDER = DEFAULT_PATH.parent / "slike"
HOSTS = {"topski.aibc-robotics.com", "mcdn.pro", "go2travelling.net", "www.skibus.rs"}
MAX_BYTES, SIZE = 12_000_000, (720, 480)


def thumbnail(raw):
    with Image.open(io.BytesIO(raw)) as im:
        if im.width * im.height > 60_000_000:
            raise ValueError("Prevelika slika")
        im = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), SIZE, Image.Resampling.LANCZOS)
        out = io.BytesIO()
        im.save(out, "WEBP", quality=78)
        return out.getvalue()


def _load(source, fetch):
    if source.startswith("https://"):
        if urlsplit(source).hostname not in HOSTS:
            raise ValueError("Nepoznat izvor slike")
        return fetch.bytes(source, MAX_BYTES)
    return base64.b64decode(source.split(",", 1)[-1])


def localize(offers, fetch, folder=FOLDER):
    """Zamenjuje izvor slike nazivom lokalnog fajla. Ponuda bez slike i dalje važi."""
    folder.mkdir(parents=True, exist_ok=True)
    done = {}
    for o in offers:
        source = o.get("image")
        if not source:
            continue
        if source not in done:
            name = hashlib.sha1(source.encode()).hexdigest()[:20] + ".webp"
            try:
                if not (folder / name).exists():
                    data = thumbnail(_load(source, fetch))
                    (folder / name).write_bytes(data)
                done[source] = name
            except Exception as e:
                print(f"Slika preskočena: {type(e).__name__}", flush=True)
                done[source] = None
        o["image"] = done[source]
    return offers
