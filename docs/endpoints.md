# API-endpoints

[Terug naar het documentatieoverzicht](README.md)

Basis-URL lokaal: `http://127.0.0.1:8000`. Onderstaande paden bevatten al `/api`.
Gebruik de trailing slash waar die vermeld staat om redirects te vermijden.
Requests en responses gebruiken JSON, behalve de foto- en documentatieroutes.
Stuur voor JSON-requests `Content-Type: application/json` mee.

`{product_id}` en `{order_id}` zijn database-ID's. Dezelfde endpoints worden
gebruikt door de webshop, inventorywebsite en het ESP32-apparaat.

## Authenticatie

**Publiek** betekent dat geen login vereist is. **Admin** vereist HTTP Basic Auth:

```http
Authorization: Basic <base64(email:wachtwoord)>
```

Base64 is geen versleuteling; gebruik HTTPS in productie. Configureer in Postman
het type **Basic Auth**, met je admin-e-mailadres als username. Er zijn geen
sessiecookies of bearer tokens. `/api/login` is een credentialcheck, geen
aanmaak van een sessie. Een adminaccount maak je via `python -m scripts.create_admin`.

| Methode | Endpoint | Toegang | Succes | Response |
| --- | --- | --- | --- | --- |
| GET | `/api/login` | Admin | 200 | `UserResponse`: `id`, `name`, `email`. |

## Producten

| Methode | Endpoint | Toegang | Succes | Gedrag / response |
| --- | --- | --- | --- | --- |
| GET | `/api/products/` | Publiek | 200 | Lijst `ProductResponse`; alleen actieve producten. |
| GET | `/api/products/categories` | Publiek | 200 | Alfabetische lijst met unieke categorieën van actieve producten. |
| GET | `/api/products/category/{category}` | Publiek | 200 | Lijst actieve producten met die categorie; hoofdletterongevoelig. |
| GET | `/api/products/search?q=zoekterm` | Publiek | 200 | Lijst actieve producten met de zoekterm in de naam; hoofdletterongevoelig. |
| GET | `/api/products/{product_id}` | Publiek | 200 | Eén actief product als `ProductResponse`. |
| POST | `/api/products/` | Admin | 201 | Product aanmaken; geeft `ProductResponse`. |
| PUT | `/api/products/{product_id}` | Admin | 200 | Productvelden vervangen; geeft `ProductResponse`. |
| DELETE | `/api/products/{product_id}` | Admin | 204 | Product logisch verwijderen; geen response-body. |
| GET | `/api/admin/products/` | Admin | 200 | Lijst actieve én inactieve producten als `ProductResponse`. |
| GET | `/api/admin/products/{product_id}` | Admin | 200 | Eén actief of inactief product als `ProductResponse`. |

Verwijderde producten komen niet meer terug in publieke of admin-productroutes.
Verwijderen bewaart bestaande orderhistoriek. Publiek ophalen van een inactief
product geeft `404`. Lijsten zonder resultaten geven `[]`.

`q` is verplicht en moet minstens één niet-witruimteteken bevatten. Zoeken gebruikt
alleen de productnaam. URL-encode categorieën en zoektermen; bijvoorbeeld
`/api/products/category/Traditional%20Dress`.

### ProductRequest: POST en PUT

```json
{
  "name": "Beaded bracelet",
  "price": "150.00",
  "unitCost": "75.00",
  "stock": 10,
  "reorderThreshold": 3,
  "category": "Beadwork",
  "maker": "Local maker",
  "description": "A colourful handmade bracelet.",
  "isCeremonialItem": false,
  "isMadeToOrder": false,
  "isActive": true
}
```

Alle getoonde velden zijn verplicht behalve `isMadeToOrder` (standaard `false`)
en `isActive` (standaard `true`). Tekstvelden moeten niet-leeg zijn. Prijzen zijn
niet-negatieve decimale bedragen; `stock` en `reorderThreshold` zijn gehele
getallen van `0` tot en met `2^63 - 1`. Booleans zijn JSON `true` of `false`.
Onbekende velden worden afgewezen.

`PUT` is geen gedeeltelijke update: stuur alle verplichte velden en de gewenste
booleans mee. Weglaten van de optionele booleans gebruikt hun standaardwaarden.
Een foto blijft bij een gewone productupdate behouden.

Bij `isMadeToOrder: true` blijft `stock` verplicht, maar de waarde wordt genegeerd
en als `0` opgeslagen. Er wordt voor dit product geen voorraad gecontroleerd,
afgeboekt of teruggezet bij orders. Bij `isActive: false` is het product niet
publiek zichtbaar of bestelbaar.

### ProductResponse

```json
{
  "id": 1,
  "name": "Beaded bracelet",
  "price": "150.00",
  "unitCost": "75.00",
  "image": "/api/products/1/image",
  "stock": 10,
  "reorderThreshold": 3,
  "category": "Beadwork",
  "maker": "Local maker",
  "description": "A colourful handmade bracelet.",
  "isCeremonialItem": false,
  "isMadeToOrder": false,
  "isActive": true
}
```

