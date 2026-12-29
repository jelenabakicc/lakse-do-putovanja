import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "ponude.db"
SCHEMA = """
CREATE TABLE IF NOT EXISTS offers(key TEXT PRIMARY KEY, agency TEXT NOT NULL, json TEXT NOT NULL, seen TEXT NOT NULL, active INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS prices(key TEXT NOT NULL, at TEXT NOT NULL, price REAL NOT NULL);
CREATE INDEX IF NOT EXISTS prices_key ON prices(key, at);
CREATE TABLE IF NOT EXISTS runs(agency TEXT NOT NULL, at TEXT NOT NULL, ok INTEGER NOT NULL, count INTEGER NOT NULL, errors TEXT NOT NULL);
"""


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def connect(path=DEFAULT_PATH):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(SCHEMA)
    return db


def key_of(o):
    parts = (o[k] for k in ("agency", "resort", "hotel", "unit", "capacity", "start", "end", "transport"))
    return hashlib.sha1("|".join("" if p is None else str(p) for p in parts).encode()).hexdigest()[:16]


def save_run(db, agency, offers, errors, at=None):
    at = at or now()
    # Nepotpuno čitanje ne sme da proglasi postojeće ponude rasprodatim.
    ok = bool(offers) and not errors
    unique = {}
    for o in offers:
        k = key_of(o)
        if k not in unique or (o["price"] or 0) < (unique[k]["price"] or 0):
            unique[k] = o
    with db:
        if ok:
            db.execute("UPDATE offers SET active=0 WHERE agency=?", (agency,))
        for k, o in unique.items():
            db.execute("INSERT INTO offers VALUES(?,?,?,?,1) ON CONFLICT(key) DO UPDATE SET json=excluded.json, seen=excluded.seen, active=1",
                       (k, agency, json.dumps(o, ensure_ascii=False), at))
            if o["price"] is None:
                continue
            last = db.execute("SELECT price FROM prices WHERE key=? ORDER BY at DESC LIMIT 1", (k,)).fetchone()
            if last is None or abs(last["price"] - o["price"]) >= 0.5:
                db.execute("INSERT INTO prices VALUES(?,?,?)", (k, at, o["price"]))
        db.execute("INSERT INTO runs VALUES(?,?,?,?,?)", (agency, at, int(ok), len(unique), json.dumps(errors[:20], ensure_ascii=False)))
    return ok, len(unique)


def active_offers(db):
    history = {}
    for r in db.execute("SELECT p.key, p.at, p.price FROM prices p JOIN offers o ON o.key=p.key WHERE o.active=1 ORDER BY p.at"):
        history.setdefault(r["key"], []).append(r)
    out = []
    for r in db.execute("SELECT key, json, seen FROM offers WHERE active=1"):
        h = history.get(r["key"], [])
        change = {"by": h[-1]["price"] - h[-2]["price"], "at": h[-1]["at"]} if len(h) > 1 else None
        out.append({**json.loads(r["json"]), "seen": r["seen"], "change": change})
    return out


def status(db):
    rows = db.execute("SELECT r.* FROM runs r JOIN (SELECT agency, MAX(at) at FROM runs GROUP BY agency) m ON m.agency=r.agency AND m.at=r.at ORDER BY r.agency")
    return [{**dict(r), "ok": bool(r["ok"]), "errors": json.loads(r["errors"])} for r in rows]
