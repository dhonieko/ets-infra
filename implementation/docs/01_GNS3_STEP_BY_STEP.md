# Panduan pelan-pelan: membangun M0 di GNS3

## 1. Sasaran pertama

Target pertama: h1 dapat ping h3 melalui OVS1–OVS2–OVS4, statistik port tersimpan,
dan dua jalur lain tetap tersedia. Belum mengaktifkan sleep/wake atau ACO.

## 2. Pilih lingkungan

Sediakan satu VM Ubuntu controller, lima node Linux OVS, dan empat host Linux.
Host Linux dipakai karena memerlukan iperf3; VPCS saja tidak cukup.

Untuk komputer RAM 16 GB, mulai dengan VM/controller 2 GB, tiap OVS 512 MB–1 GB,
dan host Linux ringan. Alokasi ini perkiraan; pantau RAM/CPU dan jangan sampai host swap.
Container dapat mengurangi beban, tetapi OVS memerlukan kernel/privilege yang benar;
panduan awal mengasumsikan VM Linux dengan systemd dan OVS kernel datapath.
Jika virtualisasi GNS3 VM belum bekerja, selesaikan masalah tersebut dahulu.

Profil controller kandidat: Ubuntu 20.04 / Python 3.8 untuk kompatibilitas Ryu 4.34.
Profil ini belum diuji pada mesin pengguna. Gunakan VM lab terisolasi dengan pembaruan
keamanan yang tersedia; jangan memasangnya sebagai layanan publik. Python 3.10/3.13
milik host Windows tidak perlu diubah. Node OVS boleh memakai Ubuntu lain yang
mendukung paket Open vSwitch dan OpenFlow 1.3.

## 3. Buat node dan adapter

Nama: CTRL, OVS1, OVS2, OVS3, OVS4, OVS5, h1, h2, h3, h4, dan OOB-SW.
OOB-SW adalah Ethernet switch biasa, bukan bagian topologi data.

- CTRL: minimal 1 adapter OOB.
- OVS1 dan OVS4: minimal 6 adapter (eth0–eth5).
- OVS2, OVS3, OVS5: minimal 3 adapter (eth0–eth2).
- Setiap host: 2 adapter, eth0 manajemen, eth1 data.
- Pastikan VM hasil clone mempunyai MAC adapter yang unik.

Nama eth0/eth1 pada panduan adalah kontrak konfigurasi. Jika Linux menampilkan
ens3/ens4, petakan adapter dengan `ip -br link` dan MAC pada GNS3. Sesuaikan nama
interface di skrip secara eksplisit sebelum menjalankan. Nomor OpenFlow tetap sesuai tabel.
Jangan mengasumsikan urutan adapter tanpa pemeriksaan.

## 4. Sambungkan OOB

Hubungkan eth0 seluruh OVS, eth0 seluruh host, dan adapter CTRL ke OOB-SW.
Gunakan subnet contoh 192.168.56.0/24 yang tidak bentrok dengan jaringan Anda.

| Node | IP manajemen contoh |
|---|---|
| CTRL | 192.168.56.10 |
| OVS1–OVS5 | 192.168.56.11–192.168.56.15 |
| h1–h4 | 192.168.56.21–192.168.56.24 |

Pasang IP melalui pengaturan jaringan OS VM, atau untuk percobaan sementara:

```bash
sudo ip addr add 192.168.56.10/24 dev eth0
sudo ip link set eth0 up
```

Ganti IP sesuai node; jangan menambahkan ulang bila sudah ada. Jangan memasukkan
eth0 ke br0. Tidak diperlukan default gateway untuk komunikasi OOB satu subnet.
Akses internet instalasi dapat memakai NAT/adapter tambahan yang tidak masuk br0.
Verifikasi OVS1 dapat `ping 192.168.56.10`. Jika firewall aktif, izinkan TCP 6653 dari
subnet OOB, misalnya `sudo ufw allow from 192.168.56.0/24 to any port 6653 proto tcp`.

## 5. Sambungkan data plane sesuai tabel

| Ujung A | Interface / OpenFlow port | Ujung B | Interface / OpenFlow port |
|---|---|---|---|
| h1 | eth1 | OVS1 | eth1 / 1 |
| h2 | eth1 | OVS1 | eth2 / 2 |
| OVS1 | eth3 / 3 | OVS2 | eth1 / 1 |
| OVS1 | eth4 / 4 | OVS3 | eth1 / 1 |
| OVS1 | eth5 / 5 | OVS5 | eth1 / 1 |
| OVS2 | eth2 / 2 | OVS4 | eth3 / 3 |
| OVS3 | eth2 / 2 | OVS4 | eth4 / 4 |
| OVS5 | eth2 / 2 | OVS4 | eth5 / 5 |
| h3 | eth1 | OVS4 | eth1 / 1 |
| h4 | eth1 | OVS4 | eth2 / 2 |

