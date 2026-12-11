"""Reset the database with sample data.  Run:  python backend/init_db.py"""
from config import DB_PATH
import db

if __name__ == "__main__":
    db.create_fresh(DB_PATH)
    print(f"Database created: {DB_PATH}")
