# Dokumentasi Produk — CampuMatch

> **CampuMatch** adalah platform kolaborasi proyek dan pembentukan tim lintas 18 fakultas Universitas Indonesia yang menghubungkan talenta mahasiswa berdasarkan kecocokan *Key Skills*, ketersediaan waktu mingguan, serta rekam karya dan ulasan rekan tim yang terverifikasi.

---

## 1. Gambaran Umum Produk (*Product Overview*)

### Latar Belakang Pengembangan
Kegiatan mahasiswa di tingkat universitas — seperti kompetisi ilmiah dan teknologi, Program Kreativitas Mahasiswa (PKM), proyek rintisan (*startup*), hingga proyek sosial — hampir selalu menuntut keahlian multidisiplin. Seorang mahasiswa dari Fakultas Ilmu Komputer yang membangun aplikasi kesehatan memerlukan rekan dari Kedokteran atau Kesehatan Masyarakat; tim lomba bisnis dari Fakultas Ekonomi & Bisnis membutuhkan pengembang produk dari Teknik atau Ilmu Komputer serta perancang komunikasi visual.

Meskipun kebutuhan kolaborasi lintas bidang sangat tinggi, proses pencarian rekan tim di kampus masih banyak dilakukan secara informal dan terfragmentasi melalui pesan di grup *chat*, unggahan cerita media sosial, atau jaringan pertemanan di dalam satu fakultas yang sama.

### Konteks Permasalahan
Dalam skenario komunikasi ad-hoc di grup *chat*:
- Informasi kebutuhan proyek tenggelam oleh percakapan harian sehingga sulit dicari ulang.
- Calon kontributor tidak memiliki standar untuk menampilkan keahlian inti dan kapasitas jam luangnya.
- Inisiator proyek kesulitan membandingkan kecocokan kandidat secara objektif, sementara mahasiswa dari fakultas lain yang tidak terhubung dengan lingkaran sosial tertentu sulit mengetahui adanya rekrutmen terbuka.
- Setelah proyek selesai, keterlibatan dan umpan balik kolaborasi antaranggota jarang terdokumentasi menjadi portofolio yang terstruktur.

### Problem Statement
Mahasiswa lintas 18 fakultas di Universitas Indonesia belum memiliki ruang kolaborasi terpadu yang menyatukan pencocokan keahlian terstruktur (*Key Skills*), transparansi ketersediaan waktu mingguan, mekanisme rekrutmen proyek dua arah yang terkendali, serta dokumentasi rekam karya dan evaluasi rekan tim dalam satu siklus produk.

### Product Vision
Menjadi ruang temu dan pembentukan tim lintas fakultas yang terpercaya bagi sivitas akademika Universitas Indonesia, di mana setiap kolaborasi dimulai dari kecocokan kompetensi yang jelas dan berakhir sebagai rekam karya yang dapat dibuktikan.

### Tujuan Pengembangan
1. Menyediakan direktori talenta dan direktori rekrutmen proyek terbuka yang mudah dicari lintas 18 fakultas dan program studi UI.
2. Menyederhanakan pencocokan antara kebutuhan peran proyek (maksimal 3 *Key Skills* per peran) dan profil keahlian mahasiswa.
3. Memberikan tata kelola rekrutmen yang jelas melalui siklus proyek 4-status (*Finite State Machine*) dan kontrol kapasitas slot tim.
4. Mengubah proyek yang telah selesai menjadi portofolio terverifikasi lengkap dengan ulasan rekan tim (*Peer Review*) dan galeri Pameran publik.

### Value Proposition
**CampuMatch** menyatukan *Talent Discovery*, *Project Recruitment*, *Peer Evaluation*, dan *Verified Portfolio Showcase* dalam satu alur kerja yang terhubung dengan identitas kampus (SSO UI) — menghilangkan proses rekrutmen yang tercecer dan memastikan setiap kontribusi proyek meninggalkan bukti karya nyata.

---

## 2. Analisis Permasalahan (*Problem Analysis*)

Berdasarkan desain fitur dan arsitektur aplikasi yang dibangun di repository, terdapat lima permasalahan utama yang diangkat oleh CampuMatch:

### Masalah 1: Pencarian Rekan Tim Lintas Fakultas Bersifat Informal dan Terkotak-kotak
1. **Kondisi:** Mahasiswa cenderung mencari rekan tim melalui kenalan di fakultas/jurusan yang sama atau menyebar pesan di grup *chat*.
2. **Pihak Terdampak:** Inisiator proyek yang butuh keahlian dari disiplin ilmu lain, serta mahasiswa dari luar lingkaran pergaulan tersebut yang ingin berkolaborasi.
3. **Mengapa Perlu Diselesaikan:** Masalah nyata di masyarakat (produk digital, riset sosial, bisnis) membutuhkan perspektif multidisiplin sejak tahap pembentukan tim.
4. **Dampak Jika Tidak Diselesaikan:** Tim terbentuk secara homogen, proyek batal karena tidak menemukan peran kunci (misalnya desainer atau analis bisnis), dan potensi kolaborasi lintas fakultas terbuang.
5. **Solusi CampuMatch:** Direktori Komunitas publik (`/community/`) dengan pencarian langsung berbasis nama, fakultas, prodi (termasuk pemetaan 331 kode organisasi UI), dan *Key Skills*, serta Direktori Rekrutmen terbuka (`/recruitments/`).

### Masalah 2: Ketidakjelasan Kualifikasi Keahlian dan Komitmen Waktu
1. **Kondisi:** Ajakan kolaborasi di media sosial sering kali tidak menyebutkan detail jam kerja mingguan maupun keahlian spesifik yang dibutuhkan; sebaliknya, profil pelamar di *chat* sulit dievaluasi cepat.
2. **Pihak Terdampak:** Ketua tim/inisiator proyek dan calon anggota tim yang memiliki jadwal kuliah padat.
3. **Mengapa Perlu Diselesaikan:** Ketidakcocokan jadwal dan ekspektasi *skill* adalah sumber utama kemacetan tim di tengah jalan.
4. **Dampak Jika Tidak Diselesaikan:** Proses wawancara informal memakan waktu lama atau tim mengalami *free-rider* dan keterlambatan karena perbedaan komitmen jam mingguan.
5. **Solusi CampuMatch:** Setiap profil wajib mencantumkan `weekly_available_hours` (0–40 jam/minggu) dan `availability_notes`, serta menyusun hingga 10 *Key Skills* terkurasi. Setiap peran proyek memiliki estimasi jam/minggu dan maksimal 3 *Key Skills* sehingga sistem dapat memeringkatkan kecocokan kandidat (`score_candidate_for_role`).

