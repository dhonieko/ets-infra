# Energy-Aware SDN — Hybrid Dijkstra–ACO v0.5

Paket source dan proyek GNS3, disusun 20 Oktober 2026. Hybrid diimplementasikan
sebagai **M2**. Laporan: `HASIL_IMPLEMENTASI_DAN_PENGUJIAN.md`.

| Metode | Routing | Kontrol port |
|---|---|---|
| M0 | Hop shortest path (BFS, ekuivalen Dijkstra bobot satu) | Semua port tetap aktif |
| M1 | Energy-aware Dijkstra sebelumnya | Sleep/wake konservatif |
| M2 hybrid | Dijkstra untuk inisialisasi, kemudian ACO | Kebijakan konservatif M1 |
| M2 dijkstra | Ablasi Dijkstra dengan biaya/kelayakan yang sama dengan M2 | Sama dengan M2 hybrid |

Inisialisasi M2 berlaku per pasangan switch asal–tujuan berarah. ARP tidak
menginisialisasi feromon. Flow berikutnya dipilih ACO; flow yang masih aktif
tetap pada jalurnya. Bukan pemilihan ulang untuk setiap paket.

## Persiapan

Salin seluruh folder ini ke GNS3 VM/Linux compute. Pada Shell VM:

```bash
cd ~/gns3_sdn_hybrid_v05
getent hosts registry-1.docker.io
sudo docker version
sudo modprobe openvswitch
sudo bash tools/build_images.sh
```

Sesuaikan `cd` dengan lokasi folder aktual. DNS harus bekerja sebelum build.
Image khusus tidak tersedia di Docker Hub; build membutuhkan internet untuk
image dasar dan paket APT/PyPI. Image baru **sdn-lab/controller:0.5** dan
**sdn-lab/node:0.5** harus dibangun di compute yang menjalankan node.

Impor **project/EnergyAwareSDN_Hybrid_M2.gns3project** melalui
**File → Import portable project**, dengan nama `EnergyAwareSDN_Hybrid_M2_v05`
dan folder tujuan baru. Semua Docker node harus menunjuk compute yang memiliki
kedua image tadi. Gunakan panduan 01 jika perlu menentukan compute ID eksplisit.
Target format GNS3 2.2.x, acuan skema v2.2.55; GUI/server harus cocok.

Start semua node; pada console CTRL:

```bash
python3 /opt/sdn/bin/lab_control.py start --method M2 --mode shadow --seed 42
```

Shadow tetap menjalankan hybrid, tetapi hanya mencatat usulan sleep/wake.
Sesudah validasi shadow, reset lalu gunakan `--mode actuate` untuk PortMod.
Jangan menjalankan dua controller sekaligus. Panduan lengkap:
`docs/03_HYBRID_M2_STEP_BY_STEP.md` dan `docs/04_ALGORITMA_DAN_BATAS_M2.md`.

## Isi dan status

- `implementation/controller/aco_core.py`: inti Dijkstra/semut/feromon.
- `implementation/controller/m2.py`: integrasi Ryu, flow affinity, kontrol port.
- `images/`, `tools/`: build, reset, pemilihan compute, pengambilan hasil.
- `implementation/tests/`, `tests/`, `runtime_tests/`: tes yang dapat diulang.
- `validation/`: hasil tes, log forwarding, PCAP dan snapshot OVS.

Topologi tetap 5 OVS, 4 host, 1 Ryu, 1 switch OOB; 11 node/20 link. Jalur
1–2–4, 1–3–4, 1–5–4, core 100 Mbps dan akses 1 Gbps.

Hybrid telah diuji secara offline dan pada Ryu–OVS dummy/TCP. **Docker build,
impor/start GUI GNS3, throughput, RTT, loss serta listrik fisik belum diuji
di lingkungan penyusunan ini.** Energi menggunakan model ilustratif.
Dokumen M0/M1 lama dipertahankan sebagai pembanding; panduan 03–04 dan laporan
root ini menjadi acuan M2. ID proyek, node dan link berbeda dari paket lama.
