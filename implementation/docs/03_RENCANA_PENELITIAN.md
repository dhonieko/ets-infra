# Rencana penelitian dan keputusan lanjut

Pembaruan v0.2: M1 prototype sudah tersedia; lihat dokumen 04–06 untuk implementasi aktual.
Bagian di bawah adalah rancangan roadmap, bukan pernyataan bahwa seluruh tahap telah selesai.

## Tujuan

Menguji pengurangan estimasi energi jaringan SDN melalui seleksi jalur dan
konsolidasi flow, dengan kualitas layanan serta overhead controller yang terukur.
Hasil emulasi daya tidak dipresentasikan sebagai pengukuran listrik perangkat nyata.

Judul kerja: Evaluasi Routing Hemat Energi Berbasis K-Shortest Paths dan
Konsolidasi Trafik dengan Histeresis pada SDN Menggunakan Ryu dan GNS3.

## Roadmap dengan gerbang keputusan

| Tahap | Pekerjaan | Bukti selesai |
|---|---|---|
| M0 (tersedia) | Baseline, OOB, routing IPv4, monitoring | Semua acceptance checklist live lolos |
| Model energi | Tetapkan komponen daya, sumber nilai, transisi | Satuan konsisten dan tanpa double counting |
| M1 (prototype tersedia) | Energy-aware Dijkstra + kebijakan energi konservatif | Flow tetap benar saat jalur dinonaktifkan |
| M2 | KSP + greedy tambahan energi + konsolidasi + histeresis | Penghematan estimasi dengan kendala kapasitas |
| M3 opsional | Dijkstra-initialized ACO memperbaiki alokasi beberapa flow | Manfaat dibanding M2, overhead dicatat |
| Eksperimen utama | Parameter terkunci, run berpasangan, topologi lebih besar | Dataset eksperimen beserta konfigurasi |
| Analisis | Energi/QoS, interval kepercayaan, ablation, sensitivitas daya | Kesimpulan sesuai bukti |
| Paper | Metode dan hasil dapat direproduksi | Source, config, log, limitations terdokumentasi |

Jadwal praktis: M0 sekitar 2–4 sesi, model energi/M1 sekitar 2–3 sesi, M2 sekitar
3–5 sesi, pilot/main experiment/analisis sesuai variasi hasil. Ini estimasi kerja,
bukan tenggat atau jadwal otomatis.

## RQ

1. Apakah seleksi tambahan energi mengurangi estimasi energi terhadap routing hop?
2. Apakah histeresis mengurangi transisi dan gangguan saat trafik berfluktuasi?
3. Apakah ACO memperbaiki alokasi dibanding heuristik sederhana secara sepadan
   dengan overhead? RQ3 digunakan jika M3 dikerjakan.

Kebaruan belum diklaim. ACO energy-aware SDN dan optimasi energi berkendala kapasitas
sudah memiliki penelitian terdahulu. Kajian literatur 2021–2026 perlu memeriksa
pembeda metode, biaya transisi, konsolidasi, dan stabilitas, dilengkapi karya dasar.

## Model energi yang harus ditetapkan sebelum M1

Untuk tahap pertama gunakan port/link sebagai objek pengendalian.
Mematikan port virtual tidak menghentikan VM dan tidak otomatis menghemat daya
switch chassis. Selama switch hidup, daya dasarnya tetap dihitung.

Model konseptual untuk satu interval:

P(t) = jumlah daya dasar switch yang tetap hidup
       + jumlah tambahan daya port sesuai status
       + komponen beban jika digunakan dan memiliki dasar sumber.

E = integral P(t) terhadap waktu + jumlah energi transisi.

Jika parameter daya total perangkat sudah termasuk seluruh port, jangan tambahkan
ulang daya port. Gunakan model komponen atau model total yang konsisten.
Catat kedua endpoint port sebuah link; nyatakan apakah parameter link sudah
mencakup keduanya. Jaringan OOB tetap menyala dan dihitung sebagai konstanta jika
batas sistem energi memasukkannya. Daya controller sebaiknya diukur terpisah;
CPU persen saja tidak dapat dikonversi menjadi watt tanpa model yang tervalidasi.

Hitung energi per bit dari data receiver yang berhasil diterima, dengan ruang
lingkup run yang sama. Jika tidak ada data diterima, rasio tidak terdefinisi.
Analisis sensitivitas beberapa profil daya dan energi transisi diperlukan.

## Spesifikasi M2

- Bentuk kandidat loopless maksimal K; nilai awal 3 pada topologi kecil.
- K dihitung dari ranking bobot yang dinyatakan dan dibatasi hop/path stretch;
  kandidat hop-shortest dapat melewatkan jalur energi terbaik. Laporkan batas ini.
- Saring dengan kapasitas tersisa dan estimasi demand flow. Statistik port saja
  belum memberi kebutuhan flow baru: gunakan demand trafik eksperimen yang
  diketahui pada fase awal, lalu bedakan dari estimasi demand online.
