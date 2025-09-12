.PHONY: help dev prod build-dev build-prod up-dev up-prod down logs clean db-migrate db-reset test lint format

# Default target
help: ## Show this help message
	@echo "Available commands:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# Development commands
dev: ## Start development environment
	@echo "Starting development environment..."
	docker compose --profile dev -f infra/compose.yml -f infra/compose.override.yml up -d
	@echo "Development environment started!"
	@echo "Web: http://localhost:3000"
	@echo "API: http://localhost:8000"
	@echo "API Docs: http://localhost:8000/docs"

dev-build: ## Build and start development environment
	@echo "Building and starting development environment..."
	docker compose --profile dev -f infra/compose.yml -f infra/compose.override.yml up -d --build
	@echo "Development environment started!"

# Production commands
prod: ## Start production environment
	@echo "Starting production environment..."
	docker compose --profile prod -f infra/compose.yml up -d
	@echo "Production environment started!"
	@echo "Application: http://localhost:8080"

prod-build: ## Build and start production environment
	@echo "Building and starting production environment..."
	docker compose --profile prod -f infra/compose.yml up -d --build
	@echo "Production environment started!"

# Build commands
build-dev: ## Build development images
	docker compose --profile dev -f infra/compose.yml -f infra/compose.override.yml build

build-prod: ## Build production images
	docker compose --profile prod -f infra/compose.yml build

# Control commands
down: ## Stop all services
	docker compose -f infra/compose.yml -f infra/compose.override.yml down

down-volumes: ## Stop all services and remove volumes
	docker compose -f infra/compose.yml -f infra/compose.override.yml down -v

logs: ## Show logs for all services
	docker compose -f infra/compose.yml -f infra/compose.override.yml logs -f

logs-web: ## Show logs for web service
	docker compose -f infra/compose.yml -f infra/compose.override.yml logs -f web

logs-api: ## Show logs for api service
	docker compose -f infra/compose.yml -f infra/compose.override.yml logs -f api

logs-db: ## Show logs for database service
	docker compose -f infra/compose.yml -f infra/compose.override.yml logs -f db

logs-scheduler: ## Show logs for scheduler service
	docker compose -f infra/compose.yml -f infra/compose.override.yml logs -f scheduler

# Database commands
db-migrate: ## Run database migrations
	docker compose --profile dev -f infra/compose.yml -f infra/compose.override.yml exec api alembic upgrade head

db-migration: ## Create a new database migration
	@read -p "Enter migration message: " msg; \
	docker compose --profile dev -f infra/compose.yml -f infra/compose.override.yml exec api alembic revision --autogenerate -m "$$msg"

db-reset: ## Reset database (WARNING: This will delete all data)
	@echo "WARNING: This will delete all database data!"
	@read -p "Are you sure? (y/N): " confirm && [ "$$confirm" = "y" ]
	docker compose -f infra/compose.yml -f infra/compose.override.yml down -v
	docker compose --profile dev -f infra/compose.yml -f infra/compose.override.yml up -d db
	sleep 5
	$(MAKE) db-migrate

db-shell: ## Access database shell
	docker compose --profile dev -f infra/compose.yml -f infra/compose.override.yml exec db psql -U app -d barber_reservation

# Test commands
test: ## Run all tests
	@echo "Running web tests..."
	cd apps/web && npm test
	@echo "Running API tests..."
	cd apps/api && poetry run pytest

test-web: ## Run web tests
	cd apps/web && npm test

test-api: ## Run API tests
	cd apps/api && PYTHONPATH=/Users/sedmahdiyar/Desktop/Barber\ Reservation/apps/api:$$PYTHONPATH python3 -m pytest

# Lint and format commands
lint: ## Run linting for all projects
	@echo "Linting web..."
	cd apps/web && npm run lint
	@echo "Linting API..."
	cd apps/api && poetry run ruff check .

lint-fix: ## Fix linting issues
	@echo "Fixing web linting..."
	cd apps/web && npm run lint:fix
	@echo "Fixing API linting..."
	cd apps/api && poetry run ruff check . --fix

format: ## Format all code
	@echo "Formatting web..."
	cd apps/web && npm run format
	@echo "Formatting API..."
	cd apps/api && poetry run black .

format-check: ## Check code formatting
	@echo "Checking web formatting..."
	cd apps/web && npm run format:check
	@echo "Checking API formatting..."
	cd apps/api && poetry run black --check .

# Worker commands
worker-up: ## Start scheduler service
	docker compose --profile dev -f infra/compose.yml -f infra/compose.override.yml up -d scheduler

worker-logs: ## Show scheduler logs
	docker compose -f infra/compose.yml -f infra/compose.override.yml logs -f scheduler

worker-down: ## Stop scheduler service
	docker compose -f infra/compose.yml -f infra/compose.override.yml stop scheduler

worker-metrics: ## Check worker metrics
	@echo "Checking worker metrics..."
	@curl -s http://localhost:9108/metrics | grep worker_ || echo "Worker metrics not available"

# Health check commands
health: ## Check health of all services
	@echo "Checking API health..."
	@curl -s http://localhost:8000/healthz | jq . || echo "API not responding"
	@echo "Checking Web health..."
	@curl -s http://localhost:3000/api/healthz | jq . || echo "Web not responding"
	@echo "Checking Scheduler health..."
	@docker compose -f infra/compose.yml -f infra/compose.override.yml exec scheduler test -f /tmp/worker.live && echo "Scheduler is live" || echo "Scheduler not live"

# Clean up commands
clean: ## Clean up Docker resources
	docker compose -f infra/compose.yml -f infra/compose.override.yml down -v --remove-orphans
	docker system prune -f
	docker volume prune -f

clean-all: ## Clean up all Docker resources (including images)
	docker compose -f infra/compose.yml -f infra/compose.override.yml down -v --remove-orphans
	docker system prune -af
	docker volume prune -f

# Setup commands
setup: ## Setup development environment
	@echo "Setting up development environment..."
	cp .env.example .env
	@echo "Please edit .env file with your configuration"
	@echo "Then run: make dev"

install-deps: ## Install dependencies for local development
	@echo "Installing web dependencies..."
	cd apps/web && npm install
	@echo "Installing API dependencies..."
	cd apps/api && poetry install
