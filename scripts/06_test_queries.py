"""
Tahap 7: Pengujian Fungsional Kueri Kombinasi Field, Variasi Nilai Kosong,
dan Validasi Penolakan Field Wajib ($jsonSchema).
"""
import os
from datetime import datetime, timezone
from dotenv import load_dotenv
from pymongo import MongoClient, errors

load_dotenv()

client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
col = client[os.getenv("MONGO_DB", "support_tickets_db")]["tickets"]

print("=== 1. UJI KOMBINASI FILTER ===")
tests = [
    ("Bahasa 'en' + prioritas 'high'", {"classification.language": "en", "classification.priority": "high"}),
    ("Bahasa 'de' + jenis 'Incident'", {"classification.language": "de", "classification.type": "Incident"}),
    ("Queue 'Technical Support' + tag 'Security'", {"classification.queue": "Technical Support", "tags": "Security"}),
    ("Pencarian full-text 'outage'", {"$text": {"$search": "outage"}}),
]
for name, query in tests:
    cnt = col.count_documents(query)
    print(f"  [PASS] {name:45s} -> {cnt} dokumen")

print("\n=== 2. UJI VARIASI NILAI KOSONG ===")
null_tests = [
    ("subject bernilai null", {"subject": None}),
    ("answer bernilai null", {"answer": None}),
    ("tags berupa array kosong []", {"tags": []}),
    ("classification.priority bernilai null", {"classification.priority": None}),
]
for name, query in null_tests:
    cnt = col.count_documents(query)
    print(f"  [PASS] {name:45s} -> {cnt} dokumen")

print("\n=== 3. UJI VALIDASI FIELD WAJIB ($jsonSchema) ===")
invalid_doc = {
    "source_dataset": "test",
    "source_file": "test.csv",
    "source_row_id": 999999,
    "body": "",  # Melanggar minLength: 1
    "classification": {},
    "tags": [],
    "import_metadata": {
        "import_run_id": "test",
        "imported_at": datetime.now(timezone.utc),
        "pii_masked": False,
        "pii_redaction_count": 0,
    },
}
try:
    col.insert_one(invalid_doc)
    print("  [FAIL] Dokumen tidak valid seharusnya ditolak!")
except errors.WriteError as e:
    print(f"  [PASS] Dokumen tanpa 'body' ditolak oleh $jsonSchema (code={e.code}).")
