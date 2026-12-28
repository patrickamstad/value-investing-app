# Commands for local development. "make" lists them.
# All of them change only the local Docker database. copy-prod-db also reads from production.

JOB_DIR   = value-investing-backend/migrations/quickfs_database
JOB_IMAGE = value-investing-job-dev
# Shares the network of the database container, so "localhost" is always the local database, whatever .env says
RUN_JOB   = docker run --rm --network container:postgres_db --env-file $(JOB_DIR)/.env -e DB_HOST=localhost -e DB_PORT=5432 $(JOB_IMAGE) python

.DEFAULT_GOAL := help
.PHONY: help start-dev-env copy-prod-db job-image refresh-fundamentals refresh-prices refresh-op-assets refresh-fx refresh-valuation refresh-screener

help:
	@awk -F ':.*## ' '/^[a-z-]+:.*## /{printf "  make %-22s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

start-dev-env: ## Start the app with Docker
	docker compose up -d
	@echo "App: http://localhost:3000   API: http://localhost:8001   pgAdmin: http://localhost:8080"

copy-prod-db: ## Replace the dev database with a copy of production (asks first)
	bash copy_prod_to_dev.sh

# The steps of the nightly job, in its order. Several at once: make refresh-valuation refresh-screener
# The first step of the nightly job (download from EODHD to S3) is left out: it costs credits and changes the S3 files of production.

job-image:
	docker compose up -d --wait db
	docker build -q --target dev -t $(JOB_IMAGE) $(JOB_DIR)

refresh-fundamentals: job-image ## 1. Import the financial statements from S3 (takes long)
	$(RUN_JOB) main.py --type bulk

refresh-prices: job-image ## 2. Get the latest prices from EODHD (takes long, uses API credits)
	$(RUN_JOB) migrate_close_prices.py

refresh-op-assets: job-image ## 3. Calculate operating assets and liabilities
	$(RUN_JOB) migrate_op_assets_and_liabilities.py

refresh-fx: job-image ## 4. Get the exchange rates from EODHD
	$(RUN_JOB) migrate_fx_rates.py

refresh-valuation: job-image ## 5. Calculate the valuations
	$(RUN_JOB) migrate_valuation_data.py

refresh-screener: job-image ## 6. Fill the screener table
	$(RUN_JOB) migrate_screener_data.py
