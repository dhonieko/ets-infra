# Menjalankan hybrid M2 di GNS3

## 1. Siapkan dan impor

Ikuti README untuk membangun **kedua image 0.5** di Shell GNS3 VM/Linux compute.
Image 0.4 tidak mengandung hybrid. Dockerfile sudah memasang Ryu/OVS; tidak perlu
install manual. DNS timeout ke Docker Hub harus dibereskan sebelum build.
Impor berkas `.gns3project` baru ke nama/folder baru dan compute yang sama.
Jika node menunjuk local Windows, gunakan panduan 01 bagian compute ID eksplisit.

## 2. Periksa koneksi dan mulai shadow

Start seluruh node. Di CTRL:

```bash
ping -c 3 192.168.56.11
python3 /opt/sdn/bin/lab_control.py start --method M2 --mode shadow --seed 42
python3 /opt/sdn/bin/lab_control.py status
```

`status` menampilkan `run_directory`. Gunakan lokasi aktual ini untuk membaca
log. Tunggu 5–10 detik agar dua sampel counter masuk. Di OVS1–5 periksa
`ovs-vsctl list Controller`: `is_connected` harus true. Di host: `ip -br addr`.

## 3. Buktikan Dijkstra lalu ACO

Di h1:

```bash
ping -I eth1 -c 3 10.0.0.3
```

Flow ICMP pertama switch 1→4 menginisialisasi Dijkstra. Balasan 4→1 memiliki
inisialisasi tersendiri. ARP tidak dihitung. Di `hybrid.csv` dalam run_directory
CTRL, lihat `SELECT_DIJKSTRA_SEED` lalu `COMMITTED_DIJKSTRA_SEED`.

Di h3 buka server:

```bash
iperf3 -s -B 10.0.0.3 -p 5201
```

Di h1 buat flow baru:

```bash
iperf3 -c 10.0.0.3 -B 10.0.0.1 -p 5201 -u -b 10M -t 30 -J > /var/log/sdn/udp_10M_client.json
```

TCP kontrol iperf dan UDP data adalah flow berbeda. Setelah inisialisasi ping,
log akan menunjukkan keputusan `SELECT_ACO` dan `COMMITTED_ACO` jika semua
switch siap dan jalur tersedia. ACO boleh memilih jalur yang sama. Stage
algoritma dan perubahan feromon membuktikan mekanisme, bukan perpindahan saja.

Periksa `pheromone.jsonl`, `routes.csv`, `ports.csv`, `events.csv`,
`controller.csv`. `compute_ms` adalah waktu komputasi controller, bukan delay
jaringan. `SELECT` adalah rencana; `COMMITTED` berarti semua barrier diterima
dan paket pertama dikirim, bukan konfirmasi host menerima paket.

## 4. Uji actuate

Hentikan trafik. Pada Shell VM, dari folder paket:

```bash
sudo python3 tools/reset_lab.py --apply
```

Ini menghentikan controller terdaftar dan memulihkan port core proyek. Di CTRL:

```bash
python3 /opt/sdn/bin/lab_control.py start --method M2 --mode actuate --seed 42
```

Tunggu counter siap, lalu buat trafik ringan pada satu flow. Amati
`decisions.csv` dan `energy.csv`. Default idle hold 45 detik, startup grace
15 detik, dwell 15 detik. Hanya port tanpa referensi flow dan dengan statistik
segar yang boleh dinonaktifkan; konektivitas switch tempat host terpasang dijaga.
ACO bisa menggunakan beberapa jalur, sehingga jumlah port tidur bisa bervariasi.

Untuk kemacetan, **pertahankan trafik utama saat flow tambahan dikirim**.
Jika satu jalur aktif, beban sekitar 80–85 Mbps dapat memicu wake setelah tiga
sampel >75%. Jalankan server h4 `iperf3 -s -B 10.0.0.4 -p 5202`, kemudian
flow baru h2→h4. Wake tidak memindahkan flow aktif; kapasitas cadangan untuk flow
baru. Pemilihan masih probabilistik saat beberapa jalur layak. Utilisasi ≥90%
mengeluarkan jalur dari kandidat flow baru. Nilai ini bukan admission guarantee.

Gunakan log aktual untuk memastikan jalur awal, beban dan kondisi tidur.
Port yang dimatikan manual dianggap gangguan eksternal dan tidak diaktifkan
otomatis. Jangan menyamakannya dengan port tidur milik controller.

## 5. Bandingkan metode

Reset sebelum setiap run. Bandingkan M0, M1, M2 hybrid dan ablasi M2:

```bash
python3 /opt/sdn/bin/lab_control.py start --method M2 --routing dijkstra --mode actuate --seed 42
```

Ablasi memakai biaya/graf, flow affinity dan kebijakan port sama, tanpa ACO.
M1 berbeda rumus biaya dari M2; M1 vs M2 saja belum mengisolasi manfaat ACO.
Samakan trafik, durasi, kapasitas, mode, kondisi awal dan komputer. Ulangi
beberapa run, misalnya seed 42–51 untuk eksplorasi awal; jumlah run final perlu
ditentukan dari variasi hasil, bukan dianggap cukup hanya karena sepuluh run.

Untuk QoS simpan JSON **sisi penerima**, bukan hanya client. Jalankan server
dengan output JSON ke `/var/log/sdn/`, lalu hentikan dengan benar agar JSON
selesai. Ukur RTT ping bersamaan. RTT bukan one-way delay; loss ICMP berbeda
dari loss UDP. Lihat panduan 02 dan `tools/analyze_qos.py`.

## 6. Ambil hasil

Ketika seluruh node masih running, pada Shell VM dari root paket:

```bash
sudo python3 tools/collect_results.py --output hasil_m2_run01
```

Gunakan nama output baru setiap run. Simpan metadata, konfigurasi, versi,
seed, jadwal trafik dan seluruh log mentah. Tools memilih container melalui
ID proyek dan marker v0.5; jangan campur tools/manifest paket lama.
Watt/joule CSV tetap model, bukan pembacaan listrik fisik.
