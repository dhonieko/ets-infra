# Form hasil eksperimen — isi dari pengujian aktual

Seluruh kolom belum diisi; bukan hasil yang telah dicapai.

## Identitas

- Run ID:
- Metode/mode:
- Tanggal/jam/timezone:
- OS dan versi Python/Ryu/OVS/GNS3:
- CPU/RAM VM dan penggunaan host:
- Konfigurasi model daya dan dasar sumbernya:
- Konfigurasi link/shaping:
- Durasi warm-up/ukur/cooldown:
- Pola offered load dan seed:
- Bukti port sudah direstore sebelum run:

## Checklist integrasi

| Pemeriksaan | Hasil aktual | Bukti/log |
|---|---|---|
| M0 ping semua pasangan | | |
| Shadow tidak mengubah port | | |
| Link yang dipakai flow tetap aktif | | |
| Sleep mendapat konfirmasi kedua endpoint | | |
| Konektivitas tetap tersedia saat pruning | | |
| Wake dipicu utilisasi aktual | | |
| Jalur wake baru dipakai setelah ready | | |
| Flow baru memanfaatkan jalur tambahan | | |
| Tidak ada error/timeout berulang | | |
| Flow lama tidak diklaim bermigrasi | | |
| Restore sebelum run berikutnya | | |

## Ringkasan metrik

| Metrik | Nilai | Sumber |
|---|---|---|
| Throughput receiver | | iperf3 JSON receiver |
| UDP loss/jitter | | iperf3 JSON receiver |
| RTT/loss ping | | log ping |
| Waktu komputasi jalur | | routes.csv |
| CPU proses controller | | controller.csv |
| Jumlah transisi dan timeout | | decisions/events.csv |
| Estimasi energi dan asumsi | | energy.csv/config |
| Saving model same-window reference | | summary_energy.json |
| Gangguan saat failure/wake | | timestamp ping/event |

Saving model same-window reference bukan hasil M0 terpisah. Simpan folder run M0
berpasangan dan bandingkan performa/QoS serta energi pada jendela ukur sebanding.

## Masalah dan keputusan

- Gejala:
- Log/traceback:
- Perubahan konfigurasi yang dilakukan:
- Perlu ulang run atau tidak, beserta alasannya:
- Layak lanjut M2 setelah checklist lengkap: belum ditentukan.
