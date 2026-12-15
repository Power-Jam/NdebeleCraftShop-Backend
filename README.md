# NdebeleCraftShop-Backend

This backend connects the webshop website, the inventory management website and
a standalone ESP32 IoT device that combines webshop and inventory functions.
All three clients use the same REST API and SQLite database for shared product,
stock and order data. The ESP32 can use the API without either website being
open; shared data requires a connection to the backend.

See [the documentation](docs/README.md) for the project overview and
[all endpoints](docs/endpoints.md) for authentication, requests and responses.

All data is stored in **database/database.db**: `users`, `products`, `orders`,
`order_items` and `ceremonial_orders`. A new database starts empty. No sample
products or admin accounts are created automatically. The local database file
is not committed to Git.

Install the dependencies and create an admin account:

```powershell
python -m pip install -r requirements.txt
python -m scripts.create_admin
```

Start the API from the project directory:

```powershell
python -m scripts.run_server
```

The server listens on all network interfaces on port `8000`.
On your own computer, use `http://127.0.0.1:8000/api/products/`.
Other devices on the same network use
`http://<your-local-IPv4-address>:8000/api/products/`.
Find your local IPv4 address with `ipconfig`. If Windows Firewall asks for access,
allow it on your private network. If connections are still blocked, the firewall
must allow incoming TCP traffic on port `8000` from your local network.

Basic Auth sends your email address and password with every protected request.
Passwords are stored as Argon2id hashes. Use HTTPS outside localhost.
Update an existing admin account with `python -m scripts.create_admin --replace`.

## Production with Docker

Create a local `.env` based on `.env.example`, then run these commands from the
project directory:

```powershell
docker compose up -d --build
docker compose ps
docker compose logs -f api
```

Docker Desktop must be running with Linux containers, or use Docker Engine with
the Compose plugin on your Linux server. The image runs Uvicorn without autoreload,
with one worker and as a non-root user. HTML templates and static files are
included in the image; your `.env`, local database and backups are excluded.

SQLite is stored at `/app/database/database.db` in the container, on the persistent
`sqlite-data` Docker volume. Orders, products, photos and admin accounts survive
rebuilding or replacing the container. Use one API container with this SQLite file.

The volume starts empty on its first use. Create an admin account:

```powershell
docker compose exec api python -m scripts.create_admin
```

Alternatively, import your existing local database. Only do this during initial
setup, before the production API receives traffic: it replaces the database in
the volume. The first command uses SQLite to create a consistent copy of your
local database.

```powershell
python -c "import sqlite3; source=sqlite3.connect('database/database.db'); target=sqlite3.connect('database/docker-import.db'); source.backup(target); target.close(); source.close()"
docker compose cp database/docker-import.db api:/tmp/docker-import.db
docker compose exec -T api python -c "import sqlite3; source=sqlite3.connect('/tmp/docker-import.db'); target=sqlite3.connect('/app/database/database.db'); source.backup(target); target.close(); source.close()"
docker compose restart api
```

By default, the API is only accessible on the Docker host at `127.0.0.1:8000`.
Place an HTTPS reverse proxy in front of the API in production so Basic Auth uses
an encrypted connection. To share the container on your local network, set
`API_BIND_HOST=0.0.0.0` in `.env`. Use `API_PORT` to choose another host port if
your local development server already uses port 8000.

Update the application with `docker compose up -d --build`. Stop it with
`docker compose down`; this preserves the volume. Do not use
`docker compose down -v` if you want to keep the database: that option also deletes
the volume. Persistent storage does not replace a backup.
The built-in healthcheck checks the API and database through the categories route.
When stopping, the container allows time for requests and background emails to finish.

## API access

All application endpoints start with `/api`. Swagger UI is disabled.
Cross-origin requests are allowed from any origin, with all methods and headers.
For Basic Auth, explicitly send the `Authorization` header from the frontend.
Do not use `credentials: "include"`; cookie credentials are disabled.
The schema is available at `/api/openapi.json`; ReDoc is at `/api/redoc`.
ReDoc uses the SCB5000 logo as its favicon. The vector file is stored at
`app/static/favicon.svg` and is served at `/api/favicon.svg`.

