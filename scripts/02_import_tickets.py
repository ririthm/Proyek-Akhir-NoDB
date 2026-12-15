"""
Tahap 4 & 5: Validasi Skema ($jsonSchema), Penyamaran PII, & Impor CSV ke MongoDB.
Mempertahankan seluruh 16 kolom asli CSV:
  subject, body, answer, type, queue, priority, language, version, tag_1..tag_8
dengan transformasi struktural (tanpa merekayasa nilai baru):
  - classification: {type, queue, priority, language, version}
  - tags: array gabungan tag_1..tag_8 yang tidak kosong & unik per dokumen
  - source_dataset, source_file, source_row_id, import_metadata
"""
import csv
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient, errors

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "support_tickets_db")
DEFAULT_CSV = os.getenv(
    "CSV_PATH",
    "data/raw/aa_dataset-tickets-multi-lang-5-2-50-version.csv",
)
DATASET_ID = "tobiasbueck/multilingual-customer-support-tickets:v10"

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)\d{3,4}[\s.-]?\d{3,4}")

TICKET_SCHEMA = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "source_dataset",
            "source_file",
            "source_row_id",
            "body",
            "classification",
            "tags",
            "import_metadata",
        ],
        "properties": {
            "source_dataset": {"bsonType": "string", "minLength": 1},
            "source_file": {"bsonType": "string", "minLength": 1},
            "source_row_id": {"bsonType": "int", "minimum": 1},
            "content_hash": {"bsonType": "string"},
            "is_duplicate_content": {"bsonType": "bool"},
            "subject": {"bsonType": ["string", "null"]},
            "body": {"bsonType": "string", "minLength": 1},
            "answer": {"bsonType": ["string", "null"]},
            "classification": {
                "bsonType": "object",
                "properties": {
                    "type": {"bsonType": ["string", "null"]},
                    "queue": {"bsonType": ["string", "null"]},
                    "priority": {"bsonType": ["string", "null"]},
                    "language": {"bsonType": ["string", "null"]},
                    "version": {"bsonType": ["int", "string", "null"]},
                },
            },
            "tags": {
                "bsonType": "array",
                "items": {"bsonType": "string"},
            },
            "import_metadata": {
                "bsonType": "object",
                "required": ["import_run_id", "imported_at", "pii_masked"],
                "properties": {
                    "import_run_id": {"bsonType": "string"},
                    "imported_at": {"bsonType": "date"},
                    "pii_masked": {"bsonType": "bool"},
                    "pii_redaction_count": {"bsonType": "int", "minimum": 0},
                },
            },
        },
    }
}


def clean_str(val):
    if val is None:
        return None
    s = val.strip()
    if not s or s.lower() in {"nan", "null", "none"}:
        return None
    return s


def parse_version(val):
    s = clean_str(val)
    if s is None:
        return None
    try:
        return int(s)
    except ValueError:
        return s


def mask_pii(text):
    if text is None:
        return None, 0
    count = 0
    text, c1 = EMAIL_RE.subn("[REDACTED_EMAIL]", text)
    count += c1
    text, c2 = PHONE_RE.subn("[REDACTED_PHONE]", text)
    count += c2
    return text, count


def setup_collection(db):
    if "tickets" not in db.list_collection_names():
        db.create_collection(
            "tickets",
            validator=TICKET_SCHEMA,
            validationLevel="strict",
            validationAction="error",
        )
    else:
        db.command({
            "collMod": "tickets",
            "validator": TICKET_SCHEMA,
            "validationLevel": "strict",
            "validationAction": "error",
        })

    db["tickets"].create_index(
        [("source_dataset", 1), ("source_file", 1), ("source_row_id", 1)],
        unique=True,
        name="uniq_source_row",
    )


