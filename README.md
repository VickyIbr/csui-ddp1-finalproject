<div align="center">
  <img src="static/images/campumatch-logo.svg" alt="Logo CampuMatch" width="72" height="72" />
  <h1>CampuMatch</h1>
  <p><strong>Temukan rekan tim lintas fakultas yang skill dan jadwalnya benar-benar cocok.</strong></p>
  <p>
    Platform kolaborasi dan pembentukan tim lintas 18 fakultas Universitas Indonesia — menghubungkan identitas talenta, pencocokan kebutuhan peran berbasis <em>Key Skills</em>, rekrutmen dua arah, evaluasi rekan tim, hingga portofolio karya terverifikasi dalam satu tempat.
  </p>

  <p>
    <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12+" />
    <img src="https://img.shields.io/badge/Django-6.1.3-092E20?style=flat-square&logo=django&logoColor=white" alt="Django 6.1.3" />
    <img src="https://img.shields.io/badge/Tailwind_CSS-v4-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white" alt="Tailwind CSS v4" />
    <img src="https://img.shields.io/badge/HTMX-2.0.4-3366CC?style=flat-square" alt="HTMX 2.0.4" />
    <img src="https://img.shields.io/badge/Alpine.js-3.14.9-8BC0D0?style=flat-square&logo=alpinedotjs&logoColor=black" alt="Alpine.js 3.14.9" />
    <img src="https://img.shields.io/badge/Object_Storage-RustFS_S3-E11D48?style=flat-square" alt="RustFS S3" />
  </p>
</div>

---

## Mengapa CampuMatch Ada?

Punya ide proyek riset, kompetisi nasional, atau produk digital, tetapi berhenti di tengah jalan karena tidak tahu harus mengajak siapa dari fakultas lain?

Di lingkungan kampus sebesar Universitas Indonesia dengan 18 fakultas dan ratusan program studi, mencari anggota tim untuk lomba, PKM, *startup*, atau proyek sosial sering kali bergantung pada pesan berantai di grup *chat*, *broadcast* singkat tanpa konteks keahlian, atau kenalan di lingkaran terdekat saja. Akibatnya, informasi tenggelam, kecocokan keahlian dan ketersediaan waktu baru ketahuan setelah tim berjalan, dan kontribusi setelah proyek selesai jarang tercatat sebagai rekam karya yang mudah diverifikasi.

**CampuMatch** hadir untuk mengubah proses mencari rekan tim dari sekadar "lempar pesan di grup" menjadi proses kolaborasi yang terstruktur, transparan, dan terukur dari awal rekrutmen hingga proyek selesai.

---

## Permasalahan & Solusi

| Permasalahan | Solusi CampuMatch |
|---|---|
| Pencarian rekan tim lintas fakultas tersebar di grup *chat* tanpa struktur keahlian yang jelas | **Direktori Komunitas (`/community/`)** dan profil talenta lintas 18 fakultas (331 kode organisasi/prodi UI) dengan *Key Skills* terkurasi dan pencarian langsung |
| Sulit menilai kesiapan dan keselarasan waktu calon anggota sebelum bergabung | Informasi **kapasitas jam luang mingguan** (0–40 jam/minggu) beserta catatan jadwal, berdampingan dengan kebutuhan komitmen peran proyek |
| Inisiator harus menyaring pelamar secara manual tanpa tahu kecocokan *skill* inti | **Pencocokan Peran Berbasis *Key Skills*** (hingga 3 *Key Skills* per peran) yang mengurutkan kandidat berdasarkan jumlah dan rasio kecocokan serta jam luang |
| Proses rekrutmen tidak terpantau batas waktunya dan rawan tumpang tindih keanggotaan | **Siklus Hidup Proyek 4-Status (*FSM*)** dan **Rekrutmen Dua Arah** (*Pull* lewat lamaran & *Push* lewat undangan) dengan penguncian slot atomik di level transaksi database |
| Kontribusi proyek mahasiswa selesai begitu saja tanpa bukti karya yang terstruktur | **Sinkronisasi Otomatis ke Portofolio**, **Ulasan Rekan Tim 360° (*Peer Review*)**, **Halaman Pameran Publik (`/showcase/`)**, dan **Portfolio Studio** |

---

## Nilai Utama yang Ditawarkan

