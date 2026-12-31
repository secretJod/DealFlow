# Local shortcuts — see README "Run locally"
.PHONY: up down logs ps build createsuperuser shell test clean
up:              ## build (cached) and start everything; app at http://localhost:5173
	docker compose up --build -d --wait
	@echo "Frontend http://localhost:5173 | API http://localhost:8000 | AI http://localhost:5001"
down:            ## stop (keeps DB data)
	docker compose down
logs:            ## follow logs of all services
	docker compose logs -f --tail=100
ps:
	docker compose ps
build:
	docker compose build
createsuperuser: ## Django admin user (password login)
	docker compose exec backend python manage.py createsuperuser
shell:
	docker compose exec backend python manage.py shell
clean:           ## stop AND delete DB + node_modules volumes
	docker compose down -v
