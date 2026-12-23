# Model energi dan batas klaim M1

## 1. Model daya ilustratif

Nilai di topology.json bukan spesifikasi perangkat dan bukan hasil pengukuran:

| Parameter | Nilai contoh | Makna |
|---|---:|---|
| Daya dasar switch | 20 W | Selalu dihitung untuk masing-masing 5 OVS |
| Tambahan port core aktif | 1 W/endpoint | Di luar daya dasar |
| Tambahan port core sleep | 0,1 W/endpoint | Asumsi administratif down sebagai proxy |
| Tambahan port akses | 1 W/port switch | Selalu aktif, 4 port akses |
| Energi transisi | 1 J/link/percobaan | Sudah mencakup kedua endpoint, tidak dihitung dua kali |
| Ekspektasi idle | 60 s | Asumsi untuk amortisasi/break-even, bukan prediksi terlatih |

Daya all-active contoh = 5×20 + 12×1 + 4×1 = 116 W.
Satu link dua endpoint yang diasumsikan sleep mengurangi komponen model 1,8 W.
Menonaktifkan kedua jalur cadangan lengkap (4 link) memberi daya model 108,8 W,
bukan mematikan daya dasar OVS3 dan OVS5. Angka ini contoh aritmetika, bukan temuan.

OVS virtual yang port-nya down tetap menjalankan VM. Tidak ada dasar untuk
menyamakan angka di atas dengan penurunan listrik PC/GNS3 host.
Model ini juga tidak mencakup daya host akhir, OOB, atau energi controller.
Batas sistem tersebut harus dituliskan di paper. Jika ditambahkan, gunakan model
komponen yang konsisten; daya total perangkat tidak boleh ditambah port dua kali.

## 2. Perhitungan energi

Integrasi menggunakan jam monoton pada interval polling dan event deskripsi port.
Status down diambil dari laporan konfigurasi administratif port, bukan hanya
perintah yang baru dikirim. Endpoint yang unknown/stale dihitung aktif secara
konservatif. Riwayat sesungguhnya antara laporan port tetap tidak diketahui.

E_total_model = integral P_model(t) dt + jumlah biaya percobaan transisi.

Biaya transisi dibebankan saat percobaan perintah dimulai, termasuk percobaan
yang mungkin gagal; bukan energi transisi fisik yang diukur. Referensi all-active
memakai jendela waktu integrasi yang sama. Nilai negatif saving boleh muncul bila
biaya transisi melebihi penghematan; jangan memotongnya menjadi nol.

Sebelum publikasi, pilih parameter bersumber dari perangkat/literatur yang sesuai
dan lakukan sensitivitas. Jangan hanya mengganti label illustrative_only menjadi
false tanpa dasar. Program tidak berubah menjadi pengukur daya ketika flag diganti.

## 3. Biaya Dijkstra

Untuk link ACTIVE:

cost = 0,001 W + utilization_penalty_w × u².

Untuk kandidat SLEEP saat merencanakan wake:

cost ditambah 2×(port_active_w − port_sleep_w)
     + transition_j_per_link / expected_idle_seconds.

Semua bobot nonnegatif. Penalti u² berfungsi sebagai preferensi kepadatan; tidak
mengukur energi CPU nyata. Biaya link ini adalah heuristic proxy, bukan optimasi
energi jaringan global yang terbukti optimal. Daya dasar switch konstan sehingga
tidak dimasukkan sebagai biaya mengaktifkan chassis.

Jalur aktif yang utilitas teramati mencapai 90% disaring untuk flow baru.
ARP boleh mencari konektivitas tanpa saringan kapasitas agar resolusi alamat
terpisah dari admission. Telemetry utilisasi yang belum tersedia tidak menjamin
kapasitas; jalur dapat dipilih tanpa angka utilisasi awal.

Batas kapasitas di sini berbasis snapshot. M1 belum mengetahui demand setiap flow
baru dan belum mereservasi kapasitas. Beberapa flow baru bisa memilih kapasitas
tersisa yang sama sebelum polling berikutnya. Karena itu tidak ada jaminan QoS.

## 4. Prasyarat sleep

- Port hanya berasal dari daftar core link; OOB dan akses host tidak dikendalikan.
- Tidak ada transisi lain yang sedang berjalan.
- Semua switch terhubung dan snapshot flow tiap switch masih segar.
- Flow reply multipart sudah lengkap dan berasal dari sesi datapath yang benar.
- Tidak ada aturan yang merujuk endpoint dan tidak ada pin route baru.
- Delta TX/RX kedua endpoint nol selama hold, bukan satu sample kosong saja.
- Minimum dwell terpenuhi dan tidak ada paket yang menunggu barrier.
- Graf yang tersisa masih menghubungkan seluruh switch tempat host terpasang.
- Penghematan model selama expected idle melebihi dua biaya transisi.
- Pada kongesti berkelanjutan, runtime menahan keputusan sleep baru.

M1 memakai idle strict nol + tidak ada flow; bukan ambang konsolidasi 30% dari
rancangan M2. Tidak ada migrasi untuk mengosongkan link yang masih dirujuk flow.
Aturan tidak dikenal yang memakai group/NORMAL/FLOOD/ALL melindungi semua link.
Paket mengasumsikan tidak ada aplikasi lain atau pipeline tambahan di switch.

## 5. State machine dan kegagalan

UNKNOWN → ACTIVE setelah metadata port dan kedua endpoint up.
ACTIVE → SLEEPING ketika perintah sleep dimulai.
SLEEPING → SLEEP setelah kedua endpoint melaporkan administratif down.
SLEEP → WAKING ketika diperlukan.
WAKING → ACTIVE hanya setelah kedua endpoint up.

Perubahan eksternal menjadi FAILED dan tidak otomatis di-up oleh mekanisme
energi. Timeout/error menghentikan sleep otomatis dan mencoba pemulihan port yang
sesi ini miliki. Riwayat kepemilikan tidak persisten antar restart controller.
Kegagalan kabel saat link administratif down baru dapat diketahui saat wake;
topologi terkonfigurasi bukan bukti bahwa link fisik selalu sehat.

## 6. Validitas penelitian

Data demo_offline.py adalah telemetry buatan dengan ACK ideal setelah 2 detik.
Ia membuktikan urutan keputusan yang dieksekusi program pada input tersebut,
bukan keandalan Ryu/OVS atau penghematan energi jaringan.

Untuk penelitian: workload, shaping, waktu ukur, kondisi awal, model daya, dan
parameter harus sama antar-metode. Bandingkan per run independen dengan pola
berpasangan. Overhead dan gangguan transisi wajib dilaporkan bersama saving.

M1→M2 kelak menguji tambahan kandidat KSP dan konsolidasi. Kebaruan belum
terverifikasi; kombinasi algoritma saja tidak menjamin kontribusi ilmiah baru.