- **Untuk Inisiator Proyek:** Menyusun kebutuhan tim per peran dengan jelas (*slot*, estimasi jam mingguan, dan maksimal 3 *Key Skills*), memantau pelamar dan rekomendasi kandidat dalam satu dasbor, serta mengunci tim dengan alur status yang rapi.
- **Untuk Talenta & Kontributor:** Menampilkan maksimal 10 *Key Skills* (dengan 3 *Top Skills* teratas), kapasitas waktu mingguan, dan karya portofolio pada URL publik `/@<slug>/` agar mudah ditemukan atau diundang ke proyek lintas disiplin.
- **Untuk Reputasi Karya Mahasiswa:** Proyek yang diselesaikan di CampuMatch otomatis tercatat di portofolio seluruh anggota aktif lengkap dengan badge terverifikasi dan ulasan rekan setim yang tidak dapat dimodifikasi sepihak.

### Apa yang Membedakan CampuMatch?

CampuMatch menggabungkan seluruh siklus kolaborasi kampus ke dalam satu alur terhubung:

1. **Identitas Kampus Terautentikasi:** Autentikasi mahasiswa menggunakan protokol CAS SSO UI dengan pemetaan resmi 18 fakultas dan program studi UI, terpisah dari akun pengelola internal.
2. **Siklus Terintegrasi dari Rekrutmen hingga Portofolio:** Talenta tidak hanya membuat profil statis, tetapi dapat melamar/diundang ke peran proyek, menyelesaikan proyek melalui status terstruktur, saling memberi *Peer Review*, lalu hasilnya otomatis tersinkronisasi ke profil publik `/@<slug>/` dan direktori `/showcase/`.
3. **Kustomisasi Portofolio Aman dengan *Sandboxed Studio*:** Selain tampilan kartu standar, pengguna dapat merancang halaman proyek portofolio kustom menggunakan HTML & CSS (dengan mesin templat bergaya Liquid khusus koleksi `projects`), disanitasi menggunakan `nh3`, dan dirender di dalam `iframe` terisolasi dengan *Content Security Policy* ketat.

---

## Fitur Utama

### 1. Identitas Kampus, Profil & Direktori Komunitas
- **Login Ganda (SSO UI CAS & Admin Internal):** Mahasiswa masuk melalui SSO UI (CAS 1.0/2.0/3.0) sementara pengelola internal masuk melalui tab email/kata sandi terpisah. Tersedia juga *Dev Login* khusus mode pengembangan (`DEBUG=True` & `SSO_UI_DEV_LOGIN=True`).
- **Profile Gate Wajib:** Pengguna baru diarahkan melengkapi profil wajib (username/slug publik, fakultas, program studi dari 331 kode organisasi UI, email kontak, jam luang mingguan, dan avatar) sebelum membuka proyek, rekrutmen, studio, atau dukungan.
- **Matriks *Key Skills* Terurut:** Pengisian hingga 10 keahlian (dari katalog terverifikasi beserta aliasnya atau usulan baru), dengan 3 urutan teratas otomatis menjadi *Top Skills* via *drag-and-drop* atau tombol urutan HTMX.
- **Direktori Komunitas (`/community/`):** Pencarian *real-time* (HTMX) berdasarkan nama, *handle*, fakultas, prodi, atau keahlian, lengkap dengan paginasi acak berbasis *seed* agar seluruh profil memiliki kesempatan tampil yang adil.

### 2. Rekrutmen Proyek & Pencocokan Kandidat
- **Manajemen Proyek 4-Status (*Finite State Machine*):** Mengelola siklus proyek secara teraudit melalui status `DRAFT` → `OPEN_RECRUITMENT` ↔ `CLOSED_RECRUITMENT` → `COMPLETED`, lengkap dengan jejak audit transisi (`ProjectStateAudit`).
- **Rekrutmen Multi-Peran & Dua Arah:** Inisiator mendefinisikan peran tim (*slot* ≥ 1, jam/minggu, maksimal 3 *Key Skills*). Kandidat dapat melamar dengan *pitch* (*pull*), atau inisiator mengundang kandidat hasil pemeringkatan kecocokan (*push*).
- **Kontrol Kapasitas Atomik:** Penerimaan lamaran maupun persetujuan undangan menjaga batas slot peran, mencegah keanggotaan aktif ganda pada proyek yang sama, dan otomatis menutup permintaan tertunda lainnya pada proyek tersebut.

