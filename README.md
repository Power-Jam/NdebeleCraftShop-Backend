# NdebeleCraftShop-Backend

Deze backend verbindt de webshopwebsite, de inventorywebsite en een standalone
IoT-apparaat met ESP32 dat webshop- en inventoryfuncties combineert. De clients
gebruiken dezelfde REST API en SQLite-database voor gedeelde product-, voorraad-
en ordergegevens. Het ESP32-apparaat kan de API gebruiken zonder dat de websites
geopend zijn; voor gedeelde gegevens is verbinding met de backend nodig.

Zie [de documentatie](docs/README.md) voor het projectoverzicht en
[alle endpoints](docs/endpoints.md) voor authenticatie, requests en responses.

Alle gegevens staan in **database/database.db**: `users`, `products`, `orders`,
`order_items` en `ceremonial_orders`. De database start leeg. Er worden geen voorbeeldproducten
of adminaccounts aangemaakt. Het lokale databasebestand wordt niet gecommit.

Installeer de dependencies en maak zelf een adminaccount aan:

```powershell
python -m pip install -r requirements.txt
python -m scripts.create_admin
```

Start de API vanuit de projectmap:

```powershell
python -m scripts.run_server
```

De server luistert op alle netwerkinterfaces, op poort `8000`.
Op je eigen computer gebruik je `http://127.0.0.1:8000/api/products/`.
Andere apparaten op hetzelfde netwerk gebruiken
`http://<jouw-lokale-IPv4-adres>:8000/api/products/`.
Je lokale IPv4-adres vind je met `ipconfig`. Als Windows Firewall toegang vraagt,
sta deze toe voor je privénetwerk. Als de verbinding geblokkeerd blijft, moet de
firewall inkomend TCP-verkeer op poort `8000` van je lokale netwerk toestaan.

Basic Auth gebruikt je e-mail en wachtwoord bij iedere beveiligde request.
Wachtwoorden worden als Argon2id-hashes opgeslagen. Gebruik HTTPS buiten localhost.
Een bestaand adminaccount aanpassen kan met `python -m scripts.create_admin --replace`.

Voor productie met Docker maak je een lokale `.env` op basis van `.env.example`
en start je vanuit de projectmap:

```powershell
docker compose up -d --build
docker compose ps
docker compose logs -f api
```

Docker Desktop moet hiervoor draaien met Linux-containers, of gebruik Docker Engine
met de Compose-plugin op je Linux-server. De image start Uvicorn zonder autoreload,
met één worker en als niet-rootgebruiker. HTML-templates en statische bestanden
zitten in de image; je `.env`, lokale database en backups niet.

SQLite staat in de container op `/app/database/database.db`, op het permanente
Docker-volume `sqlite-data`. Orders, producten, foto's en adminaccounts blijven
daardoor behouden wanneer je de container opnieuw bouwt of vervangt.
Gebruik één API-container met dit SQLite-bestand.

Bij de eerste start is het volume leeg. Maak dan een admin aan:

```powershell
docker compose exec api python -m scripts.create_admin
```

Of neem je bestaande lokale database mee. Doe dit alleen bij de eerste inrichting,
voordat de productie-API verkeer ontvangt: dit vervangt de database in het volume.
De eerste opdracht maakt via SQLite een consistente kopie van je lokale database.

```powershell
python -c "import sqlite3; source=sqlite3.connect('database/database.db'); target=sqlite3.connect('database/docker-import.db'); source.backup(target); target.close(); source.close()"
docker compose cp database/docker-import.db api:/tmp/docker-import.db
docker compose exec -T api python -c "import sqlite3; source=sqlite3.connect('/tmp/docker-import.db'); target=sqlite3.connect('/app/database/database.db'); source.backup(target); target.close(); source.close()"
docker compose restart api
```

De API is standaard alleen op de Docker-host bereikbaar via `127.0.0.1:8000`.
Plaats in productie een HTTPS-reverseproxy voor de API; Basic Auth gebruikt dan
een versleutelde verbinding. Wil je de container lokaal delen op je netwerk,
zet dan `API_BIND_HOST=0.0.0.0` in `.env`. Je kunt met `API_PORT` een andere hostpoort
kiezen als je lokale ontwikkelserver poort 8000 al gebruikt.

