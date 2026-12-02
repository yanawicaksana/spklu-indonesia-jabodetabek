"""Uji fungsi inti dengan data sintetis (tanpa internet).

Jalankan:  pytest -q tests/
"""
import sys
from pathlib import Path

import geopandas as gpd
import networkx as nx
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import spklu_coverage as sc  # noqa: E402


@pytest.fixture(scope="module")
def synth(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("synth")
    # Study area: dua "kota" berdampingan di sekitar Jakarta (WGS84)
    sa = gpd.GeoDataFrame(
        {"kabkota": ["Kota A", "Kota B"]},
        geometry=[box(106.80, -6.25, 106.85, -6.20), box(106.85, -6.25, 106.90, -6.20)],
        crs=sc.CRS_WGS84,
    ).to_crs(sc.CRS_UTM)

    # Raster populasi 100 m (~0.000833 derajat), nilai acak
    res = 0.000833333
    w, h = int(0.12 / res), int(0.07 / res)
    rng = np.random.default_rng(0)
    arr = rng.gamma(2.0, 20.0, size=(h, w)).astype("float32")
    arr[:, : w // 3] *= 3  # bagian barat lebih padat
    tif = tmp / "pop.tif"
    with rasterio.open(tif, "w", driver="GTiff", height=h, width=w, count=1, dtype="float32",
                       crs="EPSG:4326", transform=from_origin(106.79, -6.19, res, res), nodata=-99999) as dst:
        dst.write(arr, 1)

    # Graph jalan: grid 500 m dalam UTM yang menutupi study area
    minx, miny, maxx, maxy = sa.total_bounds
    xs = np.arange(minx - 500, maxx + 500, 500)
    ys = np.arange(miny - 500, maxy + 500, 500)
    M = nx.MultiGraph()
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            M.add_node((i, j), x=float(x), y=float(y))
    for i in range(len(xs)):
        for j in range(len(ys)):
            if i + 1 < len(xs):
                M.add_edge((i, j), (i + 1, j), length=500.0)
                M.add_edge((i, j), (i + 1, j), length=650.0)  # paralel lebih panjang
            if j + 1 < len(ys):
                M.add_edge((i, j), (i, j + 1), length=500.0)
    G = sc.simple_weighted_graph(M)

    # SPKLU: 3 titik di Kota A + 1 duplikat + 1 khusus motor
    pts = gpd.GeoDataFrame(
        {"name": ["S1", "S2", "S3", "S1-dup", "Motor"], "operator": ["PLN"] * 5,
         "motorcar": [None, None, None, None, "no"]},
        geometry=gpd.points_from_xy([106.81, 106.83, 106.84, 106.81001, 106.88], [-6.21, -6.23, -6.21, -6.21001, -6.22]),
        crs=sc.CRS_WGS84,
    )
    return sa, tif, G, pts


def test_pipeline(synth):
    sa, tif, G, pts = synth
    grid = sc.load_population_grid(tif, sa)
    assert len(grid) > 40 and set(grid.kabkota) == {"Kota A", "Kota B"}
    assert grid["pop"].sum() > 0

    sp = sc.clean_spklu(pts, sa)
    assert "Motor" not in sp["name"].values
    sp = sc.dedupe_points(sp, tol=50)
    assert len(sp) == 3

    cent = grid.geometry.centroid
    grid["dist_net"] = sc.network_distance_to_nearest(G, cent, sp.geometry)
    grid["dist_euc"] = sc.euclidean_distance_to_nearest(cent, sp.geometry)
    # jarak jaringan selalu >= jarak garis lurus (toleransi pembulatan snap)
    assert (grid["dist_net"] + 1 >= grid["dist_euc"]).all()

    t = sc.coverage_by_area(grid, sp, "dist_net", 3000)
    assert set(t.columns) >= {"kabkota", "pct_terlayani", "jumlah_spklu", "spklu_per_100rb"}
    a = t.set_index("kabkota")
    assert a.loc["Kota A", "pct_terlayani"] > a.loc["Kota B", "pct_terlayani"]

    g = sc.flag_priority_gaps(grid, "dist_net", 3000)
    assert g["priority_gap"].sum() > 0

    s = sc.sensitivity(grid, "dist_net", (1, 3, 10))
    assert s["pct_penduduk_terlayani"].is_monotonic_increasing

    cand = g[~g["covered"] & (g["pop"] > 0)].nlargest(50, "pop").copy()
    cand["geometry"] = cand.geometry.centroid
    sites, log = sc.greedy_mclp(G, g, cand, 3000, k=3, already_covered=g["covered"].to_numpy())
    assert len(sites) == 3
    assert log["tambahan_penduduk"].is_monotonic_decreasing  # greedy: gain menurun
    assert log["pct_terlayani"].iloc[-1] > 100 * g.loc[g.covered, "pop"].sum() / g["pop"].sum()


def test_graph_from_lines(tmp_path):
    from shapely.geometry import LineString
    # dua ruas bersilangan di (500, 0) + satu ruas residential yang harus dibuang
    g = gpd.GeoDataFrame(
        {"osm_id": [1, 2, 3], "highway": ["primary", "tertiary", "residential"]},
        geometry=[LineString([(0, 0), (500, 0), (1000, 0)]), LineString([(500, -500), (500, 0), (500, 500)]),
                  LineString([(0, 0), (0, 900)])],
        crs=sc.CRS_UTM,
    )
    p = tmp_path / "roads_a.gpkg"; g.to_file(p, driver="GPKG")
    G = sc.build_graph_from_lines([p, p])  # file ganda -> duplikat osm_id dibuang
    assert G.number_of_nodes() == 5 and G.number_of_edges() == 4
    assert abs(nx.shortest_path_length(G, (0.0, 0.0), (500.0, 500.0), weight="length") - 1000) < 1e-6
