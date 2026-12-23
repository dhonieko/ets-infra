# Penelitian Energy-Aware Routing SDN — Implementasi M1 (paket lab v0.3)

19 Oktober 2026. Paket lanjutan M0 yang sudah mencakup source M0 dan M1.
Berupa source dan panduan; bukan image VM atau .gns3project siap impor.

## Apa yang sudah ditambahkan

- Energy-aware Dijkstra dengan biaya nonnegatif berbasis tambahan daya aktivasi
  port, amortisasi energi transisi, penalti utilisasi, dan tie-break kecil.
- Pengistirahatan link yang tidak dirujuk flow dan tidak membawa trafik, setelah
  idle hold dan minimum dwell. Konektivitas antar-switch tempat host tetap dijaga.
- Menonaktifkan kedua endpoint link melalui OFPPortMod. Status SLEEP baru berlaku
  setelah kedua endpoint melaporkan konfigurasi administratif down.
- Wake-up jalur yang dimiliki sesi ini ketika diperlukan atau saat utilisasi tinggi
  bertahan selama beberapa sample. Jalur baru boleh dipakai setelah kedua ujung up.
- Mode shadow default: mencatat usulan tanpa mengirim PortMod.
- Mode actuate untuk lab: SDN_ACTUATE=1.
- Proteksi berdasarkan flow stats lengkap, timestamp request, session datapath,
  referensi in_port/output, dan pin sementara untuk route yang baru dipasang.
- Penonaktifan pengendalian energi saat error/timeout dengan upaya mengaktifkan
  kembali link milik sesi tersebut. Upaya ini bukan jaminan recovery berhasil.
- Estimasi daya/energi ke CSV, dengan angka asumsi yang ditandai ilustratif.

## Langkah yang dijalankan pengguna

1. Bila M0 belum pernah berhasil, mulai dari `docs/01_GNS3_STEP_BY_STEP.md` lalu
   `docs/02_PENGUJIAN_M0.md`. Pada paket ini gunakan SDN_METHOD=M0 untuk baseline.
2. Setelah baseline lolos, baca `docs/04_M1_STEP_BY_STEP.md`.
3. Pahami model dan batas klaim di `docs/05_MODEL_ENERGI_DAN_BATAS_METODE.md`.
4. Isi `docs/06_FORM_HASIL_EKSPERIMEN.md` menggunakan hasil nyata.

Jangan melewati baseline hanya karena source M1 sudah tersedia. Penulisan kode
berikutnya dapat berjalan, tetapi data penelitian memerlukan integrasi live yang benar.

## Menjalankan controller di VM CTRL

Aktifkan venv yang sudah disiapkan di panduan M0, kemudian dari folder sdn_m1:

```bash
source .venv/bin/activate
SDN_METHOD=M1 SDN_ACTUATE=0 bash scripts/run_controller.sh
```

Setelah shadow dan checklist lolos, hentikan controller, pulihkan port core pada
setiap OVS sesuai panduan, lalu mulai run baru:

```bash
SDN_METHOD=M1 SDN_ACTUATE=1 bash scripts/run_controller.sh
```

Untuk baseline:

```bash
SDN_METHOD=M0 SDN_ACTUATE=0 bash scripts/run_controller.sh
```

Jalankan hanya satu controller. Hentikan controller dan pulihkan semua port core
sebelum berpindah metode/restart run agar kondisi awal identik. Ownership sleep
hanya disimpan di memori sesi; port down dari sesi sebelumnya dianggap external.
Folder log baru dibuat otomatis; direktori run yang sudah ada tidak ditimpa.

## Yang belum diimplementasikan

- K-Shortest Paths, ACO, reservasi demand flow, serta admission control formal.
- Migrasi/konsolidasi flow aktif. Flow yang masih terpasang melindungi link-nya.
- Penonaktifan chassis/switch VM atau pengukuran daya listrik perangkat.
- Prediksi lama idle yang terlatih; expected_idle_seconds masih asumsi konfigurasi.
- Wake delay fisik yang dikalibrasi atau overhead energi controller.

Karena belum ada reservasi, pemfilteran utilisasi adalah pemeriksaan statistik,
bukan jaminan bahwa beberapa flow baru tidak melampaui kapasitas bersamaan.
Membangunkan jalur tidak memindahkan satu flow yang sudah aktif ke jalur tersebut.
Ini prototype M1 untuk validasi mekanisme; M2 akan menangani alokasi/konsolidasi
lebih lanjut setelah data baseline dan M1 live tersedia.

## Validasi yang benar-benar dijalankan

46 pengujian offline lulus: 12 core M0, 23 energi/kebijakan, dan 11 kontrak adapter
controller menggunakan Ryu tiruan. Demo offline sintetis, kompilasi Python, sintaks
shell, dry-run konfigurasi/restorasi, serta ringkasan energi juga diperiksa.

Pembaruan v0.3: Ryu 4.34/Python 3.8.20 dan OVS 3.3.0 telah diinstal/dibangun.
Integrasi asli OpenFlow telah diuji pada backend dummy/TCP melalui harness di
root paket lab. Lihat laporan hasil utama untuk 13 run dan bukti mentahnya.
GNS3, kernel datapath/veth, ping/iperf3 dan pengukuran daya fisik belum diuji.
Model energi tetap ilustratif. Catatan sebelumnya v0.2 yang hanya offline sudah
dilengkapi oleh hasil integrasi ini, bukan oleh pengujian GNS3 penuh.

## Bisa mencoba logika tanpa GNS3

Di Windows/Linux, dari folder sdn_m1 dengan Python 3.8+:

```bash
python -m unittest discover -s tests -v
python scripts/demo_offline.py --output hasil_demo_baru
```

Demo memakai telemetry buatan dan konfirmasi port ideal setelah 2 detik. CSV-nya
berlabel SYNTHETIC_POLICY_REPLAY; jangan dipakai sebagai hasil eksperimen paper.
Gunakan direktori output baru untuk pengulangan.

## Struktur tambahan

- `controller/energy_core.py`: fungsi Dijkstra energi, model daya, state machine.
- `controller/m1.py`: adapter Ryu dan pengendalian port.
- `scripts/restore_core_ports.py`: memulihkan port core per node, default dry-run.
- `scripts/summarize_energy.py`: ringkasan estimasi energi pada sample terakhir.
- `scripts/demo_offline.py`: replay logika dengan telemetry sintetis.
- `tests/test_energy.py`, `tests/test_controller_contract.py`: pengujian tambahan.

API teknis: https://ryu.readthedocs.io/en/latest/ofproto_v1_3_ref.html
Dokumentasi OVS: https://docs.openvswitch.org/en/stable/faq/openflow/
