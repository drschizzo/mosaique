import json

import pytest

from conftest import RACINE
from mosaique_build.marche import accoler, choisir_archetype, ecart, tourner_y


def seuil(region, i=0):
    return json.loads((RACINE / "regions" / region / "manifeste.json").read_text())["seuils"][i]


def test_ecart_foret_canyon():
    score, parts = ecart(seuil("foret"), seuil("canyon"), 13.5)
    assert score == pytest.approx(0.7825)
    assert choisir_archetype(score, seuil("foret"), seuil("canyon")) == "element-naturel"
    assert set(parts) == {"sol", "vegetation", "tags", "lumiere", "epoque"}


def test_ecart_symetrique_et_borne():
    a, b = seuil("foret"), seuil("canyon")
    assert ecart(a, b, 13.5)[0] == ecart(b, a, 13.5)[0]
    assert ecart(a, a, 13.5)[0] == 0
    assert choisir_archetype(0.0, a, a) == "interpolation"


def test_heure_cyclique():
    a = {"lumiere": {"heure": "imposee", "valeur": 23.0}}
    b = {"lumiere": {"heure": "imposee", "valeur": 1.0}}
    assert ecart(a, b, 12)[1]["lumiere"] == pytest.approx(2 / 12, abs=1e-4)


def test_echelle_impose_le_zoom():
    a, b = dict(seuil("foret")), dict(seuil("canyon"))
    b["echelle"] = a.get("echelle", 1) * 3
    assert choisir_archetype(0.1, a, b) == "zoom"


@pytest.mark.parametrize("da,db", [((1, 0, 0), (1, 0, 0)), ((-1, 0, 0), (0, 0, 1)), ((0, 0, -1), (0, 0, -1))])
def test_accoler_fait_coincider_les_ports(da, db):
    import numpy as np

    pa = {"pos": [3, 1, -2], "dir": list(da)}
    pb = {"pos": [-7, 4, 5], "dir": list(db)}
    theta, t = accoler(pa, pb)
    pos = tourner_y(theta, pb["pos"]) + t
    d = tourner_y(theta, pb["dir"])
    assert np.allclose(pos, pa["pos"], atol=1e-9)
    assert np.allclose(d, -np.array(da), atol=1e-9)
