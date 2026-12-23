# Hasil Implementasi Hybrid Dijkstra–ACO untuk SDN Ryu–GNS3

Versi 0.5 — 20 Oktober 2026.

## Kesimpulan status

**Hybrid Dijkstra–ACO sudah diimplementasikan sebagai M2**, bukan hanya
pseudocode. Jalur data awal menginisialisasi feromon melalui Dijkstra;
keputusan flow berikutnya menggunakan semut probabilistik. Sleep/wake port
menggunakan kebijakan konservatif M1. M0/M1 tetap tersedia untuk pembanding.

Mekanisme tersebut lulus pengujian logika, parser Ryu dan forwarding nyata
Ryu–OVS pada backend dummy/TCP. **Belum dilakukan build Docker, impor/start GUI
GNS3, pengukuran throughput/delay/loss, atau pembacaan listrik fisik untuk
versi hybrid ini.** Tidak ada kesimpulan bahwa hybrid lebih hemat atau lebih
cepat daripada metode lain sebelum eksperimen pembanding dilakukan.

## Apa yang dibuat

| Komponen | Implementasi |
|---|---|
| Dijkstra awal | Graf dengan biaya hop, penalti utilisasi dan biaya aktivasi port saat merencanakan wake |
| Feromon | Per pasangan switch berarah; awal 1, seed 5, batas 0.05–10 |
| ACO | 16 semut × 3 iterasi, alpha 1, beta 2, eksplorasi 0.1 |
| Heuristik | Sisa fraksi bandwidth dibagi biaya link |
| Evaporasi | rho 0.1 tiap iterasi dan poll; deposit semut serta reward setelah barrier |
| Kelayakan | Tidak memakai link gagal/WAKING, statistik stale, atau utilisasi ≥90% untuk flow baru |
| Flow aktif | Affinity dipertahankan; tanpa per-paket balancing atau migrasi paksa |
| Port energi | Idle hold, flow references, konektivitas host, wake milik controller, konfirmasi status |
| Ablasi | `--method M2 --routing dijkstra`: biaya dan kebijakan sama, tanpa ACO |
| Observabilitas | hybrid.csv, pheromone.jsonl, routes/ports/energy/decisions/events/controller.csv |

Init berlaku per pasangan switch asal–tujuan, bukan seluruh jaringan sekali
selamanya. ARP tidak memicu seed. Gangguan eksternal memicu re-seed, dan
kegagalan pencarian semut memiliki Dijkstra fallback yang tercatat eksplisit.

## Lingkungan dan hasil tes

Lingkungan runtime pengujian menggunakan CPython 3.8, Ryu 4.34 dan OVS 3.3.0
yang telah dikompilasi. Versi aktual dan SHA-256 controller disimpan dalam
`validation/hybrid_summary.json`. Unit/struktur juga menggunakan lingkungan
Python penyusunan terpisah dengan jsonschema. Pengujian Ryu parser menggunakan
datapath perekam; pengujian OVS menggunakan proses Ryu dan switch sebenarnya.

| Jenis validasi | Hasil | Yang dibuktikan |
|---|---:|---|
| Tes controller offline | 64/64 | Termasuk 18 tes ACO, state machine energi dan kontrak dengan test double |
| Tes paket | 13/13 | Wiring, startup, selektor proyek, tag image, parser fixture QoS |
| Tes parser/packet Ryu nyata | 14/14 | FlowMod terserialisasi, barrier, seed→ACO, affinity, ablation, fail/stale handling |
| Pemeriksaan skema/struktur | 140/140 | Format proyek, endpoint port dan arsip portable konsisten |
| Ryu–OVS basic | 9/9 | Forwarding Dijkstra→ACO, arah balik, flow aktif tetap berjalan |
| Ryu–OVS sleep/wake | 8/8 | Port cadangan tidur dan dipulihkan setelah gangguan |
| Ryu–OVS congestion | 10/10 | Wake saat counter tinggi dan flow baru via ACO di jalur cadangan |

Total 91 unit/contract/parser tests dan 27 pemeriksaan integrasi pada tiga
skenario final lulus. Angka ini bukan 91/27 run jaringan independen dan bukan
analisis signifikansi statistik. Setiap skenario integrasi final dijalankan
satu kali; run eksplorasi sebelumnya juga disertakan sebagai jejak debugging.

## Bukti perilaku yang teramati

### Routing dasar

Dalam `validation/final_basic/controller/hybrid.csv`:

1. Flow UDP pertama: `COMMITTED_DIJKSTRA_SEED`, jalur **1–2–4**.
2. Enam flow tambahan: `COMMITTED_ACO`; pada run ini semuanya tetap **1–2–4**.
3. Pengiriman ulang pada flow yang sudah terpasang tiba di h3 tanpa keputusan
   rute baru: paket diteruskan oleh aturan OVS.
4. Flow balik 4→1 diinisialisasi tersendiri dan berhasil diteruskan.

ACO memilih jalur sama ketika masih layak, sehingga sebaran ke jalur berbeda
bukan sesuatu yang dijamin setiap run. Log stage, jumlah semut sukses dan
feromon adalah bukti mekanisme ACO yang berjalan.

