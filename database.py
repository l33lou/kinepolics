import os
import sqlite3
import unicodedata
from contextlib import contextmanager
from typing import Any

try:
    import libsql  # type: ignore
except ImportError:
    libsql = None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "cinema.db"))
TURSO_DATABASE_URL = os.environ.get("TURSO_DATABASE_URL", "").strip()
TURSO_AUTH_TOKEN = os.environ.get("TURSO_AUTH_TOKEN", "").strip()

def normalize_movie_title(title):
    normalized = unicodedata.normalize("NFKC", str(title or "")).casefold()
    return " ".join(normalized.split())


def is_production_environment():
    return bool(
        os.environ.get("RENDER_SERVICE_ID")
        or os.environ.get("RENDER", "").lower() == "true"
        or os.environ.get("APP_ENV", "").lower() == "production"
        or os.environ.get("ENVIRONMENT", "").lower() == "production"
    )


def get_database_backend_name():
    if TURSO_DATABASE_URL:
        return "Turso remote"
    return f"SQLite local ({DB_PATH})"


def get_db_connection():
    """Connect to Turso when configured; never silently fall back to local SQLite."""
    if TURSO_DATABASE_URL:
        if libsql is None:
            raise RuntimeError(
                "TURSO_DATABASE_URL is configured, but the libsql driver is unavailable. "
                "Install the dependencies from requirements.txt."
            )
        try:
            return libsql.connect(
                database=TURSO_DATABASE_URL,
                auth_token=TURSO_AUTH_TOKEN or None,
            )
        except Exception as error:
            raise RuntimeError(
                "Could not connect to the configured Turso database; refusing local SQLite fallback."
            ) from error

    if is_production_environment():
        raise RuntimeError(
            "TURSO_DATABASE_URL must be configured in production; local SQLite is disabled."
        )

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


get_db = get_db_connection


def _rows_to_dicts(cursor, rows) -> list[dict[str, Any]]:
    """Convertit des lignes sqlite3.Row ou tuples libSQL en liste de dicts."""
    if not rows:
        return []
    first = rows[0]
    if isinstance(first, sqlite3.Row):
        return [dict(r) for r in rows]
    columns = [col[0] for col in (cursor.description or [])]
    return [dict(zip(columns, r)) for r in rows]


@contextmanager
def db_transaction():
    """Contexte transactionnel avec commit auto et rollback en cas d'erreur."""
    conn = get_db()
    try:
        cursor = conn.cursor()
        yield conn, cursor
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        try:
            conn.close()
        except Exception:
            pass


def get_kinepolics_products():
    return [
        ("Petit sucré", "popcorn", "Sucré", "Petit", 1.00, "", "🍿", 1),
        ("Petit salé", "popcorn", "Salé", "Petit", 1.00, "", "🍿", 1),
        ("Moyen sucré", "popcorn", "Sucré", "Moyen", 1.50, "", "🍿", 1),
        ("Moyen salé", "popcorn", "Salé", "Moyen", 1.50, "", "🍿", 1),
        ("Grand sucré", "popcorn", "Sucré", "Grand", 2.00, "", "🍿", 1),
        ("Grand salé", "popcorn", "Salé", "Grand", 2.00, "", "🍿", 1),
        ("Boisson 33cl", "drink", "Frais", "Canette", 1.50, "Coca, Ice Tea ou Eau", "🥤", 1),
    ]


