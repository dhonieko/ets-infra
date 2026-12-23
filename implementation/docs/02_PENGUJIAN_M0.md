# Protokol validasi M0 dan pengumpulan hasil awal

## A. Identitas run

Untuk setiap run, simpan nama metode, tanggal UTC, versi OS/Python/Ryu/OVS/GNS3,
alokasi CPU/RAM, konfigurasi topologi dan qdisc, daftar flow, durasi, serta kondisi
link. run_controller.sh membuat results/M0_<UTC>, menyimpan JSON dan pip freeze.
Output iperf3/ping pada host perlu disalin sendiri ke folder run yang bersesuaian.
Gunakan metode yang sama di semua percobaan; jangan membandingkan beban yang berbeda.

## B. Acceptance checklist

| Pemeriksaan | Target | Status aktual |
|---|---|---|
| Koneksi OOB | Seluruh OVS mencapai CTRL | Belum diuji |
| OpenFlow | 5 switch terhubung, dpid unik | Belum diuji |
| Port | Pemetaan aktual sesuai tabel | Belum diuji |
| ARP | IP target memperoleh MAC sesuai JSON | Belum diuji |
| Jalur | h1→h3 via 1-2-4 | Belum diuji |
| Host lokal | h1↔h2 dan h3↔h4 bekerja | Belum diuji |
| Host lintas | Seluruh 12 pasangan berarah bekerja | Belum diuji |
| Monitoring | Sample setelah sample pertama mempunyai rate | Belum diuji |
| Pembatasan kapasitas | Link internal mendekati batas terkonfigurasi pada uji saturasi | Belum diuji |
| Failure | Jalur kedua dan ketiga dapat digunakan | Belum diuji |
| Recovery | Link kembali tersedia, tidak ada broadcast loop | Belum diuji |
| OpenFlow error | Tidak ada error/barrier timeout berulang | Belum diuji |

Semua ini kriteria, bukan hasil yang telah diperoleh.

## C. Ping seluruh pasangan

Dari masing-masing host jalankan ping ke tiga host lain, misalnya dari h1:

```bash
ping -I eth1 -c 20 10.0.0.2
ping -I eth1 -c 20 10.0.0.3
ping -I eth1 -c 20 10.0.0.4
```

Lakukan pola yang sama pada h2/h3/h4. Simpan ringkasan RTT dan packet loss.
Proxy ARP membuat paket broadcast tidak diflood ke semua jalur.
Host yang tidak terdaftar memang tidak dilayani oleh profil M0.

## D. Uji UDP dengan offered load terkontrol

Pada h3, server tetap berjalan:

```bash
mkdir -p results_host
iperf3 -s -B 10.0.0.3 -p 5201
```

Pada h1:

```bash
mkdir -p results_host
iperf3 -c 10.0.0.3 -B 10.0.0.1 -p 5201 -u -b 10M -l 1200 -t 60 -J > results_host/udp_10M.json
iperf3 -c 10.0.0.3 -B 10.0.0.1 -p 5201 -u -b 50M -l 1200 -t 60 -J > results_host/udp_50M.json
iperf3 -c 10.0.0.3 -B 10.0.0.1 -p 5201 -u -b 90M -l 1200 -t 60 -J > results_host/udp_90M.json
```

Gunakan ringkasan receiver pada JSON untuk throughput, loss, dan jitter; jangan
menyamakan counter tx switch dengan delivered throughput.
MTU default 1500, payload 1200 menghindari fragmentasi pada profil ini.
Lakukan warm-up ping lebih dahulu dan beri idle 15 detik antarpercobaan.
Tetapkan interval warm-up/pengukuran yang konsisten saat eksperimen utama.

## E. Uji TCP paralel

Pada h1, server h3 tetap berjalan:

```bash
iperf3 -c 10.0.0.3 -B 10.0.0.1 -P 4 -t 60 -J > results_host/tcp_P4.json
```

M0 sengaja memilih jalur terpendek deterministik, sehingga empat flow TCP masih
melewati jalur A. Ini baseline, bukan kegagalan load balancing. Tidak ada janji
throughput persis 100 Mbps karena overhead, shaping, dan keterbatasan VM.

Untuk kompetisi antar pasangan, jalankan server h4 terpisah:

