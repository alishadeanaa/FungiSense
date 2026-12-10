# Kalibrasi Panduan Budidaya Jamur Tiram dengan Dashboard Fungi-Sense
Dibuat otomatis 2026-12-11 00:43. Sumber panduan: Budidaya Jamur Tiram (PDF). Threshold dashboard berasal dari Skema ProSada (ditetapkan admin) dan tidak diubah; angka PDF dipakai sebagai target optimal.

## Perbandingan aturan

| Topik | Panduan PDF | Dashboard | Status | Catatan |
|---|---|---|---|---|
| Kelembapan ideal | 80–90% (hal. 1, 5) | Normal 80–90% | Sesuai | Rentang ideal PDF sama dengan rentang Normal dashboard. |
| Suhu optimal | 25–26°C (hal. 5) | Normal 22–28°C | Sesuai | Optimal PDF berada di dalam rentang Normal; dipakai sebagai target optimal yang lebih sempit (Normal belum tentu optimal). |
| Risiko baglog kering | suhu > 28°C dan kelembapan < 70% (hal. 10) | Suhu > 28°C = Peringatan, kelembapan < 70% = Kritis | Sesuai | Batas risiko PDF sama dengan batas status dashboard; kondisi gabungan dihitung terpisah. |
| CO2 | Kadar tinggi: tangkai panjang, tudung kecil; rendah: tudung besar (hal. 5) | Normal 500–1000 ppm, Kritis > 1500 ppm | Pelengkap | PDF tidak memberi angka; menjelaskan dampak CO2 tinggi pada kualitas jamur. |
| Kelembapan berlebih | Tambah sirkulasi udara, hentikan penyiraman (hal. 9) | Kelembapan tinggi: Exhaust Fan ON, Water Sprayer OFF | Sesuai | Juga memicu hama ulat bila dibiarkan (hal. 8–9). |
| Kelembapan kurang / daerah panas | Penyiraman min. 3× sehari, tong air di kumbung, sirkulasi ditutup siang & dibuka malam (hal. 7) | Kelembapan rendah: Water Sprayer ON; suhu tinggi: Exhaust Fan ON | Sejalan | PDF menambah tindakan manual di luar aktuator. |
| Cahaya | ± 40 lux merata / 10–15%, bukan sinar matahari langsung (hal. 5, 10) | Tidak dipantau | Belum dipantau | Tidak ada sensor cahaya di perangkat IoT. |

## Kondisi kumbung dibanding panduan (7 hari data terakhir)

| Kumbung | Rata-rata suhu | Suhu optimal PDF 25–26°C | Suhu Normal dashboard | Kelembapan ideal 80–90% | Titik risiko baglog kering | Kecenderungan |
|---|---|---|---|---|---|---|

Catatan: kondisi bisa berstatus Normal di dashboard tetapi belum optimal menurut panduan (misalnya suhu 23°C: Normal, namun di bawah optimal 25–26°C).
