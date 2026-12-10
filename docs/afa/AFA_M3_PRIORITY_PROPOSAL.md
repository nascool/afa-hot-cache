# AFA M3 Priority Proposal

Dokumen ini merangkum usulan kerja untuk M3 berdasarkan posisi proyek saat ini.

Dokumen ini **bukan** pengganti handoff atau strategy resmi. Fungsinya adalah menjaga fokus agar agen baru tidak mencampur prioritas utama dengan pekerjaan arsitektur yang boleh ditunda.

## Baseline Yang Dipakai

Baseline ini harus dianggap benar sampai ada bukti baru:

```text
Azure managed disk saat ini masih menyimpan M3 251 GB
MODELSTORE Drive = 400 GB durable target untuk AFA/M3
BusinessDrive Drive = 100 GB boundary terpisah
GitHub = source/manifests/docs/tests, bukan model storage
rclone di Azure VM = sudah ada
rclone.conf di Azure VM = sudah staged
remote Drive = MODELSTORE_DRIVE aktif
Google Drive on Azure = PROVEN_WITH_SHARED_CLIENT
copy 251 GB = RUNNING pada JOB_RCLONE_COPY_M3_20260831T035448Z
M3_ALIVE prior evidence = PASS
UNKNOWN formal gate = NOT_YET_VALIDATED
```

## Urutan Prioritas Resmi

```text
P1. Pindahkan M3 keluar dari Azure managed disk ke durable target agar storage billing Azure tidak menjadi beban tetap
P2. Pastikan M3 sehat untuk produksi
P3. Bentuk tiga agen M3 yang sesuai misi AFA
```

## P1 — Prioritas Utama: Pindahkan M3 Dari Azure Storage Billing

### Kenapa ini prioritas utama

- Azure managed disk adalah cache mahal yang terus menimbulkan biaya storage bulanan.
- MODELSTORE Drive 400 GB sudah ditetapkan sebagai target durable utama untuk AFA/M3.
- Selama M3 masih hanya aman di Azure managed disk, biaya tetap berjalan walau compute dimatikan.
- Memindahkan model ke durable target yang benar mengurangi ketergantungan pada satu provider.

### Kenapa tidak boleh jalankan copy kedua sekarang

- Copy `251 GB` sudah berjalan di VM dengan `JOB_ID=JOB_RCLONE_COPY_M3_20260831T035448Z`.
- Menjalankan copy kedua ke target path yang sama akan membuat evidence dan status menjadi kacau.
- Klaim durable tetap belum boleh dibuat sampai `summary.json` dan `verification.json` menunjukkan hasil akhir PASS.

### Checklist P1

- [x] Nyalakan VM hanya saat diperlukan untuk proof/copy.
- [x] Konfigurasi OAuth remote `MODELSTORE_DRIVE` di Azure VM.
- [x] Pastikan `rclone listremotes` menampilkan `MODELSTORE_DRIVE:`.
- [x] Jalankan listing read-only ke root target.
- [x] Jalankan small-file roundtrip proof.
- [x] Verifikasi hash atau read-back file proof.
- [x] Hapus file proof.
- [x] Setelah proof lolos, mulai copy MiniMax M3 ke `MODELSTORE_DRIVE`.
- [ ] Tunggu `JOB_RCLONE_COPY_M3_20260831T035448Z` selesai.
- [ ] Baca `summary.json` dan `verification.json` dari `JOB_ROOT`.
- [ ] Verifikasi jumlah shard payload dan total bytes payload di target durable.
- [ ] Pastikan `ready_for_durable_claim = true`.
- [ ] Tandai Azure managed disk bukan lagi satu-satunya lokasi durable.
- [ ] Putuskan apakah Azure managed disk tetap dipertahankan sementara atau bisa dilepas untuk menghentikan storage billing.

### Output minimum P1

- evidence bahwa `MODELSTORE_DRIVE` siap
- evidence bahwa job copy `251 GB` benar-benar dijalankan dengan `JOB_ID` yang jelas
- evidence akhir bahwa `MiniMax M3` sudah ada di target durable
- keputusan jelas apakah Azure managed disk masih dipertahankan sementara atau bisa dilepas

### Handoff Singkat Saat Copy Masih Berjalan

Catatan minimum yang harus dibawa agen berikutnya:

```text
JOB_ID    = JOB_RCLONE_COPY_M3_20260831T035448Z
JOB_ROOT  = /var/lib/afa/jobs/JOB_RCLONE_COPY_M3_20260831T035448Z
STATUS    = COPY RUNNING
CHECKER   = scripts/afa/remote/azure_rclone_copy_m3_status.ps1
JANGAN    = start copy kedua, ubah rclone.conf, deallocate VM
```

## P2 — Prioritas Kedua: Buat M3 Sehat Untuk Produksi

### Kenapa ini urutan kedua, bukan pertama