### Masalah 3: Rekrutmen Ad-Hoc Tanpa Struktur Status dan Kontrol Kapasitas
1. **Kondisi:** Proses pendaftaran anggota lewat formulir eksternal atau *chat* pribadi tidak terhubung dengan sisa kuota peran maupun status pembukaan/penutupan tim.
2. **Pihak Terdampak:** Inisiator proyek yang mengelola banyak pendaftar dan pelamar yang menunggu kepastian status lamarannya.
3. **Mengapa Perlu Diselesaikan:** Tanpa batas slot dan status yang jelas, kandidat dapat diterima ganda, melamar ke peran yang sudah penuh, atau tidak mendapat kabar penutupan rekrutmen.
4. **Dampak Jika Tidak Diselesaikan:** Kebingungan koordinasi tim, duplikasi anggota, dan pengalaman rekrutmen yang buruk.
5. **Solusi CampuMatch:** Siklus proyek 4-status (*FSM*: `DRAFT`, `OPEN_RECRUITMENT`, `CLOSED_RECRUITMENT`, `COMPLETED`) dengan rekrutmen *pull* (lamaran) dan *push* (undangan) yang mengunci kapasitas slot peran secara atomik dan mengirim notifikasi otomatis saat status berubah.

### Masalah 4: Tidak Adanya Bukti Rekam Kolaborasi Proyek yang Terverifikasi
1. **Kondisi:** Banyak proyek kompetisi, kepanitiaan, atau riset selesai tanpa dokumentasi terpusat dan tanpa testimoni kerja sama dari rekan setim.
2. **Pihak Terdampak:** Mahasiswa yang ingin membangun portofolio kredibel dan pihak eksternal (rekan baru, juri, atau perekrut) yang ingin menilai riwayat kolaborasi seseorang.
3. **Mengapa Perlu Diselesaikan:** Klaim pengalaman di CV sering kali sulit dibedakan antara kontribusi nyata dan klaim sepihak.
4. **Dampak Jika Tidak Diselesaikan:** Mahasiswa kehilangan rekam jejak kerja tim yang berharga, dan inisiator proyek berikutnya tetap tidak tahu bagaimana performa kerja calon anggota di proyek sebelumnya.
5. **Solusi CampuMatch:** Saat proyek berstatus `COMPLETED`, sistem menyinkronkan proyek tersebut menjadi `PortfolioProject` terverifikasi (tidak dapat diedit/dihapus sepihak) dan membuka `PeerReview` 360° yang tampil langsung di portofolio publik `/@<slug>/`.

### Masalah 5: Keterbatasan Ruang Personalisasi Portofolio yang Aman di Lingkungan Kampus
1. **Kondisi:** Mahasiswa bidang teknis dan desain sering ingin menampilkan karya dengan tata letak kustom, namun mengizinkan HTML/CSS bebas di platform web berisiko memicu serangan *Cross-Site Scripting (XSS)* atau kebocoran sesi.
2. **Pihak Terdampak:** Mahasiswa kreatif yang ingin menampilkan portofolio personal dan pengelola platform yang menjaga keamanan sistem.
3. **Mengapa Perlu Diselesaikan:** Portofolio kustom meningkatkan daya tarik profil sekaligus memberi fleksibilitas ekspresi tanpa mengorbankan keamanan pengguna lain.
4. **Dampak Jika Tidak Diselesaikan:** Pilihan tampilan menjadi terlalu kaku atau sistem rentan terhadap injeksi skrip berbahaya.
5. **Solusi CampuMatch:** Portfolio Studio (`/portfolio/edit/studio/`) yang menyediakan editor HTML/CSS dengan mesin templat khusus koleksi `projects`, sanitasi server via `nh3`, dan isolasi penuh melalui `iframe sandbox` serta *Content Security Policy* ketat.

> [!NOTE]
> **Transparansi Bukti Empiris:** Repository ini belum menyertakan laporan hasil wawancara, kuesioner/survei mahasiswa, maupun data metrik penggunaan lapangan. Seluruh analisis masalah di atas diturunkan dari konteks akademik DDP1 UI dan desain kebutuhan fungsional yang diimplementasikan di dalam kode sumber. Tim disarankan melengkapi bukti observasi atau hasil uji pengguna sebelum/saat presentasi evaluasi agar argumen masalah semakin kuat secara empiris.

---

## 3. Segmen Pengguna Sasaran (*Target User Segments*)

### 1. Inisiator Proyek (Ketua Tim / Penggagas Ide)
- **Karakteristik:** Mahasiswa aktif UI lintas fakultas (terautentikasi via SSO UI) yang memiliki ide lomba, proposal PKM/riset, *startup*, atau proyek sosial.
- **Kebutuhan Utama:** Merumuskan proyek dan daftar peran yang dibutuhkan secara ringkas, melihat kandidat yang cocok *skill*-nya, menyeleksi pelamar, serta menutup rekrutmen saat tim lengkap.
- **Kesulitan:** Kewalahan menyaring pesan masuk yang tidak terstruktur, tidak tahu siapa mahasiswa dari fakultas lain yang memiliki keahlian yang tepat.
- **Bagaimana CampuMatch Membantu:** Menyediakan formulir *Project Charter*, manajemen peran multi-slot, pemeringkatan kandidat otomatis per peran, fitur undang langsung (*push*), dan panel pelamar dalam satu halaman detail proyek.

### 2. Talenta / Kontributor Mahasiswa (Pencari Tim & Peluang Proyek)
- **Karakteristik:** Mahasiswa aktif UI dari berbagai program studi yang memiliki keahlian spesifik (teknologi, desain, bisnis, riset, *soft skill*) dan waktu luang tertentu setiap minggu.
- **Kebutuhan Utama:** Menunjukkan keahlian dan karya terbaiknya secara rapi, menemukan proyek terbuka yang relevan, melamar atau menerima undangan tim, dan mengumpulkan rekam karya terverifikasi.
- **Kesulitan:** Tidak mengetahui proyek lintas fakultas yang sedang membuka rekrutmen, serta sulit membangun portofolio kerja tim yang kredibel.
- **Bagaimana CampuMatch Membantu:** Memberikan profil publik `/@<slug>/` dengan 3 *Top Skills* dan maksimal 10 *Key Skills*, pelacakan status lamaran dan undangan di `/recruitments/my-recruitment/`, serta sinkronisasi otomatis proyek selesai ke portofolio.

