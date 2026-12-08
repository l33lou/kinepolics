# ==============================================================================
# Makefile - KinepoliCS (student-cinema)
# ==============================================================================
# Commandes simples pour lancer le serveur, exécuter les tests, gérer la base
# de données SQLite et publier les modifications sur Git.
# ==============================================================================

.DEFAULT_GOAL := help
.PHONY: help run test db-reset db-users push

# Configuration par défaut (modifiable en ligne de commande : make run PORT=8080)
PORT ?= 8000
PYTHON ?= python3
DB_FILE := cinema.db

help: ## Affiche la liste des commandes disponibles
	@echo ""
	@echo "🎬 KinepoliCS - Commandes disponibles :"
	@echo "------------------------------------------------------------"
	@echo "  make help                Affiche cette aide (par défaut)"
	@echo "  make run [PORT=8000]     Démarre le serveur backend (server.py)"
	@echo "  make test                Exécute les tests unitaires (test_*.py)"
	@echo "  make db-reset            Supprime et recrée cinema.db proprement"
	@echo "  make db-users            Affiche les utilisateurs inscrits dans cinema.db"
	@echo "  make push MSG=\"...\"      Ajoute, commit et pousse les changements sur Git"
	@echo ""

run: ## Démarre le serveur Python sur le port configuré (défaut : 8000)
	@echo "Démarrage du serveur sur http://localhost:$(PORT) ..."
	PORT=$(PORT) $(PYTHON) server.py

test: ## Lance la suite de tests unitaires avec unittest
	@echo "Exécution des tests unitaires..."
	$(PYTHON) -m unittest discover -s . -p "test_*.py" -v

db-reset: ## Supprime cinema.db et réinitialise la base via database.py
	@echo "Réinitialisation de la base de données ($(DB_FILE))..."
	rm -f $(DB_FILE)
	$(PYTHON) database.py
	@echo "✅ Base de données recréée avec succès."

db-users: ## Affiche les utilisateurs enregistrés dans cinema.db
	@if [ ! -f "$(DB_FILE)" ]; then \
		echo "❌ Fichier $(DB_FILE) introuvable. Lancez 'make db-reset' d'abord."; \
		exit 1; \
	fi
	@$(PYTHON) -c 'import sqlite3; conn = sqlite3.connect("$(DB_FILE)"); rows = conn.execute("SELECT id, username, is_admin, created_at FROM users ORDER BY id").fetchall(); conn.close(); print("ID | Username | Admin | Created At"); print("-" * 55); [print(f"{r[0]} | {r[1]} | {bool(r[2])} | {r[3]}") for r in rows] if rows else print("(Aucun utilisateur enregistré)")'

push: ## Stage, commit avec MSG="..." et push vers Git
	@if [ -z "$(MSG)" ]; then \
		echo "❌ Erreur : le message de commit est vide."; \
		echo "Utilisation : make push MSG=\"Votre message de commit\""; \
		exit 1; \
	fi
	git add -A
	git commit -m "$(MSG)"
	git push

install: ## Installer les dépendances Python depuis requirements.txt
	$(PYTHON) -m pip install -r requirements.txt