- M3 yang sehat di Azure tetapi masih bergantung pada storage mahal belum menyelesaikan masalah biaya utama.
- Produksi yang benar harus berdiri di atas lokasi model yang durable dan rute boot yang bisa diulang.
- Setelah storage durable beres, health produksi menjadi jauh lebih aman dan tidak rapuh.

### Yang dimaksud sehat untuk produksi

- model dapat di-load dari lokasi canonical tanpa improvisasi
- `llama-server` bisa hidup dengan health check yang konsisten
- UNKNOWN gate formal tidak lagi `INVALID_TRUNCATED`
- boot sequence dapat diulang dengan bukti yang bersih
- deallocate/restart tidak merusak posisi runtime

### Checklist P2

- [ ] Pastikan model source canonical untuk boot sudah ditetapkan setelah P1.
- [ ] Pastikan `llama-server` health check stabil.
- [ ] Jalankan satu UNKNOWN formal gate dengan `max_tokens=512`.
- [ ] Simpan hasil formal gate ke evidence resmi.
- [ ] Pastikan identity/model path yang diload sesuai manifest.
- [ ] Pastikan boot controller tidak dibajak controller lama.
- [ ] Pastikan prosedur start/stop/deallocate terdokumentasi singkat.
- [ ] Pastikan M3 dapat kembali ke `PASS` tanpa redownload dan tanpa checksum discovery ulang.

### Output minimum P2

- `M3_HEALTH=PASS`
- UNKNOWN formal gate tervalidasi
- boot path produksi yang ringkas dan bisa diulang

## P3 — Prioritas Ketiga: Bentuk Tiga Agen M3 Sesuai Misi

### Kenapa ini bukan prioritas utama sekarang

- Desain agen di atas runtime yang belum durable akan menambah kompleksitas sebelum fondasi aman.
- Tiga agen akan jauh lebih berguna setelah model tidak lagi terikat pada storage mahal dan setelah health produksi stabil.
- Tanpa P1 dan P2, arsitektur agen mudah menjadi teori yang belum operasional.

### Tiga agen yang paling sesuai dengan misi saat ini

```text
1. M3 Chief Orchestrator
2. Qwen Worker / Planner
3. GLM Visual / Review Worker
```

### Peran yang diusulkan

#### 1. M3 Chief Orchestrator

- memimpin keputusan kerja
- mengarahkan tool use dan handoff
- memutuskan apakah evidence cukup atau perlu verifikasi tambahan

#### 2. Qwen Worker / Planner

- membuat breakdown task
- menulis draft langkah, prompt kerja, dan validasi lokal
- membantu penyusunan manifest, checklist, dan procedure

#### 3. GLM Visual / Review Worker

- membantu tugas visual, review hasil multimodal, dan QC berbasis artefak
- memisahkan kerja visual dari orkestrasi inti Chief

### Checklist P3

- [ ] Tetapkan kontrak input/output untuk tiap agen.
- [ ] Tetapkan kapan Chief memanggil Qwen atau GLM.
- [ ] Tetapkan evidence minimum yang harus dibawa setiap agen.
- [ ] Pisahkan tool privileges antar agen.
- [ ] Tentukan format handoff antar agen.
- [ ] Pastikan tidak ada agen yang boleh mengarang status `DONE` tanpa evidence.

### Output minimum P3

- definisi tiga agen yang ringkas
- kontrak tugas tiap agen
- aturan evidence dan handoff

## Usulan Tambahan Yang Sengaja Ditunda

Bagian ini sengaja diberi status bukan prioritas utama.

### A. Provider Adapter / Plug And Play M3

Kenapa ditunda:

- ini penting, tetapi manfaatnya penuh baru terasa setelah M3 durable storage dan production health selesai
- sekarang risiko terbesarnya masih biaya storage dan belum terbuktinya jalur Drive

Checklist tunda:

- [ ] Bekukan manifest model provider-agnostic.
- [ ] Bekukan serving contract yang sama antar provider.
- [ ] Buat adapter boot per provider.
- [ ] Satukan evidence contract lintas provider.

### B. Storage Mapping Per Boundary

Kenapa ditunda:

- boundary tiga storage sudah jelas, tetapi pemetaan rinci artefak bisa menyusul setelah P1 bergerak

Checklist tunda:

- [ ] Daftar apa yang masuk ke `MODELSTORE_DRIVE`.
- [ ] Daftar apa yang boleh masuk ke `BUSINESS_DRIVE`.
- [ ] Daftar apa yang tetap hanya boleh di GitHub.

## Ringkasan Eksekusi Yang Dianjurkan

```text
Sekarang fokus ke P1 dulu:
proof Drive -> copy M3 -> verifikasi durable copy -> baru stabilkan production health -> baru bentuk 3 agen.
```

Jika ada konflik prioritas di lapangan, dokumen ini harus dibaca bersama handoff dan strategy, bukan dipakai sendirian.