### 3. Pengunjung Publik (Calon Kolaborator, Mentor, Juri, atau Perekrut)
- **Karakteristik:** Pihak eksternal maupun sivitas kampus yang belum login dan ingin menelusuri karya mahasiswa atau profil talenta.
- **Kebutuhan Utama:** Melihat direktori talenta, proyek terbuka, dan dokumentasi karya secara cepat tanpa hambatan login.
- **Kesulitan:** Karya mahasiswa sering tersimpan di dokumen lokal atau tautan terpisah-pisah.
- **Bagaimana CampuMatch Membantu:** Membuka akses baca publik untuk direktori `/community/`, daftar rekrutmen `/recruitments/`, halaman Pameran `/showcase/`, pengumuman `/announcements/`, serta profil publik `/@<slug>/` (dengan tetap menyembunyikan data privat seperti `contact_email` di direktori publik dan *draft* proyek).

### 4. Pengelola Platform (Admin & Super Admin Internal)
- **Karakteristik:** Operator platform CampuMatch yang masuk melalui autentikasi email dan kata sandi internal (terpisah dari akun mahasiswa SSO UI).
- **Kebutuhan Utama:** Menjaga kualitas konten publik, memelihara katalog *skill* dan kategori proyek resmi, menyiarkan pengumuman kampus, dan menindaklanjuti masukan serta permintaan bantuan pengguna.
- **Kesulitan:** Menangani penyalahgunaan konten, duplikasi *skill* bebas dari pengguna, dan pelacakan tiket bantuan.
- **Bagaimana CampuMatch Membantu:** Menyediakan konsol `/manage/` dengan fitur moderasi *soft-takedown/restore* beraudit (`ModerationAudit`), kurasi *skill* & kategori, *broadcast* pengumuman + *toggle* visibilitas, manajemen tiket bantuan (*triage* + `mailto`), dan manajemen akun Admin (khusus Super Admin).

---

## 4. Solusi Produk & Pemetaan Nilai (*Problem-Solution Fit*)

### Hubungan Masalah, Solusi, dan Fitur Pendukung

| User Problem | Proposed Solution | Supporting Features |
|---|---|---|
| Sulit menemukan rekan lintas 18 fakultas dengan keahlian spesifik | Direktori talenta & proyek terbuka yang dapat dicari lintas fakultas dan prodi | `/community/` (HTMX live search + *seeded random pagination*), `/recruitments/`, `org_mapper.py` (18 fakultas, 331 `kd_org`) |
| Ketidakpastian kesiapan waktu dan keahlian calon anggota | Profil terstandar dengan kapasitas jam mingguan dan matriks *Key Skills* terurut | `MandatoryProfileForm` (`weekly_available_hours` 0–40 + catatan), `UserSkill` (maks 10, 3 teratas = *Top Skills*), `SkillAlias` |
| Penyaringan pelamar yang tidak objektif dan lambat | Pencocokan deterministik antara *Key Skills* peran dan keahlian mahasiswa | `rank_candidates_for_role` & `score_candidate_for_role` (maks 3 *Key Skills* per peran) di tab rekomendasi kandidat |
| Rekrutmen kacau tanpa kontrol slot dan status yang jelas | Siklus hidup proyek 4-status (*FSM*) dengan rekrutmen *pull/push* atomik | `Project` FSM (`DRAFT` → `OPEN` ↔ `CLOSED` → `COMPLETED`), `ProjectStateAudit`, kontrol slot via `select_for_update` |
| Kontribusi tim sulit dibuktikan setelah proyek selesai | Sinkronisasi otomatis ke portofolio + ulasan rekan tim 360° tanpa edit sepihak | `sync_finished_project_to_portfolios`, `PeerReview` langsung terbit, lencana "Terverifikasi CampuMatch" |
| Ingin memamerkan karya proyek secara menarik dan aman | Editor portofolio dengan gambar 4:3, Pameran publik, serta Studio HTML/CSS terisolasi | `/portfolio/edit/`, `/showcase/`, `/portfolio/edit/studio/` (*CodeMirror 6*, templat Liquid kustom, sanitasi `nh3`, `iframe sandbox`) |

### Pemetaan Kebutuhan Pengguna ke Nilai Produk (*Feature-to-Value Mapping*)

| User Needs / Pain Points | CampuMatch Solution | User Value |
|---|---|---|
| Ingin profil cepat ditemukan sesuai keahlian utama | Matriks *Key Skills* terurut (*Top 3 Skills*) + katalog ber-alias | Mengurangi waktu perkenalan; keahlian inti langsung terlihat di kartu Komunitas dan profil publik |
| Ingin tahu jadwal calon rekan sebelum mengajak bergabung | Transparansi jam luang mingguan & catatan waktu luang | Mencegah miskomunikasi komitmen waktu setelah tim terbentuk |
| Ingin menjaga identitas akademik kampus yang sah | Autentikasi CAS SSO UI + pemetaan fakultas/prodi resmi UI | Memberi rasa percaya bahwa kolaborator merupakan bagian dari ekosistem kampus |
| Ingin merekrut secara aktif maupun pasif | Rekrutmen dua arah (*Apply* dengan *pitch* & *Invite* dari hasil pencocokan) | Tim lebih cepat terisi karena inisiator tidak hanya menunggu pelamar pasif |
| Ingin portofolio yang kredibel dan dapat dipamerkan | Proyek selesai otomatis masuk portofolio + *Peer Review* rekan tim + Pameran `/showcase/` | Mahasiswa mendapat bukti rekam kolaborasi nyata untuk keperluan lomba atau karier berikutnya |
| Ingin kebebasan desain portofolio tanpa risiko keamanan | Portfolio Studio dengan templat awal dan *sandbox iframe* CSP | Mahasiswa tetap bebas berkreasi dengan HTML/CSS sambil melindungi pengguna lain dari skrip berbahaya |