### 3. Evaluasi Rekan & Portofolio Terintegrasi
- **Sinkronisasi Otomatis Proyek Selesai:** Saat proyek ditandai `COMPLETED`, sistem otomatis membuat entri `PortfolioProject` terverifikasi (tidak dapat diubah/dihapus sepihak) untuk inisiator dan seluruh anggota aktif.
- ***Peer Review* 360° Langsung Terbit:** Setelah proyek selesai, anggota tim dapat saling menulis ulasan kolaborasi (10–1000 karakter) tanpa batas tenggat waktu, yang langsung tampil di portofolio publik `/@<slug>/` dan detail Pameran.
- **Editor Portofolio & *Image Cropper*:** Pengelolaan proyek manual maupun terverifikasi, pengaturan visibilitas portofolio/pameran, pengurutan karya, serta unggah maksimal 5 foto dokumentasi rasio `4:3` (dikonversi otomatis ke WebP tanpa EXIF).
- **Portfolio Studio (`/portfolio/edit/studio/`):** Ruang kerja 3-panel berbasis CodeMirror 6 untuk menulis HTML/CSS kustom dengan templat awal (*Minimalist Cards*, *Editorial List*, *Visual Grid*), *live preview* terisolasi, dan validasi sintaks bergaris/kolom.

### 4. Pameran Karya, Notifikasi, Dukungan & Konsol Pengelola
- **Pameran Karya Publik (`/showcase/`):** Galeri terbuka untuk karya yang ditandai tampil dengan minimal 1 foto dokumentasi, mendukung pencarian HTMX dan pratinjau modal.
- **Notifikasi In-App (`/notifications/`):** Pemberitahuan lamaran baru, keputusan lamaran, undangan tim, pembukaan/penerbitan *peer review*, aksi moderasi, dan *broadcast* pengumuman.
- **Masukan & Permintaan Bantuan (`/support/`):** Kanal *feedback* satu arah (bug/fitur/UX) dan tiket bantuan dua arah dengan tindak lanjut email oleh admin.
- **Konsol Pengelola (`/manage/`):** Dasbor operasional untuk pengumuman & *toggle* visibilitas global, moderasi *soft-takedown/restore* proyek dan portofolio beraudit, kurasi katalog *skill* & kategori, *triage* bantuan, serta manajemen akun Admin/Super Admin.

> Untuk rincian alur kerja pengguna, aturan bisnis, dan batas implementasi saat ini, baca [Dokumentasi Produk (docs/PRODUCT.md)](docs/PRODUCT.md).

---

## Tampilan & Showcase Produk

Saat ini repository belum menyertakan *screenshot* halaman antarmuka aplikasi secara langsung. Visual utama yang tersedia di repository adalah ilustrasi *pixel art* yang digunakan pada bagian *hero* halaman utama (`landing.html`):

<div align="center">
  <img src="static/images/landing-image.png" alt="Ilustrasi hero halaman utama CampuMatch" width="260" />
  <p><em>Ilustrasi hero pada halaman utama CampuMatch (<code>static/images/landing-image.png</code>).</em></p>
</div>

**Rekomendasi tangkapan layar yang perlu ditambahkan tim ke repository** (misalnya pada `docs/screenshots/` saat demo aplikasi dijalankan):
1. Halaman Utama (`/`), Direktori Rekrutmen (`/recruitments/`), dan Direktori Komunitas (`/community/`).
2. Halaman Detail Proyek (tab Peran, Pelamar, Rekomendasi Kandidat, dan *Peer Review*).
3. Halaman Profil Publik (`/@<slug>/`), Pameran Karya (`/showcase/`), dan Portfolio Studio (`/portfolio/edit/studio/`).

---

## Ringkasan Teknologi

