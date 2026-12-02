"""
spklu_coverage.py
=================
Fungsi-fungsi pendukung untuk analisis celah cakupan SPKLU di Jabodetabek.

Alur besar:
    1. load_study_area()          -> batas kab/kota (GeoDataFrame)
    2. load_population_grid()     -> grid 1 km berisi jumlah penduduk (WorldPop)
    3. fetch_spklu_osm()          -> titik SPKLU dari OpenStreetMap
    4. build_road_graph()         -> graph jalan (OSMnx), diproyeksikan & undirected
    5. network_distance_to_nearest() -> jarak jaringan sel -> SPKLU terdekat
    6. coverage_by_area()         -> ringkasan cakupan per kab/kota
    7. greedy_mclp()              -> usulan lokasi SPKLU baru (Maximal Covering)

Semua perhitungan jarak dilakukan di CRS metrik (default EPSG:32748, UTM 48S).
"""

from __future__ import annotations

import os
import urllib.request
from pathlib import Path

import geopandas as gpd
import networkx as nx
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from shapely.geometry import box

CRS_WGS84 = "EPSG:4326"
CRS_UTM = "EPSG:32748"  # WGS 84 / UTM zone 48S

# 13 kab/kota Jabodetabek (Kepulauan Seribu dikecualikan)
JABODETABEK = {
    "Jakarta Pusat": "Jakarta Pusat, DKI Jakarta, Indonesia",
    "Jakarta Utara": "Jakarta Utara, DKI Jakarta, Indonesia",
    "Jakarta Barat": "Jakarta Barat, DKI Jakarta, Indonesia",
    "Jakarta Selatan": "Jakarta Selatan, DKI Jakarta, Indonesia",
    "Jakarta Timur": "Jakarta Timur, DKI Jakarta, Indonesia",
    "Kota Bogor": "Kota Bogor, Jawa Barat, Indonesia",
    "Kab. Bogor": "Kabupaten Bogor, Jawa Barat, Indonesia",
    "Kota Depok": "Kota Depok, Jawa Barat, Indonesia",
    "Kota Bekasi": "Kota Bekasi, Jawa Barat, Indonesia",
    "Kab. Bekasi": "Kabupaten Bekasi, Jawa Barat, Indonesia",
    "Kota Tangerang": "Kota Tangerang, Banten, Indonesia",
    "Kab. Tangerang": "Kabupaten Tangerang, Banten, Indonesia",
    "Kota Tangerang Selatan": "Kota Tangerang Selatan, Banten, Indonesia",
}

WORLDPOP_URL = (
    "https://data.worldpop.org/GIS/Population/Global_2000_2020_Constrained/"
    "2020/BSGM/IDN/idn_ppp_2020_UNadj_constrained.tif"
)

# Jalan utama s.d. tertiary (+ link) -> graph tetap ringan untuk satu metropolitan
ROAD_FILTER = (
    '["highway"~"motorway|motorway_link|trunk|trunk_link|primary|primary_link|'
    'secondary|secondary_link|tertiary|tertiary_link"]'
)