---

## 5. Modul & Fitur Utama (Implementasi Aktual)

Berikut seluruh modul dan fitur yang telah diverifikasi langsung pada kode sumber CampuMatch:

### Modul 1: Autentikasi Ganda & *Profile Gate* (`apps.accounts`)
- **Deskripsi Fitur:** Sistem autentikasi terpisah untuk pengguna kampus (`AccountRole.USER`) melalui protokol CAS 1.0/2.0/3.0 SSO UI dan pengelola internal (`ADMIN` / `SUPER_ADMIN`) melalui formulir email/kata sandi. Dilengkapi mode `dev-login` khusus pengembangan lokal (`DEBUG=True` dan `SSO_UI_DEV_LOGIN=True`).
- **Tujuan:** Memisahkan hak akses mahasiswa dan pengelola internal serta memastikan data wajib pengguna terisi sebelum berkolaborasi.
- **Alur Kerja Pengguna:**
  1. Pengguna membuka `/accounts/login/` dan memilih masuk lewat SSO UI (atau tab Email untuk Admin).
  2. Setelah tiket CAS tervalidasi di `/accounts/callback/`, `sync_sso_user` membuat/memperbarui `User` dan `UserProfile` serta menghasilkan `slug` bawaan.
  3. Pengguna mahasiswa diarahkan ke `/talents/edit/`. Selama `is_profile_complete` bernilai `False`, menu *Portofolio Studio*, *Rekrutmen Saya*, *Beri Feedback*, dan *Minta Bantuan* di *navbar* dan *sidebar* dikunci (*Profile Gate*) dan muncul modal pengingat yang dapat ditutup.
- **Aturan Bisnis:**
  - Akun `ADMIN` / `SUPER_ADMIN` ditolak jika mencoba login via CAS SSO UI (`ADMIN_ACCOUNT_CONFLICT`).
  - Akun pengelola internal tidak memiliki `slug` publik, portofolio, maupun akses fitur kolaborasi (`user_role_required` mengembalikan HTTP 403).
  - Rute privat (`/talents/`, `/portfolio/edit/`, `/manage/`, `/notifications/`, `/support/`) dilindungi oleh `CampuMatchSecurityAndAuthMiddleware`.
- **Input & Output:** Tiket CAS / kredensial admin + data profil wajib → sesi login Django terautentikasi + akses penuh dasbor.
- **Keterkaitan Modul:** Menjadi gerbang utama bagi seluruh modul kolaborasi (`talents`, `projects`, `portfolio`, `support`) dan konsol `manage`.
- **Status Implementasi:** **Selesai** (CAS client stdlib, sinkronisasi user, *Dev Login*, *Profile Gate*, dan RBAC 3 tingkat berfungsi penuh).

### Modul 2: Profil Talenta, Avatar & Matriks *Key Skills* (`apps.talents`)
- **Deskripsi Fitur:** Halaman pengelolaan profil wajib (`/talents/edit/`) mencakup handle unik `/@<slug>/` dengan pengecekan ketersediaan *live* via HTMX, fakultas dan program studi dari daftar 18 fakultas & 331 kode organisasi UI, email kontak, jam luang mingguan (0–40 jam), pilihan avatar (24 preset ilustrasi CC0 1.0 DiceBear v9 atau unggah foto 1:1 dengan *cropper* kanvas), serta pengelolaan hingga 10 *Key Skills*.
- **Tujuan:** Menyediakan profil terstandar yang memuat informasi kompetensi dan kesiapan waktu mahasiswa secara akurat.
- **Alur Kerja Pengguna:**
  1. Pengguna mengisi/mengubah data wajib dan memilih avatar (ilustrasi DiceBear atau foto *crop* 1:1 yang dikonversi menjadi WebP 512×512 tanpa EXIF).
  2. Pengguna menambahkan *Key Skills* lewat kolom pencarian *autocomplete* HTMX (`/talents/skills/search/`). Jika keahlian atau alias ada di katalog, sistem memetakannya ke entri kanonik `Skill`; jika belum ada, sistem membuat entri baru dengan `is_verified=False`.
  3. Pengguna mengurutkan *Key Skills* via *drag-and-drop* atau tombol naik/turun HTMX; 3 posisi teratas otomatis menjadi *Top Skills* (`display_order < 3`).
- **Aturan Bisnis:**
  - `slug` harus 3–30 karakter huruf kecil/angka/`. _ -`, tidak diawali/diakhiri titik, tidak mengandung `..`, dan tidak masuk daftar `RESERVED_SLUGS`.
  - Maksimal `MAX_USER_SKILLS = 10` per pengguna; penghapusan keahlian otomatis memadatkan kembali `display_order`.
  - Unggahan gambar hanya menerima JPG/PNG/WebP maksimal 8 MB.
- **Input & Output:** Form profil wajib, file gambar avatar, nama keahlian, urutan UUID *skill* → `UserProfile` lengkap, file `avatars/<uuid>.webp`, dan daftar `UserSkill` terurut.
- **Keterkaitan Modul:** Data *Key Skills* dan `weekly_available_hours` dipakai langsung oleh mesin pencocokan (`apps.projects.matching`) dan direktori `/community/`.
- **Status Implementasi:** **Selesai**.

### Modul 3: Direktori Komunitas Kampus (`/community/`, `apps.talents`)
- **Deskripsi Fitur:** Direktori publik profil mahasiswa aktif UI dengan pencarian *live* HTMX, pembaruan URL browser (`HX-Push-Url`), serta pengacakan urutan profil berbasis `seed` pada paginasi (10 kartu per halaman).
- **Tujuan:** Memudahkan pencarian talenta lintas fakultas dan memberi visibilitas adil bagi seluruh mahasiswa (tidak hanya yang mendaftar paling awal).
- **Alur Kerja Pengguna:** Pengunjung (anonim atau login) membuka `/community/`, mengetik kata kunci (nama, *handle*, *headline*, bio, fakultas, prodi, atau keahlian) untuk menyaring kartu talenta, atau menekan tombol acak (`shuffle=1`) untuk mendapatkan *seed* urutan baru, lalu membuka profil lengkap via tautan `Kunjungi` (`/@<slug>/`).
- **Aturan Bisnis:** Hanya menampilkan akun `AccountRole.USER` yang `is_active=True`, memiliki `slug`, dan `is_portfolio_taken_down=False`. Email kontak dan jam/minggu tidak diekspos pada kartu direktori publik ini sesuai aturan privasi di kode.
- **Input & Output:** Parameter `q`, `seed`, `page`, `shuffle` → daftar kartu profil dengan 3 *Top Skills* via SSR atau fragmen HTMX `community_results.html`.
- **Keterkaitan Modul:** Terhubung langsung ke `public_profile_view` (`/@<slug>/`).
- **Status Implementasi:** **Selesai**.

