# TSETMC Options Platform

A dockerized platform for collecting, cleaning, storing, and analyzing Tehran Stock Exchange (TSETMC) option-market tick data across 25 underlying assets (from 1402 to present). The system combines a polite Python crawler & ETL pipeline, a Go REST API with PostgreSQL storage, and a Persian RTL React/TypeScript web application.

---

## Quick Start (Docker)

1. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```
2. Build and start the database, backend, and frontend:
   ```bash
   docker compose up -d --build db backend frontend
   ```
3. *(Optional, for a fresh machine without crawling)* Load the verified sample dataset so you can explore the full UI immediately:
   ```bash
   docker compose run --rm crawler python -m crawler seed-demo
   ```
4. Open the web application:
   - **Frontend (Persian RTL):** [http://localhost:3080](http://localhost:3080)
   - **Data Quality Dashboard:** [http://localhost:3080/quality](http://localhost:3080/quality)
   - **Backend Health:** [http://localhost:8085/api/v1/health](http://localhost:8085/api/v1/health)
   - **Database Health:** [http://localhost:8085/api/v1/health/db](http://localhost:8085/api/v1/health/db)
5. Stop all services:
   ```bash
   docker compose down
   ```

---

## Folder Layout

```text
├── backend/       # Go (Gin + GORM) REST API, embedded SQL migrations, and CLI
├── frontend/      # React + TypeScript + Vite RTL web app (Vazirmatn font)
├── crawler/       # Python polite fetcher, durable tick queue, candle/as-of ETL, QC
├── docs/          # API docs, DB schema, TSETMC cookbook, verified raw samples
├── infra/         # Infrastructure assets
├── .github/       # GitHub Actions CI workflows and PR templates
└── docker-compose.yml
```

---

## Data Pipeline Commands

All network requests go through `PoliteFetcher` (single worker, honest `User-Agent`, raw-first storage in `raw_responses`, automatic block pause/stop, and resumability).

```bash
# 1. Discover active option contracts & resolve underlying insCodes
docker compose run --rm crawler python -m crawler discover-options

# 2. Discover expired option contracts (from 1402/01/01)
docker compose run --rm crawler python -m crawler discover-expired

# 3. Fetch daily OHLCV history (GetClosingPriceDailyList) into daily_prices
docker compose run --rm crawler python -m crawler fetch-daily --all-underlyings --all-options

# 4. Plan and run the durable tick queue (only days with z_tot_tran > 0)
docker compose run --rm crawler python -m crawler plan-ticks
docker compose run --rm crawler python -m crawler run-queue

# 5. Bulk-load raw GetTradeHistory JSON into trade_ticks (idempotent)
docker compose run --rm crawler python -m crawler load-ticks

# 6. Build 1m, 5m, 15m, and 1h OHLCV candles from clean ticks
docker compose run --rm crawler python -m crawler build-candles

# 7. Build zero-lookahead as-of joined option_tick_stream
docker compose run --rm crawler python -m crawler build-stream

# 8. Generate and persist the Phase 1 Data Quality Report
docker compose run --rm crawler python -m crawler quality-report
```

---

## Running Tests

```bash
# Python crawler & ETL tests (mocked HTTP, no sleeps)
crawler/.venv/bin/pytest

# Go backend unit tests
(cd backend && go test ./...)

# Frontend lint and production build
(cd frontend && npm run lint && npm run build)
```

---

## Documentation

- [TSETMC API Cookbook](docs/cookbook.md)
- [Database Schema & Data Dictionary](docs/db-schema.md)
- [REST API Reference](docs/api.md)
- [Crawler Architecture & Politeness Guide](docs/crawler.md)

---

## AI Usage Disclosure

AI coding assistants were used during development for scaffolding, boilerplate generation, SQL/ETL optimization, frontend styling, and unit test authoring. All architectural decisions, TSETMC endpoint verification, data quality checks, and code reviews were directed, verified, and understood by the project author.