- Reservasi kapasitas saat memasang flow mencegah banyak PacketIn mengambil
  kapasitas tersisa yang sama sebelum statistik berikutnya tersedia.
- Pilih tambahan daya terendah; tie-break utilisasi maksimum, lalu hop, lalu ID.
- Flow tetap di satu jalur; jangan merandom tiap paket karena potensi reordering.
- Konsolidasi memindahkan flow untuk mengosongkan link yang aman dinonaktifkan.
- Gunakan state ACTIVE, DRAINING, SLEEP, WAKING dan waktu minimum antartransisi.
- Simpan topologi fisik terkonfigurasi terpisah dari graf forwarding aktif;
  link sleep tetap calon wake-up. Jangan menunggu trafik pada link sleep.
- Aktifkan jalur, verifikasi, pasang aturan baru dengan konsistensi jalur,
  kemudian pindahkan trafik dan hapus aturan lama. Barrier saja bukan solusi
  lengkap konsistensi multi-switch saat merutekan ulang flow aktif.
- Jangan menganggap loss/counter nol selama satu interval sebagai bukti idle.
- Bila tidak ada kandidat feasible: aktifkan sumber daya yang memungkinkan;
  jika tetap tidak cukup, gunakan kebijakan admission/penolakan yang dilaporkan.

Parameter pilot contoh: polling 2 detik, ambang wake 75% selama 3 interval,
ambang konsolidasi 30% selama 15 detik, minimum dwell 10 detik. Ambang bawah
hanya pemicu pemeriksaan; seluruh demand sesudah migrasi harus tetap feasible.
Nilai ini belum optimal dan belum diimplementasikan pada M0.

## Fair comparison dan ablation

Perbandingan metode energi memakai model daya, demand, kapasitas, wake delay,
controller plumbing, dan workload yang sama. M0 all-active adalah baseline
sistem; jangan mengatribusikan seluruh beda M0 vs M2 pada KSP saja.

Bandingkan M1 vs M2 dengan kebijakan energi yang sama untuk mengisolasi routing.
Ablation: M2 tanpa histeresis; M2 tanpa konsolidasi; M3 tanpa inisialisasi Dijkstra.
Jika M3 digunakan, berikan anggaran semut/iterasi/waktu yang tetap dan log seed.
ACO sebaiknya mengoptimalkan alokasi beberapa flow, bukan sekadar memilih minimum
skor di antara tiga kandidat yang semuanya sudah dievaluasi.

## Desain eksperimen

Mulai dari 5 switch untuk validasi. Tambahkan 10–15 switch/topologi mesh dengan
link bersama dan beberapa pasangan flow untuk menguji kompetisi kapasitas.
Pola: rendah, sedang, tinggi, ramp, burst, serta failure/recovery terpisah.

Gunakan UDP terkontrol untuk offered load dan TCP paralel untuk respons aplikasi.
Warm-up, durasi ukur, cooldown, dan inisialisasi seluruh state harus identik.
Ubah urutan metode antar-run agar drift kondisi mesin tidak selalu memihak satu metode.
Seed workload berpasangan antar-metode; seed ACO dicatat terpisah.
Jangan menganggap interval statistik dalam satu run sebagai replikasi independen.

Pilot awal dapat memakai 5 run per kondisi untuk mengestimasi variasi. Tentukan
jumlah replikasi utama dari variasi/presisi yang dibutuhkan, bukan menjadikan
angka pilot sebagai jaminan kecukupan statistik. Pisahkan trace/seed tuning dari
trace/seed pengujian utama. Kunci parameter sebelum eksperimen utama.

Ringkas hasil per run: estimasi joule, energi/bit delivered, throughput receiver,
loss, jitter, RTT, waktu komputasi, CPU controller, reroute, dan port transitions.
RTT bukan one-way delay. Gunakan interval kepercayaan perbedaan berpasangan;
untuk banyak perbandingan inferensial rencanakan koreksi multiplicity.
Jangan hanya menyimpulkan dari satu nilai terbaik atau p-value.

## Catatan literatur awal

- Torkzadeh et al. (2021), Energy-aware routing considering load balancing for SDN:
  a minimum graph-based Ant Colony Optimization.
  https://doi.org/10.1007/s10586-021-03263-x
  Abstrak penerbit menunjukkan fase ACO pembentukan subgraf dan routing berbobot.
  Detail implementasi perlu ditelaah dari naskah lengkap sebelum replikasi.
- Energy-Aware Routing in Software-Defined Network using Compression (2018).
  https://doi.org/10.1093/comjnl/bxy029
  Dasar optimasi energi dengan kendala kapasitas serta ruang aturan forwarding.
- NetworkX shortest_simple_paths, dokumentasi resmi implementasi Yen.
  https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.simple_paths.shortest_simple_paths.html

Dokumen ini rancangan kerja; bukan systematic literature review yang sudah selesai.
