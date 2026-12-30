
import csv
import sqlite3
from pathlib import Path

# Project paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_DIR = BASE_DIR / "database"

DB_DIR.mkdir(exist_ok=True)
DB_PATH = DB_DIR / "customer_loyalty.db"

# Table name -> Primary key
TABLES = {
    "customer_profiles": "customer_id",
    "campaigns": "campaign_id",
    "billing": "invoice_id",
    "communications": "communication_id",
}

INTEGER_COLS = {
    "tenure_months",
    "loyalty_points",
    "events_last_30d",
    "events_previous_30d",
    "days_since_last_activity",
    "marketing_email_consent",
    "transactional_email_allowed",
    "do_not_contact",
    "min_tenure_months",
    "min_loyalty_points",
    "min_activity_30d",
    "max_days_since_last_activity",
    "max_redemptions_per_customer",
    "reminder_stage",
}

REAL_COLS = {
    "monthly_fee_inr",
    "ontime_payment_rate",
    "amount_due_inr",
    "amount_paid_inr",
    "discount_value",
    "confidence_score",
}

# Connect to SQLite
with sqlite3.connect(DB_PATH) as connection:

    connection.execute("PRAGMA foreign_keys = ON")

    for table_name, primary_key in TABLES.items():

        csv_file = DATA_DIR / f"{table_name}.csv"

        with csv_file.open(
            "r", encoding="utf-8-sig", newline=""
        ) as file:

            reader = csv.DictReader(file)
            columns = reader.fieldnames

            if not columns or primary_key not in columns:
                raise ValueError(f"Invalid CSV: {csv_file}")

            definitions = []

            for col in columns:
                if col in INTEGER_COLS:
                    data_type = "INTEGER"
                elif col in REAL_COLS:
                    data_type = "REAL"
                else:
                    data_type = "TEXT"

                definition = f'"{col}" {data_type}'

                if col == primary_key:
                    definition += " PRIMARY KEY"

                definitions.append(definition)

            # Define relationships
            if table_name in ("billing", "communications"):
                definitions.append(
                    "FOREIGN KEY (customer_id) "
                    "REFERENCES customer_profiles(customer_id)"
                )

            if table_name == "communications":
                definitions.append(
                    "FOREIGN KEY (campaign_id) "
                    "REFERENCES campaigns(campaign_id)"
                )

            # Create table
            sql = (
                f'CREATE TABLE IF NOT EXISTS "{table_name}" '
                f'({", ".join(definitions)})'
            )

            connection.execute(sql)

            # Import CSV records
            placeholders = ", ".join(["?"] * len(columns))
            column_names = ", ".join(
                f'"{col}"' for col in columns
            )

            rows = [
                tuple(
                    row[col] if row[col] != "" else None
                    for col in columns
                )
                for row in reader
            ]

            connection.executemany(
                f'INSERT OR IGNORE INTO "{table_name}" '
                f'({column_names}) VALUES ({placeholders})',
                rows
            )

        # Verify row count
        count = connection.execute(
            f'SELECT COUNT(*) FROM "{table_name}"'
        ).fetchone()[0]

        print(f"{table_name}: {count:,} records")

print("\nSQLite database created successfully!")
print("Database location:", DB_PATH)


