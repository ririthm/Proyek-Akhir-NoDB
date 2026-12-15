# Laporan Proyek Akhir — Sistem Pengelolaan Layanan dan Tiket Bantuan Berbasis Document Database (MongoDB)

> **Petunjuk Pengisian:** Setelah menjalankan skrip `01_inspect_csv.py` s.d. `06_test_queries.py`, salin angka dan sampel nyata dari folder `logs/` ke bagian bertanda `[ISI DARI logs/...]`.

---

## 1. Ringkasan Studi Kasus & Identitas Kelompok

- **Mata Kuliah:** Database Non Relational (Semester 7)
- **Anggota Kelompok:** [Isi Nama & NIM]
- **Teknologi:** MongoDB, Python 3, PyMongo, FastAPI

Sistem ini merupakan prototipe pengelolaan tiket bantuan pelanggan multibahasa berbasis *document database* (MongoDB) menggunakan seluruh baris dari dataset publik tanpa pembuatan data sintetis.

---

## 2. Sumber Dataset, Lisensi, Atribusi, & Langkah Pengunduhan

- **Judul Dataset:** Customer IT Support — Multilingual Customer Support Tickets
- **Pembuat:** Tobias Bueck (`tobiasbueck`)
- **URL Sumber Utama (Kaggle):** https://www.kaggle.com/datasets/tobiasbueck/multilingual-customer-support-tickets
- **Versi:** Versi 10 (https://www.kaggle.com/datasets/tobiasbueck/multilingual-customer-support-tickets/versions/10)
- **Berkas CSV yang Digunakan:** `aa_dataset-tickets-multi-lang-5-2-50-version.csv`
- **Tanggal Akses:** 11 Desember 2026
- **Lisensi:** CC BY 4.0 (diverifikasi pada halaman Kaggle versi 10; catatan: mirror Hugging Face menampilkan CC BY-NC 4.0).

### Langkah Pengunduhan
1. Masuk ke halaman Kaggle versi 10 pada tautan di atas.
2. Unduh arsip dataset dan ekstrak `aa_dataset-tickets-multi-lang-5-2-50-version.csv`.
3. Arahkan `CSV_PATH` pada file `.env` ke lokasi berkas CSV (file CSV mentah dimasukkan ke `.gitignore` agar tidak terunggah ke repositori publik).

---

## 3. Kualitas Data, Privasi (PII), & Keterbatasan Dataset

### 3.1 Struktur & Kualitas Data Sumber
*(Salin hasil dari `logs/inspection_report.txt`)*

- **Jumlah Kolom:** 16 kolom (`subject`, `body`, `answer`, `type`, `queue`, `priority`, `language`, `version`, `tag_1` s.d. `tag_8`).
- **Total Baris Sumber:** `[ISI DARI logs/inspection_report.txt]`
- **Duplikat Exact Row:** `[ISI]`
- **Duplikat Konten (`subject + body`):** `[ISI]`
- **Penanganan Encoding & Newline:** Berkas dibaca dengan `utf-8-sig`; literal `\n` pada `body` dan `answer` dinormalisasi menjadi baris baru (`\n`).

| Kolom | Jumlah Kosong | Persentase (%) | Penanganan |
|---|---:|---:|---|
| `subject` | `[ISI]` | `[ISI]` | Disimpan sebagai `null` |
| `body` | `[ISI]` | `[ISI]` | Wajib diisi (`$jsonSchema`); baris kosong dicatat ke `logs/import_errors.jsonl` |
| `answer` | `[ISI]` | `[ISI]` | Disimpan sebagai `null` jika tidak tersedia |
| `type` / `queue` / `priority` / `language` / `version` | `[ISI]` | `[ISI]` | Disimpan dalam subdokumen `classification` |
| `tag_1` .. `tag_8` | `[ISI]` | `[ISI]` | Digabung ke array `tags`, nilai kosong & duplikat dibuang |

### 3.2 Privasi (PII)
- Sebagian baris dataset telah menggunakan placeholder seperti `<name>` dan `<tel_num>`.
- Skrip impor (`02_import_tickets.py`) tetap menerapkan penyamaran regex untuk alamat email (`[REDACTED_EMAIL]`) dan nomor telepon (`[REDACTED_PHONE]`), lalu mencatat flag `import_metadata.pii_masked` dan `pii_redaction_count`.
- Jumlah dokumen tersamarkan PII: `[ISI DARI RINGKASAN IMPOR]`.

### 3.3 Keterbatasan Dataset
Dataset **tidak** menyediakan kolom alur status (`open → assigned → in_progress → resolved → closed`), identitas pelanggan (`customer_id`), riwayat komentar berulang, lampiran, maupun *timestamp* pembuatan/penyelesaian tiket. Oleh karena itu, sistem tidak mengarang field tersebut dan seluruh fitur dibangun murni berdasarkan 16 kolom aktual.

---

## 4. Model Dokumen, Keputusan Embedded vs Reference, Indeks, & Validasi

### 4.1 Diagram Model Dokumen

```mermaid
classDiagram
    class Ticket {
        +ObjectId _id
        +string source_dataset
        +string source_file
        +int source_row_id
        +string content_hash
        +bool is_duplicate_content
        +string? subject
        +string body
        +string? answer
        +Classification classification
        +string[] tags
        +ImportMetadata import_metadata
    }

    class Classification {
        +string? type
        +string? queue
        +string? priority
        +string? language
        +int? version
    }

    class ImportMetadata {
        +string import_run_id
        +datetime imported_at
        +bool pii_masked
        +int pii_redaction_count
    }

    class ImportRun {
        +ObjectId _id
        +string import_run_id
        +string source_file
        +datetime started_at
        +int total_source_rows
        +int inserted_count
        +int duplicate_row_count
        +int failed_count
    }

    Ticket *-- Classification : embedded
    Ticket *-- ImportMetadata : embedded
    Ticket ..> ImportRun : reference (import_run_id)
```

### 4.2 Minimal 5 Contoh Dokumen Nyata (PII Tersamarkan)
*(Salin isi `logs/sample_5_docs.json` ke blok JSON di bawah ini)*

```json
[
  "ISI DARI logs/sample_5_docs.json"
]
```

### 4.3 Keputusan Embedded vs Reference

| Komponen | Keputusan | Manfaat | Konsekuensi / Trade-off |
|---|---|---|---|
| `classification` | **Embedded** | Rasio 1:1 dan selalu dibaca bersama tiket; menghindari `$lookup`. | Pembaruan nama kategori secara massal memerlukan `updateMany`. |
| `tags` (`tag_1..tag_8`) | **Embedded Array** | Maksimal 8 elemen per dokumen; mendukung *Multikey Index* dan `$unwind`. | Tidak menyimpan atribut tambahan per tag. |
| `import_metadata` | **Embedded** | Menyimpan *provenance* & status masking PII secara atomik di tiap dokumen. | Menambah sedikit ukuran dokumen (~150 byte). |
| `import_runs` | **Reference** (`import_run_id`) | Statistik batch impor tidak terduplikasi pada puluhan ribu tiket. | Perlu kueri terpisah jika ingin melihat detail batch impor. |

### 4.4 Validasi Skema (`$jsonSchema`)
Koleksi `tickets` menerapkan validator `validationLevel: "strict"` dan `validationAction: "error"` untuk mewajibkan `source_dataset`, `source_file`, `source_row_id` (int ≥ 1), `body` (string non-kosong), `classification`, `tags` (array of string), dan `import_metadata`.

### 4.5 Daftar Indeks & Alasan Pemilihan

| Nama Indeks | Field | Tipe | Alasan Pemilihan |
|---|---|---|---|
| `uniq_source_row` | `(source_dataset, source_file, source_row_id)` | Unique Compound | Menjamin identitas sumber stabil & mencegah duplikasi saat impor ulang. |
| `idx_lang_prio_type` | `(classification.language, classification.priority, classification.type)` | Compound | Mempercepat kueri filter kombinasi bahasa, prioritas, dan jenis tiket. |
| `idx_queue_prio` | `(classification.queue, classification.priority)` | Compound | Mempercepat filter beban antrean berdasarkan prioritas. |
| `idx_tags_multikey` | `(tags)` | Multikey | Mempercepat pencarian tiket berdasarkan tag tertentu di dalam array. |
| `idx_text_subject_body` | `(subject: text, body: text)` | Text (`default_language: "none"`) | Mendukung pencarian kata kunci multibahasa tanpa konflik kode bahasa pada field `language`. |

---

## 5. Statistik Proses Impor

*(Salin dari output `python scripts/02_import_tickets.py`)*

- **Total baris sumber:** `[ISI]`
- **Berhasil diimpor (`inserted_count`):** `[ISI]`
- **Duplikat baris (`duplicate_row_count`):** `[ISI]`
- **Duplikat konten (`duplicate_content_count`):** `[ISI]`
- **Gagal validasi (`failed_count`):** `[ISI]` (rincian pada `logs/import_errors.jsonl`)
- **Dokumen tersamarkan PII (`pii_masked_docs`):** `[ISI]`

---

## 6. Daftar Endpoint Aplikasi

| Metode | Endpoint | Deskripsi |
|---|---|---|
| `GET` | `/tickets` | Filter multi-atribut (`type`, `queue`, `priority`, `language`, `version`, `tag`, `q`, `has_answer`, `missing_subject`) + paginasi |
| `GET` | `/tickets/{ticket_id}` | Menampilkan detail tiket beserta isi dan jawaban/solusi |
| `POST` | `/tickets` | Menambah tiket baru dengan validasi Pydantic + `$jsonSchema` |
| `PATCH` | `/tickets/{ticket_id}` | Memperbarui field tiket (misalnya menambah/mengubah jawaban atau tag) |
| `DELETE` | `/tickets/{ticket_id}` | Menghapus tiket berdasarkan ID |
| `GET` | `/tickets/export` | Ekspor hasil filter ke format CSV atau JSON |
| `GET` | `/analytics/by-type-priority` | Agregasi 1: Jumlah tiket per `type` dan `priority` |
| `GET` | `/analytics/by-language` | Agregasi 2: Distribusi `language` & persentase ketersediaan `answer` |
| `GET` | `/analytics/top-tags` | Agregasi 3: Top N distribusi `tags` menggunakan `$unwind` |
| `GET` | `/analytics/by-queue-priority` | Agregasi 4: Beban antrean (`queue`) menurut tingkat `priority` |
| `GET` | `/analytics/missing-fields` | Agregasi 5: Audit jumlah nilai kosong & dokumen tersamarkan PII |
| `GET` | `/import-runs` | Melihat riwayat & statistik impor |

---

## 7. Hasil Pengujian & Perbandingan Desain/Indeks

### 7.1 Hasil Pengujian Fungsional & Nilai Kosong
*(Salin hasil `python scripts/06_test_queries.py`)*

### 7.2 Tabel Pengukuran Kueri (Perbandingan 2 Desain Dokumen & Konfigurasi Indeks)
*(Salin hasil `logs/benchmark_report.txt`)*

| Skenario Pengujian | Stage | Waktu (ms) | Docs Returned | Docs Examined | Keys Examined |
|---|---|---:|---:|---:|---:|
| Q1 Multi-filter — Tanpa Indeks (`COLLSCAN`) | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` |
| Q1 Multi-filter — Compound Index (`IXSCAN`) | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` |
| Q2 Cari Tag — Desain Flat (`tag_1..tag_8`, `$or`) | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` |
| Q2 Cari Tag — Array `tags` (Tanpa Indeks) | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` |
| Q2 Cari Tag — Array `tags` (Multikey Index) | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` | `[ISI]` |

**Analisis Singkat:** `[Jelaskan penurunan waktu eksekusi dan jumlah dokumen yang dipindai antara COLLSCAN vs IXSCAN serta keunggulan array tags + multikey index dibanding 8 kolom flat.]`
