import base64
import hashlib
import hmac
import http.server
import json
import math
import mimetypes
import os
import random
import socketserver
import sqlite3
import urllib.parse
import urllib.request
from datetime import date
from typing import Any

from database import (
    BASE_DIR,
    DB_PATH,
    _rows_to_dicts,
    add_treasury_refill,
    update_treasury_refill,
    db_transaction,
    delete_order_by_id,
    get_db,
    get_database_backend_name,
    get_orders_history_and_treasury,
    init_db,
    is_production_environment,
    normalize_movie_title,
    update_order_treasury_fields,
)

PORT = int(os.environ.get("PORT", 8000))
VISUALS_DIR = os.path.join(BASE_DIR, "visuals")
ADMIN_PIN = os.environ.get("ADMIN_PIN", "").strip()
TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "").strip()
ADMIN_RESET_ENABLED = os.environ.get("ENABLE_ADMIN_RESET", "").lower() == "true"


class CinemaRequestHandler(http.server.BaseHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Admin-Pin")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def send_json(self, data, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def parse_json_body(self):
        content_length = int(self.headers.get("Content-Length", 0))
        if content_length == 0:
            return {}
        body = self.rfile.read(content_length).decode("utf-8")
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return None

    def get_current_user(self):
        auth_header = self.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return None
        token = auth_header[7:]
        try:
            decoded = base64.b64decode(token).decode("utf-8")
            username, password_hash = decoded.split(":", 1)
        except Exception:
            return None

        with db_transaction() as (_, cursor):
            cursor.execute(
                "SELECT id, username, is_admin, password_hash FROM users WHERE username = ?",
                (username,),
            )
            rows = _rows_to_dicts(cursor, cursor.fetchall())

        if rows and rows[0]["password_hash"] == password_hash:
            u = rows[0]
            return {"id": u["id"], "username": u["username"], "is_admin": bool(u["is_admin"])}
        return None

    def require_admin(self):
        user = self.get_current_user()
        if not user:
            self.send_json({"error": "Authentification requise."}, 401)
            return None
        if not user["is_admin"]:
            self.send_json({"error": "Accès réservé aux administrateurs."}, 403)
            return None
        return user

    def check_admin_auth(self):
        user = self.get_current_user()
        if user and user["is_admin"]:
            return True
        pin = self.headers.get("X-Admin-Pin", "")
        return bool(ADMIN_PIN) and hmac.compare_digest(pin, ADMIN_PIN)

    def do_GET(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        query = urllib.parse.parse_qs(parsed_url.query)

        if path == "/api/movies":
            self.handle_get_movies(query)
        elif path == "/api/tmdb/search":
            query_str = query.get("query", [""])[0]
            self.handle_get_tmdb_search(query_str)
        elif path == "/api/products":
            self.handle_get_products()
        elif path == "/api/orders":
            customer = query.get("customer", [None])[0]
            payment_method = query.get("payment_method", [None])[0]
            paid_param = query.get("is_paid", [None])[0]
            only_paid = None
            if paid_param in ("1", "true", "yes"):
                only_paid = True
            elif paid_param in ("0", "false", "no"):
                only_paid = False
            self.handle_get_orders(customer_name=customer, payment_method=payment_method, only_paid=only_paid)
        elif path == "/api/admin/treasury":
            if not self.check_admin_auth():
                return self.send_json({"error": "Accès réservé aux administrateurs."}, 401)
            payment_method = query.get("payment_method", [None])[0]
            data = get_orders_history_and_treasury(payment_method=payment_method)
            self.send_json(data)
        elif path.startswith("/api/orders/"):
            code_or_id = path[len("/api/orders/"):]
            self.handle_get_single_order(code_or_id)
        elif path == "/api/admin/stats":
            if not self.check_admin_auth():
                return self.send_json({"error": "Accès réservé aux administrateurs."}, 401)
            self.handle_get_admin_stats()
        elif path == "/api/admin/verify":
            pin = query.get("pin", [""])[0]
            self.send_json({"valid": bool(ADMIN_PIN) and hmac.compare_digest(pin, ADMIN_PIN)})
        elif path == "/api/reviews":
            movie_id = query.get("movie_id", [None])[0]
            self.handle_get_reviews(movie_id)
        elif path == "/api/wordcloud":
            movie_id = query.get("movie_id", [None])[0]
            self.handle_get_wordcloud(movie_id)
        elif path == "/api/auth/me":
            self.handle_auth_me()
        elif path == "/api/stats/leaderboard":
            self.handle_get_leaderboard()
        elif path == "/api/admin/users":
            admin = self.require_admin()
            if not admin:
                return
            self.handle_admin_get_users()
        elif path == "/api/history":
            self.handle_get_history()
        else:
            self.serve_static(path)

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path

        if path == "/api/auth/register":
            self.handle_auth_register()
        elif path == "/api/auth/login":
            self.handle_auth_login()
        elif path.startswith("/api/admin/movies/") and path.endswith("/to-history"):
            admin = self.require_admin()
            if not admin:
                return
            movie_id = path.split("/")[4]
            self.handle_admin_move_to_history(movie_id)
        elif path == "/api/admin/products":
            admin = self.require_admin()
            if not admin:
                return
            self.handle_admin_add_product()
        elif path == "/api/admin/treasury/refills":
            admin = self.require_admin()
            if not admin:
                return
            self.handle_post_treasury_refill()
        elif path == "/api/vote":
            self.handle_post_vote()
        elif path in ("/api/movies/suggest", "/api/movies"):
            self.handle_post_suggest_movie()
        elif path.startswith("/api/movies/") and path.endswith("/screened"):
            parts = path.strip("/").split("/")
            if len(parts) >= 3:
                self.handle_post_increment_screened(parts[2])
            else:
                self.send_json({"error": "Invalid URL"}, 400)
        elif path == "/api/orders":
            self.handle_post_order()
        elif path == "/api/reviews":
            self.handle_post_review()
        elif path == "/api/wordcloud":
            self.handle_post_wordcloud()
        elif path == "/api/admin/movies":
            if not self.check_admin_auth():
                return self.send_json({"error": "Unauthorized. Invalid Admin PIN."}, 401)
            self.handle_admin_add_movie()
        elif path == "/api/admin/reset":
            if is_production_environment():
                return self.send_json({"error": "Database reset is disabled in production."}, 404)
            if not ADMIN_RESET_ENABLED:
                return self.send_json({"error": "Database reset is disabled."}, 404)
            user = self.get_current_user()
            if not user or not user["is_admin"]:
                return self.send_json({"error": "Authentification administrateur requise."}, 401)
            self.handle_admin_reset()
        else:
            self.send_json({"error": "Endpoint not found"}, 404)

    def do_PATCH(self):
        path = urllib.parse.urlparse(self.path).path
        if path.startswith("/api/admin/treasury/refills/"):
            admin = self.require_admin()
            if not admin:
                return
            refill_id = path[len("/api/admin/treasury/refills/"):]
            self.handle_patch_treasury_refill(refill_id)
        elif path.startswith("/api/orders/"):
            if not self.get_current_user() and not self.check_admin_auth():
                return self.send_json({"error": "Authentification requise."}, 401)
            order_id = path[len("/api/orders/"):]
            self.handle_patch_order(order_id)
        elif path.startswith("/api/admin/products/"):
            admin = self.require_admin()
            if not admin:
                return
            product_id = path[len("/api/admin/products/"):]
            self.handle_admin_update_product(product_id)
        elif path.startswith("/api/admin/users/"):
            admin = self.require_admin()
            if not admin:
                return
            user_id = path[len("/api/admin/users/"):]
            self.handle_admin_update_user(user_id, admin)
        else:
            self.send_json({"error": "Endpoint not found"}, 404)

    def do_DELETE(self):
        path = urllib.parse.urlparse(self.path).path
        if path.startswith("/api/orders/"):
            if not self.check_admin_auth():
                return self.send_json({"error": "Accès réservé aux administrateurs."}, 401)
            order_id = path[len("/api/orders/"):]
            self.handle_delete_order(order_id)
        elif path.startswith("/api/reviews/"):
            if not self.check_admin_auth():
                return self.send_json({"error": "Accès réservé aux administrateurs."}, 401)
            review_id = path[len("/api/reviews/"):]
            self.handle_delete_review(review_id)
        elif path.startswith("/api/wordcloud/"):
            if not self.check_admin_auth():
                return self.send_json({"error": "Accès réservé aux administrateurs."}, 401)
            word_id = path[len("/api/wordcloud/"):]
            self.handle_delete_wordcloud(word_id)
        elif path.startswith("/api/admin/products/"):
            admin = self.require_admin()
            if not admin:
                return
            product_id = path[len("/api/admin/products/"):]
            self.handle_admin_delete_product(product_id)
        elif path.startswith("/api/admin/users/"):
            admin = self.require_admin()
            if not admin:
                return
            user_id = path[len("/api/admin/users/"):]
            self.handle_admin_delete_user(user_id, admin)
        elif path.startswith("/api/admin/movies/"):
            if not self.check_admin_auth():
                return self.send_json({"error": "Unauthorized. Invalid Admin PIN."}, 401)
            movie_id = path[len("/api/admin/movies/"):]
            self.handle_admin_delete_movie(movie_id)
        else:
            self.send_json({"error": "Endpoint not found"}, 404)

    # ----------------- Movie & Voting Handlers -----------------

    def handle_get_movies(self, qs):
        genre = qs.get("genre", [None])[0]
        screened = qs.get("screened", [None])[0]
        search = qs.get("search", [None])[0]

        where_clauses = ["m.is_active = 1"]
        params = []

        if genre and genre.lower() not in ("all", "tous"):
            where_clauses.append("LOWER(m.genre) LIKE ?")
            params.append(f"%{genre.lower()}%")

        if screened in ("true", "yes", "1"):
            where_clauses.append("m.screened_count > 0")
        elif screened in ("false", "no", "0"):
            where_clauses.append("(m.screened_count = 0 OR m.screened_count IS NULL)")

        if search:
            where_clauses.append("(LOWER(m.title) LIKE ? OR LOWER(m.synopsis) LIKE ?)")
            params.extend([f"%{search.lower()}%", f"%{search.lower()}%"])

        sql = f"""
            SELECT m.*, COUNT(v.id) AS vote_count
            FROM movies m
            LEFT JOIN votes v ON m.id = v.movie_id
            WHERE {" AND ".join(where_clauses)}
            GROUP BY m.id
            ORDER BY vote_count DESC, m.screened_count DESC, m.title ASC
        """
        with db_transaction() as (_, cursor):
            cursor.execute(sql, params)
            movies = _rows_to_dicts(cursor, cursor.fetchall())
            total_votes = sum(m["vote_count"] for m in movies)
            for m in movies:
                m["percentage"] = round((m["vote_count"] / total_votes * 100), 1) if total_votes > 0 else 0

            cursor.execute("SELECT DISTINCT genre FROM movies WHERE is_active = 1 AND genre IS NOT NULL")
            genres = [r["genre"] for r in _rows_to_dicts(cursor, cursor.fetchall()) if r.get("genre")]

        self.send_json({"movies": movies, "total_votes": total_votes, "genres": genres})

    def handle_get_tmdb_search(self, query):
        if not query or len(query.strip()) < 2:
            return self.send_json({"results": []})
        if not TMDB_API_KEY or TMDB_API_KEY == "TA_CLE_API_TMDB_ICI":
            return self.send_json({"results": []})

        try:
            encoded_query = urllib.parse.quote(query.strip())
            url = f"https://api.themoviedb.org/3/search/movie?api_key={TMDB_API_KEY}&query={encoded_query}&language=fr-FR"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=5) as response:
                data = json.loads(response.read().decode("utf-8"))
                raw_results = data.get("results", [])[:5]
                candidates = []
                for m in raw_results:
                    poster_path = m.get("poster_path")
                    release_date = m.get("release_date", "")
                    year = int(release_date.split("-")[0]) if release_date and len(release_date) >= 4 else None
                    candidates.append({
                        "id": m.get("id"),
                        "genre_ids": m.get("genre_ids") or [],
                        "title": m.get("title") or m.get("original_title"),
                        "year": year,
                        "synopsis": m.get("overview") or "Aucun synopsis disponible.",
                        "poster_url": f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else None,
                    })
                return self.send_json({"results": candidates})
        except Exception as e:
            print(f"Erreur recherche TMDB : {e}")
            return self.send_json({"results": []})

    def handle_post_suggest_movie(self):
        data = self.parse_json_body()
        if not data:
            return self.send_json({"error": "Corps JSON invalide"}, 400)

        title = str(data.get("title", "")).strip()
        if not title:
            return self.send_json({"error": "Le titre du film est obligatoire."}, 400)

        suggested_by = str(data.get("suggested_by", "")).strip() or None
        year = data.get("year")
        synopsis = str(data.get("synopsis", "Aucun synopsis disponible.")).strip()
        poster_url = str(data.get("poster_url") or "").strip() or None
        allowed_genres = ("Films cultes", "Horreur", "Animation", "Drames", "Action", "Comédie", "Romance", "Fantasy & Sci-Fi", "Comédie musicale")
        genre = str(data.get("genre", "")).strip()
        if genre not in allowed_genres:
            genre = "Films cultes"
        normalized_title = normalize_movie_title(title)

        with db_transaction() as (_, cursor):
            cursor.execute(
                "SELECT id, title FROM movies WHERE normalized_title = ? AND year IS ?",
                (normalized_title, year),
            )
            existing = _rows_to_dicts(cursor, cursor.fetchall())
            if existing:
                return self.send_json({
                    "success": False,
                    "already_exists": True,
                    "message": f"« {existing[0]['title']} » est déjà dans la liste des suggestions !",
                }, 200)

            cursor.execute(
                """
                INSERT INTO movies (title, normalized_title, year, genre, runtime, synopsis, poster_url, screened_count, suggested_by, is_active)
                VALUES (?, ?, ?, ?, '2h 00m', ?, ?, 0, ?, 1)
                """,
                (title, normalized_title, year, genre, synopsis, poster_url, suggested_by),
            )
            movie_id = cursor.lastrowid

        self.send_json({
            "success": True,
            "movie_id": movie_id,
            "message": f"✨ « {title} » a été ajouté aux suggestions !",
        }, 201)

    def handle_post_vote(self):
        data = self.parse_json_body()
        if not data:
            return self.send_json({"error": "Invalid JSON body"}, 400)

        voter_name = str(data.get("voter_name", "")).strip()
        movie_id = data.get("movie_id")
        if not voter_name:
            return self.send_json({"error": "Please enter your name or username to vote."}, 400)
        if not movie_id:
            return self.send_json({"error": "Please select a movie to vote for."}, 400)

        with db_transaction() as (_, cursor):
            cursor.execute("SELECT id, movie_id FROM votes WHERE LOWER(voter_name) = LOWER(?)", (voter_name,))
            existing = _rows_to_dicts(cursor, cursor.fetchall())
            if existing:
                cursor.execute(
                    "UPDATE votes SET movie_id = ?, created_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (movie_id, existing[0]["id"]),
                )
                return self.send_json({
                    "success": True,
                    "message": f"Your vote has been updated for '{voter_name}'!",
                    "updated": True,
                })

            cursor.execute("INSERT INTO votes (voter_name, movie_id) VALUES (?, ?)", (voter_name, movie_id))

        self.send_json({
            "success": True,
            "message": f"Thank you, {voter_name}! Your vote has been recorded.",
            "updated": False,
        })

    # ----------------- Snack Products & Orders / Treasury Handlers -----------------

    def handle_get_products(self):
        with db_transaction() as (_, cursor):
            cursor.execute("SELECT * FROM products WHERE is_available = 1 ORDER BY category ASC, price ASC")
            products = _rows_to_dicts(cursor, cursor.fetchall())
        self.send_json({"products": products})

    def handle_post_order(self):
        data = self.parse_json_body()
        if not data:
            return self.send_json({"error": "Invalid request body"}, 400)

        customer_name = str(data.get("customer_name", "")).strip()
        items = data.get("items", [])
        notes = str(data.get("notes", "")).strip()
        payment_method = str(data.get("payment_method", "carte")).strip().lower()
        if payment_method not in ("carte", "especes", "sumup"):
            payment_method = "carte"

        if not customer_name:
            return self.send_json({"error": "Please provide your name for order pickup."}, 400)
        if not items or len(items) == 0:
            return self.send_json({"error": "Your cart is empty."}, 400)

        with db_transaction() as (_, cursor):
            total_price = 0.0
            validated_items = []
            for it in items:
                p_id = it.get("product_id")
                qty = int(it.get("quantity", 1))
                if qty <= 0:
                    continue
                cursor.execute("SELECT * FROM products WHERE id = ? AND is_available = 1", (p_id,))
                prods = _rows_to_dicts(cursor, cursor.fetchall())
                if prods:
                    prod = prods[0]
                    total_price += float(prod["price"]) * qty
                    validated_items.append({
                        "product_id": prod["id"],
                        "product_name": prod["name"],
                        "quantity": qty,
                        "unit_price": prod["price"],
                    })

            if not validated_items:
                return self.send_json({"error": "No valid products found in cart."}, 400)

            order_code = f"POP-{random.randint(100, 999)}"
            cursor.execute(
                """
                INSERT INTO orders (order_code, customer_name, total_price, is_paid, is_delivered, payment_method, status, notes)
                VALUES (?, ?, ?, 0, 0, ?, 'pending', ?)
                """,
                (order_code, customer_name, round(total_price, 2), payment_method, notes),
            )
            order_id = cursor.lastrowid

            for it in validated_items:
                cursor.execute(
                    """
                    INSERT INTO order_items (order_id, product_id, product_name, quantity, unit_price)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (order_id, it["product_id"], it["product_name"], it["quantity"], it["unit_price"]),
                )

        self.send_json({
            "success": True,
            "order": {
                "id": order_id,
                "order_code": order_code,
                "customer_name": customer_name,
                "total_price": round(total_price, 2),
                "status": "pending",
                "is_paid": 0,
                "is_delivered": 0,
                "payment_method": payment_method,
                "items": validated_items,
            },
        }, 201)

    def handle_get_orders(self, customer_name=None, payment_method=None, only_paid=None):
        result = get_orders_history_and_treasury(
            customer_name=customer_name,
            payment_method=payment_method,
            only_paid=only_paid,
        )
        self.send_json(result)

    def handle_post_treasury_refill(self):
        data = self.parse_json_body()
        if not isinstance(data, dict):
            return self.send_json({"error": "Corps de requête invalide."}, 400)

        description = str(data.get("description", "")).strip()
        refill_date = str(data.get("refill_date", "")).strip()
        try:
            amount = float(data.get("amount", 0))
            date.fromisoformat(refill_date)
        except (TypeError, ValueError):
            return self.send_json({"error": "Date ou montant invalide."}, 400)

        if not description or not math.isfinite(amount) or amount <= 0:
            return self.send_json({"error": "Indiquez un libellé et un coût supérieur à 0 €."}, 400)

        refill = add_treasury_refill(description, amount, refill_date)
        self.send_json({"success": True, "refill": refill}, 201)

    def handle_patch_treasury_refill(self, refill_id):
        data = self.parse_json_body()
        if not isinstance(data, dict):
            return self.send_json({"error": "Corps de requête invalide."}, 400)

        description = str(data.get("description", "")).strip()
        refill_date = str(data.get("refill_date", "")).strip()
        try:
            amount = float(data.get("amount", 0))
            date.fromisoformat(refill_date)
        except (TypeError, ValueError):
            return self.send_json({"error": "Date ou montant invalide."}, 400)

        if not description or not math.isfinite(amount) or amount <= 0:
            return self.send_json({"error": "Indiquez un libellé et un coût supérieur à 0 €."}, 400)

        refill = update_treasury_refill(refill_id, description, amount, refill_date)
        if refill is None:
            return self.send_json({"error": "Dépense introuvable."}, 404)
        self.send_json({"success": True, "refill": refill})

    def handle_get_single_order(self, code_or_id):
        with db_transaction() as (_, cursor):
            cursor.execute("SELECT * FROM orders WHERE order_code = ? OR id = ?", (code_or_id, code_or_id))
            orders = _rows_to_dicts(cursor, cursor.fetchall())
            if not orders:
                return self.send_json({"error": "Order not found"}, 404)
            order_data = orders[0]
            cursor.execute("SELECT * FROM order_items WHERE order_id = ?", (order_data["id"],))
            order_data["items"] = _rows_to_dicts(cursor, cursor.fetchall())

        self.send_json({"order": order_data})

    def handle_patch_order(self, order_id):
        data = self.parse_json_body()
        if data is None:
            return self.send_json({"error": "Invalid request body"}, 400)

        if data.get("status") == "cancelled" and not self.require_admin():
            return

        try:
            updated = update_order_treasury_fields(order_id, data)
        except ValueError as exc:
            return self.send_json({"error": str(exc)}, 400)

        if updated is None:
            return self.send_json({"error": "No valid fields to update or order not found"}, 404)

        self.send_json({"success": True, "order": updated})

    def handle_delete_order(self, order_id):
        delete_order_by_id(order_id)
        self.send_json({"success": True, "message": "Order deleted."})

    # ----------------- Admin Analytics & Management -----------------

    def handle_get_admin_stats(self):
        treasury_data = get_orders_history_and_treasury()
        treasury = treasury_data["treasury"]

        with db_transaction() as (_, cursor):
            cursor.execute("SELECT DISTINCT LOWER(voter_name) as name FROM votes")
            voters = {r["name"] for r in _rows_to_dicts(cursor, cursor.fetchall())}

            cursor.execute("SELECT DISTINCT LOWER(customer_name) as name FROM orders")
            buyers = {r["name"] for r in _rows_to_dicts(cursor, cursor.fetchall())}

            cursor.execute("SELECT COUNT(id) as total_votes FROM votes")
            total_votes = _rows_to_dicts(cursor, cursor.fetchall())[0]["total_votes"]

            cursor.execute(
                """
                SELECT product_name, SUM(quantity) as total_qty, SUM(quantity * unit_price) as total_item_rev
                FROM order_items
                GROUP BY product_name
                ORDER BY total_qty DESC
                LIMIT 5
                """
            )
            top_snacks = _rows_to_dicts(cursor, cursor.fetchall())

            cursor.execute("SELECT status, COUNT(id) as count FROM orders GROUP BY status")
            order_status_counts = {r["status"]: r["count"] for r in _rows_to_dicts(cursor, cursor.fetchall())}

        self.send_json({
            "total_attendees": len(voters.union(buyers)),
            "unique_voters": len(voters),
            "unique_buyers": len(buyers),
            "total_votes": total_votes,
            "total_orders": treasury["orders_count"],
            "total_revenue": treasury["total_amount"],
            "paid_revenue": treasury["paid_amount"],
            "unpaid_revenue": treasury["unpaid_amount"],
            "treasury_by_payment_method": treasury["by_payment_method"],
            "top_snacks": top_snacks,
            "order_status_counts": order_status_counts,
        })

    def handle_admin_add_movie(self):
        data = self.parse_json_body()
        if not data:
            return self.send_json({"error": "Invalid request body"}, 400)

        title = str(data.get("title", "")).strip()
        if not title:
            return self.send_json({"error": "Movie title is required."}, 400)

        year = int(data.get("year", 2024))
        genre = str(data.get("genre", "Cinema Selection"))
        runtime = str(data.get("runtime", "2h 00m"))
        synopsis = str(data.get("synopsis", "Candidate film for the upcoming student movie night."))
        poster_url = str(data.get("poster_url") or "").strip() or None
        normalized_title = normalize_movie_title(title)

        with db_transaction() as (_, cursor):
            cursor.execute(
                "SELECT id FROM movies WHERE normalized_title = ? AND year IS ?",
                (normalized_title, year),
            )
            if cursor.fetchone():
                return self.send_json({"error": "This movie is already in nominations."}, 409)
            cursor.execute(
                """
                INSERT INTO movies (title, normalized_title, year, genre, runtime, synopsis, poster_url, is_active)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (title, normalized_title, year, genre, runtime, synopsis, poster_url),
            )
            movie_id = cursor.lastrowid

        self.send_json({"success": True, "movie_id": movie_id, "message": f"Added '{title}' to nominations!"}, 201)

    def handle_admin_delete_movie(self, movie_id):
        with db_transaction() as (_, cursor):
            cursor.execute("DELETE FROM movies WHERE id = ?", (movie_id,))
        self.send_json({"success": True, "message": "Movie removed from nominations."})

    def handle_admin_reset(self):
        with db_transaction() as (_, cursor):
            cursor.execute("DELETE FROM votes")
            cursor.execute("DELETE FROM order_items")
            cursor.execute("DELETE FROM orders")
            cursor.execute("DELETE FROM reviews")
            cursor.execute("DELETE FROM word_cloud")
        self.send_json({"success": True, "message": "Movie night reset successfully! Votes, orders, reviews, and word cloud cleared."})

    # ----------------- Reviews & Word Cloud Handlers -----------------

    def handle_get_reviews(self, movie_id=None):
        with db_transaction() as (_, cursor):
            query = """
                SELECT r.*, m.title as movie_title, m.poster_url as movie_poster
                FROM reviews r
                JOIN movies m ON r.movie_id = m.id
            """
            params = []
            if movie_id:
                query += " WHERE r.movie_id = ?"
                params.append(movie_id)
            query += " ORDER BY r.created_at DESC"
            cursor.execute(query, params)
            reviews = _rows_to_dicts(cursor, cursor.fetchall())

        avg_rating = 0.0
        total_reviews = len(reviews)
        star_counts = {i: 0 for i in range(0, 11)}
        if total_reviews > 0:
            avg_rating = round(sum(r["rating"] for r in reviews) / total_reviews, 1)
            for r in reviews:
                rounded_star = min(10, max(0, round(r["rating"])))
                star_counts[rounded_star] = star_counts.get(rounded_star, 0) + 1

        self.send_json({
            "reviews": reviews,
            "total_reviews": total_reviews,
            "avg_rating": avg_rating,
            "star_distribution": star_counts,
        })

    def handle_post_review(self):
        data = self.parse_json_body()
        if not data:
            return self.send_json({"error": "Invalid JSON body"}, 400)

        reviewer_name = str(data.get("reviewer_name", "")).strip()
        movie_id = data.get("movie_id")
        try:
            rating = float(data.get("rating", 5.0))
        except (ValueError, TypeError):
            rating = 5.0

        review_text = str(data.get("review_text", "")).strip()
        if not reviewer_name:
            return self.send_json({"error": "Please enter your name or nickname."}, 400)
        if not movie_id:
            return self.send_json({"error": "Movie ID is required."}, 400)
        if not (0 <= rating <= 10):
            return self.send_json({"error": "La note doit être comprise entre 0 et 10"}, 400)

        with db_transaction() as (_, cursor):
            cursor.execute(
                "SELECT id FROM reviews WHERE movie_id = ? AND LOWER(reviewer_name) = LOWER(?)",
                (movie_id, reviewer_name),
            )
            existing = _rows_to_dicts(cursor, cursor.fetchall())
            if existing:
                cursor.execute(
                    """
                    UPDATE reviews
                    SET rating = ?, review_text = ?, created_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (rating, review_text, existing[0]["id"]),
                )
                review_id = existing[0]["id"]
                updated = True
            else:
                cursor.execute(
                    "INSERT INTO reviews (movie_id, reviewer_name, rating, review_text) VALUES (?, ?, ?, ?)",
                    (movie_id, reviewer_name, rating, review_text),
                )
                review_id = cursor.lastrowid
                updated = False

        self.send_json({
            "success": True,
            "review_id": review_id,
            "updated": updated,
            "message": "Review updated!" if updated else "Review posted! Thanks for your thoughts.",
        }, 201)

    def handle_delete_review(self, review_id):
        with db_transaction() as (_, cursor):
            cursor.execute("DELETE FROM reviews WHERE id = ?", (review_id,))
        self.send_json({"success": True, "message": "Review deleted."})

    def handle_get_wordcloud(self, movie_id=None):
        with db_transaction() as (_, cursor):
            query = """
                SELECT LOWER(TRIM(word)) as clean_word,
                       MAX(word) as display_word,
                       COUNT(id) as count
                FROM word_cloud
            """
            params = []
            if movie_id:
                query += " WHERE movie_id = ?"
                params.append(movie_id)
            query += " GROUP BY clean_word ORDER BY count DESC, clean_word ASC LIMIT 80"
            cursor.execute(query, params)
            raw_words = _rows_to_dicts(cursor, cursor.fetchall())

        words = [{"word": r["display_word"], "count": r["count"]} for r in raw_words]
        self.send_json({"words": words, "total_submissions": sum(w["count"] for w in words)})

    def handle_post_wordcloud(self):
        data = self.parse_json_body()
        if not data:
            return self.send_json({"error": "Invalid request body"}, 400)

        word = str(data.get("word", "")).strip(" !.,?\"'#:;~*&^%$@()[]{}").strip()
        movie_id = data.get("movie_id")
        contributor = str(data.get("contributor_name", "Anonymous")).strip()

        if not word:
            return self.send_json({"error": "Please enter a word or feeling."}, 400)
        if len(word) > 40:
            return self.send_json({"error": "Keep it punchy (under 40 characters)!"}, 400)

        display_word = word.title() if len(word.split()) <= 2 else word
        with db_transaction() as (_, cursor):
            cursor.execute(
                "INSERT INTO word_cloud (movie_id, contributor_name, word) VALUES (?, ?, ?)",
                (movie_id, contributor, display_word),
            )
            word_id = cursor.lastrowid

        self.send_json({
            "success": True,
            "word_id": word_id,
            "word": display_word,
            "message": f"'{display_word}' added to the live word cloud!",
        }, 201)

    def handle_delete_wordcloud(self, word_id):
        with db_transaction() as (_, cursor):
            cursor.execute("DELETE FROM word_cloud WHERE id = ?", (word_id,))
        self.send_json({"success": True, "message": "Word removed."})

    # ----------------- Auth Handlers -----------------

    def handle_auth_register(self):
        data = self.parse_json_body()
        if not data:
            return self.send_json({"error": "Corps JSON invalide."}, 400)

        username = str(data.get("username", "")).strip()
        password = str(data.get("password", ""))
        if not username or len(username) < 2:
            return self.send_json({"error": "Le pseudo doit faire au moins 2 caractères."}, 400)
        if len(username) > 30:
            return self.send_json({"error": "Le pseudo ne peut pas dépasser 30 caractères."}, 400)
        if not password or len(password) < 4:
            return self.send_json({"error": "Le mot de passe doit faire au moins 4 caractères."}, 400)

        password_hash = hashlib.sha256(password.encode()).hexdigest()
        is_admin = 1 if (password == ADMIN_PIN or username.lower() == "csart") else 0
        token = base64.b64encode(f"{username}:{password_hash}".encode()).decode()

        try:
            with db_transaction() as (_, cursor):
                cursor.execute("SELECT id FROM users WHERE LOWER(username) = LOWER(?)", (username,))
                if cursor.fetchone():
                    return self.send_json({"error": "Ce pseudo est déjà pris."}, 409)
                cursor.execute(
                    "INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, ?)",
                    (username, password_hash, is_admin),
                )
                user_id = cursor.lastrowid
        except sqlite3.IntegrityError:
            return self.send_json({"error": "Ce pseudo est déjà pris."}, 409)

        self.send_json({
            "success": True,
            "token": token,
            "user": {"id": user_id, "username": username, "is_admin": bool(is_admin)},
            "message": f"Bienvenue {username} ! Votre compte a été créé.",
        }, 201)

    def handle_auth_login(self):
        data = self.parse_json_body()
        if not data:
            return self.send_json({"error": "Corps JSON invalide."}, 400)

        username = str(data.get("username", "")).strip()
        password = str(data.get("password", ""))
        if not username or not password:
            return self.send_json({"error": "Pseudo et mot de passe requis."}, 400)

        password_hash = hashlib.sha256(password.encode()).hexdigest()
        with db_transaction() as (_, cursor):
            cursor.execute(
                "SELECT id, username, password_hash, is_admin FROM users WHERE LOWER(username) = LOWER(?)",
                (username,),
            )
            users = _rows_to_dicts(cursor, cursor.fetchall())

        if not users or users[0]["password_hash"] != password_hash:
            return self.send_json({"error": "Pseudo ou mot de passe incorrect."}, 401)

        user = users[0]
        is_admin = bool(user["is_admin"]) or (password == ADMIN_PIN)
        token = base64.b64encode(f"{user['username']}:{password_hash}".encode()).decode()

        self.send_json({
            "success": True,
            "token": token,
            "user": {"id": user["id"], "username": user["username"], "is_admin": is_admin},
            "message": f"Content de te revoir, {user['username']} !",
        })

    def handle_auth_me(self):
        user = self.get_current_user()
        if not user:
            return self.send_json({"error": "Non connecté."}, 401)
        self.send_json({"user": user})

    # ----------------- History & Product Admin Handlers -----------------

    def handle_admin_move_to_history(self, movie_id):
        data = self.parse_json_body()
        if not data:
            return self.send_json({"error": "Corps JSON invalide."}, 400)

        screening_date = str(data.get("screening_date", "")).strip()
        if not screening_date:
            return self.send_json({"error": "La date de projection est requise."}, 400)

        with db_transaction() as (_, cursor):
            cursor.execute("SELECT id, title FROM movies WHERE id = ?", (movie_id,))
            movies = _rows_to_dicts(cursor, cursor.fetchall())
            if not movies:
                return self.send_json({"error": "Film introuvable."}, 404)

            cursor.execute("SELECT id FROM screenings WHERE movie_id = ?", (movie_id,))
            if cursor.fetchone():
                return self.send_json({"error": "Ce film est déjà dans l'historique."}, 409)

            cursor.execute("INSERT INTO screenings (movie_id, screening_date) VALUES (?, ?)", (movie_id, screening_date))
            cursor.execute("UPDATE movies SET screened_count = screened_count + 1 WHERE id = ?", (movie_id,))

        self.send_json({
            "success": True,
            "message": f"« {movies[0]['title']} » ajouté à l'historique des projections !",
        }, 201)

    def handle_get_history(self):
        with db_transaction() as (_, cursor):
            cursor.execute(
                """
                SELECT s.id as screening_id, s.screening_date, s.movie_id,
                       m.title, m.year, m.genre, m.poster_url, m.synopsis, m.runtime
                FROM screenings s
                JOIN movies m ON s.movie_id = m.id
                ORDER BY s.created_at DESC
                """
            )
            screenings = _rows_to_dicts(cursor, cursor.fetchall())

            for sc in screenings:
                mid = sc["movie_id"]
                cursor.execute(
                    "SELECT COUNT(*) as count, COALESCE(AVG(rating), 0) as avg_rating FROM reviews WHERE movie_id = ?",
                    (mid,),
                )
                rev = _rows_to_dicts(cursor, cursor.fetchall())[0]
                sc["review_count"] = rev["count"]
                sc["avg_rating"] = round(float(rev["avg_rating"]), 1)

                cursor.execute(
                    """
                    SELECT LOWER(TRIM(word)) as clean_word, MAX(word) as display_word, COUNT(*) as count
                    FROM word_cloud WHERE movie_id = ?
                    GROUP BY clean_word ORDER BY count DESC LIMIT 15
                    """,
                    (mid,),
                )
                sc["words"] = [{"word": r["display_word"], "count": r["count"]} for r in _rows_to_dicts(cursor, cursor.fetchall())]

        self.send_json({"screenings": screenings})

    def handle_admin_add_product(self):
        data = self.parse_json_body()
        if not data:
            return self.send_json({"error": "Corps JSON invalide."}, 400)

        name = str(data.get("name", "")).strip()
        price = data.get("price")
        if not name or price is None:
            return self.send_json({"error": "Nom et prix requis."}, 400)

        try:
            price = float(price)
        except (ValueError, TypeError):
            return self.send_json({"error": "Prix invalide."}, 400)

        with db_transaction() as (_, cursor):
            cursor.execute(
                """
                INSERT INTO products (name, category, flavor, size, price, description, emoji, is_available)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    name,
                    str(data.get("category", "popcorn")),
                    str(data.get("flavor", "")),
                    str(data.get("size", "")),
                    price,
                    str(data.get("description", "")),
                    str(data.get("emoji", "🍿")),
                ),
            )
            product_id = cursor.lastrowid

        self.send_json({"success": True, "product_id": product_id, "message": f"Produit '{name}' ajouté !"}, 201)

    def handle_admin_update_product(self, product_id):
        data = self.parse_json_body()
        if not data:
            return self.send_json({"error": "Corps JSON invalide."}, 400)

        updates = []
        params = []
        for field in ["name", "price", "size", "flavor", "description", "emoji", "category"]:
            if field in data:
                updates.append(f"{field} = ?")
                params.append(data[field])
        if "is_available" in data:
            updates.append("is_available = ?")
            params.append(1 if data["is_available"] else 0)

        if not updates:
            return self.send_json({"error": "Aucun champ à modifier."}, 400)

        params.append(product_id)
        with db_transaction() as (_, cursor):
            cursor.execute(f"UPDATE products SET {', '.join(updates)} WHERE id = ?", params)
            cursor.execute("SELECT * FROM products WHERE id = ?", (product_id,))
            rows = _rows_to_dicts(cursor, cursor.fetchall())

        if not rows:
            return self.send_json({"error": "Produit introuvable."}, 404)
        self.send_json({"success": True, "product": rows[0], "message": "Produit mis à jour !"})

    def handle_admin_delete_product(self, product_id):
        with db_transaction() as (_, cursor):
            cursor.execute("DELETE FROM products WHERE id = ?", (product_id,))
        self.send_json({"success": True, "message": "Produit supprimé."})

    # ----------------- Leaderboard & Admin User Handlers -----------------

    def handle_get_leaderboard(self):
        treasury = get_orders_history_and_treasury()["treasury"]
        with db_transaction() as (_, cursor):
            cursor.execute(
                """
                SELECT LOWER(customer_name) as name, MAX(customer_name) as display_name,
                       SUM(total_price) as total_spent, COUNT(id) as order_count
                FROM orders
                GROUP BY LOWER(customer_name)
                ORDER BY total_spent DESC
                LIMIT 10
                """
            )
            top_buyers = _rows_to_dicts(cursor, cursor.fetchall())

            cursor.execute(
                """
                SELECT LOWER(reviewer_name) as name, MAX(reviewer_name) as display_name,
                       COUNT(DISTINCT movie_id) as movies_reviewed,
                       ROUND(AVG(rating), 1) as avg_rating
                FROM reviews
                GROUP BY LOWER(reviewer_name)
                ORDER BY movies_reviewed DESC, avg_rating DESC
                LIMIT 10
                """
            )
            top_cinephiles = _rows_to_dicts(cursor, cursor.fetchall())

            cursor.execute(
                """
                SELECT m.title, m.poster_url, m.year,
                       ROUND(AVG(r.rating), 1) as avg_rating,
                       COUNT(r.id) as review_count
                FROM reviews r
                JOIN movies m ON r.movie_id = m.id
                GROUP BY m.id
                HAVING review_count >= 1
                ORDER BY avg_rating DESC, review_count DESC
                LIMIT 10
                """
            )
            top_rated = _rows_to_dicts(cursor, cursor.fetchall())

            cursor.execute(
                """
                SELECT LOWER(suggested_by) as name, MAX(suggested_by) as display_name,
                       COUNT(id) as suggestions_count
                FROM movies
                WHERE suggested_by IS NOT NULL AND TRIM(suggested_by) != ''
                GROUP BY LOWER(suggested_by)
                ORDER BY suggestions_count DESC, display_name ASC
                LIMIT 10
                """
            )
            top_suggesters = _rows_to_dicts(cursor, cursor.fetchall())

            cursor.execute("SELECT COUNT(DISTINCT LOWER(reviewer_name)) as cnt FROM reviews")
            unique_reviewers = _rows_to_dicts(cursor, cursor.fetchall())[0]["cnt"]

            cursor.execute("SELECT COUNT(DISTINCT LOWER(customer_name)) as cnt FROM orders")
            unique_buyers = _rows_to_dicts(cursor, cursor.fetchall())[0]["cnt"]

            cursor.execute("SELECT COUNT(*) as cnt FROM screenings")
            total_screenings = _rows_to_dicts(cursor, cursor.fetchall())[0]["cnt"]

            cursor.execute("SELECT COUNT(*) as cnt FROM users")
            total_users = _rows_to_dicts(cursor, cursor.fetchall())[0]["cnt"]

        current_user = self.get_current_user()
        is_admin = bool(current_user and current_user["is_admin"])
        general_stats = {
            "unique_reviewers": unique_reviewers,
            "unique_buyers": unique_buyers,
            "total_screenings": total_screenings,
            "total_users": total_users,
        }
        if is_admin:
            general_stats["total_revenue"] = treasury["total_amount"]
            general_stats["paid_revenue"] = treasury["paid_amount"]
            general_stats["unpaid_revenue"] = treasury["unpaid_amount"]

        self.send_json({
            "top_buyers": top_buyers,
            "top_cinephiles": top_cinephiles,
            "top_suggesters": top_suggesters,
            "top_rated_movies": top_rated,
            "general": general_stats,
        })

    def handle_admin_get_users(self):
        with db_transaction() as (_, cursor):
            cursor.execute("SELECT id, username, is_admin, created_at FROM users ORDER BY is_admin DESC, created_at ASC")
            rows = _rows_to_dicts(cursor, cursor.fetchall())

        users = [
            {
                "id": r["id"],
                "username": r["username"],
                "is_admin": bool(r["is_admin"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
        self.send_json({"users": users})

    def handle_admin_update_user(self, user_id, current_admin):
        data = self.parse_json_body()
        if data is None or "is_admin" not in data:
            return self.send_json({"error": "Champ is_admin requis."}, 400)
        try:
            target_id = int(user_id)
        except ValueError:
            return self.send_json({"error": "Identifiant utilisateur invalide."}, 400)

        new_is_admin = 1 if data["is_admin"] else 0
        if target_id == current_admin["id"] and new_is_admin == 0:
            return self.send_json({"error": "Vous ne pouvez pas révoquer vos propres droits administrateur."}, 400)

        with db_transaction() as (_, cursor):
            cursor.execute("SELECT id, username FROM users WHERE id = ?", (target_id,))
            targets = _rows_to_dicts(cursor, cursor.fetchall())
            if not targets:
                return self.send_json({"error": "Utilisateur introuvable."}, 404)
            cursor.execute("UPDATE users SET is_admin = ? WHERE id = ?", (new_is_admin, target_id))
            cursor.execute("SELECT id, username, is_admin, created_at FROM users WHERE id = ?", (target_id,))
            updated = _rows_to_dicts(cursor, cursor.fetchall())[0]

        self.send_json({
            "success": True,
            "user": {
                "id": updated["id"],
                "username": updated["username"],
                "is_admin": bool(updated["is_admin"]),
                "created_at": updated["created_at"],
            },
            "message": f"Droits mis à jour pour {updated['username']}.",
        })

    def handle_admin_delete_user(self, user_id, current_admin):
        try:
            target_id = int(user_id)
        except ValueError:
            return self.send_json({"error": "Identifiant utilisateur invalide."}, 400)
        if target_id == current_admin["id"]:
            return self.send_json({"error": "Vous ne pouvez pas supprimer votre propre compte."}, 400)

        with db_transaction() as (_, cursor):
            cursor.execute("SELECT id, username FROM users WHERE id = ?", (target_id,))
            targets = _rows_to_dicts(cursor, cursor.fetchall())
            if not targets:
                return self.send_json({"error": "Utilisateur introuvable."}, 404)
            cursor.execute("DELETE FROM users WHERE id = ?", (target_id,))

        self.send_json({"success": True, "message": f"Compte « {targets[0]['username']} » supprimé."})

    # ----------------- Static Asset Serving -----------------

    def serve_static(self, path):
        filename = "index.html" if (path == "/" or not path) else os.path.normpath(path.split("?")[0].lstrip("/"))
        if filename.startswith(".."):
            self.send_response(403)
            self.end_headers()
            return

        filepath = os.path.join(BASE_DIR, filename)
        if not os.path.exists(filepath) or os.path.isdir(filepath):
            self.send_response(404)
            self.end_headers()
            return

        mime_type, _ = mimetypes.guess_type(filepath)
        mime_type = mime_type or "application/octet-stream"

        try:
            with open(filepath, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", mime_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.end_headers()
            self.wfile.write(content)
        except Exception as e:
            print(f"Erreur lors de la lecture de {filepath} : {e}")
            self.send_response(500)
            self.end_headers()


def run_server(port=PORT):
    init_db()
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", port), CinemaRequestHandler) as httpd:
        print(f"KinepoliCS Server running at http://localhost:{port}")
        print(f"Database backend: {get_database_backend_name()}")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down server.")

def get_treasury_by_screening() -> dict[str, Any]:
    """Agrège les commandes et leurs articles par projection (screening)."""
    orders_data = get_orders_history_and_treasury()
    all_orders = orders_data["orders"]

    with db_transaction() as (_, cursor):
        cursor.execute(
            """
            SELECT s.id AS screening_id, s.screening_date, s.created_at AS screening_created_at,
                   m.id AS movie_id, m.title AS movie_title, m.year AS movie_year
            FROM screenings s
            JOIN movies m ON s.movie_id = m.id
            ORDER BY s.created_at DESC, s.id DESC
            """
        )
        screenings = _rows_to_dicts(cursor, cursor.fetchall())

    groups: list[dict[str, Any]] = []
    by_id: dict[int, dict[str, Any]] = {}

    for sc in screenings:
        sid = sc["screening_id"]
        date_label = (sc.get("screening_date") or "").strip()
        title_label = sc.get("movie_title") or "Projection"
        label = f"{title_label} ({date_label})" if date_label else title_label
        entry = {
            "screening_id": sid,
            "movie_id": sc["movie_id"],
            "movie_title": title_label,
            "screening_date": date_label,
            "label": label,
            "orders_count": 0,
            "total_amount": 0.0,
            "paid_amount": 0.0,
            "unpaid_amount": 0.0,
            "by_payment_method": {"carte": 0.0, "especes": 0.0, "sumup": 0.0},
            "orders": [],
        }
        groups.append(entry)
        by_id[sid] = entry

    unassigned = {
        "screening_id": None,
        "movie_id": None,
        "movie_title": "Autres commandes",
        "screening_date": "",
        "label": "Autres commandes (hors projection)",
        "orders_count": 0,
        "total_amount": 0.0,
        "paid_amount": 0.0,
        "unpaid_amount": 0.0,
        "by_payment_method": {"carte": 0.0, "especes": 0.0, "sumup": 0.0},
        "orders": [],
    }

    # Associe chaque commande à la projection dont la date correspond au jour de commande (ou 'Autres commandes')
    for order in all_orders:
        created_at = str(order.get("created_at") or "")
        order_day = created_at.split(" ")[0] if " " in created_at else created_at[:10]
        matched_group = None

        for g in groups:
            s_date = (g.get("screening_date") or "").strip()
            # Supporte YYYY-MM-DD ou DD/MM/YY
            if s_date and s_date in created_at:
                matched_group = g
                break
            if s_date and "/" in s_date and len(order_day) == 10 and "-" in order_day:
                parts = s_date.split("/")
                if len(parts) == 3:
                    d, m, y = parts[0].zfill(2), parts[1].zfill(2), parts[2]
                    if len(y) == 2:
                        y = "20" + y
                    if f"{y}-{m}-{d}" == order_day:
                        matched_group = g
                        break

        target = matched_group if matched_group is not None else unassigned
        amt = float(order.get("total_price") or 0.0)
        is_paid = bool(order.get("is_paid"))
        method = (order.get("payment_method") or "carte").lower()
        if method not in target["by_payment_method"]:
            method = "carte"

        target["orders"].append(order)
        target["orders_count"] += 1
        target["total_amount"] = round(target["total_amount"] + amt, 2)
        target["by_payment_method"][method] = round(target["by_payment_method"][method] + amt, 2)
        if is_paid:
            target["paid_amount"] = round(target["paid_amount"] + amt, 2)
        else:
            target["unpaid_amount"] = round(target["unpaid_amount"] + amt, 2)

    if unassigned["orders_count"] > 0:
        groups.append(unassigned)

    return {
        "screenings_treasury": groups,
        "treasury": orders_data["treasury"],
    }


if __name__ == "__main__":
    import sys
    port = PORT
    if len(sys.argv) > 1:
        try:
            port = int(sys.argv[1])
        except ValueError:
            pass
    run_server(port)