# Panduan Pengembangan & Operasional - CampuMatch

Dokumen ini berisi panduan langkah demi langkah bagi *developer* untuk menginstal, mengonfigurasi, menjalankan, menguji, dan melanjutkan pengembangan **CampuMatch** sesuai konfigurasi aktual repository.

---

## 1. Prasyarat (*Prerequisites*)

| Komponen | Kebutuhan Minimum | Keterangan |
|---|---|---|
| **Python** | `3.12+` | Terverifikasi berjalan pada Python `3.15.2` |
| **Package Manager** | `pip` & `venv` (bawaan Python) | Seluruh dependensi Python tercantum pada [requirements.txt](../requirements.txt) |
| **Git** | Terbaru | Untuk manajemen kode sumber |
| **Database** | SQLite3 (bawaan Python) | Tidak perlu memasang server database eksternal untuk pengembangan maupun skema bawaan |
| **Docker & Docker Compose** | Opsional di lokal / Wajib untuk RustFS | Hanya diperlukan jika mengaktifkan *Object Storage* S3-compatible (**RustFS**) |
| **Node.js / npm** | **Tidak Diperlukan** | Tailwind CSS v4 dikompilasi oleh biner *standalone* via `django-tailwind-cli==4.10.0` |

---

## 2. Langkah Instalasi (*Local Development*)

### 1. Clone Repository
```bash
git clone https://github.com/VickyIbr/csui-ddp1-finalproject.git
cd csui-ddp1-finalproject
```

### 2. Buat dan Aktifkan Virtual Environment
```bash
python -m venv venv
```

Aktifkan sesuai sistem operasi dan *shell* yang digunakan:
- **Windows (PowerShell):**
  ```powershell
  venv\Scripts\Activate.ps1
  ```
- **Windows (Command Prompt):**
  ```cmd
  venv\Scripts\activate.bat
  ```
- **macOS / Linux:**
  ```bash
  source venv/bin/activate
  ```

### 3. Pasang Dependensi Python
```bash
pip install -r requirements.txt
```

### 4. Siapkan File Konfigurasi `.env`
Salin file contoh [.env.example](../.env.example) menjadi `.env`:
- **Windows (PowerShell):**
  ```powershell
  Copy-Item .env.example .env
  ```
- **macOS / Linux:**
  ```bash
  cp .env.example .env
  ```

> [!TIP]
> Untuk mencoba login akun mahasiswa secara lokal tanpa menghubungi server CAS SSO UI asli, ubah nilai `SSO_UI_DEV_LOGIN=True` di dalam file `.env` (memerlukan `DEBUG=True`). Secara default `S3_STORAGE_ENABLED=False` sehingga file unggahan tersimpan di direktori `media/` lokal tanpa membutuhkan Docker.

### 5. Siapkan Basis Data (SQLite)
Tidak ada instalasi terpisah untuk SQLite. Secara default database akan dibuat pada `db.sqlite3` di direktori root proyek (atau di jalur yang ditentukan oleh `SQLITE_PATH`).

### 6. Jalankan Migrasi Database
```bash
python manage.py migrate
```
Perintah ini akan membuat tabel seluruh 7 aplikasi Django sekaligus mengisi 6 kategori proyek bawaan dari migrasi `projects/0002_seed_categories.py`.

### 7. Inisialisasi Data Awal (*Seeding*)
Untuk pengembangan lokal, jalankan *seed* katalog 32 keahlian resmi beserta aliasnya:
```bash
python manage.py seed_skills
```
Jika Anda juga ingin langsung memiliki akun `SUPER_ADMIN` dan pengumuman selamat datang (misalnya untuk menguji konsol `/manage/`), jalankan:
```bash
python manage.py seed_production --superadmin-email "admin@example.com" --superadmin-password "<password-aman>"
```

### 8. Jalankan Development Server
Jalankan server pengembangan sekaligus *watcher* kompilasi Tailwind CSS v4:
```bash
python manage.py tailwind runserver
```
Buka browser pada `http://127.0.0.1:8000/`.