# ---------------------------------------------------------------------------
# 1. Data preparation
# ---------------------------------------------------------------------------
def download_file(url: str, dest: str | Path, overwrite: bool = False) -> Path:
    """Unduh file sekali saja (cache lokal)."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not overwrite:
        print(f"[cache] {dest} sudah ada, lewati unduhan")
        return dest
    print(f"[download] {url}\n        -> {dest}")
    urllib.request.urlretrieve(url, dest)
    return dest


def load_study_area(
    queries: dict[str, str] = JABODETABEK,
    cache_path: str | Path | None = None,
    crs: str = CRS_UTM,
) -> gpd.GeoDataFrame:
    """Ambil batas kab/kota via Nominatim (osmnx.geocode_to_gdf).

    Hasil disimpan ke cache (GeoPackage) agar tidak geocode berulang.
    Jika Anda punya file batas sendiri (mis. dari BIG), cukup baca file tersebut
    dan pastikan ada kolom 'kabkota'.
    """
    import osmnx as ox

    if cache_path and Path(cache_path).exists():
        return gpd.read_file(cache_path).to_crs(crs)

    rows = []
    for name, q in queries.items():
        try:
            g = ox.geocode_to_gdf(q)
            g = g[g.geometry.geom_type.isin(["Polygon", "MultiPolygon"])].iloc[[0]]
            rows.append(gpd.GeoDataFrame({"kabkota": [name]}, geometry=g.geometry.values, crs=g.crs))
            print(f"[ok] {name}")
        except Exception as e:  # noqa: BLE001
            print(f"[GAGAL] {name}: {e}")
    gdf = pd.concat(rows, ignore_index=True)
    gdf = gpd.GeoDataFrame(gdf, geometry="geometry", crs=CRS_WGS84)
    if cache_path:
        Path(cache_path).parent.mkdir(parents=True, exist_ok=True)
        gdf.to_file(cache_path, driver="GPKG")
    return gdf.to_crs(crs)


def load_population_grid(
    tif_path: str | Path,
    study_area: gpd.GeoDataFrame,
    cell_size: float = 1000.0,
    crs: str = CRS_UTM,
) -> gpd.GeoDataFrame:
    """Agregasi raster WorldPop (100 m) menjadi grid persegi `cell_size` meter.

    Langkah: baca window raster seluas bbox study area -> piksel berpenduduk
    jadi titik -> proyeksikan -> kelompokkan ke sel grid -> jumlahkan.
    Sel hanya dipertahankan bila centroid-nya berada di dalam study area.
    """
    import rasterio
    from rasterio.windows import from_bounds

    sa_wgs = study_area.to_crs(CRS_WGS84)
    minx, miny, maxx, maxy = sa_wgs.total_bounds
    with rasterio.open(tif_path) as src:
        win = from_bounds(minx, miny, maxx, maxy, transform=src.transform).round_offsets().round_lengths()
        arr = src.read(1, window=win, masked=True)
        tr = src.window_transform(win)
        src_crs = src.crs

    arr = np.ma.filled(arr.astype("float64"), 0.0)
    rows, cols = np.nonzero(arr > 0)
    vals = arr[rows, cols]
    xs, ys = rasterio.transform.xy(tr, rows, cols, offset="center")
    pts = gpd.GeoDataFrame(
        {"pop": vals}, geometry=gpd.points_from_xy(xs, ys), crs=src_crs
    ).to_crs(crs)

    gx = np.floor(pts.geometry.x / cell_size).astype(int)
    gy = np.floor(pts.geometry.y / cell_size).astype(int)
    agg = pd.DataFrame({"gx": gx, "gy": gy, "pop": pts["pop"].values}).groupby(["gx", "gy"], as_index=False)["pop"].sum()

    geoms = [box(x * cell_size, y * cell_size, (x + 1) * cell_size, (y + 1) * cell_size) for x, y in zip(agg.gx, agg.gy)]
    grid = gpd.GeoDataFrame(agg, geometry=geoms, crs=crs)

    return assign_area(grid, study_area.to_crs(crs))


def assign_area(grid: gpd.GeoDataFrame, study_area: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Beri label kab/kota ke tiap sel berdasarkan centroid; buang sel di luar study area."""
    cent = grid.copy()
    cent["geometry"] = grid.geometry.centroid
    j = gpd.sjoin(cent, study_area[["kabkota", "geometry"]], how="inner", predicate="within")
    j = j[~j.index.duplicated(keep="first")]
    out = grid.loc[j.index].copy()
    out["kabkota"] = j["kabkota"].values
    out = out.reset_index(drop=True)
    out["cell_id"] = np.arange(len(out))
    out["area_km2"] = out.geometry.area / 1e6
    out["density"] = out["pop"] / out["area_km2"]
    return out


def fetch_spklu_osm(study_area: gpd.GeoDataFrame, crs: str = CRS_UTM) -> gpd.GeoDataFrame:
    """Ambil `amenity=charging_station` dari OSM di dalam study area."""
    import osmnx as ox

    poly = study_area.to_crs(CRS_WGS84).union_all()
    feats = ox.features_from_polygon(poly, tags={"amenity": "charging_station"})
    feats = feats.reset_index()
    return clean_spklu(feats, study_area, source="osm", crs=crs)