### Modul 4: Manajemen Proyek & Siklus 4-Status *FSM* (`apps.projects`)
- **Deskripsi Fitur:** Pembuatan *Project Charter* (`/recruitments/create/`), pengelolaan peran multi-slot, direktori rekrutmen publik (`/recruitments/`), dasbor detail proyek bertab (`overview`, `members`, `applicants`, `reviews`, `settings`), dan transisi status berbasis *Finite State Machine* (FSM).
- **Tujuan:** Mengatur siklus hidup proyek dari tahap konsep hingga selesai secara tertib dan dapat diaudit.
- **Alur Kerja Pengguna:**
  1. Inisiator membuat proyek (`DRAFT`) dengan judul, kategori (autofill dari `CategoryRecommendation` atau teks bebas), rumusan masalah, target luaran, dan tanggal target selesai.
  2. Di tab `settings`, inisiator menambahkan peran (`ProjectRole`: nama peran, slot ≥ 1, estimasi jam/minggu, dan maksimal 3 *Key Skills*).
  3. Inisiator mempublikasikan proyek ke `OPEN_RECRUITMENT` (syarat: memiliki ≥ 1 peran dengan slot ≥ 1 dan profil lengkap).
  4. Selama `DRAFT` atau `OPEN_RECRUITMENT`, inisiator masih bisa mengubah *charter* dan peran. Ketika berpindah ke `CLOSED_RECRUITMENT`, suntingan proyek dikunci dan seluruh lamaran/undangan `PENDING` otomatis ditolak. Inisiator dapat membuka kembali (`reopen`) atau menandai selesai (`complete` → `COMPLETED`).
- **Aturan Bisnis:**
  - Hanya inisiator yang dapat mengedit, mengelola peran, melihat tab `applicants` & `settings`, atau memicu transisi FSM.
  - Proyek hanya dapat dihapus saat `DRAFT`, atau saat `OPEN_RECRUITMENT` apabila belum memiliki anggota aktif.
  - Anggota aktif hanya dapat keluar atau dikeluarkan oleh inisiator selama status proyek `OPEN_RECRUITMENT`.
  - Setiap transisi status dicatat pada tabel `ProjectStateAudit`.
- **Input & Output:** Data proyek, definisi peran, aksi transisi (`publish`, `close`, `reopen`, `complete`) → entitas `Project`, `ProjectRole`, `ProjectStateAudit`.
- **Keterkaitan Modul:** Memicu `sync_finished_project_to_portfolios` (`apps.portfolio`) dan membuka `PeerReview` (`apps.execution`) ketika transisi ke `COMPLETED` dijalankan.
- **Status Implementasi:** **Selesai**.

### Modul 5: Pencocokan Kandidat & Rekrutmen Dua Arah (`apps.projects`)
- **Deskripsi Fitur:** Mesin pemeringkatan kandidat per peran (`matching.py`) serta mekanisme rekrutmen *Pull* (kandidat melamar peran dengan *pitch*) dan *Push* (inisiator mengundang kandidat dari daftar rekomendasi).
- **Tujuan:** Mempertemukan peran proyek dan talenta yang paling sesuai keahliannya tanpa risiko *race condition* atau kelebihan kuota slot.
- **Alur Kerja Pengguna:**
  - **Alur Pull (Pelamar):** Talenta melihat peran terbuka di `/recruitments/<uuid>/`, mengirim lamaran beserta *pitch* (maks 500 karakter), dan dapat memantau atau menarik lamaran di `/recruitments/my-recruitment/`. Inisiator menerima atau menolak lamaran di tab `applicants`.
  - **Alur Push (Inisiator):** Pada peran terbuka, inisiator membuka rekomendasi kandidat (`/recruitments/roles/<role_id>/matches/`) yang mengurutkan hingga 20 kandidat berdasarkan jumlah *Key Skills* yang cocok (`matched_count`), rasio kecocokan (`match_ratio`), dan jam luang mingguan (`available_hours`), lalu mengirim undangan peran. Kandidat merespons undangan di `/recruitments/my-recruitment/`.
- **Aturan Bisnis:**
  - Inisiator tidak dapat melamar atau diundang ke proyeknya sendiri; pengguna dengan keanggotaan aktif pada proyek tidak dapat melamar/diundang lagi.
  - Dalam satu proyek, seorang pengguna hanya boleh memiliki maksimal 1 lamaran `PENDING` dan 1 undangan `PENDING` pada peran terkait.
  - Saat lamaran diterima atau undangan disetujui (`_admit_member`), sistem mengunci baris database dengan `select_for_update()`, memastikan slot belum penuh, membuat `ProjectMembership(is_active=True)`, dan otomatis membatalkan/menolak lamaran/undangan `PENDING` lain milik pengguna tersebut pada proyek yang sama.
- **Input & Output:** `pitch` lamaran, `message` undangan, keputusan `accept`/`decline` → `ProjectApplication`, `ProjectInvitation`, `ProjectMembership`, serta notifikasi ke pihak terkait.
- **Keterkaitan Modul:** Mengonsumsi data `UserSkill` & `UserProfile` (`talents`/`accounts`) dan mengirim pemberitahuan melalui `apps.core.notifications`.
- **Status Implementasi:** **Selesai** untuk alur lamaran, undangan, dan rekomendasi kandidat bagi inisiator (`rank_candidates_for_role`). Catatan: fungsi `rank_roles_for_candidate` untuk rekomendasi peran bagi pelamar tersedia di `apps/projects/matching.py`, namun belum memiliki rute/tampilan UI (*Parsial / Backend-Only*).