Updates uitvoeren kan met `docker compose up -d --build`. Stoppen kan met
`docker compose down`; het volume blijft bestaan. Gebruik geen
`docker compose down -v` als je de database wilt behouden, want die optie verwijdert
ook het volume. Een volume bewaart data tussen containers, maar vervangt geen backup.
De ingebouwde healthcheck controleert de API en database via de categorieënroute.
De container krijgt bij stoppen tijd om lopende requests en achtergrondmails af te ronden.

Alle endpoints beginnen met `/api`. Swagger is uitgeschakeld.
Cross-origin requests zijn toegestaan vanaf iedere origin, met alle methodes en
headers. Voor Basic Auth stuur je expliciet de `Authorization`-header vanuit de
frontend. Gebruik geen `credentials: "include"`; cookiecredentials zijn niet ingeschakeld.
Het schema staat op `/api/openapi.json`; ReDoc staat op `/api/redoc`.
ReDoc gebruikt het SCB5000-logo als favicon. De vectorversie staat in
`app/static/favicon.svg` en is bereikbaar via `/api/favicon.svg`.

| Methode | Route | Toegang |
| --- | --- | --- |
| GET | `/api/login` | Admin |
| POST | `/api/products/` | Admin |
| GET | `/api/products/` | Openbaar |
| GET | `/api/products/categories` | Openbaar |
| GET | `/api/products/category/{category}` | Openbaar |
| GET | `/api/products/search?q=zoekterm` | Openbaar |
| GET | `/api/products/{id}` | Openbaar |
| PUT | `/api/products/{id}` | Admin |
| DELETE | `/api/products/{id}` | Admin |
| PUT | `/api/products/{id}/image` | Admin |
| GET | `/api/products/{id}/image` | Openbaar |
| GET | `/api/admin/products/` | Admin |
| GET | `/api/admin/products/{id}` | Admin |
| GET | `/api/admin/products/{id}/image` | Admin |
| POST | `/api/orders/` | Openbaar |
| GET | `/api/orders/?status=pending` | Admin |
| GET | `/api/orders/{id}` | Admin |
| PATCH | `/api/orders/{id}/status` | Admin |
| POST | `/api/ceremonial-orders/` | Openbaar |
| GET | `/api/ceremonial-orders/` | Admin |
| GET | `/api/ceremonial-orders/{id}` | Admin |
| DELETE | `/api/ceremonial-orders/{id}` | Admin |
| PATCH | `/api/ceremonial-orders/{id}/status` | Admin |

POST en PUT voor producten gebruiken dezelfde `ProductRequest` met `name`,
`unitCost` (kostprijs per stuk, verplicht decimaal bedrag vanaf `0`),
`price`, `stock`, `reorderThreshold`, `category`, `maker`, `description` en `isCeremonialItem`.
`isCeremonialItem` is verplicht als JSON-boolean (`true` of `false`, zonder quotes).
Bestaande producten krijgen `false` voor dit nieuwe veld.
`stock` is altijd verplicht als niet-negatief geheel getal, ook bij `isMadeToOrder: true`.
Voor een product op bestelling kun je `stock: 0` meesturen. Het voorraadgetal wordt
dan genegeerd en als `0` opgeslagen en teruggegeven. Bestellen controleert of vermindert
voor deze producten geen voorraad; annuleren of retourneren voegt ook niets toe.
Intern blijft de SQLite-voorraadkolom op `0` voor deze producten.
Bij `isMadeToOrder: false` is een niet-negatieve `stock` verplicht. Bestaande producten
behouden hun voorraad en krijgen standaard `isMadeToOrder: false`.
Terugschakelen naar een voorraadproduct vereist opnieuw een voorraadgetal.
Per orderregel wordt bewaard of er daadwerkelijk voorraad is afgeboekt.

