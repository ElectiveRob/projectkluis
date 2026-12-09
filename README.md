# Projectkluis

Een gedeelde lijst van grote uitgaven voor twee personen: een nieuwe auto, een airco, een thuisbatterij, de cv-ketel of een nieuwe keuken. Per project leg je vast hoe urgent het is, wat het ongeveer kost, welke offertes er zijn, wat de plus- en minpunten zijn en, bij verduurzaming, in hoeveel jaar het zich terugverdient.

* **Mobile first** web-app, ook te installeren op je beginscherm (PWA-manifest).
* **Eén Docker container** met een SQLite-database op een volume, dus data blijft bewaard.
* **REST API met OpenAPI-documentatie** en persoonlijke API-tokens, zodat een AI-agent kan meekijken en meewerken. De web-app gebruikt zelf dezelfde API.

## Snel starten met Docker

```bash
git clone https://github.com/ElectiveRob/projectkluis.git
cd projectkluis
docker compose up -d --build
```

Open daarna <http://localhost:8000> (of `http://<ip-van-je-server>:8000` vanaf je telefoon).

1. De eerste keer maak je je eigen account aan.
2. Ga naar **Instellingen → Gebruikers → Gebruiker toevoegen** om het tweede account aan te maken.
3. Klaar. Jullie zien allebei dezelfde lijst.

### Bijwerken

```bash
git pull
docker compose up -d --build
```

De data staat in het Docker-volume `projectkluis-data` en blijft behouden bij bijwerken, herstarten of opnieuw aanmaken van de container.

### Back-up

* **Snel:** Instellingen → Back-up → *Exporteer JSON* (alle projecten, offertes, punten).
* **Volledig** (database en bijlagen):

  ```bash
  docker run --rm -v projectkluis_projectkluis-data:/data -v "$PWD":/backup alpine \
    tar czf /backup/projectkluis-backup.tgz -C /data .
  ```

  Controleer de exacte volumenaam met `docker volume ls`.

### Instellingen

Via `environment` in `docker-compose.yml`:

| Variabele | Standaard | Betekenis |
|---|---|---|
| `PK_SESSION_DAYS` | `30` | Hoe lang je ingelogd blijft in de web-app |
| `PK_MAX_UPLOAD_MB` | `20` | Maximale grootte van een offerte-bijlage |
| `PK_DATA_DIR` | `/data` | Map voor database en bijlagen (in de container) |

Wil je liever een map op je server dan een Docker-volume? Vervang dan `projectkluis-data:/data` door bijvoorbeeld `./data:/data` en zorg dat die map schrijfbaar is voor gebruiker 1000 (`sudo chown 1000:1000 data`).

### Beheer vanaf de commandline

```bash
docker compose exec projectkluis python -m app.cli list-users
docker compose exec projectkluis python -m app.cli reset-password jij@example.com
docker compose exec projectkluis python -m app.cli create-user "Naam" naam@example.com
```

### Buiten de deur gebruiken

De app heeft een login met gehashte wachtwoorden (bcrypt), tokens die je kunt intrekken en een limiet op mislukte inlogpogingen. Zet hem toch niet direct op internet (geen poort openzetten op je router), maar:

* gebruik hem thuis of via een VPN (bijvoorbeeld Tailscale of WireGuard), of
* zet er een reverse proxy met HTTPS voor (Caddy, Traefik, Nginx Proxy Manager).

## Wat zit erin (versie 0.1, MVP)

| Onderdeel | Wat je kunt |
|---|---|
| Projecten | Titel, categorie (auto, huis, duurzaam, overig), omschrijving, link, status (idee, uitzoeken, offertes, gepland, bezig, klaar, afgevallen), gewenste datum of omschrijving ("voor de zomer") |
| Prioriteit | Urgentie (moet, binnenkort, wens). De lijst sorteert op urgentie, dan datum, en toont een rangnummer |
| Kosten | Raming met minimum en maximum; offertes met leverancier, bedrag, datum, geldig tot, notitie en PDF/foto-bijlage; één offerte markeren als gekozen |
| Afweging | Plus- en minpunten met gewicht (1-3) en een saldo |
| Duurzaamheid | Investering, subsidie, besparing per jaar en levensduur; berekent terugverdientijd en netto opbrengst over de levensduur |
| Overzicht (API) | `GET /api/v1/summary` geeft geplande uitgaven per jaar, uitgesplitst naar moet, binnenkort en wens; aantallen per status; top-prioriteiten. Handig voor een agent; de web-app opent direct op de projectenlijst |
| Samen | Meerdere accounts op één gedeelde lijst; per project zie je wie het aanmaakte en als laatste wijzigde |
| API | REST API onder `/api/v1`, documentatie op `/api/docs`, persoonlijke API-tokens |
| Back-up | JSON-export van alles |