### Modul 6: Evaluasi Rekan Tim 360° & Sinkronisasi Portofolio (`apps.execution` & `apps.portfolio`)
- **Deskripsi Fitur:** Ulasan kolaborasi subjektif antaranggota tim (`PeerReview`) dan sinkronisasi otomatis proyek selesai menjadi item portofolio terverifikasi.
- **Tujuan:** Menghasilkan bukti rekam kolaborasi yang objektif dan dapat dilihat oleh publik setelah proyek benar-benar rampung.
- **Alur Kerja Pengguna:**
  1. Saat inisiator menandai proyek `COMPLETED`, sistem otomatis memanggil `sync_finished_project_to_portfolios(project)` untuk membuat `PortfolioProject` bertautan (`source_project`) bagi inisiator (peran bawaan `Leader`) dan setiap anggota aktif (peran sesuai `ProjectRole.title`).
  2. Tab `Peer Review` (`?section=reviews`) aktif bagi seluruh anggota tim; setiap anggota dapat menulis ulasan (10–1000 karakter) untuk setiap rekan tim lainnya tanpa batas waktu penutupan.
  3. Ulasan yang dikirim (`is_revealed=True`) langsung diterbitkan pada profil publik `/@<slug>/` milik penerima ulasan dan pada halaman detail Pameran proyek terkait.
- **Aturan Bisnis:**
  - Satu pasang `(project, reviewer, reviewee)` hanya boleh memiliki maksimal 1 `PeerReview`, dan pengguna dilarang menilai diri sendiri (`CheckConstraint` database).
  - Item `PortfolioProject` hasil sinkronisasi bersifat *read-only* terhadap pengeditan teks atau penghapusan oleh pemiliknya (hanya dapat disembunyikan dari publik/Pameran atau ditambah foto dokumentasi).
- **Input & Output:** Komentar ulasan 10–1000 karakter → `PeerReview`, `PortfolioProject` terverifikasi, dan notifikasi `PEER_REVIEW_OPEN` / `PEER_REVIEW_REVEALED`.
- **Keterkaitan Modul:** Menghubungkan `apps.projects` (`COMPLETED`), `apps.execution`, `apps.portfolio`, dan `apps.core.notifications`.
- **Status Implementasi:** **Selesai** (catatan: model `Milestone` sebelumnya pernah ada di migrasi awal namun telah dihapus pada migrasi `execution/0002`, sehingga alur eksekusi saat ini berfokus pada penyelesaian proyek dan *Peer Review*).

### Modul 7: Portofolio Publik, Editor Karya & Pameran (`/showcase/`, `apps.portfolio`)
- **Deskripsi Fitur:** Halaman profil publik `/@<slug>/`, editor pengelolaan identitas dan proyek portofolio (`/portfolio/edit/`), serta direktori Pameran Karya publik (`/showcase/` dan `/showcase/<uuid>/`).
- **Tujuan:** Memungkinkan mahasiswa menyusun etalase karya gabungan (proyek manual maupun proyek terverifikasi CampuMatch) dan memamerkannya di galeri publik.
- **Alur Kerja Pengguna:**
  1. Di `/portfolio/edit/`, pengguna memperbarui *headline*, *bio*, tautan LinkedIn/Website, menyusun ulang urutan proyek, menambah/mengedit proyek manual (dengan pemilih bulan-tahun), atau mengunggah hingga 5 foto dokumentasi rasio `4:3` per proyek.
  2. Pengguna mengatur visibilitas per proyek: tampil/sembunyi dari profil publik (`is_visible`), dan ikut/keluar dari Pameran (`hide_from_showcase`).
  3. Di `/showcase/`, pengunjung publik dapat mencari karya dan membuka pratinjau detail karya dalam modal HTMX (atau halaman penuh jika diakses langsung).
- **Aturan Bisnis:**
  - Proyek hanya dapat ditampilkan di Pameran (`/showcase/`) jika `is_visible=True`, `hide_from_showcase=False`, memiliki minimal 1 foto dokumentasi (`PortfolioProjectImage`), akun berstatus aktif, dan tidak sedang di-*takedown*.
  - Menghapus foto terakhir pada proyek portofolio otomatis menyembunyikannya dari Pameran.
  - Setiap foto yang diunggah divalidasi (JPG/PNG/WebP, maks 8 MB), di-crop rasio `4:3` (maks lebar 1200 px), dibersihkan metadata EXIF-nya, dan disimpan sebagai WebP.
- **Input & Output:** Identitas portofolio, item proyek, foto `4:3`, kata kunci pencarian → halaman `/@<slug>/`, kartu & modal `/showcase/`.
- **Keterkaitan Modul:** Mengambil *Top Skills* & daftar keahlian dari `talents`, proyek terverifikasi dari `projects`, serta ulasan dari `execution`.
- **Status Implementasi:** **Selesai**.

### Modul 8: Portfolio Studio Kustom HTML/CSS (`/portfolio/edit/studio/`, `apps.portfolio`)
- **Deskripsi Fitur:** Editor kode 3-panel berbasis CodeMirror 6 (Panel Skema Data & Templat Awal, Editor HTML/CSS dengan *syntax highlighting* & *autocomplete*, dan Panel *Live Preview* terisolasi) untuk mengubah tampilan daftar proyek di halaman publik `/@<slug>/` ketika mode diatur ke `CUSTOM_HTML`.
- **Tujuan:** Memberikan kebebasan desain tampilan karya portofolio secara kreatif dengan isolasi keamanan penuh.
- **Alur Kerja Pengguna:**
  1. Pengguna membuka `/portfolio/edit/studio/` (atau mengaktifkan mode `CUSTOM_HTML` di `/portfolio/edit/`).
  2. Pengguna memilih salah satu dari 3 templat awal (`Minimalist Cards`, `Editorial List`, `Visual Grid`) atau menulis HTML (dengan sintaks `{% for project in projects %}`, `{% if ... %}`, `{{ project.title }}`) dan CSS kustom.
  3. Perubahan mengirim request JSON ke `/portfolio/edit/studio/preview/` untuk dikompilasi oleh mesin templat Python terbatas, disanitasi oleh `nh3`, dan dirender ulang di `iframe sandbox` secara *real-time*.
  4. Pengguna menyimpan hasilnya via `/portfolio/edit/studio/save/` atau mereset templat via `/portfolio/edit/studio/reset/`.
  5. Ketika pengunjung membuka `/@<slug>/` pada mode `CUSTOM_HTML`, sistem merender dokumen terisolasi `public_profile_custom.html` dengan `iframe` *full-viewport*.