| Method | Route | Access |
| --- | --- | --- |
| GET | `/api/login` | Admin |
| POST | `/api/products/` | Admin |
| GET | `/api/products/` | Public |
| GET | `/api/products/categories` | Public |
| GET | `/api/products/category/{category}` | Public |
| GET | `/api/products/search?q=searchterm` | Public |
| GET | `/api/products/{id}` | Public |
| PUT | `/api/products/{id}` | Admin |
| DELETE | `/api/products/{id}` | Admin |
| PUT | `/api/products/{id}/image` | Admin |
| GET | `/api/products/{id}/image` | Public |
| GET | `/api/admin/products/` | Admin |
| GET | `/api/admin/products/{id}` | Admin |
| GET | `/api/admin/products/{id}/image` | Admin |
| POST | `/api/orders/` | Public |
| GET | `/api/orders/?status=pending` | Admin |
| GET | `/api/orders/{id}` | Admin |
| PATCH | `/api/orders/{id}/status` | Admin |
| POST | `/api/ceremonial-orders/` | Public |
| GET | `/api/ceremonial-orders/` | Admin |
| GET | `/api/ceremonial-orders/{id}` | Admin |
| DELETE | `/api/ceremonial-orders/{id}` | Admin |
| PATCH | `/api/ceremonial-orders/{id}/status` | Admin |

## Products and stock

Product POST and PUT requests use the same `ProductRequest`, containing `name`,
`unitCost` (required non-negative decimal unit cost), `price`, `stock`,
`reorderThreshold`, `category`, `maker`, `description` and `isCeremonialItem`.
`isCeremonialItem` is required as a JSON boolean (`true` or `false`, without quotes).
Existing products default to `false` when this field is added to the schema.

`stock` is always required as a non-negative integer, including when
`isMadeToOrder: true`. For made-to-order products, send `stock: 0`. The supplied
stock value is ignored, stored as `0` and returned as `0`. Ordering these products
does not check or reduce stock; cancellation and returns do not add stock either.
Existing products retain their stock and default to `isMadeToOrder: false`.
Switching back to a stocked product requires a stock value. Each order line records
whether stock was actually deducted.

`isActive` determines whether a product is visible and available to order in the
webshop. It defaults to `true`, including for existing products. Public product
lists, category filters and search results only show active products. Publicly
retrieving an inactive product or its photo returns `404`; ordering it is also
rejected, including for made-to-order products.

Protected admin routes show active and inactive products, excluding deleted ones.
Inactive products have protected photo URLs under `/api/admin/products/`.
Updates, photo uploads and deletion use the existing protected `/api/products/`
routes. Include the intended `isActive` value when updating a product.
Deactivation preserves existing orders and stock.

`maker` and `description` must be non-empty strings on creation and update.
Existing records receive empty strings when these columns are first added.
The database generates the product ID. Creation returns `201`, updates return
`200` and deletion returns `204`.
`unitCost` is included in product responses, including public responses; existing
products default to `0` when the column is added. `price` remains the selling price
used for orders.

`GET /api/products/categories` returns a sorted list of unique categories from
active, non-deleted products, such as `["Baskets", "Jewellery"]`. Case differences
do not create duplicate categories. With no matching products, it returns `[]`.
Authentication is not required.

## Product photos

Upload photos separately after creating a product using
`PUT /api/products/{id}/image`, with Basic Auth and a `multipart/form-data` body
containing a file field named `file`. JPEG, PNG and WebP are supported, up to
5 MiB and 20 million pixels. The backend validates the image and stores it as a
BLOB in the same SQLite database, together with the detected content type.
Uploading replaces the existing photo and returns `200` with the product response.
Invalid images return `400`; oversized images return `413`.