Decimale bedragen worden als JSON-strings teruggegeven. `unitCost` staat momenteel
ook in publieke productresponses. `image` is een relatief pad vanaf de
backendhost, geen BLOB in de JSON. Bij inactieve producten verwijst dit naar
`/api/admin/products/{product_id}/image` en is authenticatie nodig.

## Productfoto's

| Methode | Endpoint | Toegang | Succes | Gedrag / response |
| --- | --- | --- | --- | --- |
| PUT | `/api/products/{product_id}/image` | Admin | 200 | Foto uploaden of vervangen; geeft `ProductResponse`. |
| GET | `/api/products/{product_id}/image` | Publiek | 200 | Foto of placeholder van een actief product. |
| GET | `/api/admin/products/{product_id}/image` | Admin | 200 | Foto of placeholder van een actief of inactief product. |

Upload met `multipart/form-data` en een bestandsveld genaamd **`file`**. Laat de
HTTP-client de multipart-boundary in de `Content-Type`-header bepalen. JPEG, PNG
en WebP zijn toegestaan, tot 5 MiB en maximaal 20 miljoen pixels.

De backend slaat de foto als BLOB op in SQLite en geeft bij GET de binaire
inhoud met het passende image-contenttype. Zonder foto volgt een SVG-placeholder
zonder tekst (`image/svg+xml`). Er is geen afzonderlijk endpoint om alleen een
foto te verwijderen. Een ongeldig bestand geeft `400`, een te groot bestand
`413`, en een onbekend of verwijderd product `404`.

## Gewone orders

| Methode | Endpoint | Toegang | Succes | Gedrag / response |
| --- | --- | --- | --- | --- |
| POST | `/api/orders/` | Publiek | 201 | Order aanmaken; geeft `OrderResponse`. |
| GET | `/api/orders/` | Admin | 200 | Lijst `OrderResponse`; optionele queryparameter `status`. |
| GET | `/api/orders/{order_id}` | Admin | 200 | Eén `OrderResponse`. |
| PATCH | `/api/orders/{order_id}/status` | Admin | 200 | Status wijzigen; geeft de bijgewerkte `OrderResponse`. |

Voorbeeldfilter: `/api/orders/?status=pending`. Zonder filter krijg je alle
statussen. Gewone orders worden niet automatisch verwijderd na afronding en
hebben geen DELETE-endpoint.

### OrderCreateRequest

```json
{
  "name": "Example Customer",
  "email": "customer@example.com",
  "address_line1": "123 Church Street",
  "address_line2": "",
  "suburb": "Arcadia",
  "city": "Pretoria",
  "province": "Gauteng",
  "postal_code": "0083",
  "country": "ZA",
  "products": [{"product_id": 1, "quantity": 2}]
}
```

`address_line2` en `suburb` zijn optioneel met standaard `""`. `country` is
optioneel met standaard `"ZA"` en accepteert alleen die waarde. De overige
velden zijn verplicht. `products` bevat minstens één regel; `product_id` en
`quantity` zijn positieve gehele getallen tot en met `2^63 - 1`. Dubbele
productregels worden samengevoegd; ook het gezamenlijke aantal moet binnen die
grens blijven. Naam: maximaal 200 tekens; e-mail: maximaal 254;
adresregels: maximaal 200; suburb en stad: maximaal 100.

`postal_code` is een string met precies vier cijfers. Provincies zijn:
`Eastern Cape`, `Free State`, `Gauteng`, `KwaZulu-Natal`, `Limpopo`, `Mpumalanga`,
`Northern Cape`, `North West` en `Western Cape`.

Stuur alleen product-ID's en aantallen mee. De backend bepaalt productnamen,
prijzen, status en aanmaaktijd. Ceremonial items vereisen de aparte aanvraagroute.
Een order en het afboeken van voorraad worden in dezelfde transactie opgeslagen.

### OrderResponse

```json
{
  "id": 1,
  "name": "Example Customer",
  "email": "customer@example.com",
  "province": "Gauteng",
  "address_line1": "123 Church Street",
  "address_line2": "",
  "suburb": "Arcadia",
  "city": "Pretoria",
  "postal_code": "0083",
  "country": "ZA",
  "created_at": "2026-12-14T10:00:00Z",
  "status": "pending",
  "products": [
    {"product_id": 1, "name": "Beaded bracelet", "price": "150.00", "quantity": 2}
  ]
}
```

Namen en prijzen in orderregels zijn snapshots. Nieuwe orders krijgen een
UTC-aanmaaktijd; bij oudere orders kan `created_at` `null` zijn. Er is geen
veld voor totaalprijs, betaling of verzendkosten in deze response.

### OrderStatusUpdateRequest

```json
{"status": "completed"}
```

| Huidige status | Toegestane nieuwe status |
| --- | --- |
| `pending` | `completed`, `cancelled` |
| `completed` | `returned` |
| `cancelled` | Geen andere status. |
| `returned` | Geen andere status. |

Dezelfde status herhalen is toegestaan en veroorzaakt geen nieuwe voorraadmutatie
of statusmail. Annuleren of retourneren zet eerder afgeboekte voorraad eenmaal
terug voor voorraadproducten. Een ongeldige overgang geeft `409`.