```bash
iperf3 -s -B 10.0.0.4 -p 5202
```

Lalu mulai klien h1→h3 dan h2→h4 berdekatan waktunya. Pada h2:

```bash
mkdir -p results_host
iperf3 -c 10.0.0.4 -B 10.0.0.2 -p 5202 -u -b 60M -l 1200 -t 60 -J > results_host/h2_h4_60M.json
```

Pada h1 gunakan UDP 60M ke h3 selama 60 detik juga. Kedua flow melewati jalur A
pada M0 sehingga bottleneck bersama dapat diamati. Awalnya cukup dicoba manual;
untuk eksperimen utama gunakan start time terjadwal, log waktu aktual, dan pola
yang sama pada setiap metode. Tambahkan trafik reverse untuk pengujian duplex.

## F. Uji kegagalan jalur (pisahkan dari run throughput)

Jalankan ping kontinu h1→h3. Pada OVS1 nonaktifkan port ke OVS2:

```bash
sudo ovs-ofctl -O OpenFlow13 mod-port br0 3 down
```

Ini perubahan administratif untuk simulasi failure, bukan pengukuran hemat energi.
Controller seharusnya menghapus route lama dan memilih 1-3-4 untuk paket berikutnya.
Lihat events.csv dan routes.csv. Kemudian nonaktifkan port ke OVS3:

```bash
sudo ovs-ofctl -O OpenFlow13 mod-port br0 4 down
```

Harapkan 1-5-4. Untuk menguji tidak ada jalur, nonaktifkan port 5 juga.
Pulihkan semua pada OVS1:

```bash
sudo ovs-ofctl -O OpenFlow13 mod-port br0 3 up
sudo ovs-ofctl -O OpenFlow13 mod-port br0 4 up
sudo ovs-ofctl -O OpenFlow13 mod-port br0 5 up
```

M0 kembali memilih 1-2-4 setelah invalidasi. Ada potensi loss selama reaktif
recovery; jangan menyebutnya fast failover. Catat interval request ping ketika
mengestimasi downtime dan nyatakan resolusinya.

## G. Pemeriksaan flow dan ringkasan

Pada OVS:

```bash
sudo ovs-ofctl -O OpenFlow13 dump-flows br0
sudo ovs-ofctl -O OpenFlow13 dump-ports br0
sudo tc -s qdisc show
```

Setelah Ctrl+C pada controller, dari folder paket pada CTRL:

```bash
python3 scripts/summarize_ports.py results/M0_GANTI_DENGAN_FOLDER_RUN
```

File summary_links.csv berisi rerata dan maksimum Mbps tiap endpoint/arah.
Tidak ada penjumlahan endpoint menjadi throughput end-to-end. CSV ports.csv
memuat statistik kumulatif dan laju dari delta counter/delta duration port.
Sample pertama dan counter reset diberi kolom rate kosong. Nilai drop/error
OpenFlow bisa tidak didukung atau tidak mencakup semua drop Linux qdisc; gunakan
hasil receiver dan `tc -s` sebagai bukti tambahan.

controller.csv CPU dihitung dari delta waktu CPU proses dibagi waktu monoton
(100% = satu core). rss_max_kib adalah high-water mark Linux, bukan RSS sesaat.
routes.csv compute_ms hanya waktu pencarian BFS, bukan seluruh latency pemasangan
flow atau delay jaringan. Jangan mencampurkan metrik tersebut.

## H. Kendala umum

- Tidak connect: cek OOB, firewall, 6653, protocol OpenFlow13, dan alamat CTRL.
- Tidak ada path: cek port desc, dpid, interface, dan port number; belum ada
  laporan port up dianggap tidak tersedia.
- Ping gagal walau connect: cocokkan IP/MAC/port host dan cek routes/events/log.
- Broadcast berlebih: hentikan aplikasi learning-switch lain; jangan gunakan NORMAL.
- Throughput rendah: cek VM CPU, swap, qdisc, traffic lain, dan port access.
- Import Ryu gagal: simpan traceback lengkap, `python --version`, dan `pip freeze`.

Sebelum M1/M2, simpan satu run yang lolos seluruh checklist dan konfigurasi finalnya.