The `image` response field contains `/api/products/{id}/image` for active products
and `/api/admin/products/{id}/image` for inactive products. GET returns the photo,
or a neutral SVG placeholder without text if no photo has been uploaded.
Unknown or deleted products return `404`. Regular product updates preserve the
photo. Schema updates preserve existing records; legacy text values in `image`
are not uploaded photos and are no longer used. Do not include `image` in product
request JSON.

The Postman collection includes a **Product photos** folder. Use an existing
product ID, select a local file for the upload, and run it before deleting the product.

## Orders

An order contains `name`, `email`, a South African delivery address and `products`
with a `product_id` and `quantity` for each line:

```json
{
  "name": "Recipient name",
  "email": "recipient@example.com",
  "address_line1": "Street and house number or delivery address",
  "address_line2": "",
  "suburb": "",
  "city": "Pretoria",
  "province": "Gauteng",
  "postal_code": "0083",
  "country": "ZA",
  "products": [{"product_id": 1, "quantity": 1}]
}
```

`address_line1`, `city`, `province` and `postal_code` are required.
`address_line2` and `suburb` are optional. Only `ZA` is accepted as the country.
Keep postal codes as strings of four digits, including leading zeroes.
Use one of the nine official province names: Eastern Cape, Free State, Gauteng,
KwaZulu-Natal, Limpopo, Mpumalanga, Northern Cape, North West or Western Cape.

The server sets `created_at` in UTC and returns it as an ISO 8601 timestamp.
Clients cannot supply it, and status changes do not modify it.
The server also determines product names and prices and stores them in the order
lines. Creating an order and deducting stock happen in the same transaction.
New orders start as `pending`.

Schema updates add the new columns to existing databases. Existing orders are
preserved; unknown creation times remain `null`, and previously missing address
fields remain empty. New orders always have a server timestamp and a validated address.

Allowed transitions are `pending -> completed`, `pending -> cancelled` and
`completed -> returned`. Cancellation and returns restore previously deducted
stock once for stocked products. Repeating the same status does not restore it again.

Invalid input returns `422`, missing credentials return `401`, unknown IDs return
`404`, and insufficient stock or invalid status transitions return `409`.

## Postman

Import `postman/NdebeleCraftShop.postman_collection.json` into Postman.
Fill in your admin, product and customer details in the collection variables.
Use `addressLine1`, `addressLine2`, `suburb`, `city`, `province` and `postalCode`
for delivery addresses. `created_at` is returned by the server only.
Run requests from top to bottom. Product and order IDs are captured automatically
after creation. Store passwords only in your local Postman configuration.

## Ceremonial requests

Ceremonial items use a separate request form instead of the normal shopping cart.
The frontend can choose this flow using `isCeremonialItem` in the product response.
Send the form as JSON to `POST /api/ceremonial-orders/`:

```json
{
  "name": "Customer name",
  "email": "customer@example.com",
  "reason": "Why I would like to buy this item",
  "product_id": 8,
  "quantity": 1
}
```

The product must be active, non-deleted and ceremonial. The backend records its
name and the UTC creation time and returns `201` with the request. The client
does not send a product object, price or delivery address. Invalid input returns
`422`, unavailable products return `404`, and non-ceremonial products return `409`.
Ordering ceremonial items through the normal order POST also returns `409`.

These requests are stored in `ceremonial_orders`, do not appear in `/api/orders/`
and do not reserve or deduct stock. Admins retrieve them using Basic Auth through
`GET /api/ceremonial-orders/` or `GET /api/ceremonial-orders/{id}`. Lists show the
newest requests first. Customers receive an automatic receipt confirmation;
further communication is handled manually by email.
The Postman collection includes a **Ceremonial orders** folder.

`DELETE /api/ceremonial-orders/{id}` permanently removes only that request.
It returns `204` without a response body, or `404` if the request does not exist.
The product, stock and other requests are preserved.

