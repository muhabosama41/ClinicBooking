import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "clinic.db"


def migrate():

    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")

    try:
        con.execute("BEGIN")

        # =================================
        # 1. DOCTORS TABLE
        # =================================

        doctor_columns = {
            row[1]
            for row in con.execute("PRAGMA table_info(doctors)")
        }

        new_doctor_columns = {
            "phone": "TEXT",
            "experience": "INTEGER NOT NULL DEFAULT 0",
            "fee": "REAL NOT NULL DEFAULT 0",
            "education": "TEXT"
        }

        for column, definition in new_doctor_columns.items():

            if column not in doctor_columns:

                con.execute(
                    f"ALTER TABLE doctors ADD COLUMN {column} {definition}"
                )

                print(f"Added doctors.{column}")

            else:
                print(f"doctors.{column} already exists")

        # =================================
        # 2. APPOINTMENTS TABLE
        # =================================

        appointment_columns = {
            row[1]
            for row in con.execute(
                "PRAGMA table_info(appointments)"
            )
        }

        # Add medical information columns
        for column in ["diagnosis", "prescription", "notes"]:

            if column not in appointment_columns:

                con.execute(
                    f"ALTER TABLE appointments ADD COLUMN {column} TEXT"
                )

                print(f"Added appointments.{column}")

        # Check if completed status is supported
        table_sql = con.execute("""
            SELECT sql
            FROM sqlite_master
            WHERE type='table'
            AND name='appointments'
        """).fetchone()[0]

        if "'completed'" not in table_sql:

            print("Updating appointment status constraint...")

            # Preserve all existing appointments
            con.execute("""
                CREATE TABLE appointments_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,

                    patient_id INTEGER NOT NULL
                        REFERENCES users(id) ON DELETE CASCADE,

                    doctor_id INTEGER NOT NULL
                        REFERENCES doctors(id) ON DELETE CASCADE,

                    date TEXT NOT NULL,
                    time TEXT NOT NULL,

                    status TEXT NOT NULL DEFAULT 'pending'
                        CHECK(status IN (
                            'pending',
                            'accepted',
                            'confirmed',
                            'rejected',
                            'cancelled',
                            'completed'
                        )),

                    service_id INTEGER
                        REFERENCES services(id),

                    diagnosis TEXT,
                    prescription TEXT,
                    notes TEXT
                )
            """)

            con.execute("""
                INSERT INTO appointments_new (
                    id,
                    patient_id,
                    doctor_id,
                    date,
                    time,
                    status,
                    service_id,
                    diagnosis,
                    prescription,
                    notes
                )
                SELECT
                    id,
                    patient_id,
                    doctor_id,
                    date,
                    time,
                    status,
                    service_id,
                    diagnosis,
                    prescription,
                    notes
                FROM appointments
            """)

            con.execute("DROP TABLE appointments")

            con.execute("""
                ALTER TABLE appointments_new
                RENAME TO appointments
            """)

            print("Appointments table rebuilt successfully.")

        # =================================
        # 3. RESTORE UNIQUE INDEX
        # =================================

        con.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS uq_slot
            ON appointments(doctor_id, date, time)
            WHERE status IN (
                'pending',
                'accepted',
                'confirmed'
            )
        """)

        # =================================
        # 4. VERIFY FOREIGN KEYS
        # =================================

        violations = con.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if violations:
            raise Exception(
                f"Foreign key violations: {violations}"
            )

        con.commit()

        print("\n================================")
        print("MIGRATION COMPLETED SUCCESSFULLY")
        print("================================")

    except Exception as e:

        con.rollback()

        print("\nMIGRATION FAILED!")
        print(e)

        raise

    finally:
        con.close()


if __name__ == "__main__":
    migrate()