# Solusi error overwrite proyek GNS3

Pesan yang dilaporkan:

```text
Error while overwrite project: DELETE /projects/a478e773-20fb-42df-a07f-bb4fcde6b185 not found
```

GNS3 sedang mencoba menghapus proyek lama dalam proses overwrite, tetapi
server mengembalikan status tidak ditemukan. Pesan ini saja belum cukup
untuk memastikan apakah penyebabnya folder sisa impor, referensi proyek lama,
server berbeda, atau ketidakcocokan versi GUI/server.

## Coba impor sebagai proyek baru

1. Batalkan dialog overwrite, lalu tutup proyek yang sedang terbuka.
2. Ekstrak paket versi 0.5 ke folder baru; jangan gabungkan dengan paket lama.
3. Di GNS3 desktop 2.2.x, pilih **File → Import portable project**.
4. Pilih `project/EnergyAwareSDN_Hybrid_M2.gns3project` dari paket baru.
5. Gunakan nama proyek `EnergyAwareSDN_Hybrid_M2_v05` dan lokasi tujuan baru
   yang belum digunakan, misalnya folder `EnergyAwareSDN_ImportBaru`.
   Jangan membuat proyek kosong dengan nama tersebut sebelum impor.
6. Jika muncul pertanyaan overwrite, pilih **No/Cancel**, lalu gunakan nama
   dan lokasi lain yang belum digunakan.
7. Selesaikan impor. Jika diminta memilih compute, gunakan Linux compute atau
   GNS3 VM tempat kedua image Docker telah dibangun sesuai panduan 01.

Salinan ini memiliki ID proyek, node, dan link baru; `SDN_PROJECT_ID` serta
manifest sudah diselaraskan. ID baru mengurangi bentrok dengan salinan lama,
tetapi tidak memperbaiki masalah koneksi/server atau folder tujuan yang sama.
Jangan mencampurkan manifest/tools dari kedua paket saat mengambil hasil.

## Jika masih gagal

- Tutup GNS3 lalu buka kembali. Jika perlu restart GNS3 VM/server setelah
  menghentikan lab lain dan menyimpan pekerjaan yang sedang berjalan.
- Pastikan server yang terhubung memang server yang akan dipakai. Cek versi
  desktop melalui **Help → About** dan versi server/GNS3 VM; gunakan versi
  yang cocok. Paket ini menargetkan format GNS3 2.2.x, bukan 3.x.
- Jangan menghapus folder proyek atau database GNS3 untuk mengatasi error ini.
  Pertahankan salinan proyek lama sebagai cadangan.
- Untuk diagnosis berikutnya, catat OS, versi GUI dan server, penggunaan
  local server/GNS3 VM, nama file yang dipilih, serta log server pada waktu error.

## Batas validasi

JSON, skema, hubungan port, dan kesesuaian arsip portable diperiksa secara
offline. Impor melalui GUI GNS3 belum diuji di lingkungan penyusunan ini.
Image `sdn-lab/controller:0.5` dan `sdn-lab/node:0.5` tetap harus dibangun
di compute tujuan. Error image yang muncul setelah impor adalah masalah
berikutnya yang perlu ditangani sesuai panduan 01.