`isActive` bepaalt of het product zichtbaar en bestelbaar is op de webshop.
Het veld is een boolean en staat standaard op `true`, ook voor bestaande producten.
Publieke productlijsten, categoriefilters en zoekresultaten tonen alleen actieve
producten. Een inactief product of de foto ervan publiek ophalen geeft `404`;
het product bestellen wordt ook geweigerd, zelfs bij `isMadeToOrder: true`.
De beveiligde admin-routes tonen actieve en inactieve producten, maar geen verwijderde.
Een inactief product heeft een beveiligde foto-URL onder `/api/admin/products/`.
Aanpassen, foto uploaden en verwijderen blijven via de bestaande beveiligde
`/api/products/`-routes werken. Geef bij aanpassen de gewenste `isActive` mee.
Deactiveren verwijdert niets: bestaande orders en voorraad blijven behouden.
`maker` en `description` zijn verplichte, niet-lege strings bij aanmaken en aanpassen.
Bestaande producten behouden hun gegevens en krijgen voor deze nieuwe velden een lege string.
De database genereert
het product-ID. Aanmaken geeft `201`; aanpassen geeft `200`; verwijderen geeft `204`.
`unitCost` staat ook in de productresponse. Bestaande producten krijgen hiervoor `0`.
`price` blijft de verkoopprijs die bij bestellen wordt gebruikt.

`GET /api/products/categories` geeft een alfabetische lijst met unieke categorieën
van actieve, niet-verwijderde producten terug, bijvoorbeeld `["Baskets", "Jewellery"]`.
Verschillen in hoofdletters leveren geen dubbele categorieën op. Zonder producten
geeft dit endpoint `[]`. Inloggen is niet nodig.

Foto's upload je apart nadat het product is aangemaakt: `PUT /api/products/{id}/image`,
met Basic Auth en een `multipart/form-data`-body met bestandsveld `file`.
Gebruik JPEG, PNG of WebP, maximaal 5 MiB en 20 miljoen pixels. Het bestand wordt
gecontroleerd en als BLOB in dezelfde SQLite-database opgeslagen, samen met het
vastgestelde bestandstype. Uploaden vervangt de bestaande foto en geeft `200`
met de productresponse. Een ongeldige afbeelding geeft `400`, een te grote `413`.

Het responseveld `image` bevat altijd `/api/products/{id}/image`.
`GET` op die URL geeft de foto terug, of automatisch een neutrale SVG-placeholder
zonder tekst als er geen foto is geüpload. Onbekende of verwijderde producten geven
`404`. Gewone productwijzigingen behouden de foto. Bestaande gegevens blijven bij
de schema-uitbreiding behouden; oude tekstwaarden in `image` zijn geen uploads en
worden niet meer gebruikt. Je hoeft `image` niet meer mee te sturen in product-JSON.

In Postman staat hiervoor de map **Product photos**. Gebruik een bestaand product-ID,
kies bij de upload een lokaal bestand en voer dit uit voordat je het product verwijdert.

Een order bevat `name`, `email`, een Zuid-Afrikaans afleveradres en `products`
met per regel `product_id` en `quantity`:

```json
{
  "name": "Naam ontvanger",
  "email": "ontvanger@example.com",
  "address_line1": "Straat en huisnummer of bezorgadres",
  "address_line2": "",
  "suburb": "",
  "city": "Pretoria",
  "province": "Gauteng",
  "postal_code": "0083",
  "country": "ZA",
  "products": [{"product_id": 1, "quantity": 1}]
}
```

`address_line1`, `city`, `province` en `postal_code` zijn verplicht.
`address_line2` en `suburb` zijn optioneel. Het land is uitsluitend `ZA`.
Bewaar de postcode als string van vier cijfers, inclusief eventuele voorloopnullen.
De provincie moet een van de negen officiele namen zijn: Eastern Cape, Free State,
Gauteng, KwaZulu-Natal, Limpopo, Mpumalanga, Northern Cape, North West of Western Cape.

De server bepaalt `created_at` als UTC-tijd en geeft die als ISO 8601-datum terug.
Dit veld kun je niet zelf meesturen en verandert niet bij statuswijzigingen.
De server bepaalt ook de productnaam en prijs en bewaart ze in de orderregels.
Bestellen en voorraad verminderen gebeuren in dezelfde transactie. De order begint
op `pending`.

Bij een bestaande database worden de nieuwe kolommen automatisch toegevoegd.
Bestaande orders blijven behouden; hun onbekende aanmaaktijd blijft `null` en
nog niet opgeslagen adresvelden blijven leeg. Nieuwe orders bevatten altijd
de door de server vastgelegde aanmaaktijd en een gevalideerd adres.

