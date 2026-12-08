# NdebeleCraftShop-Backend

Start vanuit de projectmap met een geactiveerde virtual environment:

```powershell
python -m uvicorn app.main:app --reload
```

Alle API-routes gebruiken de prefix `/api`. Swagger UI is uitgeschakeld.
Het OpenAPI-schema staat op `/api/openapi.json` en ReDoc op `/api/redoc`.

Importeer `postman/NdebeleCraftShop.postman_collection.json` in Postman.
De collection variable `baseUrl` is standaard `http://127.0.0.1:8000`.
Gebruik `productId` voor ophalen, aanpassen en verwijderen.

| Methode | Route | Gedrag |
| --- | --- | --- |
| GET | `/api/products/` | Alle producten |
| GET | `/api/products/category/{category}` | Filter op categorie |
| GET | `/api/products/search?q=mand` | Zoek op productnaam |
| GET | `/api/products/{product_id}` | Een product ophalen |
| PUT | `/api/products/{product_id}` | Een bestaand product aanpassen |
| DELETE | `/api/products/{product_id}` | Verwijderen; geeft `204` zonder body |

Bij `PUT` zijn alle wijzigbare velden verplicht:

```json
{
  "name": "Ndebele mand",
  "price": "59.99",
  "image": "mand.jpg",
  "stock": 8,
  "reorderThreshold": 3,
  "category": "manden"
}
```

Een onbekend product-ID geeft `404`. Ongeldige invoer geeft `422`.
Prijs, voorraad en `reorderThreshold` mogen niet negatief zijn.
`reorderThreshold` is een verplicht geheel getal, ook in de productresponses.
Het product-ID komt uit de URL.

De repository bewaart voorlopig voorbeelddata in het geheugen van één
serverproces. Wijzigingen blijven zichtbaar tussen requests en worden bij
een herstart of reload teruggezet naar de voorbeelddata.

Voer de API-tests uit met:

```powershell
python -m unittest discover -s tests -v
```