---

## 3. Konfigurasi Environment (`.env`)

Loader `.env` kustom di [config/settings.py](../config/settings.py#L22-L50) membaca variabel dari file `.env` di root proyek tanpa menimpa *environment variable* sistem yang sudah ada.

### A. Konfigurasi Inti Django & Database

| Variabel | Tujuan | Sifat | Contoh Nilai Aman |
|---|---|---|---|
| `SECRET_KEY` | Kunci kriptografi sesi, CSRF, dan token Django | Wajib (produksi) | `ganti-dengan-string-acak-panjang-dan-aman` |
| `DEBUG` | Mengaktifkan mode debug & `SSO_UI_DEV_LOGIN` | Opsional (`True` default) | `True` (lokal) / `False` (produksi) |
| `ALLOWED_HOSTS` | Daftar *hostname* yang diizinkan (dipisah koma) | Wajib di produksi | `127.0.0.1,localhost` |
| `CSRF_TRUSTED_ORIGINS` | Origin HTTPS tepercaya untuk verifikasi CSRF (dipisah koma) | Opsional (wajib di reverse proxy HTTPS) | `https://campumatch.example.com` |
| `SQLITE_PATH` | Jalur absolut/relatif kustom file database SQLite | Opsional | `/var/lib/campumatch/db.sqlite3` |

### B. Autentikasi SSO UI (CAS)

| Variabel | Tujuan | Sifat | Contoh Nilai Aman |
|---|---|---|---|
| `SSO_UI_CAS_URL` | Base URL server CAS SSO UI | Opsional | `https://sso.ui.ac.id/cas2` |
| `SSO_UI_CAS_VERSION` | Versi protokol CAS (`1.0`, `2.0`, atau `3.0`) | Opsional | `2.0` |
| `SSO_UI_SERVICE_URL` | URL *callback* eksplisit yang didaftarkan ke CAS (kosong = otomatis dari request) | Opsional | `https://campumatch.example.com/accounts/callback/` |
| `SSO_UI_TIMEOUT_SECONDS` | Batas waktu tunggu HTTP validasi tiket CAS (detik) | Opsional | `10.0` |
| `SSO_UI_LOGOUT_CAS` | Jika `True`, logout lokal juga mengalihkan ke logout global CAS | Opsional | `False` |
| `SSO_UI_DEV_LOGIN` | Mengaktifkan formulir mock *Dev Login* (`/accounts/dev-login/`, hanya aktif bila `DEBUG=True`) | Opsional | `True` (lokal) / `False` (produksi) |

### C. Object Storage (RustFS S3-Compatible)

| Variabel | Tujuan | Sifat | Contoh Nilai Aman |
|---|---|---|---|
| `RUSTFS_ACCESS_KEY` | Access key kontainer RustFS pada `docker-compose.yml` | Wajib jika pakai Docker RustFS | `rustfsadmin` |
| `RUSTFS_SECRET_KEY` | Secret key kontainer RustFS pada `docker-compose.yml` | Wajib jika pakai Docker RustFS | `<ganti-secret-key-rustfs>` |
| `S3_STORAGE_ENABLED` | Mengalihkan media storage dari lokal ke `S3Storage` (`django-storages`) | Opsional (`False` default) | `False` (lokal) / `True` (S3/RustFS) |
| `S3_ENDPOINT_URL` | Endpoint API S3 internal RustFS | Wajib jika `S3_STORAGE_ENABLED=True` | `http://127.0.0.1:9000` |
| `S3_PUBLIC_URL` | URL publik media (misal via proxy `/storage/`) | Opsional | `https://campumatch.example.com/storage` |
| `S3_BUCKET_NAME` | Nama bucket media di RustFS | Wajib jika `S3_STORAGE_ENABLED=True` | `campumatch-media` |
| `S3_ACCESS_KEY_ID` | Kredensial akses bucket untuk `boto3` (samakan dengan `RUSTFS_ACCESS_KEY`) | Wajib jika `S3_STORAGE_ENABLED=True` | `rustfsadmin` |
| `S3_SECRET_ACCESS_KEY` | Secret key bucket untuk `boto3` (samakan dengan `RUSTFS_SECRET_KEY`) | Wajib jika `S3_STORAGE_ENABLED=True` | `<ganti-secret-key-rustfs>` |
| `S3_REGION_NAME` | Nama region S3 untuk penandatanganan *signature v4* | Opsional | `us-east-1` |

### D. Email & Variabel Opsional *Seeding*

| Variabel | Tujuan | Sifat | Contoh Nilai Aman |
|---|---|---|---|
| `EMAIL_BACKEND` | Backend pengiriman email Django | Opsional | `django.core.mail.backends.console.EmailBackend` |
| `SUPERADMIN_EMAIL` | Fallback email Super Admin untuk `seed_production` | Opsional | `admin@example.com` |
| `SUPERADMIN_PASSWORD` | Fallback kata sandi Super Admin untuk `seed_production` | Opsional | `<password-aman>` |
| `SUPERADMIN_NAME` | Nama tampilan Super Admin untuk `seed_production` | Opsional | `Super Admin CampuMatch` |

---

## 4. Menjalankan Aplikasi & Layanan Pendukung

### A. Menjalankan Server Django & Tailwind CSS
- **Mode Pengembangan (Recommended):**
  ```bash
  python manage.py tailwind runserver
  ```
  Menjalankan server Django pada port `8000` sekaligus mengawasi perubahan kelas Tailwind di `templates/` dan `apps/` untuk membangun ulang `static/css/tailwind.css`.
- **Kompilasi CSS Satu Kali + Server Terpisah:**
  ```bash
  python manage.py tailwind build
  python manage.py runserver
  ```

### B. Menjalankan Layanan Object Storage RustFS (Opsional di Lokal / Wajib di Produksi)
File [docker-compose.yml](../docker-compose.yml) mendefinisikan layanan kontainer `campumatch-rustfs` (`rustfs/rustfs:latest`):
1. Pastikan variabel `RUSTFS_*` dan `S3_*` di `.env` sudah diisi dengan kunci yang sama dan `S3_STORAGE_ENABLED=True`.
2. Jalankan kontainer:
   ```bash
   docker compose up -d
   ```
3. Port yang terekspos di host lokal:
   - **S3 API:** `http://127.0.0.1:9000`
   - **RustFS Web Console:** `http://127.0.0.1:9001`
4. Buka RustFS Console (`127.0.0.1:9001`), buat bucket bernama `campumatch-media` (sesuai `S3_BUCKET_NAME`), dan atur kebijakan baca publik (**`GetObject` / public read**) agar gambar `avatars/<uuid>.webp` dan `portfolio/<uuid>.webp` dapat dimuat langsung oleh browser.

### C. Mengakses Aplikasi & Login Lokal
- **URL Aplikasi:** `http://127.0.0.1:8000/`
- **Login Mahasiswa (Mode Dev):** Buka `http://127.0.0.1:8000/accounts/login/`, pilih tombol masuk SSO; jika `DEBUG=True` dan `SSO_UI_DEV_LOGIN=True`, aplikasi akan mengarahkan ke `/accounts/dev-login/` di mana Anda bisa memasukkan `username`, `nama`, dan `email` tiruan yang diproses melalui parser XML CAS asli.
- **Login Admin / Super Admin (`/manage/`):** Gunakan tab Email & Kata Sandi pada `/accounts/login/` dengan akun yang dibuat lewat `seed_production` atau halaman `/manage/admins/`.

### D. Gambaran Deployment Produksi
Pada lingkungan produksi (`DEBUG=False`), aplikasi menggunakan konfigurasi *hardening* HTTPS di `config/settings.py` (`SECURE_PROXY_SSL_HEADER`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `X_FRAME_OPTIONS = 'DENY'`), WhiteNoise *manifest static*, dan Gunicorn:
1. Pasang dependensi, kompilasi Tailwind CSS, dan kumpulkan aset statis ber-hash:
   ```bash
   pip install -r requirements.txt
   python manage.py tailwind build
   python manage.py collectstatic --noinput
   ```
2. Jalankan migrasi & *bootstrap* data awal:
   ```bash
   python manage.py migrate
   python manage.py seed_production --superadmin-email "admin@example.com" --superadmin-password "<password-aman>"
   ```
3. Jalankan server WSGI Gunicorn (contoh port internal `8000`):
   ```bash
   gunicorn config.wsgi:application --bind 127.0.0.1:8000
   ```
4. Pada *reverse proxy* (seperti Nginx), teruskan jalur `/storage/` ke S3 API RustFS lokal agar sesuai dengan `S3_PUBLIC_URL`:
   ```nginx
   location /storage/ {
       proxy_pass http://127.0.0.1:9000/campumatch-media/;
       proxy_set_header Host 127.0.0.1:9000;
       client_max_body_size 10m;
   }
   ```

---

## 5. Manajemen Database & *Management Commands*

### Perintah Migrasi
```bash
# Terapkan seluruh migrasi ke database
python manage.py migrate

# Periksa apakah ada perubahan model yang belum dibuatkan file migrasi
python manage.py makemigrations --check --dry-run

# Buat file migrasi baru setelah mengubah models.py
python manage.py makemigrations
```

### *Management Commands* Kustom

| Perintah | Lokasi | Fungsi & Opsi |
|---|---|---|
| `seed_skills` | [apps/talents/management/commands/seed_skills.py](../apps/talents/management/commands/seed_skills.py) | Melakukan *upsert* idempoten 32 keahlian resmi (`is_verified=True`) beserta aliasnya dari `apps/talents/data/seed_skills.json` |
| `seed_production` | [apps/core/management/commands/seed_production.py](../apps/core/management/commands/seed_production.py) | Memanggil `seed_skills`, menginisialisasi `SiteConfig`, membuat pengumuman selamat datang (kecuali `--skip-announcement`), dan secara opsional membuat/memperbarui akun `SUPER_ADMIN` (`--superadmin-email`, `--superadmin-password`, `--superadmin-name`) |

### Reset Database Lokal (SQLite)
Jika ingin mengulang database pengembangan lokal dari kondisi bersih:
```powershell
# Hentikan server pengembangan terlebih dahulu, lalu hapus db.sqlite3
Remove-Item db.sqlite3 -ErrorAction SilentlyContinue
python manage.py migrate
python manage.py seed_skills
```
*(Untuk macOS/Linux, gunakan `rm -f db.sqlite3`.)* Jangan jalankan langkah ini di lingkungan produksi tanpa *backup*.

---

## 6. Pengujian (*Testing*)

CampuMatch menggunakan kerangka pengujian bawaan Django (`django.test.TestCase` berbasis `unittest`), tanpa `pytest` eksternal. Saat `test` dijalankan, `config/settings.py` otomatis mendeteksi `'test' in sys.argv` dan menggunakan `StaticFilesStorage` standar agar test tidak bergantung pada `collectstatic`.

### Struktur Test Suite (Total 213 Test di 21 File)

| Modul | File Test | Jumlah Test | Cakupan Utama |
|---|---|---|---|
| `accounts` | `apps/accounts/tests.py` | 36 | Parser/validasi CAS 1.0/2.0/3.0, `sync_sso_user`, pemetaan 18 fakultas & 331 prodi, `dev_login`, login admin, RBAC |
| `core` | `apps/core/tests.py`, `tests_manage.py`, `tests_middleware.py`, `tests_storage.py` | 38 (25+4+3+6) | Landing page, konteks global, `seed_production`, notifikasi, *Profile Gate*, konsol `/manage/`, middleware, WebP/EXIF Pillow |
| `talents` | `apps/talents/tests.py`, `tests_validators.py` | 22 (16+6) | Profil wajib, *slug* live check, *Key Skills* reorder/cap 10, direktori `/community/`, validator LinkedIn/URL/DiceBear |
| `projects` | `apps/projects/tests.py`, `tests_matching.py`, `tests_recruitment.py` | 25 (14+4+7) | FSM 4-status, jejak audit, kontrol slot atomik, rekrutmen *pull/push*, pemeringkatan kandidat/peran |
| `execution` | `apps/execution/tests.py` | 4 | Aturan *Peer Review* 360°, pencegahan *self-review*, notifikasi ulasan |
| `portfolio` | `apps/portfolio/tests.py`, `tests_sanitizer.py`, `tests_showcase.py`, `tests_studio.py`, `tests_template_engine.py` | 63 (8+9+31+9+6) | Editor portofolio, sinkronisasi otomatis, sanitasi `nh3`/CSS, galeri Pameran `/showcase/`, Studio JSON API, *template engine* AST |
| `support` | `apps/support/tests_forms.py`, `tests_manage.py`, `tests_models.py`, `tests_services.py`, `tests_views.py` | 25 (5+4+3+4+9) | Form, model, layanan, view *Feedback* & *HelpRequest*, serta *triage* admin |

### Perintah Eksekusi Pengujian
```bash
# Pemeriksaan konfigurasi sistem & konsistensi migrasi
python manage.py check
python manage.py makemigrations --check --dry-run

# Menjalankan seluruh test suite
python manage.py test --verbosity 2

# Menjalankan test untuk satu modul tertentu
python manage.py test apps.projects
python manage.py test apps.portfolio.tests_studio
```

> [!WARNING]
> **Status Hasil Test Saat Dokumentasi Disusun:**
> Saat `python manage.py test --verbosity 1` dijalankan pada kondisi repository saat ini (*commit* `7c65034`), **210 dari 213 test lulus** dan terdapat **3 test yang gagal** di `apps/core/tests.py`:
> 1. `LandingPageTests.test_all_templates_respect_v2_antislop_guards` - mendeteksi penggunaan kelas utilitas arbitrer `text-[` di `templates/core/landing.html`.
> 2. `LandingPageTests.test_landing_page_respects_design_token_and_contrast_guards` - mendeteksi token `text-[` yang sama di `templates/core/landing.html`.
> 3. `ProfileGateContextProcessorTests.test_dashboard_shell_locks_non_profile_nav_and_shows_closable_warning_modal` - ketidaksesuaian teks judul modal pada `templates/partials/user_dashboard_shell.html` (`"Selesaikan Profilmu"` vs ekspektasi test `"Lengkapi Profilmu Terlebih Dahulu"`).
>
> Persentase *code coverage* tidak diukur karena tidak ada alat *coverage* (seperti `coverage.py`) di `requirements.txt` maupun laporan *coverage* di repository.

---

## 7. Alur Kerja Pengembangan (*Development Workflow*)

### Pola Penambahan Fitur & Aplikasi Django
1. **Ikuti Pemisahan Tanggung Jawab:** Letakkan validasi bentuk/kolom di `forms.py`, aturan bisnis & transaksi `@transaction.atomic` di `services.py`, dan penanganan HTTP/HTMX di `views.py`.
2. **Menambahkan Django App Baru (Jika Diperlukan):**
   - Buat paket di bawah `apps/<nama_app>/` (sebagai paket Python dengan `__init__.py` dan `AppConfig.name = 'apps.<nama_app>'`).
   - Daftarkan `'apps.<nama_app>'` pada `INSTALLED_APPS` di `config/settings.py`.
   - Hubungkan `urls.py` app baru ke `config/urls.py` dan tambahkan nama rute terlarang ke `RESERVED_SLUGS` di [apps/talents/validators.py](../apps/talents/validators.py) agar tidak bentrok dengan `/@<slug>/`.
3. **Konvensi Styling & Template:**
   - Gunakan token desain di [tailwind/input.css](../tailwind/input.css) (`bg-primary`, `text-foreground`, `bg-surface`, `min-h-11`, `cursor-pointer`) dan hindari kelas ukuran teks arbitrer `text-[...]` agar lolos *guard test* template.
   - Pastikan seluruh fragmen HTMX membedakan *request* parsial (`HX-Request == 'true'` dan `HX-Boosted != 'true'`) agar navigasi penuh maupun *browser history* tetap berfungsi normal.
   - Jalankan `python manage.py tailwind build` sebelum *commit* atau pengujian CSS terkompilasi (perhatikan bahwa `static/css/tailwind.css` berada di `.gitignore` untuk *development*, namun diuji keberadaannya oleh `LogoIntegrationTests.test_compiled_tailwind_includes_logo_trace_and_reduced_motion`).

### Konvensi Git
Berdasarkan riwayat `git log`, tim menerapkan:
- Penamaan branch berbasis tipe perubahan (`feat/...`, `fix/...`, `style/...`).
- Pesan *commit* mengikuti gaya **Conventional Commits** (`feat(portfolio): ...`, `fix(portfolio): ...`, `test(portfolio): ...`, `refactor(portfolio): ...`, `chore(portfolio): ...`).

---

## 8. Pemecahan Masalah (*Troubleshooting*)

| Masalah | Kemungkinan Penyebab | Solusi |
|---|---|---|
| Tampilan halaman tidak memiliki CSS / kelas Tailwind baru tidak muncul | File `static/css/tailwind.css` belum dibuat atau belum diperbarui (karena masuk `.gitignore`) | Jalankan `python manage.py tailwind build` atau gunakan `python manage.py tailwind runserver` |
| Mengakses `/accounts/dev-login/` mengembalikan halaman `404 Not Found` | `DEBUG` bernilai `False` atau `SSO_UI_DEV_LOGIN` belum diatur `True` di `.env` | Pastikan `DEBUG=True` dan `SSO_UI_DEV_LOGIN=True` pada `.env` lokal, lalu *restart* server |
| Login SSO lokal malah mengarah ke `https://sso.ui.ac.id/cas2` dan gagal validasi di localhost | `SSO_UI_DEV_LOGIN` masih `False` di `.env` | Aktifkan `SSO_UI_DEV_LOGIN=True` untuk pengembangan lokal tanpa CAS UI |
| `OperationalError: no such table` saat membuka halaman atau login | Migrasi belum dijalankan pada `db.sqlite3` | Jalankan `python manage.py migrate` dan `python manage.py seed_skills` |
| Daftar rekomendasi *skill* kosong di editor profil / proyek | Data keahlian kanonik belum di-*seed* | Jalankan `python manage.py seed_skills` |
| Unggah avatar atau foto proyek gagal saat `S3_STORAGE_ENABLED=True` | Kontainer RustFS belum berjalan, kredensial tidak cocok, atau bucket `campumatch-media` belum dibuat | Jalankan `docker compose up -d`, samakan `RUSTFS_*` dan `S3_*` di `.env`, lalu buat bucket `campumatch-media` berizin *public read* di `http://127.0.0.1:9001` |
| Error `ValueError: Missing staticfiles manifest entry` saat menjalankan dengan `DEBUG=False` | `WhiteNoise` `CompressedManifestStaticFilesStorage` aktif saat `DEBUG=False` tanpa `collectstatic` | Jalankan `python manage.py tailwind build` diikuti `python manage.py collectstatic --noinput` |
| Error `DisallowedHost` atau `403 CSRF verification failed` di domain produksi / *reverse proxy* | Domain belum didaftarkan pada `ALLOWED_HOSTS` atau `CSRF_TRUSTED_ORIGINS` | Tambahkan domain/IP pada `ALLOWED_HOSTS` dan origin lengkap (`https://...`) pada `CSRF_TRUSTED_ORIGINS` di `.env` |
