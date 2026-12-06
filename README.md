# CampuMatch | Kolaborasi Lintas Fakultas

Platform pencarian partner dan pembentukan tim lintas 18 fakultas untuk kompetisi, riset/PKM, startup, dan proyek sosial berbasis kecocokan Key Skills, ketersediaan jam mingguan, dan ulasan rekan tim.

**Arsitektur & Tech Stack:**
- **Backend:** Django 6.1.3 (UUIDv4 domain schema; modular: `core`, `accounts`, `talents`, `projects`, `execution`, `portfolio`)
- **Styling:** Tailwind CSS v4 via `django-tailwind-cli` (standalone binary, tanpa Node.js/npm)
- **Interaktivitas:** HTMX 2.0.4 & Alpine.js 3.14.9
- **Object Storage & Media:** RustFS (S3-compatible via Docker Compose) + `django-storages[s3]` + `boto3` + `Pillow` (UUIDv4 WebP compression & EXIF stripping)

---

## Prasyarat
* [Python](https://www.python.org/downloads/) 3.12+
* [Git](https://git-scm.com/)
* [Docker](https://www.docker.com/) & Docker Compose (opsional di lokal bila `S3_STORAGE_ENABLED=False`; wajib di server produksi untuk Object Storage RustFS)

---

## 1. Inisialisasi Pertama Kali (Local Development)

### 1. Clone Repository & Aktifkan Virtual Environment
```bash
git clone https://github.com/VickyIbr/CSUI-TA_DDP1.git
cd CSUI-TA_DDP1
python -m venv venv
```

Aktifkan virtual environment:
- **Windows (PowerShell):**
  ```powershell
  venv\Scripts\Activate.ps1
  ```
- **macOS / Linux:**
  ```bash
  source venv/bin/activate
  ```

### 2. Install Dependency & Siapkan `.env`
```bash
pip install -r requirements.txt
```

Salin template environment variable menjadi `.env` (sesuaikan bila diperlukan):
- **Windows (PowerShell):**
  ```powershell
  Copy-Item .env.example .env
  ```
- **macOS / Linux:**
  ```bash
  cp .env.example .env
  ```

> Secara default `S3_STORAGE_ENABLED=False` di `.env.example`, sehingga media avatar/dokumentasi disimpan ke `media/` lokal tanpa memerlukan Docker. Jika ingin menguji RustFS secara lokal, jalankan langkah Object Storage di Bagian 3 lalu ubah `S3_STORAGE_ENABLED=True` di `.env`.

### 3. Migrasi Database, Seed Keahlian & Menjalankan Project
```bash
python manage.py migrate
python manage.py seed_skills
python manage.py tailwind runserver
```

> Untuk build CSS satu kali tanpa watcher, jalankan `python manage.py tailwind build`.

Buka browser dan akses `http://127.0.0.1:8000/`.

---

## 2. Object Storage (RustFS via Docker Compose)

`docker-compose.yml` hanya berisi layanan **RustFS** S3-compatible untuk menyimpan file upload (`avatars/<uuid>.webp`, `portfolio/<uuid>.webp`) secara terisolasi.

1. Pastikan variabel berikut terisi di `.env` (samakan kunci akses antara RustFS & Django):
   ```dotenv
   RUSTFS_ACCESS_KEY=rustfsadmin
   RUSTFS_SECRET_KEY=<ganti-secret-key-rustfs-yang-kuat>

   S3_STORAGE_ENABLED=True
   S3_ENDPOINT_URL=http://127.0.0.1:9000
   S3_PUBLIC_URL=https://campumatch.vickyibrahimovic.my.id/storage
   S3_BUCKET_NAME=campumatch-media
   S3_ACCESS_KEY_ID=rustfsadmin
   S3_SECRET_ACCESS_KEY=<ganti-secret-key-rustfs-yang-kuat>
   S3_REGION_NAME=us-east-1
   ```
2. Jalankan RustFS container:
   ```bash
   docker compose up -d
   ```
   - S3 API berjalan lokal di `127.0.0.1:9000`
   - Console Web RustFS berjalan lokal di `127.0.0.1:9001`
3. Buat bucket `campumatch-media` (melalui RustFS Console `127.0.0.1:9001` atau S3 CLI) dengan policy **public read (`GetObject`)** agar URL media dapat diakses browser.

---

## 3. Deployment Produksi (`ubuntu@VM-01`) & Fresh Migration

1. **Reverse Proxy (Nginx / Caddy):**
   Expose bucket RustFS secara read-only melalui path `/storage/` menuju S3 API lokal agar URL publik sesuai `S3_PUBLIC_URL`:
   ```nginx
   location /storage/ {
       proxy_pass http://127.0.0.1:9000/campumatch-media/;
       proxy_set_header Host 127.0.0.1:9000;
       client_max_body_size 10m;
   }
   ```
2. **Pull, Install Dependency & Build CSS:**
   ```bash
   source venv/bin/activate
   pip install -r requirements.txt
   python manage.py tailwind build
   python manage.py collectstatic --noinput
   ```
3. **Fresh Migration & Bootstrap Super Admin:**
   *(Hanya untuk inisialisasi baru / reset DB penuh — pastikan backup bila menimpa data lama.)*
   ```bash
   python manage.py migrate
   python manage.py seed_production \
     --superadmin-email "vickyibrahimovic.id@gmail.com" \
     --superadmin-password "<password-aman>"
   ```

---

## 4. Menjalankan Automated Test & Verification
```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test --verbosity 2
```

---

## Struktur Folder Proyek
```text
├── config/            # Konfigurasi proyek Django (settings, urls, wsgi/asgi)
├── apps/              # Aplikasi modular UUIDv4 (core, accounts, talents, projects, execution, portfolio)
├── templates/         # HTML templates terpusat
├── tailwind/          # Source CSS Tailwind (tailwind/input.css)
├── static/            # Static assets, cropper/picker JS, & hasil compile CSS
└── docker-compose.yml # Standalone RustFS S3-compatible object storage
```