def clean_spklu(
    feats: gpd.GeoDataFrame,
    study_area: gpd.GeoDataFrame,
    source: str = "osm",
    crs: str = CRS_UTM,
) -> gpd.GeoDataFrame:
    """Ubah ke titik, buang stasiun khusus non-mobil, pertahankan kolom penting."""
    f = feats.to_crs(crs).copy()
    f["geometry"] = f.geometry.representative_point()
    if "motorcar" in f.columns:
        f = f[f["motorcar"].fillna("") != "no"]
    keep = [c for c in ["name", "operator", "capacity", "brand"] if c in f.columns]
    f = f[keep + ["geometry"]].copy()
    for c in ["name", "operator"]:
        if c not in f.columns:
            f[c] = None
    f["source"] = source
    f = gpd.sjoin(f, study_area.to_crs(crs)[["kabkota", "geometry"]], how="inner", predicate="within")
    f = f.drop(columns=[c for c in f.columns if c.startswith("index_")])
    return f.reset_index(drop=True)


def load_manual_spklu(csv_path: str | Path, study_area: gpd.GeoDataFrame, crs: str = CRS_UTM) -> gpd.GeoDataFrame | None:
    """Baca CSV SPKLU tambahan (kolom wajib: name, lat, lon)."""
    p = Path(csv_path)
    if not p.exists():
        return None
    df = pd.read_csv(p, comment="#").dropna(subset=["lat", "lon"])
    if df.empty:
        return None
    g = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.lon, df.lat), crs=CRS_WGS84)
    return clean_spklu(g, study_area, source="manual", crs=crs)


def dedupe_points(gdf: gpd.GeoDataFrame, tol: float = 50.0) -> gpd.GeoDataFrame:
    """Hapus titik ganda yang berjarak < `tol` meter (ambil yang pertama)."""
    if len(gdf) < 2:
        return gdf.reset_index(drop=True)
    xy = np.column_stack([gdf.geometry.x, gdf.geometry.y])
    tree = cKDTree(xy)
    drop = set()
    for i, j in sorted(tree.query_pairs(tol)):
        if i not in drop:
            drop.add(j)
    return gdf.drop(index=gdf.index[list(drop)]).reset_index(drop=True)


def build_road_graph(
    study_area: gpd.GeoDataFrame,
    cache_path: str | Path | None = None,
    custom_filter: str | None = ROAD_FILTER,
    crs: str = CRS_UTM,
) -> nx.Graph:
    """Unduh graph jalan OSM, proyeksikan, dan jadikan undirected (bobot = length, meter)."""
    import osmnx as ox

    if cache_path and Path(cache_path).exists():
        G = ox.load_graphml(cache_path)
    else:
        poly = study_area.to_crs(CRS_WGS84).union_all().buffer(0.02)  # buffer ~2 km
        G = ox.graph_from_polygon(poly, network_type="drive", custom_filter=custom_filter, retain_all=False)
        if cache_path:
            Path(cache_path).parent.mkdir(parents=True, exist_ok=True)
            ox.save_graphml(G, cache_path)
    G = ox.project_graph(G, to_crs=crs)
    Gu = ox.convert.to_undirected(G)
    return simple_weighted_graph(Gu)


def simple_weighted_graph(G: nx.Graph) -> nx.Graph:
    """MultiGraph -> Graph sederhana (ambil edge terpendek), simpan koordinat node."""
    H = nx.Graph()
    for n, d in G.nodes(data=True):
        H.add_node(n, x=float(d["x"]), y=float(d["y"]))
    for u, v, d in G.edges(data=True):
        w = float(d.get("length", 0.0))
        if H.has_edge(u, v):
            if w < H[u][v]["length"]:
                H[u][v]["length"] = w
        else:
            H.add_edge(u, v, length=w)
    return H


# ---------------------------------------------------------------------------
# 1b. Loader data lokal (file hasil unduhan manual)
# ---------------------------------------------------------------------------
# Nama relasi OSM (admin_level=5) -> label kab/kota
OSM_NAME_MAP = {
    "Jakarta Pusat": "Jakarta Pusat", "Jakarta Utara": "Jakarta Utara", "Jakarta Barat": "Jakarta Barat",
    "Jakarta Selatan": "Jakarta Selatan", "Jakarta Timur": "Jakarta Timur",
    "Bogor": "Kota Bogor", "Kab Bogor": "Kab. Bogor", "Depok": "Kota Depok",
    "Bekasi": "Kota Bekasi", "Kab Bekasi": "Kab. Bekasi",
    "Tangerang": "Kota Tangerang", "Kabupaten Tangerang": "Kab. Tangerang", "Tangerang Selatan": "Kota Tangerang Selatan",
}