### Sleep/wake dan gangguan

Dalam `validation/final_sleep_wake/`:

- Empat link cadangan L3–L6 masuk SLEEP melalui PortMod pada kedua endpoint.
- Jalur flow aktif L1–L2 tetap ACTIVE.
- Setelah gangguan eksternal pada port jalur utama, controller mengaktifkan
  jalur cadangan yang sebelumnya ditidurkan sendiri.
- Frame berikutnya tiba di tujuan melalui **1–3–4**, dengan re-seed Dijkstra
  karena terjadi invalidasi topologi. Ini recovery, bukan keputusan ACO biasa.

### Kemacetan dan ACO

Dalam `validation/final_congestion/`:

- Pertama Dijkstra memilih **1–2–4**.
- Link cadangan tidur setelah idle hold pada profil uji.
- Trafik frame yang dipertahankan menaikkan counter di jalur utama. Controller
  mengaktifkan L3/L4 setelah ambang wake dilewati pada sampel berbeda.
- Tepat sebelum flow baru dikirim, counter memastikan utilisasi jalur awal
  masih ≥90%. Flow baru dikomit oleh **ACO** pada jalur **1–3–4** dan frame
  diterima h4.
- Tidak tercatat barrier timeout atau fault kontrol energi pada run final.

Satu uji eksplorasi awal (`validation/m2_ovs_congestion/`) gagal pada ekspektasi
perpindahan karena generator berhenti sebelum flow baru dikirim. Counter sudah
kembali nol, sehingga jalur lama layak lagi. Harness diperbaiki untuk
mempertahankan beban dan memverifikasi counter sebelum assertion. Run final
di atas memakai skenario yang diperbaiki; kegagalan awal tidak dihitung lulus.

## Arti pengujian energi dan QoS

Backend integrasi menggunakan **OVS dummy dengan frame Ethernet melalui TCP
loopback**, bukan kernel data plane GNS3. Profil fast mempercepat polling/hold
untuk uji fungsi. Skenario congestion mengubah kapasitas nominal konfigurasi
menjadi 0.005 Mbps agar frame uji memicu threshold. Itu bukan kapasitas terukur
dan bukan bukti saturasi link fisik 100 Mbps. Konfigurasi paket GNS3 tetap
poll 2 detik, idle hold 45 detik dan core 100 Mbps.

Pengujian membuktikan perubahan counter → keputusan wake → forwarding flow
baru, **bukan** throughput, delay, jitter atau persentase packet loss. PCAP
menunjukkan keberadaan frame yang dituju, bukan benchmark QoS.

Contoh model pada snapshot congestion ketika empat link cadangan tidur:
116 W all-active menjadi 108.8 W, yaitu selisih asumsi 7.2 W. Nilai tersebut
berasal dari 8 endpoint port × (1.0−0.1 W), bukan wattmeter. Semua chassis tetap
dihitung menyala. Jangan menganggap minimum dari run gangguan sebagai manfaat
algoritma karena port yang sengaja dirusak juga menurunkan model daya.

Penghematan energi akhir perlu mengintegrasikan daya terhadap durasi serta
biaya transisi, membandingkan workload identik dan memeriksa QoS. Model ini
belum membuktikan penghematan listrik nyata atau keunggulan hybrid.

## Menjalankan dan mengulang

Panduan utama: `docs/03_HYBRID_M2_STEP_BY_STEP.md`. Rumus dan batas:
`docs/04_ALGORITMA_DAN_BATAS_M2.md`.

Di console CTRL setelah image 0.5 dibangun dan semua node siap:

```bash
python3 /opt/sdn/bin/lab_control.py start --method M2 --mode shadow --seed 42
```

Untuk unit/struktur di lingkungan Python yang memiliki dependensi:

```bash
python3 -m unittest discover -s implementation/tests -v
python3 -m unittest discover -s tests -v
python3 tools/validate_project.py
```

Tes parser membutuhkan runtime Ryu kompatibel, misalnya CPython3.8 dan
dependensi terkunci dari `images/controller/requirements-tested.txt`:

```bash
EVENTLET_NO_GREENDNS=yes python -m unittest discover -s runtime_tests -v
```

Harness integrasi memerlukan backend OVS yang dikompilasi dengan dukungan
dummy, susunan direktori seperti testbed sebelumnya, beserta runtime Ryu3.8:

```bash
SDN_OVS_BACKEND=/path/to/sdn_lab_v03 python3 runtime_tests/run_m2_ovs.py --scenario basic --output hasil_basic_baru
```

Ulangi untuk `sleep_wake` dan `congestion`, dengan direktori baru. Binary OVS
dan virtualenv backend tidak dimasukkan ke ZIP ini. Log perintah, konfigurasi
profil, PCAP, snapshot flow/port dan checks.json disertakan untuk audit.

Langkah penelitian berikutnya adalah menjalankan workload terkontrol di GNS3,
mengumpulkan JSON receiver iperf dan RTT ping, mengulang beberapa seed, lalu
membandingkan M2 hybrid dengan ablasi Dijkstra. Klaim listrik fisik memerlukan
alat ukur dan desain pengukuran terpisah.
