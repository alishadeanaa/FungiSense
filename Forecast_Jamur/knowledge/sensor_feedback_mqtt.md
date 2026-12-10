# Sensor Feedback Aktuator dan Protokol MQTT di Kumbung Fungi-Sense

Dokumen ini menjelaskan sensor fisik yang memberi umpan balik (feedback) status aktuator Fungi-Sense, kelayakannya di kumbung jamur, dan cara dashboard mendeteksi alat yang rusak.

## Daftar sensor feedback

| Sensor | Dipasang pada | Yang dibaca | Topik MQTT |
|---|---|---|---|
| JSN-SR04T (ultrasonic waterproof) | Tutup atas tangki air sprayer | Persentase isi tangki 0–100% | sprayer/tank |
| YF-S201 (water flow, Hall-effect) | Pipa keluaran pompa sprayer | Debit air (L/mnt) | sprayer/status |
| ACS712 (current sensor) | Kabel daya exhaust fan di boks panel | Arus motor kipas (A) | fan/status |

Ketiganya bekerja di tegangan 3.3–5V dan langsung terhubung ke mikrokontroler ESP32, yang mengirim data ke MQTT Broker lewat Wi-Fi bawaan.

## Tahan lingkungan kumbung yang lembap dan basah

Kumbung jamur memiliki kelembapan tinggi (80–90%) dan rutin disemprot kabut air.

- JSN-SR04T memiliki probe kedap air (standar sensor parkir mobil/tangki outdoor) dan dipasang di tutup atas tangki tanpa menyentuh air, sehingga bebas korosi dan tidak terpengaruh lumut atau endapan mineral di dasar tangki.
- YF-S201 berbahan plastik food-grade tertutup rapat (sealed Hall-effect sensor), sehingga bagian elektroniknya tidak terkena air yang mengalir di dalam pipa.
- ACS712 dipasang di dalam boks panel listrik yang kering dan membaca arus kabel daya kipas secara non-invasif (terisolasi secara galvanis), sehingga aman dari kelembapan kumbung.

## Sudah terbukti di smart greenhouse dan smart farming

Komponen ini standar di pertanian presisi skala UMKM di Indonesia, bukan teknologi eksperimental yang mahal.

- JSN-SR04T + solenoid valve umum dipakai pada tandon air otomatis dan nutrisi hidroponik untuk membaca isi tangki secara bertahap (0–100%) dan memicu auto-refill saat kosong.
- YF-S201 umum dipakai pada irigasi tetes (drip irrigation) dan misting untuk mendeteksi pompa yang berjalan kering (dry run) atau nozzle yang tersumbat lumut, masalah paling sering pada penyemprot kumbung jamur.
- ACS712 + MQTT banyak diterapkan pada monitoring kipas kandang closed-house dan kumbung untuk mendeteksi fan yang mati atau putus lilitan meskipun relay sudah diperintahkan ON.

## Biaya dan kompatibilitas

- Harga masing-masing sensor sekitar Rp25.000 – Rp80.000, sehingga masuk akal diterapkan petani jamur tanpa membebani biaya operasional.
- Semua sensor kompatibel dengan ESP32 (tegangan kerja 3.3–5V, Wi-Fi bawaan).

## Efisiensi protokol MQTT di jaringan kumbung

- Kumbung jamur umumnya berada di pinggiran/pedesaan dengan koneksi internet yang tidak selalu stabil.
- MQTT memiliki overhead paket sangat kecil (mulai 2 byte) dan mendukung QoS (Quality of Service) serta Last Will and Testament (LWT).
- Dengan QoS dan LWT, status darurat seperti tangki habis (0%), nozzle mampet (FAULT_NO_FLOW), atau kipas mati (FAULT_NO_CURRENT) tetap terkirim andal ke dashboard operator meskipun sinyal terbatas. LWT juga memberi tahu dashboard bila ESP32 terputus dari broker.

## Deteksi kerusakan aktuator

Prinsipnya: perintah ON dibandingkan dengan pembacaan sensor feedback. Alat dianggap rusak bila sudah diperintah ON tetapi sensor tetap membaca 0. Saat alat OFF (standby), pembacaan 0 adalah normal, sehingga kerusakan baru terlihat ketika alat diperintah ON atau saat uji fungsi otomatis.

| Kode | Aktuator | Kondisi | Contoh payload MQTT |
|---|---|---|---|
| FAULT_NO_FLOW | Water Sprayer | Perintah ON, YF-S201 membaca 0 L/mnt | sprayer/status → {"state":"FAULT_NO_FLOW","flow_lpm":0} |
| FAULT_NO_CURRENT | Exhaust Fan | Perintah ON, ACS712 membaca 0 A | fan/status → {"state":"FAULT_NO_CURRENT","current_a":0} |

## Water Sprayer rusak (FAULT_NO_FLOW)

Kemungkinan penyebab:
- Pompa mati atau berjalan kering (dry run)
- Nozzle tersumbat lumut atau endapan mineral
- Pipa bocor atau selang terlepas
- Relay/driver pompa gagal

Dampak: air tangki tidak berkurang dan kelembapan tidak terkoreksi, sehingga baglog berisiko kering bila kelembapan terus turun di bawah 80%.

Tindakan operator: periksa pompa, bersihkan nozzle, cek sambungan pipa dan relay. Sambil menunggu perbaikan, lakukan penyiraman manual agar kelembapan tidak turun. Setelah diperbaiki, tandai "Sudah Diperbaiki" di dashboard agar pemantauan kembali normal.

## Exhaust Fan rusak (FAULT_NO_CURRENT)

Kemungkinan penyebab:
- Lilitan motor putus atau motor terbakar
- Kabel daya terlepas atau sekring putus
- Relay gagal menutup kontak
- Kipas macet terhalang kotoran

Dampak: suhu, kelembapan berlebih, dan CO2 tidak tertangani. CO2 tinggi membuat tangkai jamur panjang dan tudung kecil.

Tindakan operator: periksa kabel, sekring, dan relay kipas. Sambil menunggu perbaikan, buka ventilasi kumbung secara manual. Setelah diperbaiki, tandai "Sudah Diperbaiki" di dashboard.

## Tangki air sprayer dan auto-refill

JSN-SR04T membaca isi tangki. Dashboard memberi peringatan saat tangki ≤ 20% (hampir habis). Saat tangki 0%, solenoid valve membuka untuk auto-refill sampai 100% dan operator mendapat notifikasi.
