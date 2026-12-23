# M1: urutan menjalankan di GNS3

## 0. Pastikan M0 telah lolos

Topologi dan port sama dengan paket sebelumnya. Tidak perlu menambah node.
Jika belum berhasil ping seluruh pasangan, selesaikan M0 dahulu dengan panduan
01 dan 02. M1 tidak memperbaiki pemasangan adapter atau virtualisasi yang belum benar.

Salin folder sdn_m1 ke VM CTRL. Lingkungan virtual lama dapat dipakai:

```bash
cd ~/sdn_m1
source ~/sdn_m0/.venv/bin/activate
```

Ganti lokasi venv sesuai tempat instalasi Anda. Paket tidak menyertakan venv.
Pastikan source m0.py, m1.py, core.py dan energy_core.py berada dalam folder controller.
Skrip restore harus tersedia pada kelima OVS juga; bisa menyalin seluruh paket.

## 1. Pulihkan kondisi awal semua port

Hentikan controller yang sedang berjalan (Ctrl+C pada terminalnya).
Pada tiap OVS tampilkan rencana restorasi; contoh OVS1:

```bash
python3 scripts/restore_core_ports.py --dpid 1
```

Periksa port yang dipilih: OVS1/OVS4 port 3,4,5; OVS2/OVS3/OVS5 port 1,2.
Kemudian pada node lab yang sesuai:

```bash
sudo python3 scripts/restore_core_ports.py --dpid 1 --apply
```

Lakukan untuk dpid 1–5 pada node masing-masing, bukan semua perintah di satu node.
Periksa dengan `sudo ovs-ofctl -O OpenFlow13 show br0`.
Skrip tidak mengubah akses host atau eth0 manajemen. Cocokkan mapping aktual dahulu.

## 2. Jalankan mode shadow

Pada CTRL, dari folder paket:

```bash
SDN_METHOD=M1 SDN_ACTUATE=0 bash scripts/run_controller.sh
```

Pada h1, jalankan ping panjang agar satu jalur tetap diperlukan:

```bash
ping -I eth1 -i 1 -c 300 10.0.0.3
```

Tunggu sekitar 2 menit untuk melihat usulan sleep pada jalur cadangan, jika seluruh
flow/port snapshot lengkap dan idle hold terpenuhi. Periksa folder results terbaru.

- `events.csv`: switch/port/link dan error.
- `decisions.csv`: usulan sleep dengan mode shadow.
- `ports.csv`: byte, laju, utilisasi.
- `routes.csv`: jalur per pemasangan flow.
- `energy.csv`: seluruh port tetap aktif pada shadow normal.

Pada shadow, port OVS harus tetap up. Tidak ada penghematan energi virtual yang
boleh diklaim dari usulan saja. Usulan dievaluasi terhadap kondisi aktual dan
bukan simulasi serial semua port yang seolah-olah sudah ditidurkan.
Jika tidak ada keputusan, periksa aturan lama, trafik background, kesegaran
snapshot, konektivitas, startup grace, dan minimum dwell.

## 3. Jalankan mode pengendalian port

Hentikan shadow, ulangi restorasi port, lalu:

```bash
SDN_METHOD=M1 SDN_ACTUATE=1 bash scripts/run_controller.sh
```

Jalankan kembali ping h1→h3. Amati beberapa menit:

1. Jalur A tetap melayani ping.
2. Link cadangan yang kosong dan tidak dirujuk flow dipilih satu per satu.
3. Controller mengirim port down pada kedua endpoint link.
4. `events.csv` menunjukkan SLEEPING lalu SLEEP setelah laporan port cocok.
5. Modeled power menurun hanya sesuai asumsi port; chassis tetap hidup.

Target ini adalah ekspektasi pengujian, bukan hasil yang telah dibuktikan pada GNS3.
Durasi tepat bergantung polling, expiry aturan, pin route baru, dan waktu balasan.
Gunakan `sudo ovs-ofctl -O OpenFlow13 show br0` untuk bukti status aktual.
Jangan menilai sleep hanya dari nilai feromon atau tidak adanya traffic sesaat.

## 4. Uji wake karena beban tinggi

Pada h3:

```bash
iperf3 -s -B 10.0.0.3 -p 5201
```

Pada h1, setelah jalur cadangan sleep:

```bash
mkdir -p results_host
iperf3 -c 10.0.0.3 -B 10.0.0.1 -p 5201 -u -b 80M -l 1200 -t 120 -J > results_host/M1_h1_h3_80M.json
```

