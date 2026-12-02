# Project Definition: Celah Cakupan SPKLU di Jabodetabek

**Final Project – Spatial Analysis with Python Bootcamp (MAPID Academy)**
Penyusun: Yana Wicaksana

---

## 1. Project Topic / Title

**Analisis Celah Cakupan SPKLU (Stasiun Pengisian Kendaraan Listrik Umum) di Jabodetabek Berbasis Jaringan Jalan dan Kepadatan Penduduk, serta Usulan Lokasi SPKLU Baru**

## 2. Background / Problem

- Pemerintah mendorong percepatan adopsi kendaraan listrik berbasis baterai (KBLBB). Salah satu hambatan terbesar bagi calon pengguna adalah *range anxiety*, yaitu kekhawatiran tidak menemukan tempat mengisi daya dalam jarak yang wajar.
- SPKLU di Jabodetabek terus bertambah, tetapi lokasinya cenderung mengumpul di pusat kota, mal, kantor PLN, dan rest area tol. Belum jelas berapa banyak penduduk yang tinggal "jauh" dari SPKLU, dan di wilayah mana saja.
- Jarak garis lurus (radius) sering menipu karena orang bergerak lewat jaringan jalan. Kondisi Jabodetabek dengan sungai, tol, dan rel kereta membuat jarak tempuh nyata bisa jauh lebih panjang daripada jarak lurus.

**Permasalahan:** Belum ada gambaran spasial yang terukur tentang wilayah padat penduduk di Jabodetabek yang belum terlayani SPKLU dalam jarak tempuh wajar, dan di mana SPKLU baru sebaiknya dibangun supaya manfaatnya paling besar.

## 3. Objective / Analytical Question

**Tujuan:** memetakan cakupan layanan SPKLU berbasis jaringan jalan, mengidentifikasi celah cakupan (*coverage gap*) di area padat penduduk, dan mengusulkan lokasi SPKLU baru secara kuantitatif.

**Pertanyaan analisis:**
1. Berapa persen penduduk Jabodetabek yang tinggal dalam jarak tempuh jaringan jalan ≤ 3 km dari SPKLU terdekat? (uji sensitivitas: 2 dan 5 km)
2. Kabupaten/kota mana yang cakupannya paling rendah, dan bagaimana rasio SPKLU per 100.000 penduduk di tiap wilayah?
3. Di mana saja area padat penduduk yang belum terlayani (celah prioritas)?
4. Seberapa besar perbedaan hasil antara jarak garis lurus dan jarak jaringan jalan?
5. Jika dibangun *k* SPKLU baru (misalnya 15 unit), di mana lokasinya agar tambahan penduduk yang terlayani paling besar?

> **Catatan ambang:** ambang utama 3 km dipilih karena dengan data SPKLU yang lengkap, ambang 5 km membuat hampir semua kota tampak terlayani 100% sehingga perbedaan antarwilayah tidak terlihat. Ambang 2 dan 5 km tetap dilaporkan sebagai uji sensitivitas.

## 4. Study Area

- **Jabodetabek**, terdiri dari 13 kabupaten/kota:
  - DKI Jakarta: Jakarta Pusat, Jakarta Utara, Jakarta Barat, Jakarta Selatan, Jakarta Timur. Kepulauan Seribu dikecualikan karena berupa pulau-pulau yang tidak terhubung jalan.
  - Jawa Barat: Kota Bogor, Kabupaten Bogor, Kota Depok, Kota Bekasi, Kabupaten Bekasi.
  - Banten: Kota Tangerang, Kabupaten Tangerang, Kota Tangerang Selatan.
- **Unit analisis:** grid 1 km × 1 km (sel populasi).
- **Sistem koordinat analisis:** WGS 84 / UTM zone 48S (EPSG:32748), supaya jarak dan luas dihitung dalam meter.

## 5. Data Requirement

