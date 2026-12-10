# AFA Rclone Azure Bootstrap

Dokumen ini menerjemahkan pola `newup` ke jalur AFA yang sekarang kanonis di `<repo-root>`.

Tujuan dokumen ini sempit: membuktikan koneksi Azure VM -> Google Drive secara aman sebelum ada percakapan tentang migrasi model MiniMax M3 251 GB.

## Status Awal Yang Terkunci

Posisi saat dokumen ini ditulis:

```text
VM                    = PowerState/deallocated
Compute billing       = STOPPED
Durable M3 251 GB     = SAFE di Azure managed disk
Google Drive on Azure = NOT PROVEN
```

Bukti live read-only probe terbaru menunjukkan:

```text
rclone              = ada di /usr/bin/rclone
rclone config       = tidak ada
Google Drive mount  = tidak ada
Drive path          = tidak ada
```

Karena itu:

- jangan pakai `drive_probe.json` lama yang rusak karena paste corruption sebagai evidence
- upload ke `MODELSTORE_DRIVE` diizinkan oleh user sampai batas kapasitas target Drive `400 GB`
- yang tetap belum boleh adalah menganggap copy model sudah durable sebelum auth proof + roundtrip kecil + verifikasi remote lolos
- jangan reload M3 hanya untuk eksperimen storage

## Prinsip Yang Diadopsi Dari `newup`

Pola yang dipakai di `newup` dan relevan untuk AFA:

1. `rclone` diperlakukan sebagai adapter storage lintas provider
2. credential tidak pernah di-commit ke repo
3. secret boleh masuk runtime lewat environment
4. transfer harus diverifikasi dengan read-back atau checksum, bukan asumsi
5. kegagalan sync tidak boleh diubah menjadi klaim storage berhasil

Referensi pola lama:

- `<legacy-project>\portable_gpu_control_room\DRIVE_SYNC.md`
- `<legacy-project>\portable_gpu_control_room\drive_sync.py`

## Komponen AFA Yang Sudah Ada

`pabrikai` sudah punya adapter sendiri. Jangan buat ulang dari nol.

- `afa/src/afa/storage/rclone.py` → `RcloneDurableStore`
- `afa/src/afa/storage/secrets.py` → materialisasi ephemeral config
- `tests/afa/test_rclone_store.py` → roundtrip dan verify
- `tests/afa/test_secret_redaction.py` → secret hygiene

Environment yang didukung AFA:

- `AFA_DRIVE_REMOTE`
- `AFA_DRIVE_ROOT`
- `RCLONE_CONFIG`
- `AFA_RCLONE_CONFIG_B64`

## Urutan Eksekusi Yang Benar

Jangan lompat ke upload model. Urutan yang benar:

1. verifikasi `rclone` memang tersedia
2. siapkan OAuth remote `MODELSTORE_DRIVE`
3. lakukan read-only listing kecil
4. lakukan write test file kecil
5. lakukan read-back atau hash verify
6. hapus file test
7. lanjutkan copy model 251 GB ke `MODELSTORE_DRIVE` bila jalur sudah terbukti dan verifikasi remote dijalankan

## Probe Read-Only Kecil

Command ini aman untuk mengecek apakah VM sudah punya `rclone` dan config. Ini tidak upload, delete, mount, atau menyentuh model M3.

Script lokal yang setara agar tidak rawan paste corruption:

- `scripts/afa/remote/azure_rclone_probe.sh`
- `scripts/afa/remote/azure_rclone_probe.ps1`

```bash
az vm run-command invoke \
  -g rg-afa-m3-lab \
  -n afa-m3-chief-01 \
  --command-id RunShellScript \
  --scripts 'echo "=== RCLONE ==="; command -v rclone || true; echo "=== RCLONE CONFIG ==="; test -f "$HOME/.config/rclone/rclone.conf" && echo CONFIG_PRESENT || echo CONFIG_NOT_FOUND; echo "=== MOUNTS ==="; mount | grep -Ei "rclone|drive|google" || true; echo "=== AFA PATHS ==="; find /afa /mnt /opt /srv -maxdepth 2 -type d 2>/dev/null | grep -Ei "drive|rclone" | head -50 || true' \
  --query "value[0].message" \
  -o tsv
```

Interpretasi hasil saat ini:

- `rclone` sudah terpasang
- config belum ada
- koneksi Azure -> Drive belum terbukti

## Bootstrap Install Kecil

Jika VM memang sedang hidup dan user secara eksplisit mengizinkan bootstrap, command kecil ini memverifikasi `rclone`, memasang hanya bila ternyata belum ada, lalu mencetak status dasar. Ini belum mengatur OAuth dan belum mengunggah apa pun.

Script lokal yang setara:

- `scripts/afa/remote/azure_rclone_bootstrap.sh`
- `scripts/afa/remote/azure_rclone_bootstrap.ps1`

Jika `rclone.conf` sudah ada di host/operator yang sah, staging ke VM lebih aman dilakukan dari path file lokal tanpa commit ke repo:

- `scripts/afa/remote/azure_rclone_stage_config.ps1`