- **Aturan Bisnis:**
  - Koleksi variabel yang diikat bersifat *projects-only* (`PROJECT_DATA_SCHEMA`: `projects` beserta `title`, `description`, `role`, `timeframe`, `is_ongoing`, `is_verified`, `url`, `url_label`, `cover`, `images`, `reviews`).
  - Batas aman mesin templat: ukuran templat maks 128 KB, hasil render/HTML maks 256 KB, CSS maks 128 KB, maks 1.500 node AST, kedalaman *nesting* maks 6, iterasi *loop* maks 500.
  - Tag berbahaya (`<script>`, `<iframe>`, `<svg>`, `<object>`, dsb.), `@import` CSS, dan `javascript:` diblokir; `iframe` publik memakai `sandbox="allow-popups allow-popups-to-escape-sandbox"` dan meta CSP tanpa skrip.
  - Rute `/portfolio/raw/<slug>/` sengaja dinonaktifkan (*soft-disabled* mengembalikan HTTP 404).
- **Input & Output:** Kode HTML templat, CSS, mode tampilan → `srcdoc` terisolasi, diagnostik error baris/kolom, pembaruan `PortfolioPage`.
- **Keterkaitan Modul:** Membaca proyek yang terlihat beserta foto dan ulasannya (`serialize_projects_for_custom_template`).
- **Status Implementasi:** **Selesai** (rute `raw/` sengaja dinonaktifkan).

### Modul 9: Notifikasi In-App & Pengumuman Kampus (`apps.core`)
- **Deskripsi Fitur:** Feed notifikasi pengguna (`/notifications/`) dengan indikator jumlah belum dibaca di *navbar*, tandai baca satuan/semua, serta halaman Pengumuman Kampus publik (`/announcements/`).
- **Tujuan:** Menjaga pengguna tetap terinformasi atas setiap kejadian penting rekrutmen, evaluasi, moderasi, dan informasi resmi pengelola.
- **Alur Kerja Pengguna:** Pengguna melihat *badge* jumlah notifikasi di *navbar*, membuka `/notifications/`, lalu mengklik notifikasi untuk menandai telah dibaca (`POST`) dan langsung diarahkan ke halaman tujuan (`target_url`). Pengunjung juga dapat membaca pengumuman di `/announcements/` selama `SiteConfig.announcements_enabled=True`.
- **Aturan Bisnis:** Notifikasi terisolasi ketat per pemilik (upaya menandai baca notifikasi milik orang lain mengembalikan HTTP 404); redirect `target_url` divalidasi dengan `url_has_allowed_host_and_scheme`.
- **Status Implementasi:** **Selesai**.

### Modul 10: Masukan, Bantuan & Konsol Pengelola (`/support/` & `/manage/`)
- **Deskripsi Fitur:**
  - **Sisi Pengguna (`/support/`):** Halaman *Beri Feedback* satu arah (`BUG`, `FEATURE`, `UX`, `OTHER`) dan *Minta Bantuan* dua arah (`ACCOUNT`, `PROFILE`, `RECRUITMENT`, `PORTFOLIO`, `OTHER`) dengan *autofill* email kontak.
  - **Sisi Pengelola (`/manage/`):** Ringkasan metrik operasional, kelola Pengumuman & *Broadcast*, Moderasi *soft-takedown/restore* Proyek & Portofolio dengan riwayat `ModerationAudit`, Kurasi Katalog *Skill* (verifikasi *skill* usulan pengguna) & Rekomendasi Kategori, Daftar *Feedback*, *Triage* Permintaan Bantuan (status `OPEN`/`IN_PROGRESS`/`RESOLVED`, catatan admin, tautan `mailto:`), dan Manajemen Akun Admin/Super Admin (khusus `SUPER_ADMIN`).
- **Aturan Bisnis:**
  - Seluruh rute `/manage/` dibatasi oleh `@admin_required` atau `@superadmin_required`.
  - Pembaruan akun internal menjaga agar minimal selalu ada 1 `SUPER_ADMIN` yang aktif.
  - *Takedown* proyek/portofolio wajib disertai alasan, dicatat permanen di `ModerationAudit`, dan mengirim notifikasi ke pemiliknya.
- **Status Implementasi:** **Selesai** (tindak lanjut email dari tiket bantuan dilakukan manual oleh admin melalui tautan `mailto:` yang dihasilkan sistem, bukan pengiriman SMTP otomatis).

---

## 6. Keunikan & Diferensiasi Produk

CampuMatch dirancang bukan sekadar papan pengumuman lowongan proyek atau pembuat CV statis, melainkan penghubung utuh antara proses pembentukan tim dan pembuktian hasil kolaborasi.

| Aspek | Pendekatan Umum (Grup Chat / Broadcast / Form Ad-Hoc) | CampuMatch |
|---|---|---|
| **Cakupan Jaringan** | Terbatas pada anggota grup atau lingkaran satu fakultas | Direktori terbuka lintas 18 fakultas & 331 kode organisasi UI dengan login SSO UI |
| **Kesiapan Kolaborator** | Tidak terstruktur; baru diketahui setelah wawancara atau tim berjalan | *Key Skills* terkurasi (maks 10, 3 *Top Skills*), estimasi jam luang mingguan (0–40 jam), dan catatan waktu tersedia sejak awal |
| **Pencocokan Kandidat** | Penyaringan manual satu per satu | Pemeringkatan kandidat otomatis berbasis irisan *Key Skills* peran (maks 3 *skill* inti) + rasio kecocokan + jam luang |
| **Kontrol Rekrutmen** | Rawan kelebihan slot, pesan tenggelam, status tim tidak jelas | Siklus proyek 4-status (*FSM*), rekrutmen *pull* & *push* dengan penguncian slot atomik di database |
| **Rekam Karya & Testimoni** | Tercecer atau klaim sepihak di CV pribadi | Proyek `COMPLETED` otomatis masuk portofolio tim dengan lencana terverifikasi dan *Peer Review* 360° yang tidak dapat dihapus/diedit sepihak |
| **Kustomisasi Portofolio** | Kaku atau mengharuskan hosting situs pribadi terpisah | Menyediakan mode kartu standar sekaligus **Portfolio Studio** (HTML/CSS ter-sandbox dengan data proyek terintegrasi) |

