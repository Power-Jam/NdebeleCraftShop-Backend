# Backenddocumentatie

NdebeleCraftShop-Backend is de centrale backend voor drie toepassingen:

| Toepassing | Doel | API-gebruik |
| --- | --- | --- |
| Webshopwebsite | Klanten bekijken producten, plaatsen orders en dienen ceremonial aanvragen in. | Publieke product-, categorie-, order- en aanvraagendpoints. |
| Inventorywebsite | Admins beheren producten, voorraad, foto's, zichtbaarheid, orders en aanvragen. | Beveiligde endpoints met HTTP Basic Auth. |
| Standalone IoT-apparaat met ESP32 | Het apparaat combineert webshop- en inventoryfuncties in een eigen interface. | Dezelfde publieke en beveiligde HTTP-endpoints, afhankelijk van de functie. |

De backend bewaart de gedeelde gegevens in één SQLite-database. Een wijziging via
de inventorywebsite is daardoor bij een volgende API-request ook beschikbaar voor
de webshop en het ESP32-apparaat. Die clients beheren geen eigen centrale database.

Standalone betekent hier dat het ESP32-apparaat zelfstandig met de backend kan
communiceren, zonder dat een van de websites geopend is. De apparaatinterface en
firmware horen bij de ESP32-toepassing. Deze repository levert de backend; er is
momenteel geen aparte ESP32-route, MQTT-koppeling, realtime push of offline
synchronisatie geïmplementeerd. Voor actuele gedeelde gegevens en het opslaan van
orders is een netwerkverbinding met de backend nodig.

## Documentatie en API-tools

- [Alle endpoints en requestvoorbeelden](endpoints.md)
- [Installeren, Docker, database, mail en tests](../README.md)
- [Postman-collectie](../postman/NdebeleCraftShop.postman_collection.json)
- ReDoc op de draaiende backend: `/api/redoc`
- OpenAPI-schema op de draaiende backend: `/api/openapi.json`

## Opbouw van de backend

De backend gebruikt FastAPI en een layered architecture:

| Map | Verantwoordelijkheid |
| --- | --- |
| `app/controller/` | HTTP-routes, request- en responsetypes, statuscodes en toegang. |
| `app/service/` | Applicatielogica en omzetting naar response-DTO's. |
| `app/repository/` | Gegevens ophalen en opslaan, inclusief transacties. |
| `app/domain/` | Domeinmodellen en enums in `enum/`. |
| `app/dto/` | Request- en responsemodellen met Pydantic-validatie. |
| `app/database/` | SQLite-verbindingen en schema-initialisatie. |
| `app/mail/` | SMTP-verzending en HTML-templates met Jinja2. |
| `app/static/` | Favicon en de productplaceholder. |
| `app/dependencies.py` | Koppeling van controllers, services, repositories en authenticatie. |
| `app/main.py` | FastAPI-app, `/api`-prefix, middleware en foutafhandeling. |

Controllers gebruiken services; services gebruiken repositories; repositories
werken met SQLite. De API gebruikt DTO's voor JSON-requests en -responses.
Productfoto's zijn binaire HTTP-responses.

## Gedeelde gegevens en gedrag

- Producten bevatten onder andere verkoopprijs, kostprijs, voorraad, categorie,
  maker, beschrijving, foto en de booleans `isActive`, `isMadeToOrder` en
  `isCeremonialItem`.
- Publieke productroutes tonen alleen actieve, niet-verwijderde producten.
  De adminroutes tonen ook inactieve producten.
- Gewone orders bevatten klantgegevens, een Zuid-Afrikaans afleveradres en
  opgeslagen productnamen en prijzen. Voorraad wordt bij bestellen afgeboekt.
- Made-to-order-producten hebben voorraad `0` en worden zonder voorraadcontrole
  besteld. `stock` blijft verplicht in het productrequest.
- Ceremonial items gebruiken afzonderlijke aanvragen met een motivatie.
  Die aanvragen staan los van gewone orders en verminderen geen voorraad.
- Productfoto's staan als BLOB in dezelfde database. Zonder foto gebruikt de
  backend automatisch een SVG-placeholder zonder tekst.

Het voorraadbeheer gebruikt momenteel het volledige productrequest via `PUT`.
Er is geen afzonderlijk endpoint om alleen een voorraadmutatie door te geven.
Een client moet bij aanpassen alle verplichte productvelden meesturen.

## Verbinden vanuit de clients

Lokaal is de basis-URL `http://127.0.0.1:8000`; alle zakelijke routes beginnen
met `/api`. Een ESP32 of andere computer gebruikt het bereikbare IP-adres of
domein van de backend. `127.0.0.1` verwijst op het ESP32-apparaat naar het apparaat
zelf, niet naar de backendcomputer.

De lokale ontwikkelserver start met `python -m scripts.run_server` en luistert
op alle netwerkinterfaces. Docker bindt standaard alleen op de host aan
`127.0.0.1:8000`. Zie de hoofd-README voor netwerktoegang en productie met HTTPS.

Adminrequests gebruiken HTTP Basic Auth met het e-mailadres en wachtwoord van
een adminaccount. `/api/login` controleert die credentials en geeft het
adminprofiel terug; het maakt geen sessie, cookie of token. Stuur de credentials
opnieuw mee bij iedere beveiligde request. Publieke webshoprequests hebben geen
admincredentials nodig. Gebruik HTTPS in productie.

Browserclients mogen cross-origin requests sturen. De backend gebruikt geen
cookiecredentials (`allow_credentials=False`); stuur voor adminacties expliciet
de `Authorization`-header. CORS geldt voor browsers, niet voor de HTTP-client op
een ESP32.

## Uitvoeren en controleren

Voer opdrachten uit vanuit de projectmap:

```powershell
python -m pip install -r requirements.txt
python -m scripts.create_admin
python -m scripts.run_server
```

Of start Docker met een lokale `.env` op basis van `.env.example`:

```powershell
docker compose up -d --build
```

De database staat lokaal in `database/database.db` en in Docker op het permanente
volume onder `/app/database/database.db`. Een nieuw Docker-volume begint leeg;
de lokale database wordt niet automatisch meegenomen.

Tests draaien met tijdelijke testdatabases en gesimuleerde mailverzending:

```powershell
python -m scripts.run_tests
```

## Automatische e-mail

Een nieuwe order, een nieuwe ceremonial aanvraag en een gewijzigde gewone
orderstatus starten een achtergrondmail. De templates staan in
`app/mail/templates/`. SMTP-instellingen staan in de lokale `.env`.

Ceremonial statuswijzigingen sturen geen automatische mail; verder overleg
verloopt handmatig. Als mailverzending mislukt, blijft de opgeslagen order of
statuswijziging bestaan. Er is momenteel geen permanente mailqueue of
automatische retry.
