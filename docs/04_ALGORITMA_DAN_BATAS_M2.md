# Algoritma dan batas hybrid M2

## Graf dan biaya

IPv4, OpenFlow 1.3, topologi statis, proxy ARP. TCP/UDP menggunakan 5-tuple.
ICMP dikelompokkan per IP/protokol, tanpa membedakan identifier. Discovery
dinamis dan link paralel belum didukung.

u(e) adalah maksimum fraksi TX kedua endpoint, pendekatan konservatif full
duplex. Link layak jika status ACTIVE, switch terhubung, counter segar dan
0 ≤ u < 0.9. Counter hilang/stale bukan dianggap nol.

```text
c(e) = 1 + utilization_penalty_w*u(e)^2/energy_scale_w
       + activation_w(e)/energy_scale_w

activation_w = 0 untuk ACTIVE
activation_w = 2*(port_active_w-port_sleep_w)
               + transition_j_per_link/expected_idle_seconds untuk SLEEP
```

Cost tak berdimensi merupakan surrogate energi/beban, bukan watt terukur.
Konstanta 1 memberi penalti hop. SLEEP hanya masuk perencanaan wake, tidak
langsung dipasang. Tidak ada biaya aktivasi chassis karena chassis tetap on.

## Dijkstra dan feromon

Per pasangan switch asal–tujuan berarah, flow data pertama memakai Dijkstra.
Feromon awal 1, jalur Dijkstra 5, batas 0.05–10. ARP tidak memicu inisialisasi.
Flow baru sesudahnya memakai ACO, default 16 semut × 3 iterasi:

```text
eta(e) = (1-u(e))/c(e)
p(i→j) = tau(e)^alpha * eta(e)^beta / jumlah_bobot_tetangga_layak
score(path) = jumlah_e c(e)/(1-u(e))
```

alpha=1, beta=2. Tabu list mencegah loop. Peluang eksplorasi 0.1 memilih tetangga
belum dikunjungi secara seragam; dead end dibuang. Setiap iterasi menguapkan
feromon dengan rho=0.1 dan memberi deposit untuk semut sukses:

```text
tau(e) = max(tau_min, (1-rho)*tau(e))
delta_tau_semut = Q/(jumlah_semut*score(path)), Q=1
```

Deposit dibatasi tau_max. Jalur akhir dipilih probabilistik dari kandidat unik
dengan bobot geometric_mean(tau)^alpha / score(path)^beta, bukan selalu minimum.
Jika anggaran semut gagal menemukan jalur yang ada, Dijkstra fallback dicatat
secara eksplisit. Setelah semua barrier diterima, tambahan reward jalur Q/score
diberikan. Reward berbasis model/counter, bukan energi paket terukur.

Evaporasi juga terjadi setiap poll (default 2 detik). Laju total bergantung
waktu dan jumlah keputusan; jadwal trafik harus sama dalam perbandingan.
Maksimal 128 pasangan disimpan, FIFO eviction; pasangan terhapus diinisialisasi
lagi dengan Dijkstra. Seed default 42, dapat diubah saat start.

## Flow aktif dan kontrol port

Flow aktif mempertahankan jalur. Affinity dihapus setelah snapshot lengkap dan
segar seluruh switch di jalur memastikan cookie aturan hilang, dengan grace
35 detik; bukan expiry waktu saja. Rule idle_timeout 30 detik. Gangguan eksternal
membatalkan aturan/affinity dan memicu re-seed Dijkstra pada graf baru.

Kebijakan M1 dipakai kembali: statistik/flow references segar, idle hold,
break-even model, tidak ada pending barrier, dan konektivitas host terjaga.
Port manajemen/access tidak dimatikan. Wake hanya untuk port tidur milik
controller dan menunggu konfirmasi kedua endpoint. Timeout/error memicu
fail-open terbatas pada port yang dinonaktifkan sesi tersebut.

## Batas klaim

- Belum ada reservasi demand/admission control: beberapa flow baru dalam satu
  interval polling dapat memilih kapasitas yang sama sebelum counter berubah.
- Residual memakai fraksi kapasitas; penelitian ini core homogen 100 Mbps.
  Jaringan heterogen membutuhkan evaluasi tambahan.
- Tidak menjamin optimum global atau selalu mengalahkan Dijkstra.
- Anggaran semut membatasi perhitungan per keputusan; belum ada benchmark
  skala besar/pembatasan laju PacketIn.
- PORT_DOWN hanya administrasi port, bukan bukti perangkat fisik low-power
  atau listrik host GNS3 berkurang. Energi log memakai konstanta ilustratif.
- Barrier memastikan urutan pemrosesan pesan, bukan keberhasilan QoS.

## Sumber teknis

- [Ryu 4.34 — OpenFlow 1.3](https://ryu.readthedocs.io/en/latest/ofproto_v1_3_ref.html):
  FlowMod, PortMod, stats dan barrier.
- [Dorigo — Ant colony optimization](https://www.scholarpedia.org/article/Ant_colony_optimization):
  prinsip probabilitas feromon/heuristik dan evaporasi. Biaya energi, seeding
  dan kebijakan runtime paket ini adalah desain proyek, bukan reproduksi
  ataupun klaim hasil dari artikel tersebut.