Toegestane overgangen: `pending -> completed`, `pending -> cancelled` en
`completed -> returned`. Annuleren en retourneren zetten de voorraad eenmaal
terug. Dezelfde status herhalen verandert de voorraad niet nogmaals.

Ongeldige invoer geeft `422`, ontbrekende credentials `401`, een onbekend ID `404`,
en onvoldoende voorraad of een ongeldige statusovergang `409`.

Importeer `postman/NdebeleCraftShop.postman_collection.json` in Postman.
Vul daar je eigen admin-, product- en klantgegevens in de collection variables in.
Gebruik voor het afleveradres `addressLine1`, `addressLine2`, `suburb`, `city`,
`province` en `postalCode`. `created_at` komt uitsluitend uit de response.
Voer de requests van boven naar beneden uit. Product- en order-ID worden na het
aanmaken automatisch ingevuld. Sla wachtwoorden alleen lokaal in Postman op.

Ceremonial items gebruiken een apart aanvraagformulier in plaats van de normale
winkelwagen. De frontend kan dit kiezen via `isCeremonialItem` in de productresponse.
Stuur het formulier als JSON naar `POST /api/ceremonial-orders/`:

```json
{
  "name": "Naam klant",
  "email": "klant@example.com",
  "reason": "Waarom ik dit item wil kopen",
  "product_id": 8,
  "quantity": 1
}
```

Het product-ID moet een actief, niet-verwijderd ceremonial item zijn. De server
legt de productnaam en UTC-aanmaaktijd vast en geeft `201` met de aanvraag terug.
De klant stuurt geen productobject, prijs of afleveradres mee. Ongeldige invoer geeft
`422`, een onbeschikbaar product `404` en een niet-ceremonial product `409`.
Ceremonial items via de gewone order-POST bestellen geeft eveneens `409`.

Deze aanvragen staan in `ceremonial_orders`, komen niet voor in `/api/orders/`
en reserveren of verminderen geen voorraad. De admin haalt ze met Basic Auth op
via `GET /api/ceremonial-orders/` of `GET /api/ceremonial-orders/{id}`. De lijst
toont de nieuwste aanvragen eerst. De klant krijgt automatisch een ontvangstbevestiging.
Het verdere overleg verloopt handmatig via e-mail. In Postman staat de map **Ceremonial orders**.
Met `DELETE /api/ceremonial-orders/{id}` verwijdert de admin alleen die aanvraag.
Dit geeft `204` zonder response-body, of `404` als de aanvraag niet bestaat.
Het product, de voorraad en andere aanvragen blijven behouden.

Ceremonial aanvragen beginnen met `status: "pending"`. Bestaande aanvragen krijgen
bij de schema-update eveneens `pending`. De admin kan de status aanpassen via
`PATCH /api/ceremonial-orders/{id}/status` met bijvoorbeeld `{"status":"contacted"}`.
Dit geeft `200` met de bijgewerkte aanvraag. De mogelijke statussen zijn `pending`
(nog behandelen), `contacted` (contact opgenomen) en `closed` (afgehandeld).
Heropenen naar `pending` is ook mogelijk. De status verstuurt geen e-mail, verandert
geen voorraad en verwijdert de aanvraag niet. `closed` is geen bevestiging van aankoop.
Filter de adminlijst met bijvoorbeeld `GET /api/ceremonial-orders/?status=pending`.
Zonder filter geeft de lijst alle statussen terug, inclusief gesloten aanvragen.

E-mail verzenden werkt via `app/mail/`. Maak lokaal een `.env` aan op basis van
`.env.example` en vul je SMTP-gegevens in. Dit bestand wordt niet gecommit.
De instellingen worden pas geladen als je de verzendfunctie aanroept; de backend
kan dus ook zonder mailconfiguratie starten.

