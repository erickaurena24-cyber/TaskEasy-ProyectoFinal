# ============================================================
# TaskEasy - Makefile de operacion (Docker Compose)
# ============================================================
SHELL := /bin/bash
COMPOSE ?= docker compose
PYTHON ?= python

.DEFAULT_GOAL := help
.PHONY: help env up down logs rebuild ps health clean test seed

help: ## Muestra los targets disponibles
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

env: ## Crea .env a partir de .env.example si no existe
	@if [ ! -f .env ]; then cp .env.example .env && echo ".env creado (revisa los valores)"; \
	else echo ".env ya existe, no se sobrescribe"; fi

up: env ## Levanta toda la plataforma (build + start)
	$(COMPOSE) up -d --build
	@echo "Gateway: http://localhost:8080"

down: ## Detiene y elimina los contenedores
	$(COMPOSE) down

logs: ## Sigue los logs de todos los servicios
	$(COMPOSE) logs -f --tail=100

rebuild: ## Reconstruye imagenes sin cache y reinicia
	$(COMPOSE) build --no-cache
	$(COMPOSE) up -d

ps: ## Estado de los contenedores
	$(COMPOSE) ps

health: ## Consulta /health de los 4 servicios a traves del gateway
	@for s in usuarios tareas organizacion ia; do \
		printf "%-14s -> " "$$s"; \
		curl -fsS "http://localhost:8080/api/$$s/health" || echo "sin respuesta"; \
		echo; \
	done

clean: ## Detiene todo y borra volumenes (destruye datos)
	$(COMPOSE) down -v --remove-orphans

test: ## Instala requirements-dev y ejecuta la suite de pytest
	$(PYTHON) -m pip install -q -r tests/requirements-dev.txt
	$(PYTHON) -m pytest

seed: ## Carga los datos de demostracion (requiere el stack arriba)
	$(PYTHON) scripts/seed.py