```bash
az vm run-command invoke \
  -g rg-afa-m3-lab \
  -n afa-m3-chief-01 \
  --command-id RunShellScript \
  --scripts 'set -e
echo "=== AFA DRIVE BOOTSTRAP ==="

if command -v rclone >/dev/null 2>&1; then
  echo "RCLONE_ALREADY_INSTALLED"
else
  echo "INSTALLING_RCLONE"
  sudo -v
  curl https://rclone.org/install.sh | sudo bash
fi

echo
echo "=== RCLONE VERSION ==="
rclone version | head -5

echo
echo "=== CONFIG LOCATION ==="
rclone config file

echo
echo "=== CURRENT REMOTES ==="
rclone listremotes || true

echo
echo "=== DRIVE STATUS ==="
echo "RCLONE_READY=YES"
echo "OAUTH_CONFIGURED=NO"
echo "UPLOAD=NOT_RUN"
echo "MODEL_TRANSFER=NOT_RUN"
echo "DELETE=NOT_RUN"
echo
echo "NEXT=CONFIGURE_MODELSTORE_OAUTH"' \
  --query "value[0].message" \
  -o tsv
```

## Credential Policy

- jangan paste `client_secret`, `refresh_token`, `access_token`, atau isi `rclone.conf` ke chat
- jangan commit `rclone.conf` ke GitHub
- gunakan OAuth client milik proyek Google yang sah, bukan shared credential yang tidak stabil
- pada sisi AFA, lebih aman mengirim config ke runtime melalui `AFA_RCLONE_CONFIG_B64` atau path `RCLONE_CONFIG`
- bila operator sudah punya `rclone.conf` lokal yang sah, staging ke Azure VM harus lewat path file lokal/operator dan output tetap ter-redact

## Bentuk Remote Yang Diinginkan

Pisahkan boundary storage secara eksplisit:

```text
MODELSTORE_DRIVE:
BUSINESS_DRIVE:
```

Jangan perlakukan dua Drive itu sebagai satu pool gabungan.

## Setelah OAuth Berhasil

Jika callback browser lokal `127.0.0.1` gagal atau `refused to connect`, jangan ulang dari nol. Gunakan fallback manual ini:

1. buat atau reconnect remote lokal `MODELSTORE_DRIVE`
2. jalankan `rclone authorize "drive" "eyJzY29wZSI6ImRyaXZlIn0"` di host yang punya browser
3. selesaikan login Google untuk akun Drive `MODELSTORE`
4. copy token hasil `rclone authorize`
5. paste token itu langsung ke prompt `config_token>` pada `rclone config reconnect MODELSTORE_DRIVE:`

Browser login saja belum cukup. Sebelum token dipaste ke `config_token>`, remote lokal tetap belum usable walaupun `rclone.conf` dan nama remote sudah terbentuk.

Minimal proof yang harus lolos sebelum bicara migrasi model:

1. `rclone listremotes` menampilkan remote target
2. listing read-only ke root target berhasil
3. upload file test kecil berhasil
4. read-back atau `hashsum` remote berhasil
5. delete file test berhasil

Script lokal untuk proof kecil setelah OAuth/config siap:

- `scripts/afa/remote/azure_rclone_roundtrip_smallfile.sh`
- `scripts/afa/remote/azure_rclone_roundtrip_smallfile.ps1`

## Copy Besar Dengan Evidence Sejak Awal

Untuk migrasi `251 GB`, jangan jalankan copy besar sebagai `az vm run-command` sinkron biasa. Gunakan wrapper yang menyalakan job terlepas di dalam VM dan sejak awal menulis artefak bukti.

Script yang disiapkan:

- `scripts/afa/remote/azure_rclone_copy_m3.ps1`
- `scripts/afa/remote/azure_rclone_copy_m3_status.ps1`

Artefak evidence yang ditulis di VM pada `/var/lib/afa/jobs/JOB_RCLONE_COPY_M3_*`:

- `status.json`
- `source_manifest.json`
- `remote_manifest.json`
- `verification.json`
- `summary.json`
- `rclone-copy.log`
- `rclone-check.log`

Isi verifikasi pasca-copy mencakup:

1. manifest sumber lokal dari `/afa/modelstore/MiniMax-M3`
2. manifest remote hasil `rclone lsjson -R --files-only`
3. perbandingan path dan size untuk semua file
4. `rclone check --size-only --one-way`
5. status akhir `ready_for_durable_claim`

Dengan begitu, klaim bahwa migrasi `251 GB` sudah durable tidak bergantung pada asumsi progress log saja.

Otorisasi user terbaru:

- upload ke `MODELSTORE_DRIVE` diizinkan selama target tetap Google Drive, bukan laptop
- batas praktis yang diotorisasi user adalah kapasitas target `400 GB`
- MiniMax M3 `251 GB` boleh dipindahkan ke `MODELSTORE_DRIVE` setelah auth/config/read-write proof di Azure benar-benar lolos
- `BUSINESS_DRIVE` bukan target default untuk M3

Baru setelah itu boleh menulis keputusan berikut:

```text
Google Drive on Azure = PROVEN
```

Sebelum lima bukti itu ada, status yang benar tetap:

```text
Google Drive on Azure = NOT PROVEN
```