## Ceremonial aanvragen

Dit zijn afzonderlijke aanvragen voor ceremonial items, geen gewone orders.

| Methode | Endpoint | Toegang | Succes | Gedrag / response |
| --- | --- | --- | --- | --- |
| POST | `/api/ceremonial-orders/` | Publiek | 201 | Aanvraag aanmaken; geeft `CeremonialOrderResponse`. |
| GET | `/api/ceremonial-orders/` | Admin | 200 | Lijst `CeremonialOrderResponse`, nieuwste eerst; optioneel `status`. |
| GET | `/api/ceremonial-orders/{order_id}` | Admin | 200 | Eén `CeremonialOrderResponse`. |
| PATCH | `/api/ceremonial-orders/{order_id}/status` | Admin | 200 | Status wijzigen; geeft `CeremonialOrderResponse`. |
| DELETE | `/api/ceremonial-orders/{order_id}` | Admin | 204 | Aanvraag definitief verwijderen; geen response-body. |

Voorbeeldfilter: `/api/ceremonial-orders/?status=pending`. Zonder filter worden
ook gesloten aanvragen getoond.

### CeremonialOrderCreateRequest

```json
{
  "name": "Example Customer",
  "email": "customer@example.com",
  "reason": "I would like to discuss using this item for a ceremony.",
  "product_id": 8,
  "quantity": 1
}
```

Alle velden zijn verplicht. Naam en reden moeten niet-leeg zijn; naam heeft
maximaal 200 tekens, e-mail 254 en reden 4000. `product_id` en `quantity` zijn
positieve gehele getallen tot en met `2^63 - 1`. Het product moet actief,
niet-verwijderd en ceremonial zijn. Stuur geen adres of prijs mee.

### CeremonialOrderResponse

```json
{
  "id": 1,
  "name": "Example Customer",
  "email": "customer@example.com",
  "reason": "I would like to discuss using this item for a ceremony.",
  "product_id": 8,
  "product_name": "Ceremonial item",
  "quantity": 1,
  "created_at": "2026-12-14T10:00:00Z",
  "status": "pending"
}
```

Productnaam en UTC-aanmaaktijd worden door de backend vastgelegd. Aanvragen
reserveren of verminderen geen voorraad en verschijnen niet in `/api/orders/`.
Verwijderen van een aanvraag verwijdert geen product en wijzigt geen voorraad.

### CeremonialOrderStatusUpdateRequest

```json
{"status": "contacted"}
```

Mogelijke statussen: `pending` (nog behandelen), `contacted` (contact opgenomen)
en `closed` (afgehandeld). Heropenen naar `pending` is toegestaan. Statuswijzigingen
veranderen geen voorraad en sturen geen automatische mail. `closed` bevestigt
geen aankoop; gesloten aanvragen worden niet automatisch verwijderd.

## Overige routes

| Methode | Endpoint | Toegang | Succes | Response |
| --- | --- | --- | --- | --- |
| GET | `/api/openapi.json` | Publiek | 200 | OpenAPI-schema met alle API-modellen. |
| GET | `/api/redoc` | Publiek | 200 | HTML-documentatie met ReDoc. |
| GET | `/api/favicon.svg` | Publiek | 200 | SVG-favicon van de backend. |
| GET | `/favicon.ico` | Publiek | 307 | Redirect naar `/api/favicon.svg`. |

Swagger UI is uitgeschakeld. CORS-middleware verwerkt daarnaast browserpreflights
(`OPTIONS`); dat zijn geen aparte applicatie-endpoints.

## Statuscodes en fouten

| Code | Betekenis |
| --- | --- |
| 200 | Succesvol opgehaald of aangepast. |
| 201 | Product, order of aanvraag aangemaakt. |
| 204 | Succesvol verwijderd; geen response-body. |
| 400 | Ongeldige productafbeelding. |
| 401 | Ontbrekende of ongeldige admincredentials. |
| 404 | Record bestaat niet, is verwijderd of is niet publiek beschikbaar. |
| 409 | Onvoldoende voorraad, ongeldige orderstatusovergang of verkeerde bestelroute voor het producttype. |
| 413 | Productafbeelding overschrijdt de grootte- of pixellimiet. |
| 422 | Requestvalidatie mislukt, bijvoorbeeld een ontbrekend veld of ongeldige status. |
| 503 | Opslag tijdelijk niet beschikbaar. |

Applicatiefouten gebruiken een JSON-body zoals:

```json
{"detail": "Foutmelding"}
```

Validatiefouten (`422`) gebruiken een `detail`-lijst met veldinformatie.
Een zoekactie of lijst zonder resultaten geeft `200` met `[]`, geen `404`.
Parse een `204`-response niet als JSON.

## Mail bij API-acties

Een nieuwe gewone order, een nieuwe ceremonial aanvraag en een echte wijziging
van een gewone orderstatus starten een achtergrondmail na het opslaan.
De succesvolle HTTP-response bevestigt het opslaan; mailbezorging wordt daarmee
niet gegarandeerd. Verdere communicatie over ceremonial aanvragen verloopt
handmatig via e-mail.
