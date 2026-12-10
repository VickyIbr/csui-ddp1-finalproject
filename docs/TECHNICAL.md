# Dokumentasi Teknis & Arsitektur — CampuMatch

Dokumen ini menjelaskan arsitektur teknis, pemilihan teknologi, penerapan konsep baru di luar materi dasar kelas, kompleksitas implementasi, desain basis data (*Entity Relationship Diagram*), serta struktur kode sumber **CampuMatch** berdasarkan implementasi aktual di repository.

---

## 1. Technology Stack

Seluruh versi dependensi di bawah ini diverifikasi langsung dari [requirements.txt](../requirements.txt), [config/settings.py](../config/settings.py), [templates/base.html](../templates/base.html), [static/js/portfolio_studio.js](../static/js/portfolio_studio.js), dan [docker-compose.yml](../docker-compose.yml).

### A. Backend

| Teknologi | Versi Terverifikasi | Peran di CampuMatch |
|---|---|---|
| **Python** | `3.12+` (teruji pada `3.15.2`) | Bahasa pemrograman utama backend, layanan domain, parser templat, dan klien CAS |
| **Django** | `6.1.3` | Web framework inti (routing, ORM, auth/session, CSRF, forms, template SSR, management commands) |
| **Pure-Stdlib CAS Client** | Bawaan `urllib` & `xml.etree` | Integrasi autentikasi SSO UI melalui protokol CAS 1.0/2.0/3.0 |
| **Gunicorn** | `27.0.1` | WSGI HTTP server untuk menjalankan aplikasi Django di lingkungan produksi |
| **WhiteNoise** | `6.12.0` | Penyajian *static files* terkompresi dengan *manifest cache-busting* langsung dari proses WSGI |

#### Analisis Teknologi Backend
- **Django (`6.1.3`):**
  - *Deskripsi & Peran:* Framework web *batteries-included* berbasis pola *Model-View-Template (MVT)* yang menopang seluruh 7 modul aplikasi di direktori `apps/`.
  - *Alasan Pemilihan:* Memberikan sistem autentikasi, proteksi CSRF/XSS bawaan, ORM relasional dengan migrasi deklaratif, serta pemisahan modul (*apps*) yang matang sehingga tim dapat membagi domain tanpa membangun infrastruktur dari nol.
  - *Implementasi:* Konfigurasi terpusat di [config/settings.py](../config/settings.py) dan [config/urls.py](../config/urls.py), dengan *business logic* dipisahkan ke file `services.py`, `recruitment.py`, dan `matching.py` pada masing-masing app.
  - *Kelebihan & Trade-offs:* Mempercepat pengembangan fitur kompleks dengan konsistensi tinggi, namun bersifat sinkron (WSGI) secara default sehingga cocok untuk SSR dan operasi HTTP standar dibanding beban *real-time WebSocket* masif.
  - *Alternatif Relevan:* FastAPI + SQLAlchemy (lebih modular untuk API JSON murni, tetapi tidak memiliki *admin*, *auth*, dan *templating* terpadu bawaan) atau Flask.

- **WhiteNoise (`6.12.0`) & Gunicorn (`27.0.1`):**
  - *Peran:* Gunicorn melayani request produksi melalui [config/wsgi.py](../config/wsgi.py), sementara `WhiteNoiseMiddleware` (`whitenoise.storage.CompressedManifestStaticFilesStorage`) menghasilkan berkas ter-hash (`.css`, `.js`, gambar) beserta versi `.gz`/`.br` saat `collectstatic`.
  - *Trade-offs:* Menghilangkan kebutuhan konfigurasi Nginx terpisah untuk melayani aset statis, namun mewajibkan `collectstatic` dijalankan sebelum `DEBUG=False` aktif (saat *testing*, `settings.py` otomatis beralih ke `StaticFilesStorage` melalui deteksi `_IS_TESTING`).

### B. Frontend

| Teknologi | Versi Terverifikasi | Peran di CampuMatch |
|---|---|---|
| **Django Templates (SSR)** | Bawaan Django `6.1.3` | Rendering halaman HTML utama maupun fragmen parsial di sisi server (`templates/`) |
| **Tailwind CSS** | `v4` (CLI `4.3.5` via `django-tailwind-cli==4.10.0`) | *Utility-first CSS* dengan sistem *design token* `@theme` tanpa memerlukan Node.js/npm |
| **HTMX** | `2.0.4` (CDN `unpkg.com`) | Pembaruan DOM parsial berbasis HTML-over-the-wire untuk pencarian, *autocomplete*, dan aksi inline |
| **Alpine.js** | `3.14.9` (CDN `jsDelivr`) | Reaktivitas sisi klien ringan (*dropdown*, modal, tab, *parallax*, *cropper*, *month picker*) |
| **CodeMirror 6** | `6.0.1` (ESM via `esm.sh`) | Editor kode HTML & CSS dengan *syntax highlighting* dan *autocomplete* skema `projects` di Studio |
| **Vanilla JavaScript** | ES Modules / IIFE lokal | Kontroler Studio (`portfolio_studio.js`), *Image Cropper* (`image_cropper.js`), *Month Picker* (`month_picker.js`) |
| **DiceBear API** | `v9` (HTTP SVG) | Generator avatar ilustrasi CC0 1.0 berbasis *style* dan *seed* |

#### Analisis Teknologi Frontend
- **Tailwind CSS v4 (`django-tailwind-cli==4.10.0`):**
  - *Peran & Alasan Pemilihan:* Mengompilasi [tailwind/input.css](../tailwind/input.css) menjadi [static/css/tailwind.css](../static/css/tailwind.css) melalui biner mandiri (`.django_tailwind_cli/tailwindcss-windows-x64-4.3.5.exe`) sehingga *developer* tidak perlu memasang Node.js/npm.
  - *Implementasi:* Token warna (`--color-primary: #FACC15`, `--color-secondary: #2563EB`, `--color-tertiary: #E11D48`), tipografi (`Plus Jakarta Sans`, `DM Sans`, `Roboto Mono`), dan utilitas animasi/aksesibilitas (`prefers-reduced-motion`) didefinisikan di `tailwind/input.css`.
  - *Trade-offs:* Sangat ringan secara *tooling*, namun tim harus mengingat untuk menjalankan `tailwind build` atau `tailwind runserver` setiap mengubah kelas CSS di template.