def seed_products_if_empty(cursor):
    cursor.execute("SELECT COUNT(*) FROM products")
    if cursor.fetchone()[0] > 0:
        return
    cursor.executemany(
        """
        INSERT INTO products (name, category, flavor, size, price, description, emoji, is_available)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        get_kinepolics_products(),
    )


def migrate_movie_identity(cursor):
    cursor.execute("PRAGMA table_info(movies)")
    movie_columns = {column[1] for column in cursor.fetchall()}
    if "normalized_title" not in movie_columns:
        cursor.execute("ALTER TABLE movies ADD COLUMN normalized_title TEXT")

    cursor.execute(
        """
        SELECT id, title, year, genre, runtime, synopsis, poster_url,
               screened_count, suggested_by, is_active
        FROM movies
        ORDER BY id
        """
    )
    movies = _rows_to_dicts(cursor, cursor.fetchall())
    groups = {}
    for movie in movies:
        normalized_title = normalize_movie_title(movie.get("title"))
        if not normalized_title:
            continue
        year = movie.get("year")
        try:
            normalized_year = int(year) if year is not None else None
        except (TypeError, ValueError):
            normalized_year = str(year).strip()
        groups.setdefault((normalized_title, normalized_year), []).append(movie)

    for (normalized_title, _), duplicates in groups.items():
        canonical = duplicates[0]
        canonical_id = canonical["id"]
        merged = {
            "genre": canonical.get("genre"),
            "runtime": canonical.get("runtime"),
            "synopsis": canonical.get("synopsis"),
            "poster_url": canonical.get("poster_url"),
            "screened_count": int(canonical.get("screened_count") or 0),
            "suggested_by": canonical.get("suggested_by"),
            "is_active": int(canonical.get("is_active") or 0),
        }

        for duplicate in duplicates[1:]:
            for field in ("genre", "runtime", "synopsis", "suggested_by"):
                if not merged[field] and duplicate.get(field):
                    merged[field] = duplicate[field]
            duplicate_poster = duplicate.get("poster_url")
            canonical_poster = merged["poster_url"]
            if duplicate_poster and (
                not canonical_poster
                or "images.unsplash.com" in canonical_poster.lower()
            ):
                merged["poster_url"] = duplicate_poster
            merged["screened_count"] = max(
                merged["screened_count"], int(duplicate.get("screened_count") or 0)
            )
            merged["is_active"] = max(
                merged["is_active"], int(duplicate.get("is_active") or 0)
            )

            cursor.execute("UPDATE votes SET movie_id = ? WHERE movie_id = ?", (canonical_id, duplicate["id"]))
            cursor.execute("UPDATE screenings SET movie_id = ? WHERE movie_id = ?", (canonical_id, duplicate["id"]))
            cursor.execute("UPDATE word_cloud SET movie_id = ? WHERE movie_id = ?", (canonical_id, duplicate["id"]))

            cursor.execute(
                "SELECT id, reviewer_name, rating, review_text, created_at FROM reviews WHERE movie_id = ?",
                (duplicate["id"],),
            )
            for review in _rows_to_dicts(cursor, cursor.fetchall()):
                cursor.execute(
                    "SELECT id, created_at FROM reviews WHERE movie_id = ? AND reviewer_name = ?",
                    (canonical_id, review["reviewer_name"]),
                )
                existing_reviews = _rows_to_dicts(cursor, cursor.fetchall())
                if existing_reviews:
                    existing = existing_reviews[0]
                    if str(review.get("created_at") or "") > str(existing.get("created_at") or ""):
                        cursor.execute(
                            "UPDATE reviews SET rating = ?, review_text = ?, created_at = ? WHERE id = ?",
                            (review["rating"], review.get("review_text"), review.get("created_at"), existing["id"]),
                        )
                    cursor.execute("DELETE FROM reviews WHERE id = ?", (review["id"],))
                else:
                    cursor.execute("UPDATE reviews SET movie_id = ? WHERE id = ?", (canonical_id, review["id"]))

            cursor.execute("DELETE FROM movies WHERE id = ?", (duplicate["id"],))

        cursor.execute(
            """
            UPDATE movies
            SET normalized_title = ?, genre = ?, runtime = ?, synopsis = ?, poster_url = ?,
                screened_count = ?, suggested_by = ?, is_active = ?
            WHERE id = ?
            """,
            (
                normalized_title,
                merged["genre"],
                merged["runtime"],
                merged["synopsis"],
                merged["poster_url"],
                merged["screened_count"],
                merged["suggested_by"],
                merged["is_active"],
                canonical_id,
            ),
        )

    cursor.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_movies_normalized_title_year
        ON movies (normalized_title, COALESCE(year, -1))
        WHERE normalized_title IS NOT NULL AND normalized_title <> ''
        """
    )


