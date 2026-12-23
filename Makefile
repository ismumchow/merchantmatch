PY := api/.venv/bin/python
PIP := api/.venv/bin/pip
MANAGE := cd api && .venv/bin/python manage.py

.PHONY: up down psql install migrate seed run test lint dashboard synth

up:
	docker compose up -d --wait

down:
	docker compose down

psql:
	docker compose exec db psql -U merchantmatch

install:
	python3 -m venv api/.venv
	$(PIP) install --upgrade pip
	$(PIP) install -e "api[dev]"

migrate:
	$(MANAGE) migrate

seed:
	$(MANAGE) seed_catalog

run:
	$(MANAGE) runserver 8000

test:
	cd api && .venv/bin/pytest

lint:
	cd api && .venv/bin/ruff check . && .venv/bin/ruff format --check .

dashboard:
	npm --prefix dashboard run dev

synth:
	cd infra && CDK_DEFAULT_ACCOUNT=123456789012 CDK_DEFAULT_REGION=us-east-1 \
		npx --yes aws-cdk@2 synth --app ".venv/bin/python app.py" --quiet
