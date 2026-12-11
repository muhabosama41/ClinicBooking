import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "clinic.db"

def migrate():
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")

    try:
        con.execute("BEGIN")

        con.execute("""
            CREATE TABLE IF NOT EXISTS services (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                description TEXT,
                specialty_id INTEGER NOT NULL,
                duration_minutes INTEGER NOT NULL DEFAULT 30,
                price REAL NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,

                FOREIGN KEY (specialty_id)
                REFERENCES specialties(id),

                CHECK (duration_minutes > 0),
                CHECK (price >= 0),
                CHECK (is_active IN (0, 1))
            )
        """)

        con.commit()

        print("Migration completed successfully!")
        print("Services table created.")

        columns = con.execute(
            "PRAGMA table_info(services)"
        ).fetchall()

        print("\nServices Table Columns:")

        for column in columns:
            print(column[1])

    except Exception:
        con.rollback()
        raise

    finally:
        con.close()


if __name__ == "__main__":
    migrate()