- **HTMX (`2.0.4`) + Alpine.js (`3.14.9`):**
  - *Peran & Alasan Pemilihan:* Menjembatani kesenjangan antara web SSR klasik (*full-page reload*) dan *Single-Page Application (SPA)* tanpa kompleksitas *bundler* React/Vue atau duplikasi skema validasi di dua bahasa.
  - *Implementasi:* Dimuat di [templates/base.html](../templates/base.html) dengan header global `hx-headers='{"X-CSRFToken": "{{ csrf_token }}"}'` pada `<body>`. Digunakan pada pencarian `/community/`, `/recruitments/`, `/showcase/`, *autocomplete* dan pengurutan *Key Skills*, pengecekan *username* live, serta manajemen peran proyek.
  - *Trade-offs:* Sangat produktif untuk aplikasi *server-driven*, tetapi status UI kompleks yang sangat bergantung pada *state* lokal (seperti editor kode 3-panel Studio) tetap membutuhkan JavaScript khusus ([static/js/portfolio_studio.js](../static/js/portfolio_studio.js)).
  - *Alternatif Relevan:* React/Next.js + DRF/Django Ninja (lebih cocok bila ada klien *mobile native* terpisah).

### C. Database

| Teknologi | Versi / Konfigurasi | Peran di CampuMatch |
|---|---|---|
| **SQLite3** | `django.db.backends.sqlite3` | Mesin basis data relasional default (`db.sqlite3` atau via `SQLITE_PATH`) |
| **Skema Primary Key UUIDv4** | `uuid.UUIDField(default=uuid.uuid4)` | Identitas unik acak untuk seluruh 18 model domain utama (mencegah enumerasi ID sekuensial) |

- *Alasan Pemilihan & Trade-offs:* SQLite bersifat *zero-configuration*, portabel sebagai satu file, dan mendukung `UniqueConstraint` parsial serta `CheckConstraint` yang dipakai CampuMatch. Keterbatasannya terletak pada penguncian tulis (*write-lock* tingkat file) jika aplikasi di-*scale* secara horizontal ke banyak proses/server.

### D. Infrastructure & Storage

| Teknologi | Versi Terverifikasi | Peran di CampuMatch |
|---|---|---|
| **Docker & Docker Compose** | `docker-compose.yml` | Orkestrasi kontainer layanan **RustFS** secara terisolasi |
| **RustFS** | `rustfs/rustfs:latest` | *Object Storage* kompatibel S3 (`127.0.0.1:9000` API, `127.0.0.1:9001` Console) |
| **django-storages[s3] & boto3** | `1.14.6` & `1.42.60` | Backend penyimpanan media Django (`storages.backends.s3.S3Storage`) saat `S3_STORAGE_ENABLED=True` |
| **Pillow** | `13.0.0` | Validasi, *crop* rasio (1:1 dan 4:3), penghapusan EXIF, dan konversi gambar ke WebP |

### E. Supporting Libraries & Keamanan Konten

| Teknologi | Versi Terverifikasi | Peran di CampuMatch |
|---|---|---|
| **nh3** | `0.3.8` | Sanitasi HTML5 berbasis Rust (*Ammonia*) untuk mencegah *XSS/mXSS* di Portfolio Studio |
| **Restricted Template Engine** | Pure-Python (`template_engine.py`) | Parser & evaluator AST bergaya Liquid khusus koleksi `projects` (anti-*SSTI*) |
| **click / django-click / semver** | `8.5.1` / `2.5.0` / `3.1.3` | Utilitas CLI pendukung ekosistem paket Python/Tailwind CLI |

---

## 2. Penerapan Teknologi & Konsep Baru di Luar Materi Dasar Kelas

Bagian ini merangkum penerapan teknologi dan konsep rekayasa perangkat lunak modern di CampuMatch yang melampaui pemrograman dasar Python/web statis, lengkap dengan bukti implementasi pada kode sumber.

### 2.1. Arsitektur Modular Django dengan Pemisahan *Service Layer*
1. **Konsep:** Pemisahan domain aplikasi menjadi 7 *Django apps* (`core`, `accounts`, `talents`, `projects`, `execution`, `portfolio`, `support`) dengan lapisan *service* eksplisit (`services.py`, `recruitment.py`, `matching.py`, `manage_services.py`) terpisah dari HTTP views.
2. **Mengapa Digunakan:** Mencegah *fat views* dan mempermudah pengujian unit terhadap aturan bisnis (FSM, rekrutmen atomik, sanitasi) tanpa harus selalu mensimulasikan request HTTP penuh.
3. **Cara Kerja:** Views memvalidasi input form/request lalu memanggil fungsi layanan tertransaksi (`@transaction.atomic`) yang melempar *domain exception* spesifik (`ProjectDomainError`, `ExecutionError`, `ManageDomainError`, `SupportDomainError`).
4. **Lokasi Implementasi:** [apps/projects/services.py](../apps/projects/services.py), [apps/projects/recruitment.py](../apps/projects/recruitment.py), [apps/portfolio/services.py](../apps/portfolio/services.py), [apps/core/manage_services.py](../apps/core/manage_services.py).
5. **Kontribusi:** Memastikan invarian bisnis (seperti batas slot peran dan audit status) berlaku seragam baik dipicu dari web UI maupun *management command* seperti `seed_production`.
6. **Kelebihan & Keterbatasan:** Kode lebih mudah dirawat dan diuji, meskipun menambah jumlah file per modul dibanding menaruh semua logika langsung di `views.py`.