---

## 7. Alur Penggunaan Utama (*User Journey*)

Berikut alur lengkap penggunaan CampuMatch mulai dari pengguna masuk hingga hasil kolaborasi tampil di portofolio dan Pameran publik:

```mermaid
flowchart TD
    A["Pengguna Kampus Masuk via SSO UI / Dev Login"] --> B{"Profil Wajib Lengkap?"}
    B -- "Belum" --> C["Lengkapi Profil di /talents/edit/ (Profile Gate Aktif)"]
    C --> D["Susun Key Skills (maks 10, Top 3) & Portofolio Awal"]
    B -- "Sudah" --> D

    D --> E{"Peran dalam Kolaborasi"}
    E -- "Inisiator Proyek" --> F["Buat Project Charter (DRAFT) & Tambah Peran (maks 3 Key Skills/peran)"]
    F --> G["Publikasikan Proyek (OPEN_RECRUITMENT)"]
    G --> H["Lihat Rekomendasi Kandidat & Undang (Push) atau Tinjau Pelamar (Pull)"]

    E -- "Kontributor / Talenta" --> I["Jelajahi Direktori /recruitments/ atau /community/"]
    I --> J["Lamar Peran dengan Pitch (Pull) atau Terima Undangan (Push)"]

    H --> K["Penerimaan Atomik -> ProjectMembership Aktif & Notifikasi"]
    J --> K

    K --> L["Tutup Rekrutmen (CLOSED_RECRUITMENT) & Jalankan Proyek"]
    L --> M["Tandai Proyek Selesai (COMPLETED)"]
    M --> N["Auto-Sync ke PortfolioProject Terverifikasi & Buka Peer Review 360"]
    N --> O["Anggota Tim Saling Menulis Ulasan (Direct Publish)"]
    O --> P["Unggah Foto Dokumentasi 4:3 (opsional untuk Pameran /showcase/)"]
    P --> Q["Publikasi di Profil /@slug/ (Kartu Standar atau Custom HTML Studio)"]
```

---

## 8. Ruang Lingkup & Keterbatasan Produk

Untuk menjaga transparansi evaluasi, berikut pemisahan status fungsionalitas berdasarkan kode aktual:

### Fitur yang Sudah Tersedia Penuh (*Implemented*)
- Autentikasi ganda (SSO UI CAS 1.0/2.0/3.0, Admin internal, dan `dev-login` mode debug) beserta *Profile Gate*.
- Manajemen profil wajib, 18 fakultas & 331 kode organisasi UI, avatar DiceBear CC0 / unggah foto `1:1` WebP, dan matriks *Key Skills* (maks 10, 3 *Top Skills*) dengan katalog alias.
- Direktori Komunitas (`/community/`), Direktori Rekrutmen (`/recruitments/`), dan Pameran Karya (`/showcase/`).
- Siklus Proyek 4-status (*FSM*) dengan jejak audit, rekrutmen *pull/push* atomik, dan pemeringkatan kandidat untuk inisiator (`rank_candidates_for_role`).
- Sinkronisasi otomatis proyek `COMPLETED` ke portofolio, *Peer Review* 360° langsung terbit, Editor Portofolio (foto `4:3` WebP maks 5/proyek), dan Portfolio Studio HTML/CSS ter-*sandbox* (CodeMirror 6 + 3 templat awal + sanitasi `nh3`).
- Notifikasi *in-app*, Pengumuman kampus, kanal Support (*Feedback* & *HelpRequest*), serta Konsol Admin `/manage/` lengkap.

### Fitur Parsial, *Backend-Only*, atau Sengaja Dinonaktifkan
1. **Rekomendasi Proyek untuk Pelamar (`rank_roles_for_candidate`):** Fungsi *matching* untuk mengurutkan proyek terbuka yang cocok bagi profil seorang mahasiswa sudah tersedia dan teruji di `apps/projects/matching.py`, tetapi belum dihubungkan ke halaman UI/route khusus bagi pencari proyek (*backend-only*).
2. **Rute Portofolio Kustom Mentah (`/portfolio/raw/<slug>/`):** Sengaja dinonaktifkan (*soft-disabled* mengembalikan HTTP 404) demi keamanan; tampilan HTML kustom disajikan secara aman melalui *sandboxed `iframe srcdoc`* di `/@<slug>/`.
3. **Pengiriman Email Bantuan Otomatis:** `HelpRequest` menyediakan tombol `mailto:` bagi admin untuk membalas lewat klien email masing-masing; tidak ada integrasi pengiriman email SMTP otomatis dari dalam aplikasi saat status tiket berubah (di production `EMAIL_BACKEND` disetel ke SMTP Django standar, tetapi tidak ada pemanggilan `send_mail` di modul `support`).

### Keterbatasan Sistem & Di Luar Ruang Lingkup
- **Tidak Ada Manajemen Tugas / *Milestone* Internal:** Model `Milestone` telah dihapus pada migrasi `execution/0002`, dan sistem tidak menyediakan papan *task*, penyimpanan berkas kerja tim, maupun *real-time chat* di dalam aplikasi (koordinasi pengerjaan diasumsikan dilakukan di alat eksternal pilihan tim setelah terbentuk; catatan: salinan teks di halaman `landing.html` masih sempat menyebut kata "milestone" dan "tiga status" yang perlu diselaraskan tim dengan implementasi 4-status aktual).
- **Keterbatasan Infrastruktur Database Saat Ini:** Konfigurasi bawaan menggunakan SQLite (`db.sqlite3`) yang cocok untuk skala proyek DDP1/deployment *single-instance*, namun akan membutuhkan migrasi ke PostgreSQL jika dioperasikan dengan konkurensi tulis tinggi di beberapa *worker/node* terpisah.
- **Ketergantungan CDN Eksternal di Frontend:** Library HTMX (`unpkg.com`), Alpine.js (`cdn.jsdelivr.net`), Google Fonts, CodeMirror 6 (`esm.sh`), dan DiceBear API (`api.dicebear.com`) dimuat melalui CDN eksternal, kecuali jika CodeMirror gagal dimuat di Studio maka editor otomatis melakukan *fallback* ke `<textarea>` lokal.
