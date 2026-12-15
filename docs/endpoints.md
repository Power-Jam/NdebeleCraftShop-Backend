# API endpoints

[Back to the documentation overview](README.md)

Local base URL: `http://127.0.0.1:8000`. The paths below already include `/api`.
Keep the trailing slash where shown to avoid redirects. Requests and responses
use JSON, except for image and documentation routes. Send
`Content-Type: application/json` with JSON requests.

`{product_id}` and `{order_id}` are database IDs. The webshop, inventory website
and ESP32 device all use these same endpoints.

## Authentication

**Public** means no login is required. **Admin** requires HTTP Basic Auth:

```http
Authorization: Basic <base64(email:password)>
```

Base64 is not encryption; use HTTPS in production. In Postman, select **Basic Auth**
and use your admin email address as the username. There are no session cookies or
bearer tokens. `/api/login` checks credentials; it does not create a session.
Create an admin account with `python -m scripts.create_admin`.

| Method | Endpoint | Access | Success | Response |
| --- | --- | --- | --- | --- |
| GET | `/api/login` | Admin | 200 | `UserResponse`: `id`, `name`, `email`. |

## Products

| Method | Endpoint | Access | Success | Behaviour / response |
| --- | --- | --- | --- | --- |
| GET | `/api/products/` | Public | 200 | List of `ProductResponse`; active products only. |
| GET | `/api/products/categories` | Public | 200 | Sorted list of unique categories from active products. |
| GET | `/api/products/category/{category}` | Public | 200 | Active products in that category; case-insensitive. |
| GET | `/api/products/search?q=searchterm` | Public | 200 | Active products whose names contain the search term; case-insensitive. |
| GET | `/api/products/{product_id}` | Public | 200 | One active product as `ProductResponse`. |
| POST | `/api/products/` | Admin | 201 | Create a product; returns `ProductResponse`. |
| PUT | `/api/products/{product_id}` | Admin | 200 | Replace product fields; returns `ProductResponse`. |
| DELETE | `/api/products/{product_id}` | Admin | 204 | Soft-delete the product; no response body. |
| GET | `/api/admin/products/` | Admin | 200 | Active and inactive products as `ProductResponse`. |
| GET | `/api/admin/products/{product_id}` | Admin | 200 | One active or inactive product as `ProductResponse`. |

Deleted products are excluded from public and admin product routes. Deletion
preserves existing order history. Publicly retrieving an inactive product returns
`404`. Lists without results return `[]`.

`q` is required and must contain at least one non-whitespace character. Search
only uses the product name. URL-encode categories and search terms, for example
`/api/products/category/Traditional%20Dress`.

### ProductRequest: POST and PUT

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

All fields shown are required except `isMadeToOrder` (defaults to `false`) and
`isActive` (defaults to `true`). Text fields must be non-empty. Prices are
non-negative decimal amounts; `stock` and `reorderThreshold` are integers from
`0` through `2^63 - 1`. Booleans must be JSON `true` or `false`.
Unknown fields are rejected.

`PUT` is not a partial update: send all required fields and the intended boolean
values. Omitting optional booleans applies their default values. Regular product
updates preserve the photo.

With `isMadeToOrder: true`, `stock` remains required, but its value is ignored and
stored as `0`. Orders do not check, deduct or restore stock for these products.
With `isActive: false`, the product is not publicly visible or available to order.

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

Decimal amounts are returned as JSON strings. `unitCost` is currently included
in public product responses. `image` is a path relative to the backend host,
not a BLOB in JSON. Inactive products use
`/api/admin/products/{product_id}/image`, which requires authentication.

## Product photos

| Method | Endpoint | Access | Success | Behaviour / response |
| --- | --- | --- | --- | --- |
| PUT | `/api/products/{product_id}/image` | Admin | 200 | Upload or replace a photo; returns `ProductResponse`. |
| GET | `/api/products/{product_id}/image` | Public | 200 | Photo or placeholder for an active product. |
| GET | `/api/admin/products/{product_id}/image` | Admin | 200 | Photo or placeholder for an active or inactive product. |

Upload using `multipart/form-data` with a file field named **`file`**. Let the
HTTP client set the multipart boundary in the `Content-Type` header. JPEG, PNG
and WebP are supported, up to 5 MiB and 20 million pixels.

The backend stores the photo as a BLOB in SQLite. GET returns binary content with
the appropriate image content type. Products without photos return an SVG
placeholder without text (`image/svg+xml`). There is no separate endpoint to
remove only a photo. Invalid images return `400`, oversized images return `413`,
and unknown or deleted products return `404`.

## Regular orders

| Method | Endpoint | Access | Success | Behaviour / response |
| --- | --- | --- | --- | --- |
| POST | `/api/orders/` | Public | 201 | Create an order; returns `OrderResponse`. |
| GET | `/api/orders/` | Admin | 200 | List of `OrderResponse`; optional `status` query parameter. |
| GET | `/api/orders/{order_id}` | Admin | 200 | One `OrderResponse`. |
| PATCH | `/api/orders/{order_id}/status` | Admin | 200 | Update the status; returns the updated `OrderResponse`. |

