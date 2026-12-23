# API Documentation

This document describes the REST API endpoints available in the TSETMC options platform backend service.

---

## Base URL
- Local environment: `http://localhost:8085/api/v1`
- Docker internal: `http://backend:8080/api/v1`

---

## Endpoints

### 1. Health Checks

#### `GET /api/v1/health`
Returns the operational status of the HTTP server.

**Response `200 OK`**:
```json
{
  "is_successful": true,
  "request_uuid": "c07449b2-38e9-4e89-a359-c290ee235ef9",
  "status_code": 200,
  "message": "ok",
  "data": {
    "status": "ok"
  },
  "errors": null,
  "error_code": 0
}
```

#### `GET /api/v1/health/db`
Performs a ping (`SELECT 1`) against PostgreSQL via GORM to verify live database connectivity.

**Response `200 OK`**:
```json
{
  "is_successful": true,
  "request_uuid": "9a2b069d-d36b-4ee6-8ac4-16c3a5756199",
  "status_code": 200,
  "message": "database connection healthy",
  "data": {
    "status": "ok",
    "db": "connected"
  },
  "errors": null,
  "error_code": 0
}
```

---

### 2. Underlying Assets

#### `GET /api/v1/underlyings`
Returns a paginated list of underlying instruments (stocks, ETFs, mutual funds) traded on the exchange, sorted alphabetically by symbol (`symbol ASC`).

#### Query Parameters
| Parameter | Type | Required | Default | Constraints | Description |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `page` | integer | No | `1` | `>= 1` | Page number to retrieve (1-based index). |
| `page_size` | integer | No | `20` | `1 <= page_size <= 100` | Number of items per page. |

#### Success Response (`200 OK`)
```json
{
  "is_successful": true,
  "request_uuid": "b6a8276c-38fb-41c9-a9a7-e5fa4e6720eb",
  "status_code": 200,
  "message": "success",
  "data": {
    "items": [
      {
        "id": 20,
        "symbol": "اخابر",
        "name": "مخابرات ايران",
        "ins_code": "22811176775480091",
        "asset_type": "stock",
        "active_options_count": 41
      },
      {
        "id": 1,
        "symbol": "اطلس",
        "name": "صندوق اطلس",
        "ins_code": null,
        "asset_type": "etf",
        "active_options_count": 0
      }
    ],
    "page": 1,
    "page_size": 2,
    "total": 25
  },
  "errors": null,
  "error_code": 0
}
```

#### Field Descriptions
- `data`: Paginated payload object:
  - `items`: Array of underlying asset records.
    - `id`: Unique surrogate identifier (bigserial).
    - `symbol`: Official Persian symbol (e.g. `خودرو`, `همتراز`).
    - `name`: Full formal company/fund name if resolved.
    - `ins_code`: TSETMC instrument code string, or `null` if not yet resolved.
    - `asset_type`: Asset classification (`stock`, `etf`, `fund`).
    - `active_options_count`: Total number of active listed option contracts on this underlying.
  - `page`: The current active page number.
  - `page_size`: The number of items requested per page.
  - `total`: Total count of underlying assets across all pages.

---

#### `GET /api/v1/underlyings/:id/options`
Returns a paginated list of option contracts listed on the specified underlying asset. Supports filtering by option contract type (`call` or `put`).

#### Path Parameters
- `id` (integer, required): Unique identifier of the underlying asset.

#### Query Parameters
| Parameter | Type | Required | Default | Constraints | Description |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `page` | integer | No | `1` | `>= 1` | Page number to retrieve (1-based index). |
| `page_size` | integer | No | `20` | `1 <= page_size <= 100` | Number of items per page. |
| `type` | string | No | `""` | `call` or `put` | Optional filter by contract type (`call` = اختیار خرید, `put` = اختیار فروش). |

#### Success Response (`200 OK`)
```json
{
  "is_successful": true,
  "request_uuid": "7a356db4-8176-4d2b-bbfa-60d7ee80d322",
  "status_code": 200,
  "message": "success",
  "data": {
    "underlying": {
      "id": 11,
      "symbol": "خودرو",
      "name": "ايران خودرو",
      "ins_code": "65883838195688438",
      "asset_type": "stock",
      "active_options_count": 39
    },
    "items": [
      {
        "id": 45,
        "ins_code": "4526677786911636",
        "symbol": "ضخود1169",
        "name": "اختيارخ خودرو-900-1405/11/07",
        "underlying_id": 11,
        "option_type": "call",
        "strike_price": 900,
        "begin_date": "2026-10-31",
        "end_date": "2027-01-27",
        "contract_size": 1000,
        "is_active": true
      }
    ],
    "page": 1,
    "page_size": 20,
    "total": 39
  },
  "errors": null,
  "error_code": 0
}
```

#### Field Descriptions
- `data`:
  - `underlying`: Metadata of the parent underlying asset.
  - `items`: Array of option contracts sorted by maturity date and strike price.
    - `id`: Internal unique option ID.
    - `ins_code`: TSETMC instrument code.
    - `symbol`: Persian contract symbol (e.g. `ضخود1169`, `طخود1169`).
    - `name`: Full Persian contract name.
    - `underlying_id`: Reference to parent underlying asset.
    - `option_type`: Contract derivative type (`call` or `put`).
    - `strike_price`: Strike execution price in IRR.
    - `begin_date`: Trading start date (ISO `YYYY-MM-DD`).
    - `end_date`: Expiry maturity date (ISO `YYYY-MM-DD`).
    - `contract_size`: Lot size (number of shares, usually 1000).
    - `is_active`: Operational trading status.
  - `page`, `page_size`, `total`: Pagination metrics.