**Rekenregels**

* *Verwachte kosten* = gekozen offerte, anders je eigen raming (min-max), anders de bandbreedte van de offertes.
* *Terugverdientijd* (jaren) = (investering − subsidie) / besparing per jaar. Laat je de investering leeg, dan wordt de gekozen offerte gebruikt, of anders het midden van de raming.
  Voorbeeld: thuisbatterij € 6.000, geen subsidie, € 600 besparing per jaar → 10 jaar.
* Bedragen worden opgeslagen in hele centen om afrondingsfouten te voorkomen.

## API voor een agent

* Documentatie (Swagger): `http://<host>:8000/api/docs`
* Specificatie: `http://<host>:8000/api/openapi.json`
* Maak een token in **Instellingen → API-tokens** en stuur het mee als `Authorization: Bearer pk_...`.

Voorbeelden:

```bash
TOKEN=pk_...

# Overzicht met totalen per jaar en top-prioriteiten
curl -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/v1/summary

# Open projecten op prioriteit
curl -H "Authorization: Bearer $TOKEN" "http://localhost:8000/api/v1/projects?open_only=true"

# Project aanmaken met terugverdientijd
curl -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  http://localhost:8000/api/v1/projects -d '{
    "title": "Thuisbatterij",
    "category": "sustainable",
    "urgency": "soon",
    "cost_min_cents": 500000,
    "cost_max_cents": 700000,
    "sustainability": {"annual_savings_cents": 60000, "lifetime_years": 15}
  }'

# Offerte toevoegen en meteen als gekozen markeren
curl -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  http://localhost:8000/api/v1/projects/1/quotes \
  -d '{"supplier": "Installateur BV", "amount_cents": 589900, "chosen": true}'
```

| Endpoint | Doel |
|---|---|
| `GET /api/v1/summary` | Totalen per jaar en top-prioriteiten |
| `GET/POST /api/v1/projects` | Lijst (filter op `category`, `status`, `urgency`, `open_only`, `q`; sorteer met `sort`) en aanmaken |
| `GET/PATCH/DELETE /api/v1/projects/{id}` | Eén project met offertes, punten en terugverdientijd |
| `POST/PATCH/DELETE /api/v1/projects/{id}/quotes[/{quote_id}]` | Offertes |
| `PUT/GET/DELETE /api/v1/projects/{id}/quotes/{quote_id}/attachment` | Bijlage (PDF of foto) |
| `POST/PATCH/DELETE /api/v1/projects/{id}/pros-cons[/{item_id}]` | Plus- en minpunten |
| `PUT/DELETE /api/v1/projects/{id}/sustainability` | Duurzaamheidsgegevens |
| `GET /api/v1/export` | Alles als JSON |
| `/api/v1/tokens`, `/api/v1/users`, `/api/v1/auth/*` | Tokens, gebruikers en inloggen |

## Ontwikkelen zonder Docker

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload        # http://localhost:8000, data in ./data
pytest                               # tests
```

**Opbouw:** FastAPI + SQLAlchemy + SQLite (`app/`), een kleine JavaScript-app zonder build-stap (`static/`), tests in `tests/`.

## Volgende stappen

Bewust nog niet in deze versie: automatische prioriteitsscore, ieder een eigen score geven, werkelijke kosten na afronding, opties vergelijken binnen een project, besparing in kWh/m³, koppeling met energiedata (bijv. Homey), spaardoelen en budgetten, activiteitenlog, terugkerend onderhoud met herinneringen, JSON-import en een MCP-server bovenop de API. Databasemigraties (Alembic) komen erbij zodra het datamodel gaat veranderen.
