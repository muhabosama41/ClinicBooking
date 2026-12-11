import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "clinic.db"


def migrate():

    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")

    try:
        con.execute("BEGIN")

        columns = [
            row[1]
            for row in con.execute(
                "PRAGMA table_info(appointments)"
            )
        ]

        if "service_id" not in columns:

            con.execute("""
                ALTER TABLE appointments
                ADD COLUMN service_id INTEGER
                REFERENCES services(id)
            """)

            print("service_id column added successfully.")

        else:
            print("service_id column already exists.")

        con.commit()

        print("\nMigration completed successfully!")

        print("\nAppointments columns:")

        for row in con.execute(
            "PRAGMA table_info(appointments)"
        ):
            print(row[1])

    except Exception as e:
        con.rollback()
        print("Migration failed:", e)
        raise

    finally:
        con.close()


if __name__ == "__main__":
    migrate()