import json
import os
import sqlite3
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


def get_db():
    """Retourne une connexion Turso (si configurée) ou SQLite locale."""
    if TURSO_DATABASE_URL and libsql is not None:
        return libsql.connect(
            database=TURSO_DATABASE_URL,
            auth_token=TURSO_AUTH_TOKEN or None,
        )

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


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


def update_to_kinepolics_tarifs(cursor):
    cursor.execute("DELETE FROM products")
    cursor.executemany(
        """
        INSERT INTO products (name, category, flavor, size, price, description, emoji, is_available)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        get_kinepolics_products(),
    )


def get_kinepolics_movie_suggestions():
    return [
        ("Interstellar", 2014, "Films cultes", "2h 49m", "Une équipe d'explorateurs voyage à travers un trou de ver pour assurer la survie de l'humanité.", "https://images.unsplash.com/photo-1506703719100-a0f3a48c0f86?w=600", 2),
        ("Fight Club", 1999, "Films cultes", "2h 19m", "Un employé insomniaque et un fabriquant de savon charismatique créent un club de combat clandestin.", "https://images.unsplash.com/photo-1489599849927-2ee91cede3ba?w=600", 1),
        ("Whiplash", 2014, "Films cultes", "1h 47m", "Un jeune batteur de jazz intègre un conservatoire d'élite dirigé par un professeur impitoyable.", "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?w=600", 1),
        ("Parasite", 2019, "Films cultes", "2h 12m", "Toute la famille de Ki-taek est au chômage jusqu'au jour où le fils réussit à se faire embaucher chez les riches Park.", "https://images.unsplash.com/photo-1536440136628-849c177e76a1?w=600", 1),
        ("Joker", 2019, "Films cultes", "2h 02m", "Arthur Fleck bascule peu à peu dans la folie pour devenir le criminel le plus célèbre de Gotham.", "https://images.unsplash.com/photo-1509281373149-e957c6296406?w=600", 1),
        ("Pulp Fiction", 1994, "Films cultes", "2h 34m", "L'odyssée sanglante et burlesque de petits malfrats dans la jungle de Hollywood.", "https://images.unsplash.com/photo-1489599849927-2ee91cede3ba?w=600", 1),
        ("Oppenheimer", 2023, "Films cultes", "3h 00m", "Le physicien J. Robert Oppenheimer dirige le projet Manhattan pour concevoir la première bombe atomique.", "https://images.unsplash.com/photo-1446776811953-b23d57bd21aa?w=600", 0),
        ("Shutter Island", 2010, "Films cultes", "2h 18m", "Deux marshals enquêtent sur la disparition d'une patiente dans un hôpital psychiatrique insulaire.", "https://images.unsplash.com/photo-1518709268805-4e9042af9f23?w=600", 0),
        ("Bullet Train", 2022, "Films cultes", "2h 06m", "Cinq assassins se retrouvent à bord d'un train à grande vitesse reliant Tokyo à Kyoto.", "https://images.unsplash.com/photo-1517604931442-7e0c8ed2963c?w=600", 0),
        ("Inception", 2010, "Films cultes", "2h 28m", "Un voleur expérimenté s'infiltre dans les rêves pour y dérober ou implanter des secrets.", "https://images.unsplash.com/photo-1534447677768-be436bb09401?w=600", 0),
        ("Blade Runner", 1982, "Films cultes", "1h 57m", "Dans un Los Angeles dystopique, un policier traque des androïdes déclarés hors-la-loi.", "https://images.unsplash.com/photo-1518709268805-4e9042af9f23?w=600", 0),
        ("Chungking Express", 1994, "Films cultes", "1h 42m", "Deux policiers hongkongais vivent des histoires d'amour éphémères et poétiques.", "https://images.unsplash.com/photo-1509198397868-475647b2a1e5?w=600", 0),
        ("Le Parrain", 1972, "Films cultes", "2h 55m", "L'ascension et la chute d'une puissante famille de la mafia italo-américaine à New York.", "https://images.unsplash.com/photo-1485846234645-a62644f84728?w=600", 0),
        ("Le Loup de Wall Street", 2013, "Films cultes", "3h 00m", "L'ascension fulgurante et les excès vertigineux d'un courtier en bourse new-yorkais.", "https://images.unsplash.com/photo-1517604931442-7e0c8ed2963c?w=600", 0),
        ("The Truman Show", 1998, "Films cultes", "1h 43m", "Truman Burbank découvre que toute sa vie n'est qu'une émission de téléréalité filmée 24h/24.", "https://images.unsplash.com/photo-1536440136628-849c177e76a1?w=600", 0),
        ("L'Amour ouf", 2024, "Films cultes", "2h 46m", "Deux adolescents issus de milieux opposés tombent éperdument amoureux malgré les épreuves.", "https://images.unsplash.com/photo-1518199266791-5375a83190b7?w=600", 0),
        ("Seul sur Mars", 2015, "Films cultes", "2h 24m", "Laissé pour mort sur Mars, un astronaute tente de survivre avec d'ingénieux moyens.", "https://images.unsplash.com/photo-1614728894747-a83421e2b9c9?w=600", 0),
        ("Hunger Games", 2012, "Films cultes", "2h 22m", "Katniss Everdeen se porte volontaire pour remplacer sa sœur dans un jeu télévisé mortel.", "https://images.unsplash.com/photo-1534447677768-be436bb09401?w=600", 0),
        ("Star Wars : Rogue One", 2016, "Films cultes", "2h 13m", "Un groupe de rebelles s'organise pour voler les plans de l'Étoile de la Mort.", "https://images.unsplash.com/photo-1506703719100-a0f3a48c0f86?w=600", 0),
        ("Pirates des Caraïbes", 2003, "Films cultes", "2h 23m", "Le capitaine Jack Sparrow s'associe à un forgeron pour sauver la fille du gouverneur.", "https://images.unsplash.com/photo-1509281373149-e957c6296406?w=600", 0),
        ("Hereditary", 2018, "Horreur", "2h 07m", "Après le décès de leur grand-mère, une famille découvre de terrifiants secrets ancestraux.", "https://images.unsplash.com/photo-1509281373149-e957c6296406?w=600", 1),
        ("Conjuring", 2013, "Horreur", "1h 52m", "Les chasseurs de fantômes Ed et Lorraine Warren viennent en aide à une famille terrorisée.", "https://images.unsplash.com/photo-1509281373149-e957c6296406?w=600", 0),
        ("The Blair Witch Project", 1999, "Horreur", "1h 21m", "Trois étudiants en cinéma disparaissent dans une forêt réputée hantée.", "https://images.unsplash.com/photo-1518709268805-4e9042af9f23?w=600", 0),
        ("Sans un bruit", 2018, "Horreur", "1h 30m", "Une famille doit vivre dans le silence le plus absolu pour échapper à des créatures aveugles.", "https://images.unsplash.com/photo-1509281373149-e957c6296406?w=600", 0),
        ("Le Silence des agneaux", 1991, "Horreur", "1h 58m", "Clarice Starling consulte le Dr Hannibal Lecter pour traquer un tueur en série.", "https://images.unsplash.com/photo-1489599849927-2ee91cede3ba?w=600", 0),
        ("The Perfection", 2018, "Horreur", "1h 30m", "Une violoncelliste prodigieuse renoue avec ses anciens mentors, déclenchant une spirale de vengeance.", "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?w=600", 0),
        ("L'Île aux chiens", 2018, "Animation", "1h 41m", "Au Japon, tous les chiens de Megasaki sont bannis sur une île-poubelle. Un jeune garçon part à leur recherche.", "https://images.unsplash.com/photo-1578632767115-351597cf2477?w=600", 1),
        ("Azur et Asmar", 2006, "Animation", "1h 39m", "Deux frères de lait élevés ensemble partent chacun de leur côté à la recherche de la Fée des Djinns.", "https://images.unsplash.com/photo-1578632767115-351597cf2477?w=600", 1),
        ("Kirikou et la Sorcière", 1998, "Animation", "1h 11m", "Le minuscule Kirikou naît dans un village africain sur lequel la terrible sorcière Karaba a jeté un sort.", "https://images.unsplash.com/photo-1578632767115-351597cf2477?w=600", 1),
        ("Le Voyage de Chihiro", 2001, "Animation", "2h 05m", "Une fillette de 10 ans pénètre dans un monde enchanté gouverné par une sorcière et des esprits.", "https://images.unsplash.com/photo-1578632767115-351597cf2477?w=600", 1),
        ("Princesse Mononoké", 1997, "Animation", "2h 14m", "Un prince frappé d'une malédiction cherche l'apaisement entre les esprits de la forêt et les forgerons.", "https://images.unsplash.com/photo-1578632767115-351597cf2477?w=600", 0),
        ("Le Château ambulant", 2004, "Animation", "1h 59m", "Sophie est transformée en vieille femme et trouve refuge dans le château magique du magicien Hauru.", "https://images.unsplash.com/photo-1578632767115-351597cf2477?w=600", 0),
        ("Le Roi et l'Oiseau", 1980, "Animation", "1h 23m", "Chef-d'œuvre poétique de Paul Grimault d'après Hans Christian Andersen.", "https://images.unsplash.com/photo-1578632767115-351597cf2477?w=600", 0),
        ("La Grande Aventure Lego", 2014, "Animation", "1h 40m", "Une figurine ordinaire est prise par erreur pour l'élu capable de sauver l'univers Lego.", "https://images.unsplash.com/photo-1585366119957-e9730b6d0f60?w=600", 0),
        ("Le Cercle des poètes disparus", 1989, "Drames", "2h 08m", "Un professeur de lettres peu conventionnel éveille ses élèves à la liberté de penser et à la poésie.", "https://images.unsplash.com/photo-1457369804613-52c61a468e7d?w=600", 1),
        ("Slumdog Millionaire", 2008, "Drames", "2h 00m", "Un jeune orphelin des bidonvilles de Mumbai participe au jeu Qui veut gagner des millions ?.", "https://images.unsplash.com/photo-1536440136628-849c177e76a1?w=600", 0),
        ("12 Hommes en colère", 1957, "Drames", "1h 36m", "Douze jurés délibèrent sur le sort d'un jeune homme accusé de parricide.", "https://images.unsplash.com/photo-1509198397868-475647b2a1e5?w=600", 0),
        ("Les Évadés (The Shawshank Redemption)", 1994, "Drames", "2h 22m", "Condamné à tort pour le meurtre de sa femme, Andy Dufresne garde espoir au pénitencier de Shawshank.", "https://images.unsplash.com/photo-1518709268805-4e9042af9f23?w=600", 0),
        ("La vie est belle", 1997, "Drames", "1h 56m", "Un père use d'imagination et d'humour pour protéger son fils des horreurs d'un camp de concentration.", "https://images.unsplash.com/photo-1485846234645-a62644f84728?w=600", 0),
        ("Gatsby le Magnifique", 2013, "Drames", "2h 22m", "L'histoire d'un mystérieux millionnaire qui organise de somptueuses fêtes pour reconquérir son amour de jeunesse.", "https://images.unsplash.com/photo-1514306191717-452ec28c7814?w=600", 0),
        ("Kill Bill (Vol. 1 & 2)", 2003, "Action", "1h 51m", "Une ancienne tueuse à gages sort du coma et se lance dans une impitoyable vendetta contre ses anciens associés.", "https://images.unsplash.com/photo-1509198397868-475647b2a1e5?w=600", 0),
        ("Pacific Rim", 2013, "Action", "2h 11m", "Pour affronter de gigantesques monstres marins, l'humanité conçoit des robots colossaux pilotés par deux personnes.", "https://images.unsplash.com/photo-1534447677768-be436bb09401?w=600", 0),
        ("American Sniper", 2014, "Action", "2h 13m", "Le tireur d'élite le plus redoutable des Navy SEALs tente de préserver sa vie de famille entre chaque mission.", "https://images.unsplash.com/photo-1489599849927-2ee91cede3ba?w=600", 0),
        ("Astérix & Obélix : Mission Cléopâtre", 2002, "Comédie", "1h 47m", "Pour séduire César, Cléopâtre fait appel à l'architecte Numérobis, aidé des célèbres Gaulois et de leur potion magique.", "https://images.unsplash.com/photo-1517604931442-7e0c8ed2963c?w=600", 0),
        ("La Cité de la peur", 1994, "Comédie", "1h 39m", "Pendant le Festival de Cannes, un tueur élimine des projectionnistes avec une faucille et un marteau.", "https://images.unsplash.com/photo-1489599849927-2ee91cede3ba?w=600", 0),
        ("La Tour Montparnasse infernale", 2001, "Comédie", "1h 32m", "Deux laveurs de carreaux se retrouvent piégés dans la tour Montparnasse face à un commando de terroristes.", "https://images.unsplash.com/photo-1514306191717-452ec28c7814?w=600", 0),
        ("The Dictator", 2012, "Comédie", "1h 23m", "Le général Aladeen risque sa vie pour s'assurer que la démocratie ne verra jamais le jour dans son pays.", "https://images.unsplash.com/photo-1509198397868-475647b2a1e5?w=600", 0),
        ("La La Land", 2016, "Comédie musicale", "2h 08m", "À Los Angeles, un pianiste de jazz passionné et une actrice débutante tombent éperdument amoureux.", "https://images.unsplash.com/photo-1514306191717-452ec28c7814?w=600", 1),
        ("West Side Story", 2021, "Comédie musicale", "2h 36m", "Dans le New York des années 1950, deux bandes rivales s'affrontent tandis qu'une romance naît entre deux jeunes.", "https://images.unsplash.com/photo-1514306191717-452ec28c7814?w=600", 0),
        ("Le Seigneur des Anneaux : La Trilogie", 2001, "Fantasy & Sci-Fi", "3h 28m", "Frodon Sacquet entreprend un périlleux voyage pour détruire l'Anneau Unique au cœur de la Montagne du Destin.", "https://images.unsplash.com/photo-1518709268805-4e9042af9f23?w=600", 0),
        ("Snowpiercer", 2013, "Fantasy & Sci-Fi", "2h 06m", "Dans un train géant condamné à tourner indéfiniment autour d'une Terre glacée, la révolte gronde dans les wagons de queue.", "https://images.unsplash.com/photo-1534447677768-be436bb09401?w=600", 0),
        ("Gravity", 2013, "Fantasy & Sci-Fi", "1h 31m", "Deux astronautes se retrouvent isolés dans le vide spatial après la destruction de leur navette.", "https://images.unsplash.com/photo-1446776811953-b23d57bd21aa?w=600", 0),
        ("In the Mood for Love", 2000, "Romance", "1h 38m", "À Hong Kong en 1962, deux voisins découvrent que leurs conjoints respectifs ont une liaison.", "https://images.unsplash.com/photo-1518199266791-5375a83190b7?w=600", 0),
        ("Titanic", 1997, "Romance", "3h 14m", "L'amour passionné entre Jack et Rose à bord du paquebot insubmersible lors de sa traversée inaugurale.", "https://images.unsplash.com/photo-1518199266791-5375a83190b7?w=600", 0),
    ]


def seed_data(cursor):
    movies = [
        ("Interstellar", 2014, "Sci-Fi / Adventure", "2h 49m", "When Earth becomes uninhabitable in the future, a farmer and ex-NASA pilot is tasked to pilot a spacecraft along with a team of researchers to find a new planet for humans.", "https://images.unsplash.com/photo-1506703719100-a0f3a48c0f86?w=600&auto=format&fit=crop&q=80", 1),
        ("Spirited Away", 2001, "Animation / Fantasy", "2h 05m", "During her family's move to the suburbs, a sullen 10-year-old girl wanders into a world ruled by gods, witches and spirits, where humans are changed into beasts.", "https://images.unsplash.com/photo-1578632767115-351597cf2477?w=600&auto=format&fit=crop&q=80", 1),
        ("Spider-Man: Into the Spider-Verse", 2018, "Action / Animation", "1h 57m", "Teen Miles Morales becomes the new Spider-Man and joins other Spider-Heroes from alternate dimensions to stop a threat for all realities.", "https://images.unsplash.com/photo-1635805737707-575885ab0820?w=600&auto=format&fit=crop&q=80", 1),
        ("La La Land", 2016, "Comedy / Drama / Musical", "2h 08m", "While navigating their careers in Los Angeles, a pianist and an actress fall in love while attempting to reconcile their aspirations for the future.", "https://images.unsplash.com/photo-1514306191717-452ec28c7814?w=600&auto=format&fit=crop&q=80", 1),
    ]
    cursor.executemany(
        """
        INSERT INTO movies (title, year, genre, runtime, synopsis, poster_url, is_active)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        movies,
    )

    cursor.executemany(
        """
        INSERT INTO products (name, category, flavor, size, price, description, emoji, is_available)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        get_kinepolics_products(),
    )

    reviews = [
        (1, "Clara_Cinephile", 5.0, "The docking scene with Zimmer's soundtrack in a lecture hall with friends gave me full-body chills! Absolute cinema masterpiece."),
        (1, "Thomas R.", 4.5, "Loved the scientific ambition and emotional father-daughter core. Tars is the real hero though."),
        (1, "Maya2004", 4.0, "A bit long in the middle act, but that black hole sequence on the big screen made it unforgettable."),
        (2, "StudioGhibliFan", 5.0, "Pure visual poetry. The train on the water scene will forever be one of the most serene moments in animation history."),
    ]
    cursor.executemany(
        """
        INSERT OR IGNORE INTO reviews (movie_id, reviewer_name, rating, review_text)
        VALUES (?, ?, ?, ?)
        """,
        reviews,
    )

    words = [
        (1, "Lucas", "Masterpiece"), (1, "Sarah", "Masterpiece"), (1, "Amir", "Masterpiece"), (1, "Elena", "Masterpiece"),
        (1, "Alex", "Emotional"), (1, "Chloe", "Emotional"), (1, "David", "Emotional"),
        (1, "Lea", "Hans Zimmer"), (1, "Marc", "Hans Zimmer"), (1, "Sophie", "Hans Zimmer"),
        (1, "Nico", "Black Hole"), (1, "Julien", "Black Hole"),
        (1, "Tom", "Relativity"),
        (1, "Paul", "Goosebumps"), (1, "Sam", "Goosebumps"),
        (1, "Lina", "Epic"), (1, "Romain", "Epic"), (1, "Zoé", "Epic"), (1, "Théo", "Epic"),
        (1, "Anna", "Cosmic"), (1, "Max", "Tears"),
    ]
    cursor.executemany(
        "INSERT INTO word_cloud (movie_id, contributor_name, word) VALUES (?, ?, ?)",
        words,
    )


def sync_kinepolics_movie_suggestions(cursor):
    cursor.execute("SELECT LOWER(title) FROM movies")
    existing_titles = {row[0] for row in cursor.fetchall()}

    for title, year, genre, runtime, synopsis, poster, screened_count in get_kinepolics_movie_suggestions():
        if title.lower() not in existing_titles:
            cursor.execute(
                """
                INSERT INTO movies (title, year, genre, runtime, synopsis, poster_url, screened_count, is_active)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (title, year, genre, runtime, synopsis, poster, screened_count),
            )
        elif screened_count > 0:
            cursor.execute(
                """
                UPDATE movies SET screened_count = ?
                WHERE LOWER(title) = ? AND (screened_count = 0 OR screened_count IS NULL)
                """,
                (screened_count, title.lower()),
            )