MAJOR_ROADS = [
    "motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link",
    "secondary", "secondary_link", "tertiary", "tertiary_link",
]


def load_study_area_from_osm(osm_path: str | Path, name_map: dict = OSM_NAME_MAP, crs: str = CRS_UTM) -> gpd.GeoDataFrame:
    """Batas kab/kota dari file OSM XML (Overpass: rel[boundary=administrative][admin_level=5])."""
    import osmnx as ox

    g = ox.features_from_xml(osm_path, tags={"boundary": "administrative"})
    g = g[g.geom_type.isin(["Polygon", "MultiPolygon"]) & g["name"].isin(name_map)]
    out = gpd.GeoDataFrame({"kabkota": g["name"].map(name_map).values}, geometry=g.geometry.make_valid().values, crs=CRS_WGS84)
    out = out.dissolve("kabkota").reset_index()
    missing = set(name_map.values()) - set(out.kabkota)
    if missing:
        print("[PERINGATAN] batas tidak ditemukan:", missing)
    return out.to_crs(crs)


def load_spklu_osm_xml(osm_path: str | Path, study_area: gpd.GeoDataFrame, crs: str = CRS_UTM) -> gpd.GeoDataFrame:
    """SPKLU dari file OSM XML (Overpass: nwr[amenity=charging_station])."""
    import osmnx as ox

    f = ox.features_from_xml(osm_path, tags={"amenity": "charging_station"}).reset_index()
    return clean_spklu(f, study_area, source="osm", crs=crs)


def load_spklu_petaspklu(json_path: str | Path, study_area: gpd.GeoDataFrame, crs: str = CRS_UTM) -> gpd.GeoDataFrame:
    """SPKLU dari petaspklu.id (PLN): file JSON hasil https://petaspklu.id/api/v1/spklu/all."""
    import json

    d = pd.DataFrame(json.loads(Path(json_path).read_text(encoding="utf-8")))
    d["lat"] = pd.to_numeric(d["latitude"], errors="coerce")
    d["lon"] = pd.to_numeric(d["longitude"], errors="coerce")
    d = d.dropna(subset=["lat", "lon"])

    def _kw(c):
        vals = []
        for x in c or []:
            try:
                vals.append(float(str(x.get("watt") or "0").split()[0].replace(",", ".")))
            except ValueError:
                pass
        return max(vals) if vals else np.nan

    d["n_charger"] = d["chargerboxes"].apply(lambda c: sum(int(x.get("jumlah_charger") or 0) for x in (c or [])))
    d["max_kw"] = d["chargerboxes"].apply(_kw)
    g = gpd.GeoDataFrame(
        d.rename(columns={"nama_lokasi": "name"})[["name", "type_charge", "n_charger", "max_kw"]].assign(operator="PLN (petaspklu.id)"),
        geometry=gpd.points_from_xy(d["lon"], d["lat"]), crs=CRS_WGS84,
    ).to_crs(crs)
    g = gpd.sjoin(g, study_area.to_crs(crs)[["kabkota", "geometry"]], how="inner", predicate="within")
    g = g.drop(columns=[c for c in g.columns if c.startswith("index_")])
    g["source"] = "petaspklu"
    return g.reset_index(drop=True)


def build_graph_from_lines(
    paths: list[str | Path],
    highway_classes: list[str] = MAJOR_ROADS,
    crs: str = CRS_UTM,
    largest_component: bool = True,
) -> nx.Graph:
    """Bangun graph jalan dari file garis (GPKG/SHP hasil HOT Export / Geofabrik / BBBike).

    Setiap ruas dipecah per vertex; vertex dengan koordinat identik (persimpangan OSM)
    menjadi node yang sama. Bobot edge = panjang segmen (meter, di CRS UTM).
    Beberapa file (mis. potongan barat & timur) digabung dan duplikat osm_id dibuang.
    """
    parts = []
    for p in paths:
        g = gpd.read_file(p, columns=["osm_id", "highway"])
        parts.append(g[g["highway"].isin(highway_classes)])
    roads = pd.concat(parts, ignore_index=True)
    if "osm_id" in roads.columns:
        roads = roads.drop_duplicates("osm_id")
    roads = gpd.GeoDataFrame(roads, geometry="geometry", crs=parts[0].crs).to_crs(crs).explode(index_parts=False)

    G = nx.Graph()
    for geom in roads.geometry.values:
        xy = np.round(np.asarray(geom.coords)[:, :2], 2)  # 1 cm -> titik yang sama jadi satu node
        keys = [tuple(c) for c in xy]
        seg = np.hypot(np.diff(xy[:, 0]), np.diff(xy[:, 1]))
        for (a, b, w) in zip(keys[:-1], keys[1:], seg):
            if a == b:
                continue
            if G.has_edge(a, b):
                if w < G[a][b]["length"]:
                    G[a][b]["length"] = float(w)
            else:
                G.add_edge(a, b, length=float(w))
    for n in G.nodes:
        G.nodes[n]["x"], G.nodes[n]["y"] = n
    if largest_component and G.number_of_nodes():
        cc = max(nx.connected_components(G), key=len)
        G = G.subgraph(cc).copy()
    return G


