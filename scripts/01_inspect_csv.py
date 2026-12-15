"""
Tahap 2: Inspeksi Struktur CSV, Kualitas Data, Duplikasi, & Deteksi Potensi PII.
Membaca CSV_PATH dari .env atau argumen CLI.
Output juga otomatis disimpan ke logs/inspection_report.txt untuk bahan laporan.
"""
import csv
import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DEFAULT_CSV = os.getenv(
    "CSV_PATH",
    "data/raw/aa_dataset-tickets-multi-lang-5-2-50-version.csv",
)

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)\d{3,4}[\s.-]?\d{3,4}")
PLACEHOLDER_RE = re.compile(r"<[a-zA-Z0-9_]+>")


def inspect_csv(csv_path: str):
    path = Path(csv_path)
    if not path.exists():
        print(f"[ERROR] File tidak ditemukan: {path}")
        sys.exit(1)

    total_rows = 0
    null_counts = Counter()
    exact_hashes = set()
    content_hashes = set()
    exact_dupes = 0
    content_dupes = 0
    literal_newline_rows = 0
    pii_hits = {"email": 0, "phone": 0}
    placeholders = Counter()
    cat_cols = ["type", "queue", "priority", "language", "version"]
    categorical_values = {c: Counter() for c in cat_cols}
    tag_counts = Counter()

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        columns = reader.fieldnames or []
        tag_cols = [c for c in columns if c.lower().startswith("tag")]

        for row in reader:
            total_rows += 1

            for col in columns:
                val = (row.get(col) or "").strip()
                if not val or val.lower() in {"nan", "null", "none"}:
                    null_counts[col] += 1

            raw_sig = hashlib.sha256(
                json.dumps(row, sort_keys=True, ensure_ascii=False).encode("utf-8")
            ).hexdigest()
            if raw_sig in exact_hashes:
                exact_dupes += 1
            else:
                exact_hashes.add(raw_sig)

            subj = (row.get("subject") or "").strip()
            body = (row.get("body") or "").strip()
            ans = (row.get("answer") or "").strip()

            if "\\n" in body:
                literal_newline_rows += 1

            content_sig = hashlib.sha256(f"{subj}||{body}".encode("utf-8")).hexdigest()
            if content_sig in content_hashes:
                content_dupes += 1
            else:
                content_hashes.add(content_sig)

            combined = f"{subj} {body} {ans}"
            if EMAIL_RE.search(combined):
                pii_hits["email"] += 1
            if PHONE_RE.search(combined):
                pii_hits["phone"] += 1
            for ph in PLACEHOLDER_RE.findall(combined):
                placeholders[ph] += 1

            for c in cat_cols:
                if c in columns:
                    val = (row.get(c) or "").strip() or "<EMPTY>"
                    categorical_values[c][val] += 1

            for tc in tag_cols:
                t = (row.get(tc) or "").strip()
                if t and t.lower() not in {"nan", "null", "none"}:
                    tag_counts[t] += 1

    lines = [
        f"=== INSPEKSI BERKAS: {path.name} ===",
        f"Path lengkap     : {path}",
        f"Jumlah kolom     : {len(columns)}",
        f"Nama kolom       : {columns}",
        f"Total baris data : {total_rows}",
        f"Duplikat exact   : {exact_dupes}",
        f"Duplikat konten  : {content_dupes}",
        f"Baris literal \\n : {literal_newline_rows}",
        f"Pola email (PII) : {pii_hits['email']} baris",
        f"Pola telp  (PII) : {pii_hits['phone']} baris",
        f"Top placeholder  : {placeholders.most_common(10)}",
        "",
        "--- Jumlah Nilai Kosong per Kolom ---",
    ]
    for col in columns:
        cnt = null_counts[col]
        pct = (cnt / total_rows * 100) if total_rows else 0
        lines.append(f"  {col:12s}: {cnt:6d} ({pct:5.2f}%)")

    lines.append("\n--- Distribusi Kolom Kategorikal ---")
    for c, ctr in categorical_values.items():
        if ctr:
            lines.append(f"\n[{c}] ({len(ctr)} nilai unik):")
            for k, v in ctr.most_common(20):
                lines.append(f"  {k:38s}: {v}")

    lines.append(f"\n--- Top 20 Tag (Total tag unik: {len(tag_counts)}) ---")
    for t, cnt in tag_counts.most_common(20):
        lines.append(f"  {t:30s}: {cnt}")

    report = "\n".join(lines)
    print(report)

    Path("logs").mkdir(exist_ok=True)
    out_path = Path("logs/inspection_report.txt")
    out_path.write_text(report, encoding="utf-8")
    print(f"\n[OK] Laporan inspeksi tersimpan di: {out_path}")


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_CSV
    inspect_csv(target)
