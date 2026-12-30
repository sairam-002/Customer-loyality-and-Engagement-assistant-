
from pathlib import Path
import pandas as pd

# Locate dataset directory
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

# Our four database tables
TABLES = {
    "customer_profiles": "customer_id",
    "billing": "invoice_id",
    "campaigns": "campaign_id",
    "communications": "communication_id",
}

data = {}

for table_name, primary_key in TABLES.items():
    file_path = DATA_DIR / f"{table_name}.csv"

    # Check that the CSV exists
    if not file_path.exists():
        raise FileNotFoundError(f"Missing: {file_path}")

    # Read the table
    df = pd.read_csv(file_path, dtype=str)

    # Validate primary key
    assert primary_key in df.columns
    assert df[primary_key].is_unique
    assert df[primary_key].notna().all()

    data[table_name] = df

    print(f"{table_name}: {len(df)} records")

# Verify relationships between tables
customer_ids = set(
    data["customer_profiles"]["customer_id"]
)

for table_name in ["billing", "communications"]:
    linked_ids = set(data[table_name]["customer_id"])

    assert linked_ids.issubset(customer_ids), (
        f"Invalid customer reference in {table_name}"
    )

print("\nAll four datasets validated successfully!")

# Show one sample customer
print("\nSample customer:")
customer = data["customer_profiles"].iloc[0]

print("ID:", customer["customer_id"])
print("Name:", customer["display_name"])
print("Plan:", customer["plan_tier"])
print("Loyalty points:", customer["loyalty_points"])
