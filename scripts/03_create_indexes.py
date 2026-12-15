"""
Tahap 6: Pembuatan Indeks pada Koleksi 'tickets'.
Mencakup Compound Index, Multikey Index, dan Text Index multibahasa.
"""
import os
from dotenv import load_dotenv
from pymongo import ASCENDING, TEXT, MongoClient

load_dotenv()

client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
col = client[os.getenv("MONGO_DB", "support_tickets_db")]["tickets"]

indexes = [
    # 1. Compound index untuk filter kombinasi bahasa, prioritas, dan jenis
    (
        [
            ("classification.language", ASCENDING),
            ("classification.priority", ASCENDING),
            ("classification.type", ASCENDING),
        ],
        {"name": "idx_lang_prio_type"},
    ),
    # 2. Compound index untuk filter antrean (queue) & prioritas
    (
        [
            ("classification.queue", ASCENDING),
            ("classification.priority", ASCENDING),
        ],
        {"name": "idx_queue_prio"},
    ),
    # 3. Multikey index untuk pencarian & agregasi array tags
    (
        [("tags", ASCENDING)],
        {"name": "idx_tags_multikey"},
    ),
    # 4. Text index multibahasa (language_override dinonaktifkan agar aman untuk semua kode bahasa)
    (
        [("subject", TEXT), ("body", TEXT)],
        {
            "name": "idx_text_subject_body",
            "default_language": "none",
            "language_override": "text_search_lang_disabled",
        },
    ),
]

for keys, opts in indexes:
    name = col.create_index(keys, **opts)
    print(f"[OK] Indeks dibuat: {name}")

print("\nDaftar seluruh indeks aktif pada koleksi 'tickets':")
for idx in col.list_indexes():
    print(" ", dict(idx))
