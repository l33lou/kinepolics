import atexit
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

_TEST_ROOT = tempfile.TemporaryDirectory(prefix="kinepolics-tests-")
atexit.register(_TEST_ROOT.cleanup)
os.environ["TURSO_DATABASE_URL"] = ""
os.environ["DB_PATH"] = os.path.join(_TEST_ROOT.name, "isolated.sqlite3")
os.environ["APP_ENV"] = "test"
os.environ["ENVIRONMENT"] = "test"
os.environ["RENDER"] = "false"
os.environ.pop("RENDER_SERVICE_ID", None)

import database


class AppDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.db_dir = tempfile.TemporaryDirectory(dir=_TEST_ROOT.name)
        self.addCleanup(self.db_dir.cleanup)
        database.TURSO_DATABASE_URL = ""
        database.DB_PATH = os.path.join(self.db_dir.name, "app.sqlite3")
        database.libsql = None
        database.init_db()

    def test_empty_database_has_no_demo_records(self):
        with database.db_transaction() as (_, cursor):
            for table in ("movies", "reviews", "word_cloud", "screenings"):
                cursor.execute(f"SELECT COUNT(*) FROM {table}")
                self.assertEqual(cursor.fetchone()[0], 0, table)
            cursor.execute("SELECT COUNT(*) FROM products")
            self.assertEqual(cursor.fetchone()[0], 7)

    def test_product_seed_does_not_replace_existing_catalog(self):
        with database.db_transaction() as (_, cursor):
            cursor.execute("UPDATE products SET name = ? WHERE name = ?", ("Produit personnalisé", "Petit sucré"))

        database.init_db()

        with database.db_transaction() as (_, cursor):
            cursor.execute("SELECT name FROM products WHERE name = ?", ("Produit personnalisé",))
            self.assertIsNotNone(cursor.fetchone())
            cursor.execute("SELECT COUNT(*) FROM products")
            self.assertEqual(cursor.fetchone()[0], 7)

    def test_transaction_commit_persists_between_connections(self):
        with database.db_transaction() as (_, cursor):
            cursor.execute(
                "INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, ?)",
                ("test-user", "test-hash", 0),
            )

        with database.db_transaction() as (_, cursor):
            cursor.execute("SELECT username FROM users WHERE username = ?", ("test-user",))
            self.assertEqual(cursor.fetchone()[0], "test-user")

    def test_order_preparation_status_supports_timeline_steps(self):
        with database.db_transaction() as (_, cursor):
            cursor.execute(
                "INSERT INTO orders (order_code, customer_name, total_price) VALUES (?, ?, ?)",
                ("POP-001", "Test User", 5.0),
            )
            order_id = cursor.lastrowid

        updated = database.update_order_treasury_fields(order_id, {"status": "preparing"})
        self.assertEqual(updated["status"], "preparing")

        updated = database.update_order_treasury_fields(order_id, {"status": "prepared"})
        self.assertEqual(updated["status"], "prepared")

        updated = database.update_order_treasury_fields(order_id, {"status": "cancelled"})
        self.assertEqual(updated["status"], "cancelled")

        with self.assertRaisesRegex(ValueError, "Statut de commande invalide"):
            database.update_order_treasury_fields(order_id, {"status": "unknown"})

    def test_treasury_refill_can_be_updated(self):
        refill = database.add_treasury_refill("Ancienne dépense", 10.0, "2026-12-01")

        updated = database.update_treasury_refill(
            refill["id"],
            "Dépense corrigée",
            12.5,
            "2026-12-02",
        )

        self.assertEqual(updated["description"], "Dépense corrigée")
        self.assertEqual(updated["amount"], 12.5)
        self.assertEqual(updated["refill_date"], "2026-12-02")
        self.assertIsNone(database.update_treasury_refill(99999, "Introuvable", 1, "2026-12-02"))

    def test_turso_url_never_falls_back_to_local_sqlite(self):
        class BrokenLibsqlDriver:
            @staticmethod
            def connect(**_kwargs):
                raise OSError("remote unavailable")

        with patch.object(database, "TURSO_DATABASE_URL", "libsql://example.turso.io"), patch.object(
            database, "libsql", BrokenLibsqlDriver
        ):
            with self.assertRaisesRegex(RuntimeError, "refusing local SQLite fallback"):
                database.get_db_connection()

    def test_production_requires_turso_url(self):
        with patch.dict(os.environ, {"RENDER_SERVICE_ID": "test-service"}), patch.object(
            database, "TURSO_DATABASE_URL", ""
        ):
            with self.assertRaisesRegex(RuntimeError, "configured in production"):
                database.get_db_connection()

    def test_existing_admin_account_is_promoted_without_password_reset(self):
        with database.db_transaction() as (_, cursor):
            cursor.execute(
                "INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, ?)",
                ("csart", "existing-hash", 0),
            )

        database.init_db()

        with database.db_transaction() as (_, cursor):
            cursor.execute("SELECT password_hash, is_admin FROM users WHERE username = ?", ("csart",))
            self.assertEqual(tuple(cursor.fetchone()), ("existing-hash", 1))

    def test_movie_identity_migration_merges_duplicates_and_preserves_relations(self):
        connection = sqlite3.connect(":memory:")
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(
            """
            CREATE TABLE movies (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                year INTEGER,
                genre TEXT,
                runtime TEXT,
                synopsis TEXT,
                poster_url TEXT,
                screened_count INTEGER,
                suggested_by TEXT,
                is_active INTEGER
            );
            CREATE TABLE votes (id INTEGER PRIMARY KEY, voter_name TEXT, movie_id INTEGER REFERENCES movies(id));
            CREATE TABLE screenings (id INTEGER PRIMARY KEY, movie_id INTEGER REFERENCES movies(id), screening_date TEXT);
            CREATE TABLE word_cloud (id INTEGER PRIMARY KEY, movie_id INTEGER REFERENCES movies(id), word TEXT);
            CREATE TABLE reviews (
                id INTEGER PRIMARY KEY,
                movie_id INTEGER REFERENCES movies(id),
                reviewer_name TEXT,
                rating REAL,
                review_text TEXT,
                created_at TEXT,
                UNIQUE(movie_id, reviewer_name)
            );
            """
        )
        connection.executemany(
            "INSERT INTO movies (id, title, year, poster_url, screened_count, is_active) VALUES (?, ?, 2018, ?, ?, 1)",
            [
                (1, "L'Île aux chiens", "https://images.unsplash.com/old.jpg", 1),
                (2, "L'I\u0302le aux chiens", "https://custom.example/poster.jpg", 3),
            ],
        )
        connection.executemany("INSERT INTO votes (voter_name, movie_id) VALUES (?, ?)", [("Camille", 1), ("Noah", 2)])
        connection.executemany("INSERT INTO screenings (movie_id, screening_date) VALUES (?, ?)", [(1, "2026-10-01"), (2, "2026-10-08")])
        connection.executemany("INSERT INTO word_cloud (movie_id, word) VALUES (?, ?)", [(1, "émouvant"), (2, "superbe")])
        connection.executemany(
            "INSERT INTO reviews (movie_id, reviewer_name, rating, review_text, created_at) VALUES (?, ?, ?, ?, ?)",
            [(1, "Alice", 3, "Ancien avis", "2026-10-01"), (2, "Alice", 5, "Avis récent", "2026-10-10")],
        )

        database.migrate_movie_identity(connection.cursor())

        movies = connection.execute("SELECT id, poster_url, screened_count FROM movies").fetchall()
        self.assertEqual(movies, [(1, "https://custom.example/poster.jpg", 3)])
        for table in ("votes", "screenings", "word_cloud", "reviews"):
            self.assertEqual(
                {row[0] for row in connection.execute(f"SELECT movie_id FROM {table}")},
                {1},
            )
        self.assertEqual(
            connection.execute("SELECT rating, review_text FROM reviews WHERE reviewer_name = 'Alice'").fetchone(),
            (5, "Avis récent"),
        )
        self.assertEqual(connection.execute("SELECT COUNT(*) FROM screenings").fetchone()[0], 2)
        self.assertEqual(connection.execute("SELECT COUNT(*) FROM word_cloud").fetchone()[0], 2)
        connection.close()


if __name__ == "__main__":
    unittest.main()