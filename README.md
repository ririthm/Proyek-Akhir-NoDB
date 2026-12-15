# Sistem Pengelolaan Layanan dan Tiket Bantuan Berbasis Document Database (MongoDB)

Prototipe sistem pengelolaan tiket bantuan multibahasa berbasis **MongoDB** dan **FastAPI (Python)** menggunakan dataset publik *Customer IT Support — Multilingual Customer Support Tickets* tanpa data sintetis.

## 1. Sumber Dataset, Atribusi, & Lisensi

- **Judul Dataset:** Customer IT Support — Multilingual Customer Support Tickets
- **Pembuat (Author):** Tobias Bueck (`tobiasbueck`)
- **URL Sumber Utama (Kaggle):** https://www.kaggle.com/datasets/tobiasbueck/multilingual-customer-support-tickets
- **Versi yang Digunakan:** Versi 10 (https://www.kaggle.com/datasets/tobiasbueck/multilingual-customer-support-tickets/versions/10)
- **Berkas CSV Utama:** `aa_dataset-tickets-multi-lang-5-2-50-version.csv` (16 kolom: `subject`, `body`, `answer`, `type`, `queue`, `priority`, `language`, `version`, `tag_1` s.d. `tag_8`)
- **Tanggal Akses:** 11 Desember 2026 *(sesuaikan jika diunduh pada tanggal lain)*
- **Lisensi:** CC BY 4.0 (sesuai halaman Kaggle versi 10; catatan: mirror Hugging Face menampilkan CC BY-NC 4.0 — proyek ini merujuk langsung pada sumber Kaggle).

> **Catatan Privasi:** Berkas CSV mentah **tidak** disertakan di repositori ini (diabaikan melalui `.gitignore`). Skrip impor secara otomatis menyamarkan pola PII (alamat email dan nomor telepon) sebelum disimpan ke MongoDB.

## 2. Langkah Pengunduhan Dataset

1. Kunjungi https://www.kaggle.com/datasets/tobiasbueck/multilingual-customer-support-tickets/versions/10.
2. Unduh arsip dataset dan ekstrak berkas `aa_dataset-tickets-multi-lang-5-2-50-version.csv`.
3. Salin `.env.example` menjadi `.env`, lalu atur lokasi berkas CSV melalui variabel `CSV_PATH` (default: `data/raw/aa_dataset-tickets-multi-lang-5-2-50-version.csv`).

## 3. Instalasi & Menjalankan Proyek

### Prasyarat
- Python 3.10+
- MongoDB Community Server (lokal pada `mongodb://localhost:27017`) atau Docker (`docker run -d --name mongo-tickets -p 27017:27017 mongo:7`)

### Setup Virtual Environment
```powershell
# Salin konfigurasi contoh lalu sesuaikan CSV_PATH jika diperlukan
Copy-Item .env.example .env

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Urutan Menjalankan Skrip
```powershell
# 1. Inspeksi kualitas data, kolom, null, duplikasi, & potensi PII
python scripts/01_inspect_csv.py

# 2. Validasi skema ($jsonSchema), penyamaran PII, & impor CSV ke MongoDB
python scripts/02_import_tickets.py

# 3. Buat indeks (compound, multikey, text index multibahasa)
python scripts/03_create_indexes.py

# 4. Uji kueri fungsional, kasus nilai kosong, & validasi penolakan field wajib
python scripts/06_test_queries.py

# 5. Benchmark perbandingan 2 desain dokumen & konfigurasi indeks
python scripts/04_benchmark.py

# 6. Ekstrak 5 contoh dokumen nyata (PII tersamarkan) untuk laporan
python scripts/05_sample_docs.py
```

### Menjalankan REST API
```powershell
uvicorn app.main:app --reload
```
Dokumentasi interaktif (Swagger UI) dapat diakses di: `http://127.0.0.1:8000/docs`

## 4. Struktur Folder

```text
projek/
├── .env.example              # Templat konfigurasi (MONGO_URI, MONGO_DB, CSV_PATH)
├── .gitignore                # Mengabaikan data/, logs/, .env, .venv/, *.csv
├── README.md
├── requirements.txt
├── app/
│   ├── __init__.py
│   ├── db.py                 # Koneksi MongoDB
│   └── main.py               # REST API CRUD, filter, 5 agregasi, ekspor CSV/JSON
├── scripts/
│   ├── 01_inspect_csv.py     # Inspeksi CSV & kualitas data
│   ├── 02_import_tickets.py  # Validasi $jsonSchema, masking PII, & impor batch
│   ├── 03_create_indexes.py  # Pembuatan indeks optimal
│   ├── 04_benchmark.py       # Perbandingan desain Flat vs Array & COLLSCAN vs IXSCAN
│   ├── 05_sample_docs.py     # Ekstrak 5 contoh dokumen nyata
│   └── 06_test_queries.py    # Pengujian fungsional, nilai kosong, & validasi skema
├── docs/
│   └── LAPORAN_PROYEK_AKHIR.md
└── logs/                     # Dihasilkan otomatis saat menjalankan skrip
```
