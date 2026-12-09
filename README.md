# Projectkluis

Een gedeelde lijst van grote uitgaven voor twee personen: een nieuwe auto, een airco, een thuisbatterij, de cv-ketel of een nieuwe keuken. Per project leg je vast hoe urgent en waardevol het is, wat het ongeveer kost, welke offertes er zijn, wat de plus- en minpunten zijn en, bij verduurzaming, in hoeveel jaar het zich terugverdient.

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
* gebruik een **Cloudflare Tunnel** (zit al in `docker-compose.yml`, zie hieronder), of
* zet er een andere reverse proxy met HTTPS voor (Caddy, Traefik, Nginx Proxy Manager).

## Cloudflare Tunnel (van buitenaf bereikbaar, bijvoorbeeld voor een AI-agent)

Met een Cloudflare Tunnel maakt je server zelf een uitgaande verbinding naar Cloudflare. Je krijgt een adres als `https://kluis.jouwdomein.nl` met automatisch HTTPS, en je hoeft geen poorten open te zetten op je router. De tunnel draait als extra container (`cloudflared`) en is optioneel: zonder het profiel `tunnel` start alleen de app.

**Wat je nodig hebt:** een (gratis) Cloudflare-account en een eigen domein waarvan de DNS bij Cloudflare staat.

### 1. Tunnel aanmaken in het Cloudflare-dashboard

1. Ga naar [one.dash.cloudflare.com](https://one.dash.cloudflare.com) (Zero Trust). De eerste keer kies je een teamnaam en het gratis plan.
2. Ga naar **Networks → Tunnels** en klik op **Create a tunnel**.
3. Kies **Cloudflared**, geef de tunnel een naam (bijvoorbeeld `projectkluis`) en klik op **Save tunnel**.
4. Kies bij de installatie-instructies **Docker**. Je ziet een commando met `--token eyJ...`. Kopieer alleen het lange token (alles na `--token`). Het commando zelf hoef je niet uit te voeren.
5. Klik op **Next** en voeg een **Public hostname** toe (in nieuwere versies van het dashboard heet dit *Published application route*):
   * **Subdomain:** bijvoorbeeld `kluis`
   * **Domain:** je eigen domein
   * **Service type:** `HTTP`
   * **URL:** `projectkluis:8000` (de naam van de app-container in Docker, niet `localhost`)
6. Sla op.

### 2. Token op de server zetten en starten

```bash
cd projectkluis
cp .env.example .env
nano .env        # vul CLOUDFLARE_TUNNEL_TOKEN=eyJ... in
docker compose --profile tunnel up -d --build
```

Controleer of de tunnel verbonden is:

```bash
docker compose logs -f cloudflared     # zoek naar "Registered tunnel connection"
```

In het dashboard staat de tunnel daarna op **Healthy**. Open `https://kluis.jouwdomein.nl` om te testen.

Bijwerken gaat voortaan met `docker compose --profile tunnel up -d --build` (anders blijft de tunnel-container gewoon draaien zoals hij was). Tunnel uitzetten: `docker compose stop cloudflared`.

> Het token in `.env` geeft toegang tot je tunnel. `.env` staat in `.gitignore`; deel het bestand niet. Is het token toch uitgelekt, gebruik dan in het dashboard bij de tunnel **Refresh token** en zet het nieuwe token in `.env`.

### 3. Beveiligen

Met de tunnel staat de app op internet. Doe minimaal dit:

* **Sterke wachtwoorden** voor beide accounts (lang en uniek, bijvoorbeeld uit een wachtwoordmanager).
* **API-tokens per toepassing:** maak voor elke agent een eigen token en trek het in onder **Instellingen → API-tokens** zodra je het niet meer gebruikt.
* **Poort 8000 alleen thuis:** zet nooit een port forward voor poort 8000 op je router. Wil je de app ook thuis alleen nog via de tunnel gebruiken, verander dan in `docker-compose.yml` de regel `"8000:8000"` in `"127.0.0.1:8000:8000"`.

**Aangeraden: Cloudflare Access voor de web-app.** Hiermee moet je eerst bij Cloudflare inloggen (bijvoorbeeld met een eenmalige code per e-mail) voordat je de app überhaupt ziet. Een agent kan die stap niet doen, dus de API laat je door; die is al beveiligd met je API-token.

1. In Zero Trust: **Access → Applications → Add an application → Self-hosted**.
2. **Applicatie 1, de web-app:** naam `Projectkluis`, domein `kluis.jouwdomein.nl` (pad leeg). Voeg een policy toe met actie **Allow** en als regel *Emails* met jullie twee e-mailadressen. Als inlogmethode is *One-time PIN* (code per e-mail) genoeg.
3. **Applicatie 2, de API:** naam `Projectkluis API`, domein `kluis.jouwdomein.nl` met pad `api/v1`. Voeg een policy toe met actie **Bypass** en als regel *Everyone*. Cloudflare kiest altijd de applicatie met het meest specifieke pad, dus `/api/v1/...` gaat zonder Access-login door en de rest van de site niet.

Resultaat:

| Adres | Wie komt erbij |
|---|---|
| `https://kluis.jouwdomein.nl/` (web-app, `/api/docs`) | Alleen na Cloudflare-login met jullie e-mailadres, daarna nog de gewone login van de app |
| `https://kluis.jouwdomein.nl/api/v1/...` | Iedereen kan het adres bereiken, maar zonder geldig `Authorization: Bearer pk_...` krijg je alleen `401` |

Test het met:

```bash
curl -i https://kluis.jouwdomein.nl/api/v1/summary                                 # 401 Niet ingelogd
curl -H "Authorization: Bearer $TOKEN" https://kluis.jouwdomein.nl/api/v1/summary  # je overzicht
```

Een agent koppel je daarna aan `https://kluis.jouwdomein.nl/api/v1` met een eigen API-token (zie [API voor een agent](#api-voor-een-agent)).

## Wat zit erin (versie 0.1, MVP)

| Onderdeel | Wat je kunt |
|---|---|
| Projecten | Titel, categorie (auto, huis, duurzaam, overig), omschrijving, link, status (idee, uitzoeken, offertes, gepland, bezig, klaar, afgevallen), gewenste datum of omschrijving ("voor de zomer") |
| Prioriteit | Urgentie (moet, binnenkort, wens) plus waarde-score 1-5. De lijst sorteert op urgentie, dan waarde, dan datum, en toont een rangnummer |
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
    "value_score": 4,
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
