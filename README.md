# ⚡ Celah Cakupan SPKLU di Jabodetabek

**Analisis aksesibilitas stasiun pengisian kendaraan listrik berbasis jaringan jalan, beserta usulan lokasi SPKLU baru dengan *Maximal Covering Location Problem* (MCLP)**

Final Project – *Spatial Analysis with Python Bootcamp*, MAPID Academy
Penyusun: **Yana Wicaksana** · Desember 2026

---

## Daftar Isi
1. [Ringkasan](#1-ringkasan)
2. [Latar Belakang & Permasalahan](#2-latar-belakang--permasalahan)
3. [Tujuan & Pertanyaan Analisis](#3-tujuan--pertanyaan-analisis)
4. [Study Area](#4-study-area)
5. [Data](#5-data)
6. [Metodologi](#6-metodologi)
7. [Hasil](#7-hasil)
8. [Interpretasi & Rekomendasi](#8-interpretasi--rekomendasi)
9. [Keterbatasan & Pengembangan Lanjutan](#9-keterbatasan--pengembangan-lanjutan)
10. [Struktur Repository](#10-struktur-repository)
11. [Cara Menjalankan](#11-cara-menjalankan)
12. [Sumber Data, Lisensi & Kredit](#12-sumber-data-lisensi--kredit)

---

## 1. Ringkasan

| Indikator | Nilai |
|---|---|
| Lokasi SPKLU yang dianalisis (petaspklu.id + OSM, setelah deduplikasi) | **1.083** |
| Penduduk Jabodetabek (WorldPop 2020, UN-adjusted) | **35,9 juta** |
| Penduduk ≤ 3 km **jaringan jalan** dari SPKLU terdekat | **61,7%** (22,1 juta jiwa) |
| Penduduk ≤ 3 km jika memakai **radius garis lurus** | 81,4% (melebih-lebihkan cakupan 19,7 poin persen) |
| Wilayah dengan cakupan terendah | Kab. Bekasi 30%, Kab. Bogor 32%, Kab. Tangerang 37% |
| Celah prioritas (sel padat yang belum terlayani) | 261 sel grid 1 km, **3,32 juta jiwa** |
| Cakupan setelah 15 SPKLU baru di lokasi usulan MCLP | **66,2%** (+1,62 juta jiwa) |

**Temuan utama:** SPKLU di Jabodetabek terkonsentrasi di Jakarta, yang cakupannya 83–100%. Tiga kabupaten pinggiran (Bekasi, Bogor, Tangerang) baru terlayani 30–37%. Selain itu, perencanaan yang memakai radius garis lurus menghasilkan gambaran yang terlalu optimistis.

![Usulan lokasi SPKLU baru](outputs/figures/fig07_mclp_sites.png)

---

## 2. Latar Belakang & Permasalahan

- Pemerintah mendorong percepatan adopsi Kendaraan Bermotor Listrik Berbasis Baterai (KBLBB). Salah satu hambatan utama bagi calon pengguna adalah ***range anxiety***, yaitu kekhawatiran tidak menemukan tempat mengisi daya dalam jarak yang wajar.
- Jumlah SPKLU terus bertambah, tetapi lokasinya cenderung mengumpul di pusat kota, mal, kantor PLN, dan rest area tol.
- Analisis cakupan sering memakai **radius garis lurus**. Padahal orang bergerak lewat jaringan jalan, dan sungai, tol, maupun rel kereta membuat jarak tempuh nyata jauh lebih panjang.

**Permasalahan:** belum ada gambaran spasial yang terukur tentang wilayah padat penduduk di Jabodetabek yang belum terlayani SPKLU dalam jarak tempuh wajar, dan di mana SPKLU baru sebaiknya dibangun supaya manfaatnya paling besar.

---

## 3. Tujuan & Pertanyaan Analisis

**Tujuan:** memetakan cakupan layanan SPKLU berbasis jaringan jalan, mengidentifikasi celah cakupan di area padat penduduk, dan mengusulkan lokasi SPKLU baru secara kuantitatif.

| # | Pertanyaan analisis | Dijawab di |
|---|---|---|
| 1 | Berapa % penduduk yang tinggal ≤ 3 km jaringan jalan dari SPKLU terdekat? | [7.1](#71-cakupan-keseluruhan) |
| 2 | Kab/kota mana yang cakupannya paling rendah, dan berapa SPKLU per 100 ribu penduduk? | [7.2](#72-cakupan-per-kabupatenkota) |
| 3 | Di mana celah prioritas, yaitu area padat yang belum terlayani? | [7.4](#74-celah-prioritas) |
| 4 | Seberapa beda hasilnya jika memakai jarak garis lurus dibanding jarak jaringan? | [7.1](#71-cakupan-keseluruhan) |
| 5 | Jika dibangun 15 SPKLU baru, di mana lokasi terbaiknya? | [7.5](#75-usulan-lokasi-spklu-baru-mclp) |

> **Ambang 3 km.** Dengan data SPKLU yang lengkap, ambang 5 km membuat hampir semua kota tampak terlayani 100% sehingga perbedaan antarwilayah tidak terlihat. Karena itu ambang utama yang dipakai adalah 3 km, dan ambang 2 km serta 5 km dilaporkan sebagai uji sensitivitas.

Rencana proyek lengkap (7 komponen Project Definition) ada di [`docs/project_definition.md`](docs/project_definition.md).

---

## 4. Study Area

**Jabodetabek**, 13 kabupaten/kota dengan total luas 6.814 km²:

| Provinsi | Kabupaten/Kota |
|---|---|
| DKI Jakarta | Jakarta Pusat, Jakarta Utara, Jakarta Barat, Jakarta Selatan, Jakarta Timur (Kepulauan Seribu dikecualikan karena tidak terhubung jalan) |
| Jawa Barat | Kota Bogor, Kab. Bogor, Kota Depok, Kota Bekasi, Kab. Bekasi |
| Banten | Kota Tangerang, Kab. Tangerang, Kota Tangerang Selatan |

- **Unit analisis:** grid 1 km × 1 km, sebanyak 5.735 sel berpenduduk.
- **CRS analisis:** WGS 84 / UTM zone 48S (EPSG:32748), sehingga jarak dan luas dalam meter.

![Kepadatan penduduk](outputs/figures/fig02_population_grid.png)

---

## 5. Data

| Data | Sumber | Format | Keterangan |
|---|---|---|---|
| Lokasi SPKLU (utama) | [petaspklu.id](https://petaspklu.id) (PLN), endpoint `/api/v1/spklu/all` | JSON | 3.029 lokasi se-Indonesia, 1.199 di Jabodetabek |
| Lokasi SPKLU (pelengkap) | OpenStreetMap `amenity=charging_station` via Overpass | OSM XML | 18 titik di Jabodetabek |
| Jaringan jalan | OpenStreetMap via [HOT Export Tool](https://export.hotosm.org), dua potongan (barat & timur) | GeoPackage | Dipakai kelas motorway s.d. tertiary, sekitar 10.400 km |
| Batas kab/kota | OpenStreetMap `boundary=administrative`, `admin_level=5` via Overpass | OSM XML | 13 kab/kota |
| Populasi 2020 | [WorldPop](https://www.worldpop.org) `idn_ppp_2020_UNadj_constrained.tif` | GeoTIFF 100 m | Diagregasi ke grid 1 km |

> **Kenapa tidak memakai OSM saja untuk SPKLU?** OSM hanya memuat sekitar 19 SPKLU di Jabodetabek, padahal petaspklu.id memuat lebih dari 1.000 lokasi. Analisis yang hanya memakai OSM akan menyimpulkan hampir seluruh Jabodetabek belum terlayani. Kesimpulan itu keliru dan berasal dari data yang tidak lengkap.

Cara mengunduh setiap file dijelaskan di [bagian 11](#11-cara-menjalankan).

---

## 6. Metodologi

```mermaid
flowchart LR
    A[WorldPop 100 m] --> B[Grid populasi 1 km]
    C[petaspklu.id + OSM] --> D[SPKLU bersih<br/>deduplikasi 50 m]
    E[Jalan OSM<br/>HOT Export] --> F[Graph jalan<br/>undirected]
    B & D & F --> G[Jarak jaringan<br/>multi-source Dijkstra]
    G --> H[Cakupan ≤ 3 km<br/>& celah prioritas]
    H --> I[Greedy MCLP<br/>15 lokasi baru]
    I --> J[Peta, tabel,<br/>PPT]
```

| Tahap | Proses | Tools |
|---|---|---|
| **1. Data Preparation** | Membaca batas kab/kota, raster populasi, SPKLU (petaspklu + OSM), dan potongan jaringan jalan. | `osmnx`, `rasterio`, `geopandas` |
| **2. Data Processing** | (a) Reproject ke EPSG:32748. (b) Agregasi piksel WorldPop 100 m menjadi grid 1 km. (c) Gabungkan SPKLU, buang stasiun khusus non-mobil, lalu gabungkan titik yang berjarak < 50 m menjadi satu lokasi (1.217 entri → 1.083 lokasi). (d) Gabungkan dua potongan jalan, pecah per vertex menjadi graph undirected (sekitar 377 ribu node), dan ambil komponen terhubung terbesar. | `geopandas`, `networkx` |
| **3. Aksesibilitas** | Jarak dari setiap sel ke SPKLU terdekat dengan **multi-source Dijkstra**: semua SPKLU dijadikan sumber sekaligus, cukup satu kali komputasi. `jarak = snap(sel → jalan) + jarak jalan + snap(jalan → SPKLU)`. Sebagai pembanding dihitung juga jarak garis lurus. | `networkx`, `scipy.cKDTree` |
| **4. Cakupan & celah** | Sel dianggap terlayani bila jaraknya ≤ 3 km. **Celah prioritas** = sel yang belum terlayani dengan populasi ≥ persentil-75 (≥ 9.590 jiwa/km²). Uji sensitivitas dilakukan pada 2, 3, dan 5 km. | `pandas` |
| **5. Location-allocation** | **Greedy MCLP**: kandidat adalah 400 sel terpadat yang belum terlayani. Setiap iterasi memilih kandidat yang menambah penduduk terlayani paling banyak, dengan SPKLU eksisting dianggap tetap. | `networkx` (Dijkstra dengan cutoff) |
| **6. Visualisasi** | 8 peta/grafik statis dan 1 peta interaktif. | `matplotlib`, `contextily`, `folium` |

**Parameter utama** (dapat diubah di bagian 1 notebook):

| Parameter | Nilai |
|---|---|
| Ukuran grid | 1.000 m |
| Ambang cakupan | 3 km (sensitivitas 2 / 5 km) |
| Ambang celah prioritas | persentil-75 populasi sel |
| Jumlah kandidat MCLP | 400 |
| Jumlah SPKLU baru | 15 |
| Toleransi deduplikasi | 50 m |

---

## 7. Hasil

### 7.1 Cakupan keseluruhan

| Ambang | Jaringan jalan | Garis lurus | Selisih |
|---|---|---|---|
| ≤ 2 km | 45,3% | 69,7% | 24,4 pp |
| **≤ 3 km** | **61,7%** | **81,4%** | **19,7 pp** |
| ≤ 5 km | 80,0% | 90,2% | 10,2 pp |

- Rata-rata jarak tempuh penduduk ke SPKLU terdekat adalah **3,6 km** lewat jalan, sedangkan jarak garis lurusnya 2,1 km.
- Median rasio jarak jaringan terhadap garis lurus (*detour index*) adalah **1,57**.
- **Kesimpulan:** perencanaan dengan radius garis lurus melebih-lebihkan cakupan hingga 24 poin persen.

![Garis lurus vs jaringan](outputs/figures/fig06_euclid_vs_network.png)

### 7.2 Cakupan per kabupaten/kota

| Kab/Kota | Penduduk (juta) | Lokasi SPKLU | SPKLU / 100 rb | Jarak rata-rata (km) | % terlayani ≤ 3 km |
|---|---|---|---|---|---|
| Kab. Bekasi | 4,17 | 43 | 1,03 | 7,5 | **30,3%** |
| Kab. Bogor | 6,36 | 54 | 0,85 | 5,7 | **32,4%** |
| Kab. Tangerang | 4,56 | 86 | 1,89 | 4,9 | **37,5%** |
| Kota Bogor | 1,16 | 15 | 1,29 | 2,5 | 61,5% |
| Kota Depok | 2,48 | 33 | 1,33 | 2,8 | 62,4% |
| Kota Bekasi | 2,98 | 56 | 1,88 | 2,3 | 71,5% |
| Kota Tangerang | 2,22 | 61 | 2,75 | 2,0 | 79,0% |
| Kota Tangerang Selatan | 1,66 | 68 | 4,10 | 1,9 | 82,3% |
| Jakarta Utara | 1,74 | 100 | 5,73 | 1,9 | 82,9% |
| Jakarta Timur | 2,92 | 111 | 3,79 | 1,6 | 91,8% |
| Jakarta Barat | 2,58 | 103 | 3,99 | 1,3 | 96,1% |
| Jakarta Selatan | 2,17 | 235 | 10,85 | 1,1 | 97,8% |
| Jakarta Pusat | 0,86 | 118 | 13,71 | 0,8 | 100,0% |

- Rasio SPKLU per 100 ribu penduduk timpang. Jakarta Pusat (13,7) memiliki rasio **16 kali** lebih besar daripada Kab. Bogor (0,85).

![Cakupan per kab/kota](outputs/figures/fig05_coverage_by_kabkota.png)

### 7.3 Peta jarak tempuh ke SPKLU

![Jarak jaringan](outputs/figures/fig03_network_distance.png)

### 7.4 Celah prioritas

- **261 sel** (3,32 juta jiwa) padat penduduk tetapi berjarak > 3 km dari SPKLU.
- Konsentrasi terbesarnya ada di **Kota Depok** (785 rb jiwa), **Kota Bekasi** (721 rb), **Kab. Bogor** (326 rb), **Kota Bogor** (296 rb), dan **Kota Tangerang** (291 rb).

![Celah prioritas](outputs/figures/fig04_priority_gap.png)

### 7.5 Usulan lokasi SPKLU baru (MCLP)

15 SPKLU baru menaikkan cakupan dari **61,7% menjadi 66,2%** (+1,62 juta jiwa). Lima lokasi pertama menyumbang 38% dari total tambahan tersebut.

| # | Kab/Kota | Koordinat (lat, lon) | Tambahan penduduk |
|---|---|---|---|
| 1 | Kota Depok | -6.39764, 106.77661 | 145 rb |
| 2 | Kota Bekasi | -6.29729, 107.02024 | 129 rb |
| 3 | Kab. Bogor | -6.57857, 106.75012 | 126 rb |
| 4 | Kab. Bekasi | -6.18884, 107.01079 | 112 rb |
| 5 | Jakarta Utara | -6.10770, 106.94726 | 112 rb |
| 6 | Kota Bekasi | -6.33359, 106.98423 | 110 rb |
| 7 | Kota Depok | -6.37042, 106.80363 | 110 rb |
| 8 | Kota Tangerang | -6.15408, 106.59509 | 104 rb |
| 9 | Kab. Bogor | -6.44222, 106.94850 | 102 rb |
| 10 | Kota Depok | -6.43374, 106.79481 | 99 rb |
| 11 | Kota Bekasi | -6.34280, 106.93909 | 97 rb |
| 12 | Kab. Bogor | -6.63272, 106.77744 | 96 rb |
| 13 | Kab. Bekasi | -6.22489, 107.03803 | 95 rb |
| 14 | Kota Bekasi | -6.24328, 106.95679 | 93 rb |
| 15 | Jakarta Utara | -6.15287, 106.95645 | 92 rb |

Koordinat di atas adalah centroid sel grid. Daftar lengkapnya ada di [`outputs/tables/usulan_spklu_baru.csv`](outputs/tables/usulan_spklu_baru.csv) dan [peta interaktif](outputs/maps/peta_interaktif_spklu.html). Peta interaktif perlu diunduh dan dibuka di browser.

![Marginal gain](outputs/figures/fig08_mclp_gain.png)

---

## 8. Interpretasi & Rekomendasi

1. **Ketimpangan pusat dan pinggiran.** Jakarta (kecuali Jakarta Utara) sudah terlayani lebih dari 90%. Sebaliknya, tiga kabupaten pinggiran yang dihuni sekitar 15 juta jiwa baru terlayani 30–37%. Jarak rata-rata ke SPKLU di Kab. Bekasi mencapai 7,5 km.
2. **Dampak vs pemerataan.** MCLP memaksimalkan jumlah penduduk yang terlayani, sehingga lokasi yang terpilih cenderung berada di **pinggiran kota yang padat** (Depok, Bekasi), bukan di kabupaten dengan cakupan terendah. Kedua sudut pandang ini sama-sama valid. Rekomendasinya:
   - **Dampak cepat:** bangun mengikuti urutan MCLP. Lima lokasi pertama menjangkau sekitar 600 ribu jiwa.
   - **Pemerataan:** alokasikan kuota khusus untuk Kab. Bekasi, Kab. Bogor, dan Kab. Tangerang, misalnya dengan menjalankan MCLP terpisah per kabupaten.
3. **Gunakan jarak jaringan, bukan radius.** Radius garis lurus memberi gambaran cakupan 10–24 poin persen lebih tinggi daripada kenyataan.
4. **Validasi lapangan.** Titik usulan masih berupa centroid sel 1 km. Langkah berikutnya adalah mencari lahan konkret di sekitarnya, seperti SPBU, mal, kantor PLN, atau rest area.

---

## 9. Keterbatasan & Pengembangan Lanjutan

**Keterbatasan:**
- SPKLU non-PLN yang tidak tercatat di petaspklu.id maupun OSM belum tercakup, sehingga celah cakupan bisa sedikit *overestimate*.
- Graph hanya memuat jalan motorway s.d. tertiary. Jarak dari tengah sel ke jalan terdekat dihitung garis lurus (median sekitar 340 m), dan ini ikut memperbesar *detour index*.
- Graph bersifat undirected, tanpa memperhitungkan arah satu jalan maupun kemacetan, sehingga yang diukur adalah jarak, bukan waktu tempuh.
- Demand diwakili jumlah penduduk 2020, bukan kepemilikan kendaraan listrik.
- Greedy MCLP memberi solusi yang mendekati optimal, belum tentu optimal global.

**Pengembangan lanjutan:**
- Memakai waktu tempuh dengan kecepatan per kelas jalan atau data lalu lintas.
- Membobot demand dengan data kepemilikan kendaraan listrik atau pendapatan.
- Membandingkan greedy MCLP dengan solusi optimal berbasis *integer programming* (misalnya PuLP).
- Menganalisis cakupan per jenis charger (*fast/ultrafast* vs *medium*).

---

## 10. Struktur Repository

```
spklu-coverage-jabodetabek/
├── README.md                          ← dokumen ini
├── requirements.txt
├── docs/
│   └── project_definition.md          ← Project Definition (7 komponen)
├── notebooks/
│   └── spklu_coverage_analysis.ipynb  ← notebook utama (sudah dijalankan, bagian 1–9)
├── src/
│   └── spklu_coverage.py              ← fungsi analisis (loader, graph, Dijkstra, MCLP)
├── tests/
│   └── test_synthetic.py              ← uji fungsi inti dengan data sintetis
├── data/
│   ├── raw/                           ← data mentah (tidak di-commit, lihat bagian 11)
│   ├── interim/                       ← cache
│   └── processed/                     ← hasil_analisis_spklu.gpkg (dibuat oleh notebook)
└── outputs/
    ├── figures/                       ← fig01–fig08 (PNG)
    ├── tables/                        ← ringkasan_kabkota.csv, usulan_spklu_baru.csv, sensitivitas_ambang.csv, mclp_gain_log.csv
    ├── maps/peta_interaktif_spklu.html
    └── summary.json                   ← angka kunci
```

---

## 11. Cara Menjalankan

### 11.1 Instalasi
```bash
git clone https://github.com/yanawicaksana/spklu-coverage-jabodetabek.git
cd spklu-coverage-jabodetabek
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt   # atau: conda install -c conda-forge geopandas osmnx rasterio ...
pytest -q tests/                  # cek fungsi inti (tanpa internet)
```

### 11.2 Siapkan data di `data/raw/`

| Nama file | Cara mendapatkan |
|---|---|
| `idn_ppp_2020_UNadj_constrained.tif` | Unduh dari [WorldPop](https://data.worldpop.org/GIS/Population/Global_2000_2020_Constrained/2020/BSGM/IDN/) (sekitar 51 MB) |
| `spklu_petaspklu.json` | Buka `https://petaspklu.id/api/v1/spklu/all` di browser, lalu Ctrl+S |
| `spklu.osm` | Overpass: `[out:xml];nwr["amenity"="charging_station"](-6.85,106.33,-5.88,107.32);out center;` |
| `batas.osm` | Overpass: `[out:xml];rel["boundary"="administrative"]["admin_level"="5"](-6.85,106.33,-5.88,107.32);(._;>;);out;` |
| `roads_barat.gpkg`, `roads_timur.gpkg` | [HOT Export Tool](https://export.hotosm.org), format GeoPackage, tema jalan, bbox `106.33,-6.85,106.83,-5.88` dan `106.82,-6.85,107.32,-5.88` |

Query Overpass bisa dijalankan di [overpass-turbo.eu](https://overpass-turbo.eu) (Export → raw OSM data) atau lewat server alternatif `https://overpass.private.coffee/api/interpreter?data=...`. Sejak pertengahan 2026, server utama overpass-api.de sering membalas *406 Not Acceptable*.

### 11.3 Jalankan
```bash
jupyter lab notebooks/spklu_coverage_analysis.ipynb   # lalu Run All
```
Dengan data lokal, notebook selesai dalam sekitar 1 menit. Semua output tersimpan di `outputs/`. Jika file lokal tidak ditemukan, notebook mencoba mengunduh langsung lewat OSMnx.

---

## 12. Sumber Data, Lisensi & Kredit

- **OpenStreetMap:** © OpenStreetMap contributors, [ODbL](https://opendatacommons.org/licenses/odbl/). Ekstrak jalan melalui HOT Export Tool.
- **WorldPop:** Global 2000–2020 Constrained Population, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Data SPKLU:** [petaspklu.id](https://petaspklu.id) (PLN), dipakai untuk keperluan edukasi non-komersial.
- **Tools:** geopandas, rasterio, networkx, scipy, OSMnx, matplotlib, contextily, folium.

Proyek ini dibuat sebagai Final Project *Spatial Analysis with Python Bootcamp*, MAPID Academy.
