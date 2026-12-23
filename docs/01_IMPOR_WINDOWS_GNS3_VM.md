# Langkah impor pada Windows dan GNS3 VM

## 1. Prasyarat

Komputer Windows menjalankan GUI GNS3; node Docker berjalan di Linux compute,
umumnya GNS3 VM. Docker node tidak dijalankan langsung pada local server Windows.
GNS3 VM harus sudah dapat start dan terhubung ke GUI. Jika sebelumnya muncul
masalah VT-x/EPT atau GNS3 VM belum configured, selesaikan itu terlebih dahulu.
Alternatifnya gunakan remote GNS3 server Linux yang sudah berfungsi.

Untuk komputer RAM 16 GB, alokasi awal GNS3 VM sekitar 4 vCPU dan 6 GB RAM dapat
dicoba, lalu disesuaikan berdasarkan penggunaan aktual. Ini saran alokasi, bukan
hasil benchmark. Container berbagi layer image sehingga tidak memerlukan lima
VM switch terpisah.

## 2. Salin paket ke compute Linux

Ekstrak paket ZIP pada Windows. Salin folder gns3_sdn_hybrid_v05 ke GNS3 VM/Linux
compute menggunakan SCP, SFTP, atau shared folder yang tersedia. Gunakan IP,
username, dan metode akses yang ditampilkan/dikonfigurasi oleh GNS3 VM Anda.
Jangan menggunakan contoh credential yang tidak sesuai lingkungan Anda.

Seluruh build berikut dijalankan pada compute tersebut, dari folder paket:

```bash
sudo docker version
sudo modprobe openvswitch
sudo bash tools/build_images.sh
```

Build memerlukan internet untuk base image dan paket APT/PyPI. Script menghasilkan
dua image lokal dengan tag yang sama seperti yang dirujuk proyek. Output build
mencakup uji import Ryu dan versi OVS apabila build benar-benar berhasil.

Image node menggunakan Ubuntu 22.04 dengan OVS dari repositori; image controller
menggunakan Python 3.8.20 dan dependensi Ryu yang versinya dicatat dari pengujian
sebelumnya. Versi OVS aktual perlu dicatat setelah build, tidak diasumsikan sama
dengan versi 3.3.0 dari backend dummy sebelumnya.

Jika `modprobe openvswitch` gagal karena module tidak ada, compute harus memakai
kernel yang menyediakan OVS. Jangan mengganti kernel networking dengan dummy
backend lalu menganggapnya sebagai hasil GNS3 kernel.

## 3. Pilih cara membuka proyek

### Cara A melalui impor portable

Pada GUI GNS3, gunakan menu impor portable project dan pilih:

```text
project/EnergyAwareSDN_Hybrid_M2.gns3project
```

Ikuti dialog pemilihan server/compute bila muncul. Semua Docker node harus
berjalan pada Linux compute/GNS3 VM tempat kedua image dibangun. Apabila node
masih menunjuk ke local server Windows atau image tidak ditemukan, hentikan
proses start dan gunakan Cara B.

### Cara B siapkan berkas dengan compute ID eksplisit

Script ini membaca daftar compute dari GNS3 controller API, lalu membuat salinan
proyek. Jalankan dari Windows dengan Python, atau dari komputer yang bisa
mengakses controller GNS3. Endpoint bawaan GUI lokal adalah contoh berikut:

```powershell
python tools/compute_project.py --server http://127.0.0.1:3080 --list
```

Pilih `compute_id` dari GNS3 VM yang berstatus connected. Kemudian:

```powershell
python tools/compute_project.py --server http://127.0.0.1:3080 --compute-id ID_HASIL_LIST --output EnergyAwareSDN_VM.gns3
```

Ganti ID_HASIL_LIST dengan nilai aktual. Script tidak memilih server secara
sembarang dan tidak mengubah pengaturan server. Buka berkas .gns3 hasilnya pada
GUI GNS3 yang sama. Jika controller API membutuhkan autentikasi, gunakan fasilitas
pemilihan compute GUI atau konfigurasi autentikasi API yang sesuai; script
bawaan ini tidak memasukkan credential.

Pada Linux local compute, berkas .gns3 asli menggunakan compute_id `local`.

## 4. Periksa isi topologi

Harus terdapat CTRL, OOB-SW, OVS1–OVS5, dan h1–h4. Total 11 node, 20 link.

| Node | Adapter | IP manajemen | IP data |
|---|---:|---|---|
| CTRL | 1 | 192.168.56.10 | — |
| OVS1 | 6 | 192.168.56.11 | bridge data tanpa IP |
| OVS2 | 3 | 192.168.56.12 | bridge data tanpa IP |
| OVS3 | 3 | 192.168.56.13 | bridge data tanpa IP |
| OVS4 | 6 | 192.168.56.14 | bridge data tanpa IP |
| OVS5 | 3 | 192.168.56.15 | bridge data tanpa IP |
| h1–h4 | 2 masing-masing | 192.168.56.21–24 | 10.0.0.1–4 |

eth0 selalu manajemen. Adapter Docker memakai penomoran nol: adapter 0 = eth0,
adapter 1 = eth1. Port OpenFlow data pada OVS sengaja diminta sama dengan nomor
eth-nya. OOB-SW menggunakan adapter 0 dan nomor port 0–9.

## 5. Start node dan periksa startup

Start semua node lalu buka console CTRL, satu OVS, dan satu host. Start command
menjalankan konfigurasi otomatis, kemudian membuka bash. Periksa:

```bash
cat /var/log/sdn/startup.log
cat /var/log/sdn/startup.json
ip -br addr
```

Pada OVS1:

```bash
ovs-vsctl show
ovs-ofctl -O OpenFlow13 show br0
tc -s qdisc show
```

eth0 tidak boleh menjadi anggota br0. Link core dibatasi TBF 100 Mbps pada kedua
arah; port akses 1 Gbps. MTU data 1500; offload dinonaktifkan sebisanya dan output
perintah tersimpan di startup.log. Periksa fitur aktual bila uji TCP bermasalah.

Pada CTRL, ping alamat manajemen salah satu OVS:

```bash
ping -c 3 192.168.56.11
```

## 6. Jalankan M0

Pada CTRL:

```bash
python3 /opt/sdn/bin/lab_control.py start --method M0
python3 /opt/sdn/bin/lab_control.py status
```

Tunggu sekitar 10 detik. Pada setiap OVS, `ovs-vsctl list Controller` harus
menunjukkan is_connected true. Kemudian lakukan pengujian di dokumen 02.

## 7. Jika ada error

- Image missing/pull access denied: build kedua image pada compute yang benar.
- Docker unsupported pada Windows local: pindahkan ke GNS3 VM/Linux compute.
- Startup gagal: baca startup.log; periksa module OVS dan jumlah adapter.
- Port OpenFlow -1: OVS/kernel/interface belum berhasil; jangan ambil data penelitian.
- Ryu keluar: baca controller.log pada run_directory yang diberikan status.
- IP/MAC berbeda: jangan mengubah host tanpa memperbarui registry controller.
- Node duplikat saat collect/reset: hentikan salinan proyek lain dengan lab marker
  yang sama; tools menolak jika menemukan dua node dengan identitas yang sama.

Paket tidak memerlukan IOS atau qcow2 berlisensi. Walaupun tidak membutuhkan
IOSv, GNS3 VM yang dipilih tetap harus dapat berjalan pada laptop Anda.
