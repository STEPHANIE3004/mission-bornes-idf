"""Tests de la table de passage des IRIS et du rattachement GPS."""

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from bornes_idf.geo import CRS_METRIQUE, rattacher_points, table_passage_iris


@pytest.fixture
def contours():
    # Deux IRIS côte à côte de 1 km sur 1 km (Lambert 93), convertis en GPS
    zones = gpd.GeoDataFrame(
        {
            "code_iris": ["751010101", "770010000"],
            "code_insee": ["75101", "77001"],
        },
        geometry=[box(650000, 6860000, 651000, 6861000), box(651000, 6860000, 652000, 6861000)],
        crs=CRS_METRIQUE,
    )
    return zones.to_crs("EPSG:4326")


def en_gps(x, y):
    point = gpd.GeoSeries(gpd.points_from_xy([x], [y]), crs=CRS_METRIQUE).to_crs("EPSG:4326")
    return point.x.iloc[0], point.y.iloc[0]


def test_rattachement_dedans_proche_loin_et_sans_coordonnees(contours):
    lieux = [
        en_gps(650500, 6860500),
        en_gps(651500, 6860500),
        en_gps(652050, 6860500),
        en_gps(660000, 6860500),
    ]
    points = pd.DataFrame(
        {
            "longitude": [lieux[0][0], lieux[1][0], lieux[2][0], lieux[3][0], None],
            "latitude": [lieux[0][1], lieux[1][1], lieux[2][1], lieux[3][1], None],
        }
    )
    r = rattacher_points(points, contours, tolerance_metres=100)
    assert r["methode"].tolist() == [
        "dans_iris",
        "dans_iris",
        "proche",
        "hors_idf",
        "sans_coordonnees",
    ]
    assert r["code_iris"].tolist()[:3] == ["751010101", "770010000", "770010000"]
    assert r["code_commune_gps"].iloc[0] == "75101"
    assert 40 < r["distance_m"].iloc[2] < 60
    assert r["code_iris"].iloc[3:].isna().all()


def test_point_sur_une_limite_rattache_une_seule_fois(contours):
    x, y = en_gps(651000, 6860500)
    r = rattacher_points(pd.DataFrame({"longitude": [x], "latitude": [y]}), contours)
    assert len(r) == 1 and r["code_iris"].notna().all()


def test_table_de_passage(contours):
    insee = pd.DataFrame(
        {
            "GEO": ["751010101", "77001", "751010199"],
            "GEO_OBJECT": ["IRIS", "COM", "IRIS"],
        }
    )
    extra = contours.iloc[[0]].assign(code_iris="751010102")
    passage = table_passage_iris(insee, pd.concat([contours, extra])).set_index("code_iris")
    assert passage.loc["751010101", "statut"] == "identique"
    assert passage.loc["770010000", "statut"] == "commune_non_decoupee"
    assert passage.loc["770010000", "GEO"] == "77001"
    assert passage.loc["751010199", "statut"] == "absent_ign"
    assert passage.loc["751010102", "statut"] == "absent_insee"