# ---------------------------------------------------------------------------
# 2. Network analysis
# ---------------------------------------------------------------------------
def snap_to_nodes(G: nx.Graph, points: gpd.GeoSeries) -> tuple[np.ndarray, np.ndarray]:
    """Node terdekat (KD-tree) untuk tiap titik + jarak snap (meter)."""
    nodes = list(G.nodes)
    xy = np.array([[G.nodes[n]["x"], G.nodes[n]["y"]] for n in nodes])
    tree = cKDTree(xy)
    d, idx = tree.query(np.column_stack([points.x, points.y]))
    return [nodes[i] for i in idx], d


def network_distance_to_nearest(
    G: nx.Graph,
    demand_pts: gpd.GeoSeries,
    facility_pts: gpd.GeoSeries,
) -> np.ndarray:
    """Jarak jaringan (meter) dari tiap titik demand ke fasilitas terdekat.

    jarak = snap(demand->node) + jarak graph(node->node fasilitas) + snap(fasilitas->node)
    Dihitung sekali dengan multi-source Dijkstra (semua fasilitas sebagai sumber).
    Untuk menyertakan jarak snap fasilitas, dibuat super-source virtual.
    """
    f_nodes, f_snap = snap_to_nodes(G, facility_pts)
    H = G.copy()
    SRC = "__super_source__"
    H.add_node(SRC)
    for n, s in zip(f_nodes, f_snap):
        if H.has_edge(SRC, n):
            H[SRC][n]["length"] = min(H[SRC][n]["length"], s)
        else:
            H.add_edge(SRC, n, length=float(s))
    dist = nx.single_source_dijkstra_path_length(H, SRC, weight="length")
    d_nodes, d_snap = snap_to_nodes(G, demand_pts)
    out = np.array([dist.get(n, np.inf) for n in d_nodes]) + d_snap
    return out


def euclidean_distance_to_nearest(demand_pts: gpd.GeoSeries, facility_pts: gpd.GeoSeries) -> np.ndarray:
    tree = cKDTree(np.column_stack([facility_pts.x, facility_pts.y]))
    d, _ = tree.query(np.column_stack([demand_pts.x, demand_pts.y]))
    return d


# ---------------------------------------------------------------------------
# 3. Coverage & gap
# ---------------------------------------------------------------------------
def coverage_by_area(grid: gpd.GeoDataFrame, spklu: gpd.GeoDataFrame, dist_col: str, threshold_m: float) -> pd.DataFrame:
    """Ringkasan per kab/kota: penduduk, % terlayani, jumlah SPKLU, SPKLU/100rb."""
    g = grid.assign(
        covered_pop=np.where(grid[dist_col] <= threshold_m, grid["pop"], 0.0),
        d_x_pop=np.minimum(grid[dist_col], 1e6) * grid["pop"],  # inf (tak terhubung) dibatasi
    )
    t = g.groupby("kabkota").agg(
        penduduk=("pop", "sum"),
        penduduk_terlayani=("covered_pop", "sum"),
        luas_km2=("area_km2", "sum"),
        d_x_pop=("d_x_pop", "sum"),
    )
    # jarak rata-rata tertimbang penduduk (km)
    t["jarak_rata2_km"] = t.pop("d_x_pop") / t["penduduk"] / 1000
    n = spklu.groupby("kabkota").size().rename("jumlah_spklu")
    t = t.join(n).fillna({"jumlah_spklu": 0})
    t["jumlah_spklu"] = t["jumlah_spklu"].astype(int)
    t["pct_terlayani"] = 100 * t["penduduk_terlayani"] / t["penduduk"]
    t["spklu_per_100rb"] = 1e5 * t["jumlah_spklu"] / t["penduduk"]
    return t.sort_values("pct_terlayani").reset_index()


