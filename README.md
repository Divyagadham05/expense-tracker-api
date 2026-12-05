# Expense Manager REST API

A REST API built with **FastAPI + SQLite** to manage personal expenses.
Built to demonstrate the core concepts of REST APIs.

**Author:** Divya Gadham

## How to run
```
pip install fastapi uvicorn sqlalchemy pytest httpx
python -m uvicorn main:app --reload
```
Open `http://127.0.0.1:8000/docs` (Swagger UI) to test the API.
All endpoints need the header `X-API-Key: my-secret-key-123`
(in Swagger: click **Authorize**).

## Endpoints
| Method | URL | Purpose | Success | Errors |
|---|---|---|---|---|
| GET | `/` | Health check | 200 | 401, 429 |
| POST | `/api/v1/expenses` | Create an expense | 201 + Location header | 401, 422, 429 |
| GET | `/api/v1/expenses` | List (filter, sort, paginate) | 200 + X-Total-Count | 401, 422, 429 |
| GET | `/api/v1/expenses/{id}` | Get one expense | 200 / 304 (ETag) | 401, 404, 429 |
| PUT | `/api/v1/expenses/{id}` | Replace the whole expense | 200 | 401, 404, 422, 429 |
| PATCH | `/api/v1/expenses/{id}` | Change some fields | 200 | 401, 404, 422, 429 |
| DELETE | `/api/v1/expenses/{id}` | Delete an expense | 204 | 401, 404, 429 |
| GET | `/api/v1/summary` | Total spent per category | 200 | 401, 429 |

### Query parameters for `GET /api/v1/expenses`
`category`, `min_amount`, `max_amount`, `sort` (date/amount/title),
`order` (asc/desc), `page`, `limit` (max 100)

Example: `/api/v1/expenses?category=food&sort=amount&order=desc&page=1&limit=10`

## REST concepts demonstrated
| Concept | Where in this project |
|---|---|
| Resources and URI design | `/api/v1/expenses` (plural noun, no verbs) |
| HTTP methods | GET, POST, PUT, PATCH, DELETE |
| Status codes | 200, 201, 204, 304, 401, 404, 422, 429 |
| JSON | All requests and responses |
| Headers | `Content-Type`, `X-API-Key`, `Location`, `ETag`, `X-Total-Count`, `Cache-Control` |
| Statelessness | The API key is sent with every request, no server session |
| Authentication | API key (401 if missing or wrong) |
| Query parameters | Filtering and sorting |
| Pagination | `page` and `limit` + `X-Total-Count` header |
| Versioning | `/api/v1/` |
| Validation | Pydantic rules, e.g. amount > 0, limit <= 100 (422) |
| Error format | JSON `{"detail": "..."}` |
| Rate limiting | 30 requests per minute per client (429) |
| CORS | Only `http://localhost:3000` allowed |
| Caching | ETag + `If-None-Match` returns 304 Not Modified |
| Documentation | Swagger UI at `/docs`, ReDoc at `/redoc` |
| Testing | 14 automated pytest tests |

## Idempotency notes
- GET, PUT, DELETE: repeating the call leaves the same final state.
- POST: not idempotent. Sending it twice creates two records.

## Project structure
```
database.py   SQLite connection
models.py     database table
schemas.py    request and response validation
main.py       endpoints, authentication, rate limiting, CORS, caching
test_api.py   automated tests
```

## Run the tests
```
python -m pytest -v
```