#### Error Responses
- **`404 Not Found`**: Returned when `:id` does not match any underlying asset in `underlying_assets`.
- **`400 Bad Request`**: Returned when `:id` is not a positive integer, or `type` is not `call` or `put`.

#### Error Response (`400 Bad Request`)
Returned when invalid pagination parameters are provided (e.g. `page < 1`, `page_size < 1`, `page_size > 100`, or non-integer values).

```json
{
  "is_successful": false,
  "request_uuid": "d35f6610-1849-4702-869d-21019688ae21",
  "status_code": 400,
  "message": "page_size must be an integer greater than or equal to 1",
  "data": {},
  "errors": [
    "page_size must be an integer greater than or equal to 1"
  ],
  "error_code": 40000
}
```

---

### 3. Raw Responses & Trade Data Extraction

#### `GET /api/v1/raw-responses`
Returns the list of all archived raw responses stored in the `raw_responses` table, excluding response bodies to conserve bandwidth.

##### Success Response (`200 OK`)
```json
{
  "is_successful": true,
  "request_uuid": "4b886829-ee37-4f69-a208-66405d1115d8",
  "status_code": 200,
  "message": "success",
  "data": [
    {
      "id": 1,
      "endpoint": "/Trade/GetTradeHistory/31459957843277944/20261111/false",
      "ins_code": "31459957843277944",
      "http_status": 200,
      "is_blocked": false,
      "fetched_at": "2026-11-24T16:48:35.688168Z",
      "body_size": 2723
    }
  ],
  "errors": null,
  "error_code": 0
}
```

##### Field Descriptions
- `data`: Array of raw response metadata items:
  - `id`: Unique surrogate primary key.
  - `endpoint`: API endpoint path.
  - `ins_code`: TSETMC instrument code.
  - `http_status`: HTTP status code returned when fetched.
  - `is_blocked`: Flag indicating if the response was a block/captcha.
  - `fetched_at`: UTC timestamp of when response was fetched.
  - `body_size`: Byte length of the verbatim response body.

---

#### `GET /api/v1/raw-responses/:id/trades`
Parses the stored raw JSON payload of a `GetTradeHistory` response and returns individual trade items along with an aggregated summary. Excludes canceled trades (`canceled != 0`) from the summary metrics.

##### Path Parameters
- `id` (integer, required): The ID of the raw response record.

##### Success Response (`200 OK`)
```json
{
  "is_successful": true,
  "request_uuid": "8ef6f8ac-ce85-40a1-bc1d-98dfbbd825d6",
  "status_code": 200,
  "message": "success",
  "data": {
    "summary": {
      "trade_count": 14,
      "total_volume": 1251,
      "total_value": 377073,
      "min_price": 290,
      "max_price": 313,
      "first_price": 290,
      "last_price": 299
    },
    "trades": [
      {
        "n_tran": 14,
        "time": "12:29:40",
        "volume": 10,
        "price": 299,
        "canceled": false
      },
      {
        "n_tran": 13,
        "time": "12:15:21",
        "volume": 6,
        "price": 299,
        "canceled": false
      }
    ]
  },
  "errors": null,
  "error_code": 0
}
```

##### Field Descriptions
- `summary`:
  - `trade_count`: Total number of valid (non-canceled) trades.
  - `total_volume`: Sum of trade volumes for valid trades.
  - `total_value`: Sum of (volume * price) for valid trades.
  - `min_price`: Lowest transaction price among valid trades.
  - `max_price`: Highest transaction price among valid trades.
  - `first_price`: Transaction price of the earliest trade of the session.
  - `last_price`: Transaction price of the latest trade of the session.
- `trades`: Array of all trades:
  - `n_tran`: Sequential transaction number.
  - `time`: Trade timestamp formatted as `HH:MM:SS`.
  - `volume`: Trade share/contract quantity (`qTitTran`).
  - `price`: Executed transaction price (`pTran`).
  - `canceled`: Boolean flag indicating if trade was canceled.

##### Error Responses
- **`404 Not Found`**: Returned when `:id` does not exist in `raw_responses`.
- **`400 Bad Request`**: Returned when `:id` is not a positive integer, or when the endpoint of the record is not a `GetTradeHistory` response.


---

### 4. Data Quality & Market Data (Candles, Daily Prices, Clean Ticks)

#### `GET /api/v1/quality/latest`
Returns the most recent persisted Phase 1 data quality report from `data_quality_reports`, including underlying/option registry counts, tick coverage vs trading calendar, exact daily reconciliation rate, canceled/invalid tick counts, and zero-lookahead verification for `option_tick_stream`.

#### `GET /api/v1/instruments/:ins_code/daily`
Returns daily OHLCV and volume history from `daily_prices` ordered by `trade_date DESC`.
- **Query Params:** `limit` (default `120`, max `1000`).

#### `GET /api/v1/instruments/:ins_code/candles`
Returns aggregated OHLCV candles from `candles` ordered chronologically (`bucket_start_utc ASC`) for charting.
- **Query Params:**
  - `timeframe`: one of `1m`, `5m`, `15m`, `1h` (default `5m`).
  - `limit`: default `200`, max `2000`.

#### `GET /api/v1/instruments/:ins_code/ticks`
Returns clean parsed trade ticks from `trade_ticks` ordered by `ts_utc DESC, n_tran DESC`.
- **Query Params:**
  - `date`: optional ISO date filter (`YYYY-MM-DD`).
  - `limit`: default `500`, max `2000`.
