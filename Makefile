.PHONY: up down build test clean logs

up:
	docker-compose up --build

down:
	docker-compose down

build:
	docker-compose build

test:
	cd tests && python test_idempotency.py
	cd tests && python test_retry_dlq.py

clean:
	docker-compose down -v
	docker system prune -f

logs:
	docker-compose logs -f

logs-api:
	docker-compose logs -f api

logs-worker:
	docker-compose logs -f worker

logs-db:
	docker-compose logs -f postgres