Example filter: `/api/orders/?status=pending`. Without a filter, all statuses are
included. Regular orders are not automatically deleted after completion and have
no DELETE endpoint.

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

`address_line2` and `suburb` are optional and default to `""`. `country` is optional,
defaults to `"ZA"` and only accepts that value. All other fields are required.
`products` must contain at least one line; `product_id` and `quantity` must be
positive integers no greater than `2^63 - 1`. Duplicate product lines are merged;
the combined quantity must also remain within this limit. Name: up to 200
characters; email: 254; address lines: 200 each; suburb and city: 100 each.

`postal_code` is a string of exactly four digits. Accepted provinces are:
`Eastern Cape`, `Free State`, `Gauteng`, `KwaZulu-Natal`, `Limpopo`, `Mpumalanga`,
`Northern Cape`, `North West` and `Western Cape`.

Only send product IDs and quantities for order lines. The backend determines
product names, prices, status and creation time. Ceremonial items require the
separate request route. The order and stock deductions are saved in one transaction.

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

Names and prices in order lines are snapshots. New orders receive a UTC creation
time; older orders may have `created_at: null`. This response has no total price,
payment or shipping cost fields.

### OrderStatusUpdateRequest

```json
{"status": "completed"}
```

| Current status | Allowed new status |
| --- | --- |
| `pending` | `completed`, `cancelled` |
| `completed` | `returned` |
| `cancelled` | No different status. |
| `returned` | No different status. |

Repeating the same status is allowed and does not cause another stock change or
status email. Cancellation and returns restore previously deducted stock once
for stocked products. Invalid transitions return `409`.

## Ceremonial requests

These are separate requests for ceremonial items, independent of regular orders.

| Method | Endpoint | Access | Success | Behaviour / response |
| --- | --- | --- | --- | --- |
| POST | `/api/ceremonial-orders/` | Public | 201 | Create a request; returns `CeremonialOrderResponse`. |
| GET | `/api/ceremonial-orders/` | Admin | 200 | List of `CeremonialOrderResponse`, newest first; optional `status` filter. |
| GET | `/api/ceremonial-orders/{order_id}` | Admin | 200 | One `CeremonialOrderResponse`. |
| PATCH | `/api/ceremonial-orders/{order_id}/status` | Admin | 200 | Update the status; returns `CeremonialOrderResponse`. |
| DELETE | `/api/ceremonial-orders/{order_id}` | Admin | 204 | Permanently delete the request; no response body. |

Example filter: `/api/ceremonial-orders/?status=pending`. Without a filter, closed
requests are also included.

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

All fields are required. Name and reason must be non-empty; name allows up to
200 characters, email 254 and reason 4000. `product_id` and `quantity` must be
positive integers no greater than `2^63 - 1`. The product must be active,
non-deleted and ceremonial. Do not send an address or price.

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

The backend records the product name and UTC creation time. Requests do not
reserve or deduct stock and do not appear in `/api/orders/`. Deleting a request
does not delete the product or change stock.

### CeremonialOrderStatusUpdateRequest

```json
{"status": "contacted"}
```

Available statuses are `pending` (awaiting review), `contacted` (contact made)
and `closed` (handled). Reopening a request as `pending` is allowed. Status
changes do not affect stock or send automatic emails. `closed` does not confirm
a purchase; closed requests are not automatically deleted.

## Other routes

| Method | Endpoint | Access | Success | Response |
| --- | --- | --- | --- | --- |
| GET | `/api/openapi.json` | Public | 200 | OpenAPI schema containing the API models. |
| GET | `/api/redoc` | Public | 200 | HTML documentation using ReDoc. |
| GET | `/api/favicon.svg` | Public | 200 | Backend SVG favicon. |
| GET | `/favicon.ico` | Public | 307 | Redirect to `/api/favicon.svg`. |

Swagger UI is disabled. CORS middleware also handles browser preflight requests
(`OPTIONS`); these are not separate application endpoints.

## Status codes and errors

| Code | Meaning |
| --- | --- |
| 200 | Successfully retrieved or updated. |
| 201 | Product, order or request created. |
| 204 | Successfully deleted; no response body. |
| 400 | Invalid product image. |
| 401 | Missing or invalid admin credentials. |
| 404 | Record does not exist, was deleted or is not publicly available. |
| 409 | Insufficient stock, invalid order status transition or the wrong ordering route for the product type. |
| 413 | Product image exceeds the file size or pixel limit. |
| 422 | Request validation failed, such as a missing field or invalid status. |
| 503 | Storage temporarily unavailable. |

Application errors use a JSON body such as:

```json
{"detail": "Error message"}
```

Validation errors (`422`) use a `detail` list with field information.
A search or list without results returns `200` with `[]`, not `404`.
Do not parse a `204` response as JSON.

## Email triggered by API actions

A new regular order, a new ceremonial request and an actual regular order status
change trigger background emails after saving. A successful HTTP response confirms
that the data was saved; it does not guarantee email delivery. Further communication
about ceremonial requests is handled manually by email.