| Lapisan | Teknologi Utama | Peran di CampuMatch |
|---|---|---|
| **Backend & Auth** | Django `6.1.3` (Python `3.12+`), Pure-Stdlib CAS Client | Logika domain modular (7 *Django apps*), *FSM*, autentikasi SSO UI & RBAC |
| **Frontend & UI** | Django Templates (SSR), Tailwind CSS v4 (`django-tailwind-cli`), HTMX `2.0.4`, Alpine.js `3.14.9`, CodeMirror 6 | Antarmuka responsif tanpa *build pipeline* Node.js, interaksi parsial HTMX, editor kode Studio |
| **Database** | SQLite3 + skema *UUIDv4* | Penyimpanan relasional dengan *constraint* integritas dan penguncian transaksi atomik |
| **Keamanan Portofolio** | `nh3` `0.3.8`, Mesin Templat Kustom Python, `iframe` *Sandbox* CSP | Sanitasi HTML/CSS dan isolasi rendering portofolio kustom pengguna |
| **Media & Storage** | Pillow `13.0.0`, `django-storages[s3]` `1.14.6`, `boto3` `1.42.60`, RustFS (Docker) | Pemrosesan gambar WebP (*EXIF stripping*, crop 1:1 & 4:3) serta penyimpanan objek S3-compatible |
| **Server & Static** | Gunicorn `27.0.1`, WhiteNoise `6.12.0` | *Application server* WSGI dan penyajian *static assets* dengan *manifest cache-busting* |

Pembahasan mendalam mengenai arsitektur sistem, alasan pemilihan teknologi, penerapan konsep baru, dan desain basis data (ERD) tersedia di [Dokumentasi Teknis (docs/TECHNICAL.md)](docs/TECHNICAL.md).

---

## Memulai Secara Lokal

Pastikan **Python 3.12+** dan **Git** sudah terpasang (Node.js/npm tidak diperlukan). Untuk menjalankan pengembangan lokal tanpa Docker:

```bash
# 1. Clone repository
git clone https://github.com/VickyIbr/csui-ddp1-finalproject.git
cd csui-ddp1-finalproject

# 2. Buat dan aktifkan virtual environment
python -m venv venv
# Windows (PowerShell):
venv\Scripts\Activate.ps1
# macOS / Linux:
# source venv/bin/activate

# 3. Pasang dependensi Python
pip install -r requirements.txt

# 4. Salin konfigurasi environment
# Windows (PowerShell):
Copy-Item .env.example .env
# macOS / Linux:
# cp .env.example .env
```

Untuk mencoba login mahasiswa secara lokal tanpa terhubung ke server CAS SSO UI aktif, atur `SSO_UI_DEV_LOGIN=True` di file `.env`. Lalu jalankan migrasi, *seed* keahlian awal, dan server pengembangan:

```bash
python manage.py migrate
python manage.py seed_skills
python manage.py tailwind runserver
```

Akses aplikasi melalui browser di `http://127.0.0.1:8000/`. Untuk konfigurasi RustFS (Docker Compose), variabel `.env` lengkap, pengujian, dan panduan produksi, lihat [Panduan Pengembangan (docs/DEVELOPMENT.md)](docs/DEVELOPMENT.md).

---

## Navigasi Dokumentasi

| Dokumen | Fokus Pembahasan | Tautan |
|---|---|---|
| **Product Documentation** | Latar belakang masalah, analisis pengguna, *value proposition*, spesifikasi fitur aktual, *user journey*, dan batasan produk | [docs/PRODUCT.md](docs/PRODUCT.md) |
| **Technical Documentation** | *Tech stack*, penerapan teknologi baru, arsitektur sistem (diagram Mermaid), kompleksitas program, desain database (ERD), dan struktur folder | [docs/TECHNICAL.md](docs/TECHNICAL.md) |
| **Development Guide** | Prasyarat, langkah instalasi, konfigurasi `.env`, Docker RustFS, manajemen database, *testing*, alur kerja pengembangan, dan *troubleshooting* | [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) |

---

## Informasi Proyek

- **Konteks Akademik:** Proyek Tugas Akhir mata kuliah **Dasar-Dasar Pemrograman 1 (DDP1)** — Fakultas Ilmu Komputer, Universitas Indonesia (CSUI), dengan cakupan ekosistem kolaborasi 18 fakultas UI.
- **Repository:** [https://github.com/VickyIbr/csui-ddp1-finalproject](https://github.com/VickyIbr/csui-ddp1-finalproject)
- **Kontributor Repository (berdasarkan riwayat `git shortlog`):**
  - `VickyIbr` (99 *commit*, termasuk author `Vicky Ibr`)
  - `Mt-bite` (70 *commit*)
  - `AkhtarKAz` (62 *commit*)
  > *Catatan: Nama lengkap resmi, NPM, dan pembagian peran anggota tim belum tercantum di dalam file repository dan dapat ditambahkan oleh tim.*
- **Lisensi:** Belum terdapat file `LICENSE` di repository saat dokumentasi ini disusun.
