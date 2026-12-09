# Native dev workflow (DB in Docker, apps on host). See scripts/dev.sh.
.PHONY: dev dev-db dev-down dev-check test-backend

dev:          ## start db + backend + ai_service + frontend
	@scripts/dev.sh up

dev-db:       ## start only Postgres + pgvector
	@scripts/dev.sh db

dev-down:     ## stop the database container
	@scripts/dev.sh down

dev-check:    ## check prerequisites (docker, uv, npm)
	@scripts/dev.sh check

test-backend: dev-db ## run Django tests against the dev pgvector DB
	@cd backend && DJANGO_DEBUG=True DATABASE_URL=postgres://dealflow:dealflow@localhost:$${DB_PORT:-5433}/dealflow_db .venv/bin/python manage.py test