def seed_initial_screenings(cursor):
    cursor.execute("SELECT COUNT(*) as count FROM screenings")
    row = cursor.fetchone()
    count = row["count"] if isinstance(row, sqlite3.Row) else row[0]
    if count > 0:
        return

    historical = [
        ("Parasite", "03/10/25"),
        ("Le Cercle des poètes disparus", "10/10/25"),
        ("L'Île aux chiens", "15/10/25"),
        ("Whiplash", "20/10/25"),
        ("Hunger Games", "21/11/25"),
        ("Azur et Asmar", ""),
        ("Blade Runner", ""),
        ("Le Roi et l'Oiseau", ""),
    ]

    for title, date in historical:
        cursor.execute("SELECT id FROM movies WHERE LOWER(title) LIKE LOWER(?)", (f"%{title}%",))
        found = cursor.fetchone()
        if found:
            movie_id = found["id"] if isinstance(found, sqlite3.Row) else found[0]
            cursor.execute("INSERT INTO screenings (movie_id, screening_date) VALUES (?, ?)", (movie_id, date))


def init_db():
    """Crée les tables, applique les migrations légères et peuple les données initiales."""
    with db_transaction() as (conn, cursor):
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS movies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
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

        cursor.execute("SELECT COUNT(*) FROM movies")
        m_row = cursor.fetchone()
        m_cnt = m_row[0] if m_row else 0
        if m_cnt == 0:
            seed_data(cursor)
        else:
            cursor.execute("SELECT COUNT(*) FROM products WHERE category = 'popcorn' AND size = 'Petit'")
            p_row = cursor.fetchone()
            p_cnt = p_row[0] if p_row else 0
            if p_cnt == 0:
                update_to_kinepolics_tarifs(cursor)

        sync_kinepolics_movie_suggestions(cursor)
        seed_initial_screenings(cursor)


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
        fields.append("status = ?")
        params.append(str(updates_dict["status"]).strip())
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


if __name__ == "__main__":
    init_db()
    print("Database initialized successfully at", TURSO_DATABASE_URL or DB_PATH)