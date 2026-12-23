# Pengujian GNS3 dan pengambilan hasil

## 1. Validasi M0

Jalankan CTRL sebagai M0 sesuai panduan impor. Pada h1:

```bash
ping -I eth1 -c 20 10.0.0.3
ping -I eth1 -c 20 10.0.0.2
ping -I eth1 -c 20 10.0.0.4
```

Lakukan juga arah balik dan pasangan host lain. Jalur h1→h3 normal adalah
OVS1–OVS2–OVS4; periksa routes.csv dan byte counter pada OVS1/2/4.

## 2. Uji throughput UDP dan loss aplikasi

Pada h3:

```bash
mkdir -p /var/log/sdn/qos/M0_low
iperf3 -s -1 -J -B 10.0.0.3 -p 5201 > /var/log/sdn/qos/M0_low/receiver.json
```

Perintah server menunggu satu sesi. Pada h1:

```bash
mkdir -p /var/log/sdn/qos/M0_low
iperf3 -c 10.0.0.3 -B 10.0.0.1 -p 5201 -u -b 10M -l 1200 -t 60 -J > /var/log/sdn/qos/M0_low/sender.json
```

Setiap pengulangan perlu menjalankan server -1 kembali. Gunakan folder run baru.
Dari console h1 yang lain, jalankan probe selama transfer:

```bash
ping -D -n -I eth1 -i 0.1 -c 600 10.0.0.3 > /var/log/sdn/qos/M0_low/ping.txt
```

JSON penerima mengukur throughput/loss/jitter UDP. Ping mengukur RTT dan kehilangan
ICMP. Jangan menyamakan keduanya. Catat waktu mulai aktual agar interval pengukuran
sebanding. Uji TCP dapat memakai iperf3 tanpa -u/-b dan dengan -P 4; loss paket
TCP tidak diperoleh hanya dari ringkasan ping.

## 3. M1 shadow

Pada CTRL hentikan proses terdaftar:

```bash
python3 /opt/sdn/bin/lab_control.py stop
```

Sebelum setiap run baru, pulihkan core port. Pilihan otomatis dijalankan pada
compute/GNS3 VM dari folder paket (bukan di container CTRL):

```bash
sudo python3 tools/reset_lab.py
sudo python3 tools/reset_lab.py --apply
```

Default script adalah dry-run; --apply menghentikan Ryu yang terdaftar dan
memulihkan core port lima OVS milik proyek ini. Script membutuhkan 10 container
lab dalam status running. OOB-SW built-in tidak dihitung sebagai container.

Pada CTRL:

```bash
python3 /opt/sdn/bin/lab_control.py start --method M1 --mode shadow
```

Beri trafik ringan dan tunggu idle hold. Harapkan usulan sleep pada decisions.csv,
sementara port tetap up. Jika usulan belum muncul, cek flow yang belum expired,
kesegaran statistik, startup grace dan trafik background. Jangan mengklaim
penghematan dari shadow.

## 4. M1 actuate

Hentikan controller dan lakukan reset seperti tahap sebelumnya. Pada CTRL:

```bash
python3 /opt/sdn/bin/lab_control.py start --method M1 --mode actuate
```

Kirim ping ringan h1→h3. Setelah kondisi idle terpenuhi, periksa backup L3–L6
berubah SLEEPING→SLEEP dan jalur aktif tetap meneruskan frame. Dengan timer default,
beri waktu setidaknya 1–2 menit; ini bukan batas waktu pasti. Periksa status kedua
endpoint melalui ovs-ofctl, bukan hanya keputusan yang baru dikirim.

## 5. Uji wake dan flow baru

Jalankan UDP 80–85 Mbps h1→h3 selama 120 detik. Pada link core 100 Mbps, indikator
utilisasi diharapkan melewati 75% selama tiga sample baru. Gunakan counter aktual
sebagai bukti karena offered load dan utilisasi bukan angka yang identik.

Setelah jalur tambahan terkonfirmasi ACTIVE, mulai flow h2→h4 (server iperf3
berbeda, misalnya port 5202). Periksa jalur flow baru di routes.csv.

M1 tidak memindahkan flow yang sudah berjalan. Dua flow yang dimulai bersamaan
sebelum statistik diperbarui dapat sama-sama memilih jalur A. Karena itu waking
spare saja belum menjamin load balancing atau peningkatan throughput. Jangan
menggunakan hasil yang diharapkan sebagai angka hasil pengujian.

## 6. Uji failure

Pisahkan dari eksperimen energi normal. Pada OVS1:

```bash
ovs-ofctl -O OpenFlow13 mod-port br0 3 down
```

Dengan ping kontinu, catat pemulihan dan jalur alternatif. Untuk mengembalikan:

```bash
ovs-ofctl -O OpenFlow13 mod-port br0 3 up
```

Port yang dimatikan manual tidak otomatis menjadi milik pengendalian energi.
Wake dapat menyebabkan paket awal hilang. Model daya pada run failure juga bisa
mencakup port yang dimatikan manual; jangan menghitung seluruh selisih sebagai
keuntungan algoritma.

## 7. Ambil seluruh hasil

Pada compute/GNS3 VM, dari folder paket:

```bash
sudo python3 tools/collect_results.py --output hasil_GNS3_run_baru
```

Tool menyalin /var/log/sdn dari CTRL, OVS1–5 dan h1–h4. Folder CTRL mencakup semua
run controller yang belum dibersihkan; pilih run dan waktu yang cocok dengan file
QoS. Folder host memuat keluaran iperf3/ping yang Anda simpan. Source image juga
mencakup skrip summarize_ports.py dan summarize_energy.py sebelumnya.

Contoh analisis setelah log dikumpulkan:

```bash
python3 tools/analyze_qos.py --iperf hasil_GNS3_run_baru/h3/qos/M0_low/receiver.json --ping hasil_GNS3_run_baru/h1/qos/M0_low/ping.txt --output ringkasan_M0_low.json
```

Parser memakai statistik receiver; RTT p95 menggunakan nearest rank. Selisih RTT
berurutan dihitung atas sample yang berhasil diterima dan bukan definisi jitter
UDP. Simpan juga jumlah paket ICMP dan sampel RTT.

## 8. Matriks penelitian berikutnya

Bandingkan M0, M1 shadow dan M1 actuate dengan pola yang sama, minimal pilot beberapa
run untuk menilai variasi. Uji rendah, tinggi, burst, dan transisi secara terpisah.
Reset kondisi awal, gunakan durasi/warm-up yang sama, dan catat versi image/kernel,
CPU/RAM, qdisc, offload serta jumlah flow. Tentukan replikasi utama dari presisi
hasil pilot, bukan hanya satu run terbaik.

Belum ada angka throughput/RTT/loss baru pada paket ini. Angka 116 W atau108,8 W
pada model adalah asumsi, bukan pengukuran listrik GNS3 VM/laptop.
