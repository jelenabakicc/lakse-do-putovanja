"""Čitanje cena: python -m putovanja.collect [go2 puzzle skibus skifun skimanijaci]"""
import sys
from concurrent.futures import ThreadPoolExecutor

from . import db as store
from .collectors import SOURCES
from .images import localize
from .util import Fetcher

START, END = "2027-03-01", "2027-03-31"


def read(source):
    try:
        fetch = Fetcher()
        offers, errors = source.collect(fetch, START, END)
        localize(offers, fetch)
    except Exception as e:
        offers, errors = [], [f"{type(e).__name__}: {e}"]
    return source, [o for o in offers if START <= o["start"] <= END], errors


def collect_all(path=store.DEFAULT_PATH, sources=SOURCES, log=print):
    db = store.connect(path)
    try:
        # Sajtovi se čitaju istovremeno, ali na svaki ide samo jedan zahtev u isto vreme.
        with ThreadPoolExecutor(len(sources)) as pool:
            for job in [pool.submit(read, s) for s in sources]:
                source, offers, errors = job.result()
                ok, count = store.save_run(db, source.AGENCY, offers, errors)
                log(f"{source.AGENCY}: {count} ponuda" + ("" if ok else f", nepotpuno ({len(errors)} grešaka: {errors[:1]})"), flush=True)
    finally:
        db.close()


if __name__ == "__main__":
    chosen = [s for s in SOURCES if not sys.argv[1:] or s.__name__.rsplit(".", 1)[-1] in sys.argv[1:]]
    if not chosen:
        sys.exit("Izaberi: " + ", ".join(s.__name__.rsplit(".", 1)[-1] for s in SOURCES))
    collect_all(sources=chosen)
