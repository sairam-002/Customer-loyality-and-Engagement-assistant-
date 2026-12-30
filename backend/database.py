import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "database" / "customer_loyalty.db"

def get_db_connection():
    if not DB_PATH.is_file():
        raise FileNotFoundError(
            "SQLite database not found. "
            "Run python backend/db_setup.py first."
        )

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row

    return connection
