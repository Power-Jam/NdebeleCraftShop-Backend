# Backend documentation

NdebeleCraftShop-Backend is the central backend for three applications:

| Application | Purpose | API usage |
| --- | --- | --- |
| Webshop website | Customers browse products, place orders and submit ceremonial requests. | Public product, category, order and request endpoints. |
| Inventory management website | Admins manage products, stock, photos, visibility, orders and requests. | Protected endpoints using HTTP Basic Auth. |
| Standalone ESP32 IoT device | The device combines webshop and inventory functions in its own interface. | The same public and protected HTTP endpoints, depending on the function. |

The backend stores shared data in one SQLite database. Changes made through the
inventory website are therefore available to the webshop and ESP32 on their next
API request. These clients do not manage their own central database.

Standalone means the ESP32 can communicate with the backend without either
website being open. Its interface and firmware belong to the ESP32 application.
This repository provides the backend; there is currently no separate ESP32 route,
MQTT integration, realtime push or offline synchronisation. Accessing current
shared data and saving orders requires a network connection to the backend.

## Documentation and API tools

- [All endpoints and request examples](endpoints.md)
- [Installation, Docker, database, email and tests](../README.md)
- [Postman collection](../postman/NdebeleCraftShop.postman_collection.json)
- ReDoc on the running backend: `/api/redoc`
- OpenAPI schema on the running backend: `/api/openapi.json`

## Backend structure

The backend uses FastAPI and a layered architecture:

| Directory | Responsibility |
| --- | --- |
| `app/controller/` | HTTP routes, request and response types, status codes and access control. |
| `app/service/` | Application logic and conversion to response DTOs. |
| `app/repository/` | Retrieving and saving data, including transactions. |
| `app/domain/` | Domain models and enums in `enum/`. |
| `app/dto/` | Request and response models with Pydantic validation. |
| `app/database/` | SQLite connections and schema initialisation. |
| `app/mail/` | SMTP delivery and HTML templates using Jinja2. |
| `app/static/` | Favicon and product image placeholder. |
| `app/dependencies.py` | Wiring controllers, services, repositories and authentication. |
| `app/main.py` | FastAPI application, `/api` prefix, middleware and error handling. |

Controllers use services; services use repositories; repositories work with
SQLite. The API uses DTOs for JSON requests and responses. Product photos are
returned as binary HTTP responses.

## Shared data and behaviour

- Products include selling price, unit cost, stock, category, maker, description,
  photo and the booleans `isActive`, `isMadeToOrder` and `isCeremonialItem`.
- Public product routes only show active, non-deleted products. Admin routes also
  include inactive products.
- Regular orders contain customer details, a South African delivery address and
  saved product names and prices. Stock is deducted when an order is placed.
- Made-to-order products have stock `0` and are ordered without stock checks.
  `stock` remains required in product requests.
- Ceremonial items use separate requests with a reason. These are independent of
  regular orders and do not reduce stock.
- Product photos are stored as BLOBs in the same database. Without a photo, the
  backend automatically uses an SVG placeholder without text.

Inventory updates currently use the full product request through `PUT`. There is
no separate endpoint for stock adjustments only. Clients must include all required
product fields when updating a product.

## Connecting clients

The local base URL is `http://127.0.0.1:8000`; all application routes start with
`/api`. An ESP32 or another computer must use the backend's reachable IP address
or domain. On the ESP32, `127.0.0.1` refers to the device itself, not the computer
hosting the backend.

Start the local development server with `python -m scripts.run_server`; it listens
on all network interfaces. Docker binds to `127.0.0.1:8000` on the host by default.
See the main README for network access and production setup with HTTPS.

Admin requests use HTTP Basic Auth with an admin account's email address and
password. `/api/login` checks these credentials and returns the admin profile;
it does not create a session, cookie or token. Send credentials again with each
protected request. Public webshop requests do not need admin credentials.
Use HTTPS in production.

Browser clients may send cross-origin requests. The backend does not use cookie
credentials (`allow_credentials=False`); explicitly send the `Authorization`
header for admin actions. CORS applies to browsers, not to the ESP32's HTTP client.

## Running and checking

Run commands from the project directory:

```powershell
python -m pip install -r requirements.txt
python -m scripts.create_admin
python -m scripts.run_server
```

Alternatively, start Docker with a local `.env` based on `.env.example`:

```powershell
docker compose up -d --build
```

The database is stored locally at `database/database.db` and in Docker on the
persistent volume at `/app/database/database.db`. A new Docker volume starts
empty; the local database is not copied automatically.

Tests use temporary databases and simulated email delivery:

```powershell
python -m scripts.run_tests
```

## Automatic email

A new regular order, a new ceremonial request and a changed regular order status
trigger background emails. Templates are stored in `app/mail/templates/`.
SMTP settings belong in the local `.env`.

Ceremonial status changes do not send automatic emails; further communication is
manual. If email delivery fails, the saved order or status change is preserved.
There is currently no persistent email queue or automatic retry.
