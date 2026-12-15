# TSETMC Options Platform

A dockerized platform for collecting, storing, and analyzing Tehran Stock Exchange (TSETMC) option-market tick data. The system provides a modular architecture with an automated data ingestion pipeline, a high-performance Go backend with PostgreSQL storage, and a TypeScript/React frontend dashboard for monitoring and data exploration.

## Quick Start

1. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```
2. Build and start all services via Docker Compose:
   ```bash
   docker compose up -d --build
   ```
3. Open the frontend in your browser:
   [http://localhost:3080](http://localhost:3080)

4. Verify backend health endpoints:
   - Application health: [http://localhost:8085/api/v1/health](http://localhost:8085/api/v1/health)
   - Database health: [http://localhost:8085/api/v1/health/db](http://localhost:8085/api/v1/health/db)

## Folder Layout

```text
├── backend/       # Go REST API service, migrations, and CLI commands
├── frontend/      # React + TypeScript + Vite SPA dashboard
├── crawler/       # Python tick data crawler (added in later cards)
├── docs/          # Platform documentation and guides (cookbook in E1-1)
├── infra/         # Infrastructure configurations and deployment assets
├── .github/       # GitHub Actions CI workflows and PR templates
└── docker-compose.yml # Orchestration for local development and services
```

## Tick queue

`plan-ticks` queues one `GetTradeHistory` job for every option day in `daily_prices` with `z_tot_tran > 0`. Days already stored in `raw_responses` are marked skipped. `run-queue` fetches pending jobs with one worker. Extra delay starts at `TICK_MIN_DELAY_SECONDS` (0 after the 2026-12-11 probe: eight back-to-back calls all returned HTTP 200). A timeout or error widens that gap; twenty clean replies narrow it again. A block waits `TICK_BLOCK_WAIT_SECONDS` (900) and retries the same job. Results are logged to Telegram when the bot token is set.

```bash
docker compose run --rm crawler python -m crawler plan-ticks
docker compose run --rm crawler python -m crawler run-queue --limit 5
```

Omit `--limit` only when the full pending queue should run. That is hundreds of thousands of requests at the 300s pace.

## Workflow

To maintain code quality and delivery standards, adhere to the following workflow rules:
- **No Direct Push to `main`**: All changes must go through feature branches and pull requests.
- **Branch Naming**: Use the format `<card-id>-<desc>` (e.g., `E6-1-repo-skeleton`).
- **Commit Messages**: Follow conventional commits: `type(scope): message` (e.g., `feat(backend): add health endpoints`).
- **Pull Requests**: Open a PR using the provided PR template, conduct self-review, and ensure CI checks are green before merging.

## AI Usage Disclosure

An AI coding agent was used for initial repository scaffolding, boilerplate generation, and configuration setup. The author thoroughly reviewed, tested, and understands all code within this repository. Core domain components including crawler routines, contract registry logic, and quality control (QC) checks are authored and verified by the platform author.