def flag_priority_gaps(grid: gpd.GeoDataFrame, dist_col: str, threshold_m: float, pop_quantile: float = 0.75) -> gpd.GeoDataFrame:
    """Sel 'celah prioritas' = tidak terlayani & populasi >= persentil tertentu."""
    q = grid.loc[grid["pop"] > 0, "pop"].quantile(pop_quantile)
    g = grid.copy()
    g["covered"] = g[dist_col] <= threshold_m
    g["priority_gap"] = (~g["covered"]) & (g["pop"] >= q)
    g.attrs["pop_threshold"] = float(q)
    return g


def sensitivity(grid: gpd.GeoDataFrame, dist_col: str, thresholds_km=(3, 5, 10)) -> pd.DataFrame:
    tot = grid["pop"].sum()
    return pd.DataFrame(
        {"ambang_km": t, "pct_penduduk_terlayani": 100 * grid.loc[grid[dist_col] <= t * 1000, "pop"].sum() / tot}
        for t in thresholds_km
    )


# ---------------------------------------------------------------------------
# 4. Location-allocation (greedy MCLP)
# ---------------------------------------------------------------------------
def greedy_mclp(
    G: nx.Graph,
    grid: gpd.GeoDataFrame,
    candidates: gpd.GeoDataFrame,
    threshold_m: float,
    k: int = 15,
    already_covered: np.ndarray | None = None,
) -> tuple[gpd.GeoDataFrame, pd.DataFrame]:
    """Maximal Covering Location Problem dengan heuristik greedy.

    - Demand  : sel grid (bobot = penduduk), centroid di-snap ke node jalan.
    - Kandidat: titik calon lokasi (mis. centroid sel padat yang belum terlayani).
    - Sel tercakup oleh kandidat j jika snap_j + d_graph(j, i) + snap_i <= threshold.
    - Tiap iterasi memilih kandidat dengan tambahan penduduk tercakup terbesar.

    Greedy memberi solusi minimal ~63% dari optimum (1 - 1/e) dan umumnya jauh
    lebih baik dalam praktik; cukup untuk perencanaan awal.
    """
    pop = grid["pop"].to_numpy()
    covered = np.zeros(len(grid), bool) if already_covered is None else already_covered.copy()

    d_nodes, d_snap = snap_to_nodes(G, grid.geometry.centroid)
    node_to_cells: dict = {}
    for i, (n, s) in enumerate(zip(d_nodes, d_snap)):
        node_to_cells.setdefault(n, []).append((i, s))

    c_nodes, c_snap = snap_to_nodes(G, candidates.geometry)
    cover_sets = []
    for n, s in zip(c_nodes, c_snap):
        budget = threshold_m - s
        cells = []
        if budget > 0:
            reach = nx.single_source_dijkstra_path_length(G, n, cutoff=budget, weight="length")
            for m, dm in reach.items():
                for i, si in node_to_cells.get(m, []):
                    if s + dm + si <= threshold_m:
                        cells.append(i)
        cover_sets.append(np.array(sorted(set(cells)), dtype=int))

    chosen, log = [], []
    base = pop[covered].sum()
    for step in range(1, k + 1):
        gains = np.array([pop[cs[~covered[cs]]].sum() if len(cs) else 0.0 for cs in cover_sets])
        if chosen:
            gains[chosen] = -1
        j = int(np.argmax(gains))
        if gains[j] <= 0:
            break
        chosen.append(j)
        covered[cover_sets[j]] = True
        log.append({"urutan": step, "kandidat_idx": j, "tambahan_penduduk": gains[j],
                    "kumulatif_terlayani": pop[covered].sum(), "kumulatif_tambahan": pop[covered].sum() - base})

    sites = candidates.iloc[chosen].copy().reset_index(drop=True)
    log_df = pd.DataFrame(log)
    if len(sites):
        sites["urutan"] = log_df["urutan"].values
        sites["tambahan_penduduk"] = log_df["tambahan_penduduk"].values
    log_df["pct_terlayani"] = 100 * log_df["kumulatif_terlayani"] / pop.sum() if len(log_df) else []
    return sites, log_df