Gunakan satu OVS1 dan satu OVS4. Terdapat tiga jalur paralel, bukan node duplikat.

## 6. Instal dependensi pada node

Salin folder sdn_m0 ke CTRL, seluruh OVS, dan host melalui SCP/shared folder.
Contoh lokasi kerja: `~/sdn_m0`. Pada semua perintah berikut, masuk ke folder tersebut.

Pada OVS1–OVS5:

```bash
sudo apt update
sudo apt install -y openvswitch-switch python3 iproute2
sudo systemctl enable --now openvswitch-switch
```

Pada h1–h4:

```bash
sudo apt update
sudo apt install -y iperf3 iputils-ping iproute2
```

Pada CTRL dengan Python 3.8:

```bash
sudo apt update
sudo apt install -y python3.8-venv python3-dev gcc
python3.8 -m venv .venv
source .venv/bin/activate
python -m pip install 'pip==23.3.2' 'setuptools==57.5.0' 'wheel==0.37.1'
python -m pip install -r requirements-controller.txt
EVENTLET_NO_GREENDNS=yes python -c "import ryu; import eventlet; print('Import dasar OK')"
```

Jika instalasi/import gagal, simpan traceback lengkap dan versi Python. Jangan
mengganti dependensi secara acak lalu mengambil data eksperimen. Profil belum
terkunci sampai ryu-manager benar-benar dapat dijalankan dan smoke test lulus.

## 7. Konfigurasi OVS

Pada setiap OVS, tampilkan rencana dahulu, dengan dpid sesuai nama node:

```bash
python3 scripts/configure_ovs.py --dpid 1 --controller 192.168.56.10
```

Periksa bahwa eth0 tidak tercantum sebagai port br0. Setelah cocok, terapkan:

```bash
sudo python3 scripts/configure_ovs.py --dpid 1 --controller 192.168.56.10 --apply
```

Ganti 1 menjadi 2, 3, 4, atau 5 pada node bersangkutan. Skrip hanya untuk node lab;
menimpa qdisc pada interface data. Bawaan dry-run, dan menolak interface data yang
mempunyai alamat IPv4/default route serta br0 dengan port tak terduga.

Link internal dibatasi TBF 100 Mbps pada kedua arah. Port akses dibatasi 1 Gbps.
TBF memperkenalkan buffering; ini bagian konfigurasi eksperimen yang harus identik
pada semua metode. Utilisasi dapat sementara melebihi 100% karena burst/polling.
Pengaturan tidak otomatis persisten setelah reboot.

Verifikasi pada setiap OVS:

```bash
sudo ovs-vsctl show
sudo ovs-ofctl -O OpenFlow13 show br0
sudo tc -s qdisc show
```

Nomor port aktual harus persis seperti tabel. ofport_request adalah permintaan;
periksa hasil nyata. Jika -1 atau pemetaan berbeda, jangan lanjutkan.

## 8. Konfigurasi host

Pada h1:

```bash
bash scripts/configure_host.sh 1
sudo bash scripts/configure_host.sh 1 --apply
```

Pada h2/h3/h4 ganti angka menjadi 2/3/4. Skrip memberi IP 10.0.0.N/24,
MAC 02:00:00:00:00:0N, dan batas egress 1 Gbps pada eth1.
Jalankan sekali setelah boot; pengulangan --apply menolak eth1 yang sudah ber-IP.
Jika perlu mengulang, periksa kondisi interface dan ubah secara manual.
Jangan memakai IP/MAC acak karena controller menggunakan registrasi statis.

Verifikasi `ip -br addr` dan `ip link show eth1`.

## 9. Jalankan controller

Pada CTRL:

```bash
source .venv/bin/activate
SDN_METHOD=M0 SDN_ACTUATE=0 bash scripts/run_controller.sh
```

Biarkan terminal terbuka. Dari terminal CTRL lain:

```bash
ss -lnt | grep 6653
```

Pada tiap OVS:

```bash
sudo ovs-vsctl list Controller
```

Harus tampak `is_connected: true`. Tunggu 10 detik agar deskripsi port dan statistik
awal terkumpul. Lihat CSV controller.csv: connected_switches harus 5.
Jangan menjalankan simple_switch_13 bersamaan; broadcast flooding pada topologi
berloop dapat menyebabkan broadcast storm.

## 10. Uji pertama

Pada h1:

```bash
ping -I eth1 -c 20 10.0.0.3
```

Periksa routes.csv: arah h1→h3 semestinya 1-2-4 jika seluruh link sehat.
ICMP balasan dihitung sebagai arah terpisah, biasanya 4-2-1.
Beberapa paket awal dapat hilang saat pembentukan koneksi; ulangi setelah warm-up.
Untuk bukti forwarding, periksa flow dan perubahan penghitung byte di OVS1/2/4.
Setelah ini ikuti dokumen pengujian, bukan langsung menguji sleep/wake.
