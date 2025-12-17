from datetime import datetime, timedelta, timezone
from supabase import create_client
from data_fetcher import CoinbaseAPI
from dotenv import load_dotenv
import os
import time

# ---------------- ENV ----------------
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError("❌ SUPABASE_URL or SUPABASE_KEY missing")

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
api = CoinbaseAPI()

# ---------------- CONFIG ----------------
PRODUCTS = [
    "BTC-USD",
    "ETH-USD",
    "SOL-USD",
    "ADA-USD"
]

DAYS_TO_FETCH = 7
GRANULARITY = 900              # 15-minute candles
MAX_CANDLES = 300
CHUNK_SECONDS = GRANULARITY * MAX_CANDLES
BATCH_SIZE = 200               # safe Supabase batch size

# ---------------- INGEST FUNCTION ----------------
def ingest_product(product_id):
    print(f"\n📥 Ingesting {product_id}")

    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(days=DAYS_TO_FETCH)
    current_start = start_time

    while current_start < end_time:
        current_end = min(
            current_start + timedelta(seconds=CHUNK_SECONDS),
            end_time
        )

        print(
            f"➡ Fetching {product_id} | "
            f"{current_start.isoformat()} → {current_end.isoformat()}"
        )

        df = api.get_candles(
            product_id,
            current_start.replace(microsecond=0).isoformat(),
            current_end.replace(microsecond=0).isoformat(),
            GRANULARITY,
        )

        if df.empty:
            print("⚠ No data returned")
            current_start = current_end
            continue

        records = []
        for _, row in df.iterrows():
            records.append({
                "product_id": product_id,
                "time": row["time"].isoformat(),
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
                "volume": float(row["volume"]),
            })

        # 🔥 BATCH INSERTS
        for i in range(0, len(records), BATCH_SIZE):
            batch = records[i:i + BATCH_SIZE]

            try:
                supabase.table("coinbase_data").insert(batch).execute()
                print(f"✅ Inserted batch {i // BATCH_SIZE + 1}")
                time.sleep(0.2)
            except Exception as e:
                print("⚠ Insert failed, retrying...", e)
                time.sleep(2)
                supabase.table("coinbase_data").insert(batch).execute()

        current_start = current_end
        time.sleep(0.3)

# ---------------- RUN INGESTION ----------------
for product in PRODUCTS:
    ingest_product(product)

print("\n🎉 Coinbase data ingestion completed successfully")