Voor Gmail gebruik je `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587` en
`SMTP_SECURITY=starttls`, je volledige Gmail-adres bij `SMTP_USERNAME` en een
Google-appwachtwoord bij `SMTP_PASSWORD`. Hiervoor moet tweestapsverificatie aanstaan.
Zie [Google-appwachtwoorden](https://support.google.com/accounts/answer/185833?hl=en)
en [Google SMTP-instellingen](https://developers.google.com/workspace/gmail/imap/imap-smtp).
Laat `MAIL_FROM` leeg om je SMTP-gebruikersnaam als afzender te gebruiken.

Gebruik de functie vanuit Python:

```python
from app.mail import send_mail

send_mail(
    to="customer@example.com",
    subject="Your ceremonial request",
    template_name="notification.html",
    context={
        "title": "We received your request",
        "name": "Customer",
        "message": "Thank you. We will contact you to discuss your request.",
    },
)
```

HTML-templates staan in `app/mail/templates/` en gebruiken `base.html` als gedeelde
opmaak. `notification.html` blijft beschikbaar voor losse berichten. Jinja2 vult de variabelen in, escapet klantinvoer
en meldt ontbrekende variabelen. Een gewone tekstversie wordt automatisch toegevoegd;
je kunt die overschrijven met `text_body="..."`. Optioneel kun je `reply_to="..."`
meegeven. `MailService.render_template(...)` rendert alleen de HTML, zonder mail te sturen.
De gedeelde basis vraagt expliciet om light mode met `color-scheme: light only`
en vaste achtergrond- en tekstkleuren. Gmail ondersteunt deze opt-out voor Google-accounts
in de mobiele apps; zie [Google's dark-theme documentatie](https://developers.google.com/workspace/gmail/design/css#dark-theme).
Andere mailclients kunnen kleuren alsnog aanpassen; light mode is niet universeel af te dwingen.

Voor een andere provider wijzig je alleen de instellingen. Gebruik `SMTP_SECURITY=ssl`
met de bijbehorende poort (vaak `465`) voor directe TLS, of `starttls` met de STARTTLS-poort.
Er is geen onversleutelde fallback. `SMTP_TIMEOUT` staat standaard op 15 seconden.
Herstart de backend na wijzigingen aan de SMTP-instellingen.
Optioneel kun je `MAIL_SITE_NAME`, `MAIL_SITE_URL`, `MAIL_BRAND_IMAGE_URL` en
`MAIL_SUPPORT_EMAIL` instellen. Zonder website-URL of banner-URL worden die links
en afbeeldingen weggelaten. Het supportadres gebruikt standaard de afzender.
Gebruik voor de banner een publiek bereikbare afbeelding; een lokaal bestandspad
werkt niet in de mailbox van de klant. Er is nog geen publieke order-trackingpagina,
dus de knop om een individuele order te bekijken wordt niet getoond.

`send_mail` is synchroon en geeft `None` terug bij succes. Ongeldige configuratie
geeft `MailConfiguration`; verbindings-, authenticatie- of verzendproblemen geven
`MailDeliveryFailed`. Templates en invoer worden gecontroleerd voordat er verbinding
wordt gemaakt.

Automatische mails worden na het opslaan als achtergrondtaak verzonden:

- Een nieuwe gewone order gebruikt `order_confirmation.html`.
- Een nieuwe ceremonial aanvraag gebruikt `ceremonial_order_confirmation.html`.
- Een gewijzigde gewone orderstatus gebruikt `order_status_update.html`.

De bevestiging gebruikt de productnamen, prijzen en aantallen uit de opgeslagen
order en toont bedragen in rand. Makers worden niet getoond, omdat orders geen
makersnapshot bewaren. Verzendkosten en het uiteindelijke totaal staan op
`To be confirmed`, omdat deze nog niet in de order worden vastgelegd.
Een ontvangstbevestiging bevestigt geen betaling.

Dezelfde status herhalen verstuurt geen tweede mail, ook niet bij gelijktijdige
identieke updates. Foutieve orders, opvragen en verwijderen sturen geen mail.
De statussen van ceremonial aanvragen blijven een interne administratie en sturen
geen automatische update; het verdere klantcontact is handmatig.

Als verzenden mislukt, wordt de fout gelogd en blijft de order of statuswijziging
opgeslagen. Er is geen automatische retry of permanente mailqueue. De achtergrondtaak
kan bij een serverstop verloren gaan. De tests simuleren mailverzending, ook als een
ontwikkelaar echte SMTP-credentials in `.env` heeft staan.

Tests gebruiken eigen tijdelijke databases; de applicatiedatabase blijft leeg
zolang je zelf geen gegevens invoert:

```powershell
python -m scripts.run_tests
```