def init_db():
    """Crée les tables, applique les migrations légères et peuple les données initiales."""
    with db_transaction() as (conn, cursor):
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS movies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            normalized_title TEXT,
            year INTEGER,
            genre TEXT,
            runtime TEXT,
            synopsis TEXT,
            poster_url TEXT,
            screened_count INTEGER DEFAULT 0,
            suggested_by TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)

        cursor.execute("PRAGMA table_info(movies)")
        movie_cols = [col[1] for col in cursor.fetchall()]
        if "screened_count" not in movie_cols:
            cursor.execute("ALTER TABLE movies ADD COLUMN screened_count INTEGER DEFAULT 0")
        if "suggested_by" not in movie_cols:
            cursor.execute("ALTER TABLE movies ADD COLUMN suggested_by TEXT")

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS votes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            voter_name TEXT NOT NULL,
            movie_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (movie_id) REFERENCES movies (id) ON DELETE CASCADE,
            UNIQUE(voter_name)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            flavor TEXT,
            size TEXT,
            price REAL NOT NULL,
            description TEXT,
            emoji TEXT,
            is_available INTEGER DEFAULT 1
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_code TEXT UNIQUE NOT NULL,
            customer_name TEXT NOT NULL,
            total_price REAL NOT NULL,
            is_paid INTEGER DEFAULT 0,
            is_delivered INTEGER DEFAULT 0,
            payment_method TEXT DEFAULT 'carte',
            status TEXT DEFAULT 'pending',
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)

        cursor.execute("PRAGMA table_info(orders)")
        existing_order_cols = {col[1] for col in cursor.fetchall()}
        if "payment_method" not in existing_order_cols:
            cursor.execute("ALTER TABLE orders ADD COLUMN payment_method TEXT DEFAULT 'carte'")
        if "is_delivered" not in existing_order_cols:
            cursor.execute("ALTER TABLE orders ADD COLUMN is_delivered INTEGER DEFAULT 0")
        if "projection_date" not in existing_order_cols:
            cursor.execute("ALTER TABLE orders ADD COLUMN projection_date TEXT")
        cursor.execute(
            "UPDATE orders SET projection_date = substr(created_at, 1, 10) "
            "WHERE projection_date IS NULL OR projection_date = ''"
        )

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS treasury_refills (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            description TEXT NOT NULL,
            amount REAL NOT NULL,
            refill_date TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER,
            product_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE CASCADE
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            movie_id INTEGER NOT NULL,
            reviewer_name TEXT NOT NULL,
            rating REAL NOT NULL,
            review_text TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (movie_id) REFERENCES movies (id) ON DELETE CASCADE,
            UNIQUE(movie_id, reviewer_name)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS word_cloud (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            movie_id INTEGER,
            contributor_name TEXT,
            word TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (movie_id) REFERENCES movies (id) ON DELETE CASCADE
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            is_admin INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS screenings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            movie_id INTEGER NOT NULL,
            screening_date TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (movie_id) REFERENCES movies(id) ON DELETE CASCADE
        )
        """)

        cursor.execute("SELECT COUNT(*) FROM users WHERE LOWER(username) = 'csart'")
        row = cursor.fetchone()
        cnt = row[0] if row else 0
        if cnt > 0:
            cursor.execute("UPDATE users SET is_admin = 1 WHERE LOWER(username) = 'csart'")

        migrate_movie_identity(cursor)
        seed_products_if_empty(cursor)


# ==============================================================================
# HISTORIQUE DES COMMANDES & GESTION DE LA TRÉSORERIE (ADMIN)
# ==============================================================================

def get_orders_history_and_treasury(
    customer_name: str | None = None,
    payment_method: str | None = None,
    only_paid: bool | None = None,
) -> dict[str, Any]:
    """
    Retourne l'historique détaillé des commandes et les indicateurs de trésorerie
    pour faciliter le suivi de caisse de l'association (carte, espèces, SumUp).
    """
    with db_transaction() as (_, cursor):
        where_clauses = []
        params: list[Any] = []

        if customer_name and customer_name.strip():
            where_clauses.append("LOWER(o.customer_name) = LOWER(?)")
            params.append(customer_name.strip())

        if payment_method and payment_method.strip().lower() in ("carte", "especes", "sumup"):
            where_clauses.append("LOWER(COALESCE(o.payment_method, 'carte')) = ?")
            params.append(payment_method.strip().lower())

        if only_paid is True:
            where_clauses.append("o.is_paid = 1")
        elif only_paid is False:
            where_clauses.append("o.is_paid = 0")

        sql = "SELECT o.* FROM orders o"
        if where_clauses:
            sql += " WHERE " + " AND ".join(where_clauses)
        sql += " ORDER BY o.created_at DESC, o.id DESC"

        cursor.execute(sql, params)
        orders = _rows_to_dicts(cursor, cursor.fetchall())

        by_method: dict[str, dict[str, Any]] = {
            "carte": {"count": 0, "total_amount": 0.0, "paid_amount": 0.0, "unpaid_amount": 0.0},
            "especes": {"count": 0, "total_amount": 0.0, "paid_amount": 0.0, "unpaid_amount": 0.0},
            "sumup": {"count": 0, "total_amount": 0.0, "paid_amount": 0.0, "unpaid_amount": 0.0},
        }

        total_amount = 0.0
        paid_amount = 0.0
        unpaid_amount = 0.0
        delivered_count = 0

        for order in orders:
            cursor.execute(
                """
                SELECT id, order_id, product_id, product_name, quantity, unit_price,
                       ROUND(quantity * unit_price, 2) AS line_total
                FROM order_items
                WHERE order_id = ?
                ORDER BY id ASC
                """,
                (order["id"],),
            )
            items = _rows_to_dicts(cursor, cursor.fetchall())
            order["items"] = items

            amt = float(order.get("total_price") or 0.0)
            is_paid = bool(order.get("is_paid"))
            is_delivered = bool(order.get("is_delivered"))
            method = (order.get("payment_method") or "carte").lower()
            if method not in by_method:
                method = "carte"

            order["payment_method"] = method
            order["is_paid"] = 1 if is_paid else 0
            order["is_delivered"] = 1 if is_delivered else 0
            order["projection_date"] = order.get("projection_date") or str(order.get("created_at") or "")[:10]

            total_amount = round(total_amount + amt, 2)
            by_method[method]["count"] += 1
            by_method[method]["total_amount"] = round(by_method[method]["total_amount"] + amt, 2)

            if is_paid:
                paid_amount = round(paid_amount + amt, 2)
                by_method[method]["paid_amount"] = round(by_method[method]["paid_amount"] + amt, 2)
            else:
                unpaid_amount = round(unpaid_amount + amt, 2)
                by_method[method]["unpaid_amount"] = round(by_method[method]["unpaid_amount"] + amt, 2)

            if is_delivered:
                delivered_count += 1

        treasury = {
            "orders_count": len(orders),
            "delivered_count": delivered_count,
            "pending_delivery_count": max(0, len(orders) - delivered_count),
            "total_amount": total_amount,
            "paid_amount": paid_amount,
            "unpaid_amount": unpaid_amount,
            "by_payment_method": by_method,
        }

        cursor.execute("SELECT * FROM treasury_refills ORDER BY refill_date DESC, id DESC")
        refills = _rows_to_dicts(cursor, cursor.fetchall())

        return {
            "orders": orders,
            "treasury": treasury,
            "refills": refills,
        }


def update_order_treasury_fields(order_id: int | str, updates_dict: dict[str, Any]) -> dict[str, Any] | None:
    """Met à jour le statut de paiement, de retrait, de commande ou le moyen de paiement."""
    fields = []
    params: list[Any] = []

    if "is_paid" in updates_dict:
        fields.append("is_paid = ?")
        params.append(1 if updates_dict["is_paid"] else 0)
    if "is_delivered" in updates_dict:
        fields.append("is_delivered = ?")
        params.append(1 if updates_dict["is_delivered"] else 0)
    if "status" in updates_dict:
        status = str(updates_dict["status"]).strip()
        if status not in ("pending", "preparing", "prepared", "cancelled"):
            raise ValueError("Statut de commande invalide (pending, preparing, prepared, cancelled).")
        fields.append("status = ?")
        params.append(status)
    if "payment_method" in updates_dict:
        method = str(updates_dict["payment_method"]).strip().lower()
        if method not in ("carte", "especes", "sumup"):
            raise ValueError("Moyen de paiement invalide (carte, especes, sumup).")
        fields.append("payment_method = ?")
        params.append(method)
    if "notes" in updates_dict:
        fields.append("notes = ?")
        params.append(str(updates_dict["notes"]).strip())
    if "projection_date" in updates_dict:
        projection_date = str(updates_dict["projection_date"]).strip()
        if projection_date and (len(projection_date) != 10 or projection_date[4] != "-" or projection_date[7] != "-"):
            raise ValueError("Date de projection invalide.")
        fields.append("projection_date = ?")
        params.append(projection_date or None)

    if not fields:
        return None

    params.append(order_id)
    with db_transaction() as (_, cursor):
        cursor.execute(f"UPDATE orders SET {', '.join(fields)} WHERE id = ?", params)
        cursor.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
        rows = _rows_to_dicts(cursor, cursor.fetchall())
        if not rows:
            return None
        updated = rows[0]
        cursor.execute("SELECT * FROM order_items WHERE order_id = ? ORDER BY id ASC", (order_id,))
        updated["items"] = _rows_to_dicts(cursor, cursor.fetchall())
        return updated


def delete_order_by_id(order_id: int | str) -> bool:
    """Supprime une commande (et ses lignes via CASCADE)."""
    with db_transaction() as (_, cursor):
        cursor.execute("DELETE FROM orders WHERE id = ?", (order_id,))
        return cursor.rowcount > 0


def add_treasury_refill(description: str, amount: float, refill_date: str) -> dict[str, Any]:
    """Enregistre une dépense de réassort en trésorerie."""
    with db_transaction() as (_, cursor):
        cursor.execute(
            "INSERT INTO treasury_refills (description, amount, refill_date) VALUES (?, ?, ?)",
            (description.strip(), round(amount, 2), refill_date),
        )
        refill_id = cursor.lastrowid
        cursor.execute("SELECT * FROM treasury_refills WHERE id = ?", (refill_id,))
        return _rows_to_dicts(cursor, cursor.fetchall())[0]


def update_treasury_refill(
    refill_id: int | str,
    description: str,
    amount: float,
    refill_date: str,
) -> dict[str, Any] | None:
    """Met à jour le libellé, le montant et la date d'une dépense."""
    with db_transaction() as (_, cursor):
        cursor.execute(
            """
            UPDATE treasury_refills
            SET description = ?, amount = ?, refill_date = ?
            WHERE id = ?
            """,
            (description.strip(), round(amount, 2), refill_date, refill_id),
        )
        if cursor.rowcount == 0:
            return None
        cursor.execute("SELECT * FROM treasury_refills WHERE id = ?", (refill_id,))
        rows = _rows_to_dicts(cursor, cursor.fetchall())
        return rows[0] if rows else None


if __name__ == "__main__":
    init_db()
    print("Database initialized successfully at", TURSO_DATABASE_URL or DB_PATH)