Dengan kapasitas internal 100 Mbps, utilisasi terukur diharapkan melampaui ambang
75% selama tiga sample baru. Wake proaktif mungkin terjadi beberapa detik sesudah
beban meningkat. Jika angka aktual berbeda, gunakan `ports.csv`, bukan offered load
sebagai bukti threshold terlampaui. TBF overhead dan laju aktual berpengaruh.

Periksa `decisions.csv` untuk alasan wake dan `events.csv` untuk WAKING→ACTIVE.
Port up harus terkonfirmasi pada kedua endpoint sebelum jalur digunakan.
Selama indikator kongesti bertahan, M1 tidak mengirim keputusan sleep baru.

Flow 80M yang sudah berjalan tetap pada jalur awal. Untuk menguji penempatan flow
baru pada jalur tambahan, jalankan server pada h4:

```bash
iperf3 -s -B 10.0.0.4 -p 5202
```

Setelah wake terkonfirmasi, pada h2:

```bash
mkdir -p results_host
iperf3 -c 10.0.0.4 -B 10.0.0.2 -p 5202 -u -b 10M -l 1200 -t 60 -J > results_host/M1_h2_h4_10M.json
```

Periksa routes.csv dan statistik receiver. Jalur baru diharapkan dipilih jika
penalti utilisasinya lebih kecil, tetapi M1 belum memiliki reservasi kapasitas.
Jangan menyebutnya pembuktian jaminan QoS atau migrasi elephant flow.

## 5. Uji kegagalan dan wake reaktif

Pisahkan dari run performa. Mulai ping panjang dan tunggu backup sleep.
Nonaktifkan port 3 OVS1 secara manual sesuai prosedur M0. Controller memperlakukan
perubahan tersebut sebagai failure eksternal, menghapus route lama, dan mencoba
membangunkan jalur milik sesi ketika paket berikut memerlukan jalur.

Paket awal selama wake dapat hilang; M1 tidak menahan/replay paket menunggu wake.
Retransmisi TCP/ping berikutnya akan memicu pencarian ulang setelah port ready.
Catat packet loss dan waktu pemulihan, jangan menyebutnya fast failover.

Pulihkan port 3 secara manual setelah pengujian. M1 tidak mengaktifkan kembali
port yang dimatikan manual dan tidak dimiliki pengendalian energi sesi tersebut.

## 6. Uji kembali idle

Hentikan flow tambahan. Aturan lama mempunyai idle_timeout 30 detik dan harus
hilang dari snapshot flow. Setelah hold/dwell serta pemeriksaan lain terpenuhi,
link cadangan dapat sleep kembali. Jika flow TCP kontrol masih aktif, sleep
memang akan tertunda. Ini berbeda dari konsolidasi flow aktif yang baru ada pada M2.

## 7. Error dan penghentian

Jika `energy_control_disabled` tercatat, M1 menonaktifkan keputusan sleep untuk
sisa sesi dan mencoba memulihkan link miliknya. Jika OOB gagal, perintah mungkin
tidak sampai; verifikasi port, hentikan controller dan gunakan restore manual.
Jangan memasukkan run bermasalah ke hasil utama tanpa penjelasan.

Menghentikan controller tidak otomatis mengembalikan semua port. Restore manual
wajib sebelum sesi baru agar ownership dan kondisi awal tidak ambigu.

## 8. Ringkas hasil

Setelah berhenti, jalankan pada CTRL:

```bash
python3 scripts/summarize_ports.py results/GANTI_FOLDER_RUN
python3 scripts/summarize_energy.py results/GANTI_FOLDER_RUN
```

Ringkasan energi menggunakan sample terakhir yang tercatat. Interval sesudah
sample terakhir sampai proses berhenti tidak tercakup. Referensi all-active
adalah model pada jendela waktu sama, bukan run M0 terpisah yang telah diukur.
Tetap kumpulkan eksperimen M0 berpasangan untuk perbandingan throughput/QoS.

## 9. Gerbang menuju M2

Lengkapi form hasil eksperimen. Kriteria lanjut: M0 bekerja, M1 shadow tidak
mengubah port, M1 sleep melindungi flow dan konektivitas, wake terkonfirmasi,
serta reset antar-run konsisten. Baru setelah itu lakukan KSP, reservasi demand,
dan konsolidasi agar kontribusi tiap komponen bisa diukur.