def import_csv(csv_path: str, batch_size: int = 1000):
    path = Path(csv_path)
    if not path.exists():
        print(f"[ERROR] File tidak ditemukan: {path}")
        sys.exit(1)

    Path("logs").mkdir(exist_ok=True)
    error_log_path = Path("logs/import_errors.jsonl")

    client = MongoClient(MONGO_URI)
    db = client[MONGO_DB]
    setup_collection(db)
    col = db["tickets"]

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    started_at = datetime.now(timezone.utc)

    total_rows = 0
    inserted_count = 0
    duplicate_row_count = 0
    duplicate_content_count = 0
    failed_count = 0
    pii_masked_docs = 0

    seen_content_hashes = set()
    batch = []

    def flush_batch(err_file):
        nonlocal inserted_count, duplicate_row_count, failed_count
        if not batch:
            return
        try:
            res = col.insert_many(batch, ordered=False)
            inserted_count += len(res.inserted_ids)
        except errors.BulkWriteError as bwe:
            inserted_count += bwe.details.get("nInserted", 0)
            for err in bwe.details.get("writeErrors", []):
                if err.get("code") == 11000:
                    duplicate_row_count += 1
                else:
                    failed_count += 1
                    err_file.write(
                        json.dumps(
                            {
                                "row_id": batch[err["index"]].get("source_row_id"),
                                "code": err.get("code"),
                                "errmsg": err.get("errmsg"),
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
        batch.clear()

    with path.open("r", encoding="utf-8-sig", newline="") as f, error_log_path.open(
        "w", encoding="utf-8"
    ) as err_file:
        reader = csv.DictReader(f)
        tag_cols = [c for c in (reader.fieldnames or []) if c.lower().startswith("tag")]

        for idx, row in enumerate(reader, start=1):
            total_rows += 1

            raw_subject = clean_str(row.get("subject"))
            raw_body = clean_str(row.get("body"))
            raw_answer = clean_str(row.get("answer"))

            if not raw_body:
                failed_count += 1
                err_file.write(
                    json.dumps(
                        {"row_id": idx, "reason": "Field wajib 'body' kosong"},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                continue

            # Normalisasi literal '\n' menjadi newline standar agar mudah dibaca
            norm_body = raw_body.replace("\\n", "\n")
            norm_answer = raw_answer.replace("\\n", "\n") if raw_answer else None

            subject, c1 = mask_pii(raw_subject)
            body, c2 = mask_pii(norm_body)
            answer, c3 = mask_pii(norm_answer)
            redactions = c1 + c2 + c3
            if redactions > 0:
                pii_masked_docs += 1

            content_hash = hashlib.sha256(
                f"{subject or ''}||{body}".encode("utf-8")
            ).hexdigest()
            is_content_dup = content_hash in seen_content_hashes
            if is_content_dup:
                duplicate_content_count += 1
            else:
                seen_content_hashes.add(content_hash)

            tags = []
            for tc in tag_cols:
                t = clean_str(row.get(tc))
                if t and t not in tags:
                    tags.append(t)

            doc = {
                "source_dataset": DATASET_ID,
                "source_file": path.name,
                "source_row_id": idx,
                "content_hash": content_hash,
                "is_duplicate_content": is_content_dup,
                "subject": subject,
                "body": body,
                "answer": answer,
                "classification": {
                    "type": clean_str(row.get("type")),
                    "queue": clean_str(row.get("queue")),
                    "priority": clean_str(row.get("priority")),
                    "language": clean_str(row.get("language")),
                    "version": parse_version(row.get("version")),
                },
                "tags": tags,
                "import_metadata": {
                    "import_run_id": run_id,
                    "imported_at": datetime.now(timezone.utc),
                    "pii_masked": redactions > 0,
                    "pii_redaction_count": redactions,
                },
            }
            batch.append(doc)
            if len(batch) >= batch_size:
                flush_batch(err_file)

        flush_batch(err_file)

    summary = {
        "import_run_id": run_id,
        "source_dataset": DATASET_ID,
        "source_file": path.name,
        "started_at": started_at,
        "finished_at": datetime.now(timezone.utc),
        "total_source_rows": total_rows,
        "inserted_count": inserted_count,
        "duplicate_row_count": duplicate_row_count,
        "duplicate_content_count": duplicate_content_count,
        "failed_count": failed_count,
        "pii_masked_docs": pii_masked_docs,
    }
    db["import_runs"].insert_one(summary)

    print("=== RINGKASAN IMPOR ===")
    for k, v in summary.items():
        if k != "_id":
            print(f"  {k:25s}: {v}")
    print(f"Log error disimpan di: {error_log_path}")


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_CSV
    import_csv(target)