Ceremonial requests start with `status: "pending"`. Existing requests receive
`pending` when the status column is added. Admins update the status through
`PATCH /api/ceremonial-orders/{id}/status`, for example with `{"status":"contacted"}`.
This returns `200` with the updated request. Available statuses are `pending`
(awaiting review), `contacted` (contact made) and `closed` (handled).
Reopening a request as `pending` is allowed. Status updates do not send emails,
change stock or delete requests. `closed` is not a purchase confirmation.
Filter lists with `GET /api/ceremonial-orders/?status=pending`.
Without a filter, all statuses are included, including closed requests.

## Email

Email functionality lives in `app/mail/`. Create a local `.env` based on
`.env.example` and fill in your SMTP credentials. This file is not committed.
Settings are loaded when sending is first requested, so the backend can start
without email configuration.

For Gmail, use `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587` and
`SMTP_SECURITY=starttls`, your full Gmail address as `SMTP_USERNAME` and a Google
app password as `SMTP_PASSWORD`. Two-step verification must be enabled.
See [Google app passwords](https://support.google.com/accounts/answer/185833?hl=en)
and [Google SMTP settings](https://developers.google.com/workspace/gmail/imap/imap-smtp).
Leave `MAIL_FROM` empty to use your SMTP username as the sender address.

Call the function from Python:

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

HTML templates are stored in `app/mail/templates/` and share `base.html`.
`notification.html` remains available for standalone messages. Jinja2 fills in
variables, escapes customer input and reports missing variables. A plain-text
version is added automatically; override it with `text_body="..."` if needed.
Optionally supply `reply_to="..."`. `MailService.render_template(...)` renders
HTML without sending an email.

The shared base explicitly requests light mode using `color-scheme: light only`
and fixed background and text colours. Gmail supports this opt-out for Google
accounts in its mobile apps; see [Google's dark theme documentation](https://developers.google.com/workspace/gmail/design/css#dark-theme).
Other email clients may still adjust colours; light mode cannot be enforced universally.

To use another provider, change the settings. Use `SMTP_SECURITY=ssl` with the
appropriate port (often `465`) for direct TLS, or `starttls` with its STARTTLS port.
There is no unencrypted fallback. `SMTP_TIMEOUT` defaults to 15 seconds.
Restart the backend after changing SMTP settings.

Optional settings are `MAIL_SITE_NAME`, `MAIL_SITE_URL`, `MAIL_BRAND_IMAGE_URL`
and `MAIL_SUPPORT_EMAIL`. Website and banner links are omitted when their URLs
are not configured. The support address defaults to the sender address.
Banners must use publicly accessible images; local paths do not work in customer
inboxes. No public order tracking page exists yet, so individual order links
are not displayed.

`send_mail` is synchronous and returns `None` on success. Invalid configuration
raises `MailConfiguration`; connection, authentication or delivery failures raise
`MailDeliveryFailed`. Templates and input are checked before opening a connection.

Automatic emails run as background tasks after saving:

- New regular order: `order_confirmation.html`.
- New ceremonial request: `ceremonial_order_confirmation.html`.
- Changed regular order status: `order_status_update.html`.

Confirmations use the product names, prices and quantities saved in the order and
show amounts in rand. Makers are not shown because orders do not store maker
snapshots. Shipping costs and the final total show `To be confirmed`, because
these values are not yet recorded on orders. A receipt does not confirm payment.

Repeating the same status does not send a second email, including concurrent
identical updates. Failed orders, reads and deletions do not send emails.
Ceremonial statuses are internal administration and do not send automatic updates;
further customer communication is manual.

If delivery fails, the error is logged and the order or status change remains
saved. There is no automatic retry or persistent email queue. A background task
can be lost during a server shutdown. Tests simulate delivery, even when a
developer has real SMTP credentials in `.env`.

## Tests

Tests use their own temporary databases and do not modify the application database:

```powershell
python -m scripts.run_tests
```