| No | Data | Sumber | Format | Kegunaan |
|---|---|---|---|---|
| 1 | Lokasi SPKLU (sumber utama) | petaspklu.id (PLN), endpoint `/api/v1/spklu/all` | JSON lat/lon | Fasilitas yang dianalisis |
| 2 | Lokasi SPKLU (pelengkap) | OpenStreetMap `amenity=charging_station` via Overpass | OSM XML | Melengkapi data petaspklu |
| 3 | Jaringan jalan (motorway s.d. tertiary) | OpenStreetMap via HOT Export Tool (2 potongan: barat & timur) | GeoPackage garis | Perhitungan jarak tempuh jaringan |
| 4 | Batas administrasi kabupaten/kota | OpenStreetMap `boundary=administrative`, `admin_level=5` via Overpass | OSM XML | Batas study area dan agregasi per wilayah |
| 5 | Populasi 2020, resolusi 100 m (UN-adjusted, constrained) | WorldPop (`idn_ppp_2020_UNadj_constrained.tif`) | Raster GeoTIFF | Permintaan (*demand*) per grid 1 km |
| 6 | Basemap | CartoDB / OSM tiles via `contextily` / `folium` | Tile | Visualisasi |

## 6. Analysis Plan

| Tahap | Kegiatan | Metode / Tools |
|---|---|---|
| 1. Data Preparation | Unduh batas wilayah, raster populasi, titik SPKLU, dan jaringan jalan. Cek kelengkapan dan CRS. | `osmnx`, `rasterio`, `geopandas` |
| 2. Data Processing | (a) Reproject ke EPSG:32748. (b) Agregasi populasi 100 m menjadi grid 1 km. (c) Gabungkan SPKLU petaspklu + OSM, filter yang bukan untuk mobil, lalu hapus duplikat dalam radius 50 m. (d) Gabungkan potongan jalan, pecah per vertex menjadi graph undirected, ambil komponen terhubung terbesar. | Raster-to-point, grid aggregation, spatial join, deduplikasi |
| 3. Spatial Analysis – Aksesibilitas | Hitung jarak jaringan dari setiap sel ke SPKLU terdekat dengan *multi-source Dijkstra*, lalu bandingkan dengan jarak garis lurus (`sjoin_nearest`). | Network analysis (`networkx`) |
| 4. Spatial Analysis – Cakupan & Celah | Klasifikasikan sel menjadi terlayani (≤ 3 km) atau belum. Hitung % penduduk terlayani per kab/kota dan rasio SPKLU per 100 ribu penduduk. Celah prioritas = sel tidak terlayani dengan populasi ≥ persentil-75. Uji sensitivitas pada ambang 2, 3, dan 5 km. | Overlay, agregasi zonal |
| 5. Location-Allocation | *Maximal Covering Location Problem* (MCLP) dengan algoritma greedy (ambang 3 km). Kandidat = sel padat yang belum terlayani. Pilih *k* lokasi yang menambah penduduk terlayani paling banyak. | Greedy MCLP, Dijkstra dengan cutoff |
| 6. Visualization | Peta SPKLU, peta kepadatan penduduk, peta jarak ke SPKLU, peta celah prioritas, grafik cakupan per wilayah, kurva tambahan cakupan, dan peta interaktif. | `matplotlib`, `contextily`, `folium` |
| 7. Interpretation | Menjawab pertanyaan analisis, menjelaskan rekomendasi, dan mencatat keterbatasan. | Notebook dan PPT |

**Asumsi dan keterbatasan (dicatat sejak awal):**
- Data SPKLU di OSM sangat tidak lengkap (hanya sekitar 19 titik di Jabodetabek), sehingga sumber utama adalah petaspklu.id (PLN). SPKLU non-PLN yang tidak tercatat di kedua sumber dapat membuat celah cakupan *overestimate*.
- Jaringan jalan dibatasi hingga kelas *tertiary* agar komputasi ringan. Jarak dari sel ke jalan terdekat dihitung sebagai garis lurus.
- Jarak tempuh belum memperhitungkan kemacetan dan arah satu-arah (graph undirected).
- Demand diwakili jumlah penduduk, bukan jumlah kepemilikan kendaraan listrik.

## 7. Expected Output

1. **Notebook Python** yang terdokumentasi dan dapat dijalankan ulang (repo GitHub).
2. **Peta tematik:** sebaran SPKLU, kepadatan penduduk grid 1 km, jarak jaringan ke SPKLU terdekat, serta celah cakupan prioritas.
3. **Tabel ringkasan per kabupaten/kota:** jumlah SPKLU, penduduk, % terlayani, dan SPKLU per 100 ribu penduduk.
4. **Usulan lokasi SPKLU baru** (koordinat dan tambahan penduduk terlayani) beserta kurva *marginal gain*.
5. **Peta interaktif** (HTML, folium).
6. **Presentasi PPT** berisi ringkasan masalah, metode, hasil, rekomendasi, dan keterbatasan.
