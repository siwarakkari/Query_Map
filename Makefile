# Makefile for SQL Normalizer Project

# Variables
DOCKER_COMPOSE = docker-compose
APP_SERVICE = app

# Default target
.DEFAULT_GOAL := help

## 🐳 Build and start the project
up:
	$(DOCKER_COMPOSE) up -d --build

## 🐳 Stop the project
down:
	$(DOCKER_COMPOSE) down

## 🐳 View logs
logs:
	$(DOCKER_COMPOSE) logs -f $(APP_SERVICE)

## 🐳 Restart the project
restart: down up

## 🧹 Remove containers, networks, volumes, and images
clean:
	$(DOCKER_COMPOSE) down --volumes --remove-orphans
	docker system prune -f

## 🧪 Run tests inside the container
test:
	$(DOCKER_COMPOSE) exec $(APP_SERVICE) pytest -v

## 🐍 Run FastAPI app locally (without Docker)
run-local:
	uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

## 📦 Install dependencies locally
install:
	pip install -r requirements.txt

## 🔧 Help (list all commands)
help:
	@echo ""
	@echo "Available commands:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'
	@echo ""