### 2.2. Django ORM Tingkat Lanjut, *UUIDv4 Schema*, dan Penguncian Transaksi Atomik
1. **Konsep:** Pemodelan relasional dengan *UUIDv4 primary key*, *partial unique constraints*, *check constraints*, agregasi `Case/When` & `Count`, serta *row-level locking* via `select_for_update()`.
2. **Mengapa Digunakan:** Mencegah *ID enumeration* (IDOR berbasis tebakan angka `1, 2, 3`), mencegah *race condition* ketika dua mahasiswa diterima bersamaan pada 1 slot tersisa, dan meminimalkan *N+1 queries*.
3. **Cara Kerja:** Saat inisiator menerima lamaran atau kandidat menyetujui undangan (`_admit_member`), transaksi mengunci baris peran/lamaran dengan `select_for_update()`, menghitung `ProjectMembership` aktif terhadap `role.slots`, lalu menggunakan *partial `UniqueConstraint`* di level database sebagai pengaman lapis kedua.
4. **Lokasi Implementasi:** [apps/projects/models.py](../apps/projects/models.py), [apps/projects/recruitment.py](../apps/projects/recruitment.py#L52-L164), [apps/talents/views.py](../apps/talents/views.py#L354-L364) (`in_bulk` + `Prefetch`).
5. **Kontribusi:** Menjamin integritas kuota tim, keunikan keanggotaan aktif, dan ketertiban riwayat audit proyek.
6. **Kelebihan & Keterbatasan:** Sangat aman di SQLite/PostgreSQL, namun pada SQLite *locking* berlaku pada tingkat file database sehingga tidak ditujukan untuk trafik tulis paralel berskala sangat tinggi.

### 2.3. HTMX (*HTML-over-the-Wire*) untuk Interaktivitas *Server-Driven*
1. **Konsep:** Pembaruan antarmuka dinamis secara parsial dengan mengirimkan fragmen HTML langsung dari Django, bukan JSON API yang harus dirender ulang oleh JavaScript.
2. **Mengapa Digunakan:** Memberikan pengalaman pencarian *live*, pengurutan keahlian, dan modal detail Pameran yang responsif tanpa membangun *frontend framework* SPA terpisah.
3. **Cara Kerja:** Template memicu request asinkron melalui atribut `hx-get` / `hx-post` dan `hx-target`. View Django memeriksa header `request.headers.get('HX-Request') == 'true'` (dan mengecualikan `HX-Boosted`), merender template fragmen (`partials/*.html`), serta menyetel header `HX-Push-Url` atau `HX-Redirect` bila perlu.
4. **Lokasi Implementasi:** [apps/talents/views.py](../apps/talents/views.py#L229-L396), [apps/portfolio/views_showcase.py](../apps/portfolio/views_showcase.py#L18-L74), [apps/projects/views.py](../apps/projects/views.py#L238-L416), dan [apps/accounts/decorators.py](../apps/accounts/decorators.py#L61-L62).
5. **Kontribusi:** Pencarian komunitas `/community/`, rekrutmen `/recruitments/`, pameran `/showcase/`, *skill autocomplete*, dan modal detail karya berjalan mulus tanpa muat ulang penuh halaman.
6. **Kelebihan & Keterbatasan:** Mengurangi ukuran JavaScript secara drastis dan mempertahankan *Single Source of Truth* di server, tetapi memerlukan perhatian khusus untuk menangani kondisi `HX-Request` pada *redirect* dekorator.

### 2.4. Alpine.js & *Client-Side Canvas Image Cropper*
1. **Konsep:** Reaktivitas UI deklaratif dengan Alpine.js `3.14.9` dipadukan dengan pemrosesan kanvas HTML5 sisi klien (`cmImageCropper`).
2. **Mengapa Digunakan:** Menangani interaksi instan sisi klien (seperti modal peringatan profil, dropdown navigasi, *month picker*, serta *drag-and-zoom* pemotongan foto `1:1` dan `4:3`) sebelum file dikirim ke server.
3. **Cara Kerja:** `cmImageCropper` memuat pratinjau file secara lokal via `URL.createObjectURL`, menghitung skala dan batas geser (`clampOffsets`), lalu menggambar ulang area terpotong ke `<canvas>` dan menyuntikkannya ke `<input type="file">` melalui `DataTransfer` sebelum form dikirim ke Django.
4. **Lokasi Implementasi:** [static/js/image_cropper.js](../static/js/image_cropper.js), [static/js/month_picker.js](../static/js/month_picker.js), [templates/partials/navbar.html](../templates/partials/navbar.html), [templates/talents/profile_edit.html](../templates/talents/profile_edit.html).
5. **Kontribusi:** Meningkatkan kualitas UX unggah foto profil dan dokumentasi karya tanpa bergantung pada pustaka JS eksternal yang berat.
6. **Kelebihan & Keterbatasan:** Instan di browser, namun tetap wajib divalidasi dan diproses ulang oleh Pillow di backend karena input sisi klien dapat dimanipulasi.

### 2.5. Restricted Template Engine + Sanitasi `nh3` + *Sandboxed CSP Iframe* (Portfolio Studio)
1. **Konsep:** Eksekusi templat HTML/CSS buatan pengguna secara aman melalui tiga lapis pertahanan: (a) *custom restricted parser* (anti-*Server-Side Template Injection*), (b) sanitasi HTML5/CSS dengan `nh3` (anti-*XSS/mXSS*), dan (c) isolasi eksekusi browser via `iframe sandbox` + *Content Security Policy* (CSP).
2. **Mengapa Digunakan:** Mengizinkan mahasiswa merancang halaman proyek portofolio kustom tanpa membuka celah injeksi Jinja/Django template maupun *Cross-Site Scripting* pada domain aplikasi utama.
3. **Cara Kerja:**
   - [apps/portfolio/template_engine.py](../apps/portfolio/template_engine.py) mengkompilasi templat secara manual menjadi AST node (`_TextNode`, `_VarNode`, `_ForNode`, `_IfNode`), membatasi ukuran (`128 KB`), jumlah node (`1.500`), kedalaman blok (`6`), dan iterasi loop (`500`), serta hanya mengikat variabel `projects` dengan *HTML escaping* otomatis.
   - [apps/portfolio/sanitizer.py](../apps/portfolio/sanitizer.py) membersihkan hasil render memakai `nh3.clean` (*allowlist* tag & atribut, menghapus `<script>`, `<iframe>`, `<svg>`, memaksa `<a target="_blank" rel="noopener noreferrer nofollow">`) dan menyaring CSS (`_scrub_css` memblokir `@import`, `expression()`, `javascript:`, dan `url()` non-HTTPS).
   - Hasil akhir dirakit menjadi `srcdoc` dengan meta `<meta http-equiv="Content-Security-Policy" ...>` (`script-src 'none'; form-action 'none'; default-src 'none'`) dan dimuat pada `iframe` dengan `sandbox="allow-popups allow-popups-to-escape-sandbox"`.
4. **Lokasi Implementasi:** [apps/portfolio/template_engine.py](../apps/portfolio/template_engine.py), [apps/portfolio/sanitizer.py](../apps/portfolio/sanitizer.py), [apps/portfolio/views_studio.py](../apps/portfolio/views_studio.py), [static/js/portfolio_studio.js](../static/js/portfolio_studio.js), [templates/portfolio/public_profile_custom.html](../templates/portfolio/public_profile_custom.html).
5. **Kontribusi:** Menjadi fitur pembeda (*Portfolio Studio* 3-panel dengan CodeMirror 6) sekaligus studi kasus nyata penerapan *secure-by-design*.
6. **Kelebihan & Keterbatasan:** Memberikan kebebasan ekspresi HTML/CSS yang aman, namun sintaks templat terbatas pada konstruksi dasar (`for`, `if/elif/else`, variabel `projects`) dan tidak mendukung JavaScript interaktif di halaman kustom.

### 2.6. *S3-Compatible Object Storage* (RustFS) & Pipeline Sanitasi Gambar WebP
1. **Konsep:** Pemisahan penyimpanan berkas media unggahan pengguna ke layanan *Object Storage* S3-compatible (**RustFS** via Docker Compose) dengan pemrosesan ulang seluruh berkas gambar di server.
2. **Mengapa Digunakan:** Memisahkan aset dinamis pengguna dari sistem berkas aplikasi agar lebih siap *deployment*, mencegah serangan berbasis metadata gambar atau ekstensi palsu, serta menghemat *bandwidth* melalui format WebP.
3. **Cara Kerja:** `process_uploaded_image` di [apps/core/storage.py](../apps/core/storage.py) memverifikasi gambar lewat `Image.verify()`, melakukan `exif_transpose()`, mengonversi ke RGB (menghilangkan transparansi dengan latar putih dan membuang seluruh metadata EXIF), melakukan *center-crop* (`1:1` 512px untuk avatar; `4:3` 1200px untuk dokumentasi proyek), dan menyimpannya dengan kunci UUIDv4 acak (`avatars/<uuid>.webp` atau `portfolio/<uuid>.webp`) ke `FileSystemStorage` lokal atau `S3Storage` RustFS tergantung `S3_STORAGE_ENABLED`.
4. **Lokasi Implementasi:** [apps/core/storage.py](../apps/core/storage.py), [config/settings.py](../config/settings.py#L171-L207), [docker-compose.yml](../docker-compose.yml).
5. **Kontribusi:** Melindungi privasi pengguna (penghapusan EXIF lokasi/kamera) dan menjaga performa pemuatan halaman Pameran dan Komunitas.
6. **Kelebihan & Keterbatasan:** Mendukung *switch* mulus antara mode lokal (`DEBUG`) dan produksi (RustFS), namun pada produksi bucket RustFS harus dikonfigurasi *public-read* (`GetObject`) dan di-proxy oleh Nginx pada `/storage/`.

### 2.7. Integrasi Protokol CAS SSO UI (*Pure-Stdlib*) & Middleware Keamanan Kustom
1. **Konsep:** Implementasi klien protokol *Central Authentication Service (CAS)* versi 1.0, 2.0, dan 3.0 menggunakan pustaka standar Python (`urllib.request`, `xml.etree.ElementTree`, `json`) tanpa dependensi CAS pihak ketiga yang sering usang, serta *middleware* gerbang autentikasi dan header keamanan.
2. **Mengapa Digunakan:** Menghubungkan aplikasi secara langsung dengan SSO UI (`https://sso.ui.ac.id/cas2`) sekaligus menjaga kontrol penuh terhadap batas ukuran respons (`MAX_CAS_RESPONSE_BYTES = 65_536`), *timeout*, serta pemisahan jalur admin internal dan mahasiswa.
3. **Lokasi Implementasi:** [apps/accounts/cas.py](../apps/accounts/cas.py), [apps/accounts/org_mapper.py](../apps/accounts/org_mapper.py), [apps/core/middleware.py](../apps/core/middleware.py).
4. **Kontribusi:** Autentikasi kampus yang andal, pemetaan 18 fakultas & 331 program studi UI, serta perlindungan otomatis rute privat (`/talents/`, `/portfolio/edit/`, `/manage/`, `/notifications/`, `/support/`) di level *middleware*.

---

## 3. Arsitektur Sistem (*System Architecture*)

### Pendekatan Arsitektur
CampuMatch dibangun menggunakan pola **Modular Monolith** di atas Django dengan **Service Layer Pattern**. Seluruh domain berada dalam satu basis kode terpadu agar mudah dikembangkan dan diuji secara terintegrasi, namun batas tanggung jawab antarmodul ditegakkan melalui layanan domain dan model terpisah.

Komunikasi *Frontend–Backend* menggunakan tiga mekanisme sesuai kebutuhannya:
1. **Standard SSR (GET/POST):** Halaman penuh dan form tradisional dengan proteksi CSRF dan pola *Post-Redirect-Get* (PRG).
2. **HTMX Partial Updates:** Pencarian, filter, paginasi, *autocomplete*, dan manajemen peran/skill mengembalikan fragmen HTML kecil dengan pengecekan `HX-Request` vs `HX-Boosted`.
3. **JSON Fetch API (Khusus Portfolio Studio):** Endpoint `/portfolio/edit/studio/preview/`, `/save/`, dan `/reset/` menerima payload JSON dari `portfolio_studio.js` (dengan `AbortController` untuk membatalkan *preview* usang) dan mengembalikan JSON berisi `srcdoc` atau daftar galat `{message, line, column}`.

### 1. High-Level System Architecture

```mermaid
flowchart LR
    Browser["Browser Pengguna (Tailwind v4 + HTMX 2.0.4 + Alpine.js 3.14.9 + CodeMirror 6)"]
    Proxy["Reverse Proxy Nginx / Produksi (Opsional Lokal)"]
    App["Django 6.1.3 WSGI / Gunicorn + WhiteNoise"]
    DB["Database Relasional SQLite3 (Skema UUIDv4)"]
    Storage["Object Storage: Media Lokal atau RustFS S3 (Docker :9000 / :9001)"]
    CAS["SSO UI CAS Server (sso.ui.ac.id/cas2)"]
    DiceBear["DiceBear v9 API (Avatar CC0 1.0)"]

    Browser -->|"HTTP / HTTPS (SSR, HTMX, JSON)"| Proxy
    Proxy -->|"WSGI / Static WhiteNoise"| App
    Proxy -->|"/storage/ (Read-Only Media Proxy)"| Storage
    App <-->|"Django ORM + Atomic Locks"| DB
    App -->|"django-storages S3 / FileSystem"| Storage
    App <-->|"CAS 1.0/2.0/3.0 Ticket Validate"| CAS
    Browser -.->|"Avatar SVG URL"| DiceBear
```

### 2. Django Application Architecture (7 Modul)

```mermaid
flowchart TD
    Config["config (settings, root urls, wsgi/asgi)"]
    Core["apps.core (Middleware, Context Processor, SiteConfig, Announcement, Notification, ModerationAudit, /manage/)"]
    Accounts["apps.accounts (UserProfile, SSO CAS Client, OrgMapper 18 Fak/331 Prodi, RBAC Decorators)"]
    Talents["apps.talents (Skill, SkillAlias, UserSkill, /community/ Directory)"]
    Projects["apps.projects (Project 4-State FSM, Roles, Pull/Push Recruitment, Matching, Audit)"]
    Execution["apps.execution (PeerReview 360 Direct-Publish)"]
    Portfolio["apps.portfolio (PortfolioPage, PortfolioProject, Images, Showcase, Studio Engine & nh3 Sanitizer)"]
    Support["apps.support (Feedback & HelpRequest + Admin Triage)"]

    Config --> Core
    Config --> Accounts
    Config --> Talents
    Config --> Projects
    Config --> Portfolio
    Config --> Support

    Accounts --> Talents
    Talents --> Projects
    Projects --> Execution
    Projects --> Portfolio
    Execution --> Portfolio
    Core --> Projects
    Core --> Accounts
    Core --> Support
    Core --> Talents
```

**Pemisahan Tanggung Jawab Modul:**
- `apps.accounts`: Identitas pengguna, login ganda (SSO UI CAS vs Admin Internal), pemetaan 18 fakultas/prodi (`org_mapper.py`), dan dekorator otorisasi (`user_role_required`, `profile_complete_required`, `admin_required`, `superadmin_required`).
- `apps.talents`: Katalog keahlian kanonik beserta alias, manajemen matriks *Key Skills* pengguna (maks 10, Top 3), edit profil wajib, dan direktori `/community/`.
- `apps.projects`: Manajemen proyek (*charter* & peran), FSM 4-status, pemeringkatan kandidat (`matching.py`), rekrutmen *pull/push* (`recruitment.py`), dan keanggotaan aktif.
- `apps.execution`: Evaluasi rekan tim 360° (`PeerReview`) pasca proyek selesai.
- `apps.portfolio`: Profil publik `/@<slug>/`, etalase karya gabungan (manual & tersinkronisasi), galeri `/showcase/`, *Portfolio Studio* (`template_engine.py`, `sanitizer.py`, `starter_templates.py`).
- `apps.support`: Formulir *Feedback* dan *HelpRequest* pengguna serta panel *triage* admin.
- `apps.core`: *Middleware* keamanan & gerbang login, *context processor* global, *storage processor* WebP, notifikasi *in-app*, pengumuman publik, dan konsol terpusat `/manage/`.

### 3. Request-Response Flow (Normal SSR vs HTMX vs Studio JSON)

```mermaid
sequenceDiagram
    actor User as Browser Pengguna
    participant MW as CampuMatchSecurityAndAuthMiddleware
    participant View as Django View & Decorators
    participant Svc as Domain Service / ORM
    participant Tpl as Template / Sanitizer

    Note over User,Tpl: Alur 1: Request Normal (SSR) atau HTMX Partial
    User->>MW: GET /community/?q=python (opsional HX-Request: true)
    MW->>View: Teruskan request setelah cek PRIVATE_PREFIXES
    View->>Svc: Query UserProfile + Prefetch UserSkill + Paginator
    Svc-->>View: QuerySet / Page Object
    alt HX-Request == true (bukan HX-Boosted)
        View->>Tpl: Render talents/partials/community_results.html
        Tpl-->>User: HTML Fragment + Header HX-Push-Url
    else Request Halaman Penuh
        View->>Tpl: Render talents/community_list.html
        Tpl-->>User: Dokumen HTML5 Lengkap + Header X-Content-Type-Options
    end

    Note over User,Tpl: Alur 2: Live Preview Portfolio Studio (JSON)
    User->>MW: POST /portfolio/edit/studio/preview/ (JSON html & css + X-CSRFToken)
    MW->>View: Lolos prefix /portfolio/edit/ -> cek @login_required, @user_role_required, @profile_complete_required
    View->>Svc: serialize_projects_for_custom_template(user)
    Svc-->>View: List[dict] allowlisted projects
    View->>Tpl: template_engine.compile+render -> sanitizer nh3 -> build_custom_portfolio_srcdoc
    Tpl-->>User: JsonResponse {ok, srcdoc, errors, project_count}
```

---

## 4. Kompleksitas Program & Implementasi

Implementasi CampuMatch memiliki beberapa titik kompleksitas teknis yang saling berinteraksi lintas modul:

1. **Mesin Status Terbatas (*4-State FSM*) dengan *Cross-Module Side Effects*:**
   - Transisi proyek pada [apps/projects/services.py](../apps/projects/services.py) dikawal oleh `select_for_update()` dan mencatat `ProjectStateAudit`.
   - Transisi ke `CLOSED_RECRUITMENT` atau `COMPLETED` otomatis menolak lamaran & undangan `PENDING`.
   - Khusus transisi `complete_project`, sistem melakukan dua efek lintas modul secara atomik: memanggil `sync_finished_project_to_portfolios(project)` di `apps.portfolio` (membuat `PortfolioProject` terverifikasi untuk inisiator dan seluruh anggota aktif) serta mengirim notifikasi `PEER_REVIEW_OPEN` melalui `apps.core.notifications`.

2. **Rekrutmen Atomik & Pencegahan *Race Condition*:**
   - Dalam [apps/projects/recruitment.py](../apps/projects/recruitment.py), baik jalur *Pull* (`decide_application`) maupun *Push* (`respond_to_invitation`) bermuara ke satu helper atomik `_admit_member(role, talent)` di dalam `@transaction.atomic`.
   - Helper tersebut memvalidasi ulang kelengkapan profil, status proyek, keanggotaan ganda, dan sisa kuota `role.slots` di bawah penguncian `select_for_update()`. Setelah `ProjectMembership` dibuat, seluruh lamaran/undangan `PENDING` milik pengguna yang sama pada proyek itu otomatis ditutup agar tidak muncul duplikasi keanggotaan.

3. **Algoritma Pencocokan Deterministik (`matching.py`):**
   - `score_candidate_for_role` menghitung irisan himpunan antara `UserSkill` mahasiswa dan `ProjectRoleSkill` (maksimal 3 *skill* inti) menghasilkan `MatchBreakdown` (`matched_skills`, `missing_skills`, `matched_count`, `match_ratio`, `available_hours`).
   - `rank_candidates_for_role` mengambil kandidat layak dalam satu *batch query* (`skills_by_user`) agar tidak terjadi *N+1 query*, lalu mengurutkan kandidat berdasarkan `(matched_count, match_ratio, available_hours)` secara menurun.

4. **Otorisasi Berlapis (*Defense in Depth*) & Perlindungan IDOR:**
   - **Lapisan 1 (Middleware):** `CampuMatchSecurityAndAuthMiddleware` memblokir pengguna anonim pada `/talents/`, `/portfolio/edit/`, `/manage/`, `/notifications/`, `/support/`.
   - **Lapisan 2 (Decorators):** `@user_role_required` memisahkan mahasiswa (`USER`) dari operator (`ADMIN`/`SUPER_ADMIN`); `@profile_complete_required` menegakkan *Profile Gate* (mengembalikan HTTP `200` + `HX-Redirect` jika dipicu via HTMX); `@admin_required` & `@superadmin_required` melindungi konsol `/manage/`.
   - **Lapisan 3 (Object-Level Ownership):** Setiap mutasi data memverifikasi kepemilikan (`user=request.user`, `project.initiator_id == request.user.id`, atau `recipient=user` pada notifikasi sehingga akses lintas akun mengembalikan `403` atau `404`).

5. **Validasi Input Multi-Lapis & Penanganan Error Domain:**
   - Validasi dilakukan di *Form* (`clean_*`), *Validators* (`apps/talents/validators.py` untuk regex *slug*, *reserved slugs*, URL LinkedIn, skema HTTP/HTTPS), dan *Services* (melempar `ProjectDomainError`, `ExecutionError`, `ManageDomainError`, `PortfolioValidationError`, `CasError`).
   - Di `apps/portfolio/template_engine.py`, galat sintaks atau batas *runtime* mengembalikan koordinat eksak `(line, column)` yang langsung dimanfaatkan `static/js/portfolio_studio.js` untuk melompatkan kursor editor ke baris bermasalah.

6. **Komputasi & Optimasi Query Database:**
   - Direktori `/community/` ([apps/talents/views.py](../apps/talents/views.py#L348-L364)) mengambil daftar ID terurut, mengacak urutan secara deterministik memakai `random.Random(seed)`, memotong halaman via `Paginator`, lalu mengambil objek lengkap hanya untuk 10 kartu pada halaman aktif memakai `.in_bulk(...)` dengan `Prefetch('user__skills', ...)`.
   - Direktori `/recruitments/` memakai `Case/When` untuk memprioritaskan proyek `OPEN_RECRUITMENT` di atas status lainnya, serta `annotate(filled_slots=Count(...))` untuk menghindari penghitungan berulang di template.

---

## 5. Desain Basis Data (*Database Design*)

### Teknologi & Konfigurasi Database
- **Engine:** `django.db.backends.sqlite3`
- **Lokasi File:** Variabel environment `SQLITE_PATH` (jika kosong, menggunakan `BASE_DIR / 'db.sqlite3'`).
- **Identitas Entitas:** Seluruh 18 model domain menggunakan `UUIDField(primary_key=True, default=uuid.uuid4, editable=False)`, kecuali `SiteConfig` (singleton integer `pk=1`) dan model bawaan Django `auth.User`.

### Entity Relationship Diagram (ERD)

Diagram berikut mencerminkan 100% model, relasi *foreign key*, dan kardinalitas aktual di seluruh file `models.py` dan `migrations/`:

```mermaid
erDiagram
    AUTH_USER ||--o| UserProfile : "has profile (1:1)"
    AUTH_USER ||--o| PortfolioPage : "has page (1:1)"
    AUTH_USER ||--o{ UserSkill : "owns skills"
    AUTH_USER ||--o{ Project : "initiates"
    AUTH_USER ||--o{ ProjectApplication : "applies"
    AUTH_USER ||--o{ ProjectInvitation : "receives invite"
    AUTH_USER ||--o{ ProjectInvitation : "sends invite"
    AUTH_USER ||--o{ ProjectMembership : "member of"
    AUTH_USER ||--o{ ProjectStateAudit : "acts transition"
    AUTH_USER ||--o{ PeerReview : "writes review"
    AUTH_USER ||--o{ PeerReview : "receives review"
    AUTH_USER ||--o{ PortfolioProject : "showcases"
    AUTH_USER ||--o{ Notification : "receives"
    AUTH_USER ||--o{ Announcement : "authors"
    AUTH_USER ||--o{ ModerationAudit : "moderates"
    AUTH_USER ||--o{ SiteConfig : "updates config"
    AUTH_USER ||--o{ Feedback : "submits"
    AUTH_USER ||--o{ HelpRequest : "requests help"
    AUTH_USER ||--o{ HelpRequest : "resolves help"
    AUTH_USER ||--o{ UserProfile : "moderates portfolio"
    AUTH_USER ||--o{ Project : "moderates project"

    Skill ||--o{ SkillAlias : "has aliases"
    Skill ||--o{ UserSkill : "assigned to user"
    Skill ||--o{ ProjectRoleSkill : "required by role"

    Project ||--o{ ProjectRole : "defines roles"
    Project ||--o{ ProjectMembership : "has members"
    Project ||--o{ ProjectStateAudit : "logs state"
    Project ||--o{ PeerReview : "hosts reviews"
    Project ||--o{ PortfolioProject : "synced to portfolio"

    ProjectRole ||--o{ ProjectRoleSkill : "requires skills"
    ProjectRole ||--o{ ProjectApplication : "receives applications"
    ProjectRole ||--o{ ProjectInvitation : "sends invitations"
    ProjectRole ||--o{ ProjectMembership : "assigns role"

    PortfolioProject ||--o{ PortfolioProjectImage : "has 4:3 images"

    UserProfile {
        uuid id PK
        int user_id UK
        string account_role
        string faculty
        string study_program
        string slug UK
        int weekly_available_hours
        bool is_portfolio_taken_down
    }

    Skill {
        uuid id PK
        string name
        string normalized_name UK
        string slug UK
        string category
        bool is_verified
    }

    SkillAlias {
        uuid id PK
        string alias_name
        string normalized_key UK
        uuid skill_id FK
    }

    UserSkill {
        uuid id PK
        int user_id FK
        uuid skill_id FK
        int display_order
    }

    CategoryRecommendation {
        uuid id PK
        string name
        string normalized_name UK
        string slug UK
        bool is_active
        int display_order
    }

    Project {
        uuid id PK
        int initiator_id FK
        string title
        string category
        string state
        bool is_work_finished
        bool is_taken_down
    }

    ProjectRole {
        uuid id PK
        uuid project_id FK
        string title
        int slots
        int min_hours_per_week
    }

    ProjectRoleSkill {
        uuid id PK
        uuid role_id FK
        uuid skill_id FK
    }

    ProjectApplication {
        uuid id PK
        uuid role_id FK
        int applicant_id FK
        string status
    }

    ProjectInvitation {
        uuid id PK
        uuid role_id FK
        int invitee_id FK
        int invited_by_id FK
        string status
    }

    ProjectMembership {
        uuid id PK
        uuid project_id FK
        uuid role_id FK
        int user_id FK
        bool is_active
    }

    ProjectStateAudit {
        uuid id PK
        uuid project_id FK
        int actor_id FK
        string from_state
        string to_state
    }

    PeerReview {
        uuid id PK
        uuid project_id FK
        int reviewer_id FK
        int reviewee_id FK
        text comment
        bool is_revealed
    }

    PortfolioPage {
        uuid id PK
        int user_id UK
        string mode
        text raw_html
        text raw_css
        text sanitized_html
    }

    PortfolioProject {
        uuid id PK
        int user_id FK
        uuid source_project_id FK
        string title
        bool is_visible
        bool hide_from_showcase
        int display_order
    }

    PortfolioProjectImage {
        uuid id PK
        uuid portfolio_project_id FK
        string image
        int display_order
    }

    SiteConfig {
        int id PK
        bool announcements_enabled
        int updated_by_id FK
    }

    Announcement {
        uuid id PK
        string title
        string slug UK
        bool is_published
        int author_id FK
    }

    ModerationAudit {
        uuid id PK
        int actor_id FK
        string target_type
        uuid target_id
        string action
    }

    Notification {
        uuid id PK
        int recipient_id FK
        string notification_type
        bool is_read
    }

    Feedback {
        uuid id PK
        int user_id FK
        string category
        text message
    }

    HelpRequest {
        uuid id PK
        int user_id FK
        string contact_email
        string category
        string status
        int resolved_by_id FK
    }
```

### Daftar Entitas Utama & Tanggung Jawab

| App | Model | Tanggung Jawab Utama |
|---|---|---|
| `accounts` | `UserProfile` | Menyimpan peran akun (`USER`, `ADMIN`, `SUPER_ADMIN`), data akademik, *slug* publik, jam luang, avatar, tautan sosial JSON, serta status moderasi portofolio |
| `talents` | `Skill`, `SkillAlias`, `UserSkill` | Katalog keahlian terverifikasi/usulan, pemetaan sinonim/alias, dan daftar *Key Skills* terurut per pengguna (`display_order < 3` menjadi *Top Skills*) |
| `projects` | `CategoryRecommendation` | Saran kategori proyek aktif untuk *autofill* formulir |
| `projects` | `Project`, `ProjectRole`, `ProjectRoleSkill` | *Charter* proyek 4-status, definisi peran multi-slot, serta maksimal 3 *Key Skills* per peran |
| `projects` | `ProjectApplication`, `ProjectInvitation`, `ProjectMembership`, `ProjectStateAudit` | Rekrutmen dua arah, keanggotaan aktif/historis, dan jejak audit transisi FSM |
| `execution` | `PeerReview` | Ulasan rekan tim 360° pasca proyek selesai (`is_revealed=True`) |
| `portfolio` | `PortfolioPage`, `PortfolioProject`, `PortfolioProjectImage` | Konfigurasi mode portofolio (Standar vs HTML Kustom), karya manual/tersinkronisasi, dan foto dokumentasi `4:3` (maks 5) |
| `core` | `SiteConfig`, `Announcement`, `ModerationAudit`, `Notification` | Konfigurasi global situs, pengumuman kampus, audit moderasi *append-only*, dan notifikasi pengguna |
| `support` | `Feedback`, `HelpRequest` | Masukan satu arah dan tiket permintaan bantuan dua arah beserta catatan *triage* admin |

### *Constraints*, Kebijakan *Cascade*, dan Metode Penting

1. **Database Constraints:**
   - `UserSkill`: `UniqueConstraint(fields=['user', 'skill'], name='unique_user_skill')` mencegah duplikasi keahlian pada profil yang sama.
   - `ProjectRole`: `CheckConstraint(condition=Q(slots__gte=1), name='project_role_slots_gte_1')` menjamin minimal 1 slot peran.
   - `ProjectRoleSkill`: `UniqueConstraint(fields=['role', 'skill'], name='unique_role_skill')` dengan `on_delete=models.PROTECT` pada `Skill` agar keahlian yang sedang dipakai proyek tidak terhapus sembarangan oleh admin.
   - `ProjectApplication` & `ProjectInvitation`: *Partial `UniqueConstraint`* (`condition=Q(status='PENDING')`) agar pengguna tidak bisa mengirim lebih dari satu lamaran/undangan `PENDING` pada peran yang sama, tetapi tetap boleh melamar ulang jika sebelumnya ditolak/ditarik.
   - `ProjectMembership`: *Partial `UniqueConstraint`* (`fields=['project', 'user'], condition=Q(is_active=True)`) menjamin seorang mahasiswa hanya memiliki satu keanggotaan aktif pada satu proyek.
   - `PeerReview`: `UniqueConstraint(fields=['project', 'reviewer', 'reviewee'])` dan `CheckConstraint(condition=~Q(reviewer=F('reviewee')))` melarang duplikasi dan *self-review*.
   - `PortfolioProject`: *Partial `UniqueConstraint`* (`fields=['user', 'source_project'], condition=Q(source_project__isnull=False)`) menjamin sinkronisasi proyek selesai bersifat *idempotent*.

2. **Properti & Metode Model Penting:**
   - `UserProfile.is_profile_complete`: Memeriksa kelengkapan `display_name`, `slug`, `faculty`, `study_program`, `contact_email`, dan `weekly_available_hours` sebagai penentu *Profile Gate*.
   - `UserProfile.avatar_url`: Mengembalikan URL foto WebP unggahan jika `avatar_mode == UPLOAD`, atau fallback ke URL SVG DiceBear v9 (`build_dicebear_url`).
   - `UserProfile._normalize_fields()` & `save()`: Otomatis menormalkan `slug` ke huruf kecil dan menyetel `slug = None` bagi akun `ADMIN`/`SUPER_ADMIN`.
   - `UserSkill.is_top_skill`: Mengembalikan `True` untuk `display_order < 3`.
   - `PortfolioProject.clean()` & `is_shown_in_showcase`: Menjaga invarian bahwa proyek hanya boleh tampil di `/showcase/` jika `is_visible=True`, `hide_from_showcase=False`, dan memiliki ≥ 1 `PortfolioProjectImage`.
   - `PortfolioProject.project_url_label`: Mendeteksi host `github.com`, `gitlab.com`, `bitbucket.org`, `codeberg.org` untuk menampilkan label *"Lihat Repository"* vs *"Lihat Demo / Tautan"*.
   - `SiteConfig.get_solo()`: Mengambil atau menginisialisasi baris konfigurasi singleton `pk=1`.
   - `HelpRequest.mailto_href`: Membentuk tautan `mailto:` ter-encode untuk tindak lanjut email admin.

---

## 6. Struktur Proyek (*Project Structure*)

```text
csui-ddp1-finalproject/
├── config/                     # Konfigurasi inti Django (settings, root urls, wsgi, asgi)
├── apps/
│   ├── accounts/               # Autentikasi SSO UI CAS & Admin, UserProfile, org_mapper, RBAC
│   │   └── data/               # org_code_details.json (331 kode organisasi UI)
│   ├── core/                   # Middleware, context processor, storage WebP, notifications, /manage/
│   │   └── management/commands/# seed_production.py
│   ├── execution/              # PeerReview 360° pasca proyek selesai
│   ├── portfolio/              # Profil publik, Editor, Showcase, Studio Engine, Sanitizer, Starters
│   ├── projects/               # Project 4-state FSM, Roles, Matching, Pull/Push Recruitment
│   ├── support/                # Feedback, HelpRequest, dan view triage admin
│   └── talents/                # Skill catalog, UserSkill, /community/, profil wajib, validators
│       ├── data/               # seed_skills.json (32 keahlian kanonik + alias)
│       └── management/commands/# seed_skills.py
├── templates/                  # Seluruh HTML templates & HTMX partials terpusat
│   ├── accounts/               # login.html, dev_login.html, auth_error.html, profile.html
│   ├── core/                   # landing.html, announcement_*, notification_list.html
│   ├── manage/                 # base_manage.html, dashboard, announcements, moderation, catalog, admins, support
│   ├── partials/               # navbar.html, footer.html, logo.html, user_dashboard_shell.html
│   ├── portfolio/              # public_profile*.html, editor.html, studio.html, showcase_*
│   ├── projects/               # project_list/detail/form, my_recruitment, partials/
│   ├── support/                # feedback.html, help.html
│   └── talents/                # profile_edit.html, community_list.html, partials/
├── tailwind/
│   └── input.css               # Sumber Tailwind CSS v4 (@theme tokens & custom animations)
├── static/
│   ├── css/tailwind.css        # Hasil kompilasi Tailwind CSS v4 (git-ignored, di-generate CLI)
│   ├── images/                 # campumatch-logo.svg, landing-image.png
│   └── js/                     # image_cropper.js, month_picker.js, portfolio_studio.js
├── docs/                       # Dokumentasi produk, teknis, dan pengembangan
├── docker-compose.yml          # Layanan RustFS S3-compatible object storage
├── requirements.txt            # Daftar dependensi Python terpinning
├── .env.example                # Template variabel environment
└── manage.py                   # Utilitas CLI manajemen Django
```

| Direktori / Komponen | Tanggung Jawab |
|---|---|
| `config/` | Pengaturan environment, daftar app, *middleware*, penyimpanan statis/media, database, dan *routing* URL utama |
| `apps/accounts/` | Autentikasi SSO UI (CAS 1.0/2.0/3.0), autentikasi admin email, `UserProfile`, pemetaan fakultas/prodi, dan dekorator RBAC |
| `apps/talents/` | Katalog keahlian & alias, penyuntingan profil wajib, direktori `/community/`, serta validator *slug*/tautan/DiceBear |
| `apps/projects/` | *Lifecycle* proyek 4-status, manajemen peran, algoritma pencocokan *skill*, dan rekrutmen *pull/push* atomik |
| `apps/execution/` | Evaluasi kolaborasi rekan tim (`PeerReview`) pada proyek berstatus `COMPLETED` |
| `apps/portfolio/` | Rendering `/@<slug>/`, *Showcase* `/showcase/`, editor karya & foto `4:3`, serta *Portfolio Studio* dengan *template engine* & sanitasi `nh3` |
| `apps/support/` | Pengajuan *Feedback* dan *HelpRequest* pengguna serta antrean *triage* pengelola |
| `apps/core/` | *Middleware* keamanan, notifikasi *in-app*, pengumuman, moderasi *takedown/restore*, pemroses gambar Pillow WebP, dan konsol `/manage/` |
| `templates/` & `static/` | Lapisan presentasi SSR, fragmen parsial HTMX, token desain Tailwind CSS v4, aset grafis, dan skrip klien |
| `docker-compose.yml` | Definisi kontainer **RustFS** untuk penyimpanan objek media S3-compatible |
