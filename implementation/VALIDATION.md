# Pembaruan validasi implementasi M1 pada paket lab v0.3

Tanggal: 19 Oktober 2026.

Source M0/M1 ini adalah implementasi dari tahap sebelumnya. Paket lab sekarang
menambahkan instalasi nyata Ryu 4.34 pada Python 3.8.20 dan OVS 3.3.0 mode dummy,
serta harness komunikasi OpenFlow/TCP. Lihat laporan utama di root paket dan
`evidence/aggregate_results.json` untuk bukti pemeriksaan aktual.

46 tes offline lulus pada Python 3.8.20 dan 3.12.14. Tes integrasi asli dijalankan
di proses terpisah dari test doubles sehingga tidak memakai Ryu tiruan.
13 run integrasi akhir lulus; satu percobaan persiapan awal gagal akibat Unix
socket dilarang, lalu backend disesuaikan ke TCP loopback. Bukti kegagalan itu
tetap dipertahankan, tidak dianggap hasil algoritma gagal atau dihapus.

Belum diuji: GNS3 GUI, OVS kernel/veth, QoS ping/iperf3, serta energi fisik.
Angka daya dalam JSON masih parameter ilustratif.
