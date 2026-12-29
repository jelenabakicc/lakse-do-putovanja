# lakse-do-putovanja

Poredi ponude agencija za skijanje u martu 2027. i računa ukupnu cenu za celu grupu, sa prevozom.

## Pokretanje

    python3 -m venv .venv
    .venv/bin/pip install -r requirements-dev.txt

    .venv/bin/python -m putovanja.server            # http://localhost:8080
    .venv/bin/python -m putovanja.collect           # ručno čitanje, oko 10 minuta
    .venv/bin/python -m putovanja.collect go2       # samo jedna agencija
    .venv/bin/python -m pytest

Dok server radi, cene se čitaju jednom dnevno.

Bez lozinke stranica radi samo na ovom računaru.

## Mini server

Treba mali Linux server (1 GB memorije je dovoljan) sa Docker-om i otvorenim portovima 80 i 443.
Domen nije obavezan: za adresu 203.0.113.7 može `203-0-113-7.sslip.io`.

1. Prebaciti projekat na server, zajedno sa folderom `data` da se sačuva istorija cena.
2. Napraviti `.env`:

       SITE_PASSWORD=duga-lozinka-za-prijatelje
       DOMEN=203-0-113-7.sslip.io

3. Pokrenuti:

       sudo chown -R 1000:1000 data
       docker compose up -d --build

HTTPS sertifikat se pravi sam. Cene se čitaju jednom dnevno, a posle svakog ažuriranja
prijatelji ponovo unose lozinku.

## API

- `GET /api/search`: `persons`, `date`, `flex` (± dana), `transport` (`bus,avio,own`), `resort`, `country`,
  i za kombi `rentPerDay`, `days`, `vanLiters`, `carLiters`, `fuel`, `parking`, `chains`.
- `GET /api/meta`: mesta, padovi cena u poslednjih 7 dana, podrazumevane vrednosti za kombi i stanje podataka.

## Kako radi

- `putovanja/collectors/`: po jedan čitač za Go2 Travelling, Puzzle Group, SkiBus i Ski&Fun, i raspored SkiManijaka bez cena.
- `putovanja/search.py`: pretraga i najjeftiniji raspored grupe, najviše tri apartmana. Prazan krevet se računa kao plaćen.
- `putovanja/van.py`: računica za kombi, sa pretpostavkama na vrhu fajla.
- `putovanja/db.py`: ponude i istorija cena, u `data/ponude.db`.
- `putovanja/images.py`: umanjene slike smeštaja, u `data/slike`. Go2 daje samo sliku mesta.
- Poredi se boravak, a ne polazak busa. Bus koji kreće 5.3. i vraća se 14.3. je boravak 6–13.3.
- Kad čitanje sajta nije potpuno, stare ponude ostaju, a stranica to prikazuje.

## Pravila za sajtove

Na svaki sajt ide jedan po jedan zahtev, sa pauzom. Filip Travel, Big Blue i Fibula zabranjuju
automatsku pretragu, pa se ne čitaju bez njihove dozvole. Ski&Fun `robots.txt` vraća grešku 500,
pa pravila nisu poznata. SkiBus nema `robots.txt`, a SkiManijaci dozvoljavaju čitanje, ali ne objavljuju cene. Pre šireg deljenja stranice pitati agencije.
