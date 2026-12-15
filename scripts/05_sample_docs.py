"""
Ekstrak minimal 5 contoh dokumen nyata dari MongoDB (PII sudah tersamarkan)
untuk dilampirkan pada Laporan Akhir.
"""
import json
import os
from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
col = client[os.getenv("MONGO_DB", "support_tickets_db")]["tickets"]

samples = []
# Ambil 5 dokumen pertama yang mewakili variasi bahasa & antrean
for doc in col.find().sort("source_row_id", 1).limit(5):
    doc["_id"] = str(doc["_id"])
    doc["import_metadata"]["imported_at"] = doc["import_metadata"]["imported_at"].isoformat()
    samples.append(doc)

Path("logs").mkdir(exist_ok=True)
out_path = Path("logs/sample_5_docs.json")
out_path.write_text(json.dumps(samples, indent=2, ensure_ascii=False), encoding="utf-8")

print(f"[OK] {len(samples)} contoh dokumen nyata tersimpan di: {out_path}")
print(json.dumps(samples[:2], indent=2, ensure_ascii=False))
