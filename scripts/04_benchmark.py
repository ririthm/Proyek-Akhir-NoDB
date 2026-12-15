"""
Tahap 8: Benchmark Perbandingan 2 Desain Dokumen & Konfigurasi Indeks.
1. COLLSCAN (tanpa indeks) vs Compound Index (IXSCAN)
2. Desain Flat (tag_1..tag_8 dengan $or) vs Desain Embedded Array (tags + Multikey Index)
Output juga disimpan ke logs/benchmark_report.txt untuk tabel laporan.
"""
import os
from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
db = client[os.getenv("MONGO_DB", "support_tickets_db")]
col = db["tickets"]


def explain_query(collection, query, hint=None):
    cursor = collection.find(query)
    if hint:
        cursor = cursor.hint(hint)
    stats = cursor.explain()["executionStats"]
    stage = stats["executionStages"]["stage"]
    return {
        "stage": stage,
        "time_ms": stats["executionTimeMillis"],
        "n_returned": stats["nReturned"],
        "docs_examined": stats["totalDocsExamined"],
        "keys_examined": stats["totalKeysExamined"],
    }


def build_flat_collection():
    flat_col = db["tickets_flat"]
    flat_col.drop()
    docs = []
    for d in col.find({}, {"subject": 1, "classification": 1, "tags": 1}):
        c = d.get("classification") or {}
        flat_doc = {
            "subject": d.get("subject"),
            "type": c.get("type"),
            "queue": c.get("queue"),
            "priority": c.get("priority"),
            "language": c.get("language"),
            "version": c.get("version"),
        }
        tags = d.get("tags") or []
        for i in range(8):
            flat_doc[f"tag_{i+1}"] = tags[i] if i < len(tags) else None
        docs.append(flat_doc)
        if len(docs) >= 2000:
            flat_col.insert_many(docs)
            docs.clear()
    if docs:
        flat_col.insert_many(docs)
    return flat_col


def main():
    sample = col.find_one({"tags.0": {"$exists": True}})
    if not sample:
        print("[ERROR] Koleksi 'tickets' kosong. Jalankan 02_import_tickets.py terlebih dahulu.")
        return

    c = sample["classification"]
    sample_tag = sample["tags"][0]
    sample_lang = c["language"]
    sample_prio = c["priority"]
    sample_type = c["type"]

    # Eksperimen 1: Filter multi-atribut
    q1 = {
        "classification.language": sample_lang,
        "classification.priority": sample_prio,
        "classification.type": sample_type,
    }
    r1_no_idx = explain_query(col, q1, hint=[("$natural", 1)])
    r1_with_idx = explain_query(col, q1, hint="idx_lang_prio_type")

    # Eksperimen 2: Pencarian tag (Flat tag_1..tag_8 vs Embedded Array tags)
    flat_col = build_flat_collection()
    q2_flat = {"$or": [{f"tag_{i}": sample_tag} for i in range(1, 9)]}
    q2_array = {"tags": sample_tag}

    r2_flat = explain_query(flat_col, q2_flat)
    r2_array_no_idx = explain_query(col, q2_array, hint=[("$natural", 1)])
    r2_array_idx = explain_query(col, q2_array, hint="idx_tags_multikey")

    results = [
        ("Q1 Multi-filter (Tanpa Indeks / COLLSCAN)", r1_no_idx),
        ("Q1 Multi-filter (Compound Index)", r1_with_idx),
        ("Q2 Cari Tag - Desain Flat ($or 8 kolom)", r2_flat),
        ("Q2 Cari Tag - Array tags (Tanpa Indeks)", r2_array_no_idx),
        ("Q2 Cari Tag - Array tags (Multikey Index)", r2_array_idx),
    ]

    lines = [
        f"Parameter uji: language={sample_lang}, priority={sample_prio}, type={sample_type}, tag={sample_tag}",
        "",
        f"{'Skenario':45s} | {'Stage':10s} | {'Time(ms)':8s} | {'Returned':8s} | {'DocsExam':8s} | {'KeysExam':8s}",
        "-" * 102,
    ]
    for label, r in results:
        lines.append(
            f"{label:45s} | {r['stage']:10s} | {r['time_ms']:8d} | {r['n_returned']:8d} | {r['docs_examined']:8d} | {r['keys_examined']:8d}"
        )

    report = "\n".join(lines)
    print(report)

    Path("logs").mkdir(exist_ok=True)
    out_path = Path("logs/benchmark_report.txt")
    out_path.write_text(report, encoding="utf-8")
    print(f"\n[OK] Hasil benchmark tersimpan di: {out_path}")


if __name__ == "__main__":
    main()
