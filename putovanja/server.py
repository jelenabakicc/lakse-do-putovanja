"""Stranica i API: python -m putovanja.server"""
import hmac
import os
import secrets
import threading
import time
from datetime import date, datetime, timedelta, timezone

from flask import Flask, g, jsonify, redirect, render_template, request, send_from_directory, session

from . import db as store
from .collect import SOURCES, collect_all
from .images import FOLDER
from .search import search
from .van import DEFAULTS

KINDS = ("bus", "avio", "own")
VAN_KEYS = ("rentPerDay", "days", "vanLiters", "carLiters", "fuel", "parking", "chains")
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
    "X-Robots-Tag": "noindex, nofollow",
}
TRIES, LOCK_SECONDS = 8, 15 * 60


def _number(value, low, high):
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if low <= n <= high else None


def read_query(args):
    try:
        day = date.fromisoformat(args.get("date", "")).isoformat()
    except ValueError:
        day = "2027-03-10"
    persons, flex = _number(args.get("persons"), 1, 20), _number(args.get("flex"), 0, 31)
    van = {k: _number(args.get(k), 0, 9999) for k in VAN_KEYS}
    return {
        "persons": int(persons or 9), "date": day, "flex": 7 if flex is None else int(flex),
        "transport": [t for t in args.get("transport", "bus,avio,own").split(",") if t in KINDS],
        "resort": args.get("resort") or None, "country": args.get("country") or None,
        "van": {k: v for k, v in van.items() if v is not None},
    }


def create_app(path=store.DEFAULT_PATH, password="", images=FOLDER):
    app = Flask(__name__)
    app.secret_key = secrets.token_bytes(32)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=4096,
                      SESSION_COOKIE_SECURE=os.environ.get("HTTPS") == "1", PERMANENT_SESSION_LIFETIME=timedelta(days=30))
    app.json.ensure_ascii = False
    fails, lock = {}, threading.Lock()

    def db():
        if "db" not in g:
            g.db = store.connect(path)
        return g.db

    @app.teardown_appcontext
    def close(_):
        if "db" in g:
            g.db.close()

    @app.before_request
    def guard():
        if not password or session.get("ok") or request.endpoint in ("login", "static_css", "font"):
            return None
        if request.path.startswith("/api/"):
            return jsonify(error="Potrebna je lozinka."), 401
        return render_template("login.html", message=""), 401

    @app.after_request
    def headers(res):
        res.headers.update(HEADERS)
        if request.endpoint in ("picture", "font") and res.status_code == 200:
            res.headers["Cache-Control"] = "private, max-age=604800"
        return res

    @app.get("/style.css")
    def static_css():
        return app.send_static_file("style.css")

    @app.get("/fonts/<name>")
    def font(name):
        return send_from_directory(app.static_folder + "/fonts", name)

    @app.get("/slike/<name>")
    def picture(name):
        return send_from_directory(images, name, mimetype="image/webp")

    @app.post("/login")
    def login():
        ip, t = request.remote_addr, time.monotonic()
        with lock:
            count, at = fails.get(ip, (0, t))
            count = 0 if t - at > LOCK_SECONDS else count
            if count >= TRIES:
                return render_template("login.html", message="Previše pokušaja. Probaj ponovo za 15 minuta."), 429
            if not password or not hmac.compare_digest(request.form.get("password", "").encode(), password.encode()):
                fails[ip] = (count + 1, t)
                return render_template("login.html", message="Pogrešna lozinka."), 401
            fails.pop(ip, None)
        session.permanent = True
        session["ok"] = True
        return redirect("/", 303)

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/search")
    def api_search():
        return jsonify(**search(store.active_offers(db()), **read_query(request.args)), status=store.status(db()))

    @app.get("/api/meta")
    def api_meta():
        offers = store.active_offers(db())
        since = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        drops = sorted((o for o in offers if o["change"] and o["change"]["by"] < 0 and o["change"]["at"] > since), key=lambda o: o["change"]["by"])
        keys = ("agency", "resort", "hotel", "unit", "start", "transport", "price", "change", "url")
        places = sorted({(o["resort"], o["country"]) for o in offers})
        return jsonify(places=[{"resort": r, "country": c} for r, c in places], van=DEFAULTS,
                       drops=[{k: o[k] for k in keys} for o in drops[:10]], status=store.status(db()))

    return app


def needs_reading(rows, hours=20):
    limit = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    return len(rows) < len(SOURCES) or min(r["at"] for r in rows) < limit


def scheduler(path=store.DEFAULT_PATH):
    """Proverava svakog sata, pa radi i kad je računar bio ugašen."""
    while True:
        try:
            db = store.connect(path)
            rows = store.status(db)
            db.close()
            if needs_reading(rows):
                collect_all(path)
        except Exception as e:
            print("Čitanje cena nije uspelo:", e, flush=True)
        time.sleep(3600)


def load_env(path):
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not line.lstrip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip())


def main():
    from waitress import serve
    load_env(store.DEFAULT_PATH.parent.parent / ".env")
    password, port = os.environ.get("SITE_PASSWORD", ""), int(os.environ.get("PORT", "8080"))
    if os.environ.get("BEHIND_PROXY") == "1" and len(password) < 10:
        raise SystemExit("Za javnu stranicu upiši SITE_PASSWORD od najmanje 10 znakova u .env")
    # Bez lozinke stranica je dostupna samo na ovom računaru.
    host = os.environ.get("HOST", "127.0.0.1") if password else "127.0.0.1"
    if os.environ.get("NO_COLLECT") != "1":
        threading.Thread(target=scheduler, daemon=True).start()
    print(f"Otvori http://localhost:{port}" + ("" if password else " (bez lozinke, samo ovaj računar)"), flush=True)
    # Iza Caddy-ja prava adresa posetioca stiže u zaglavlju. Bez ovoga bi jedan pogrešan unos zaključao sve.
    proxy = {"trusted_proxy": "*", "trusted_proxy_count": 1, "trusted_proxy_headers": {"x-forwarded-for", "x-forwarded-proto"},
             "clear_untrusted_proxy_headers": True} if os.environ.get("BEHIND_PROXY") == "1" else {}
    serve(create_app(password=password), host=host, port=port, threads=8, **proxy)


if __name__ == "__main__":
    main()
