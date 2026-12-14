import copy
import json

import pytest

from conftest import RACINE
from mosaique_build.commun import ErreurContrat
from mosaique_build.monde import _validateurs, charger_atlas, valider


def lire(p):
    return json.loads(p.read_text(encoding="utf-8"))


def test_atlas_et_manifestes_du_prototype_valides():
    atlas, regions, utilises = charger_atlas(RACINE / "atlas" / "proto.json")
    assert set(regions) == {"foret", "canyon"}
    assert utilises == {("foret", "sentier-ouest"), ("canyon", "piste-est")}


@pytest.mark.parametrize(
    "casser",
    [
        lambda m: m.pop("seuils"),
        lambda m: m["seuils"][0].update(genre="teleporteur"),
        lambda m: m["seuils"][0]["pose"].update(dir=[1, 0]),
        lambda m: m.update(protocole="9.9"),
        lambda m: m["emprise"]["budget"].pop("triangles"),
    ],
    ids=["sans-seuils", "genre-inconnu", "direction-2d", "protocole", "budget-incomplet"],
)
def test_manifeste_invalide_refuse(casser):
    m = copy.deepcopy(lire(RACINE / "regions" / "canyon" / "manifeste.json"))
    casser(m)
    with pytest.raises(ErreurContrat):
        valider(_validateurs()["manifeste"], m, "canyon")


def test_liaison_vers_seuil_inconnu(monde_neuf):
    a = monde_neuf["atlas"]
    atlas = lire(a)
    atlas["liaisons"][0]["b"]["seuil"] = "nulle-part"
    a.write_text(json.dumps(atlas))
    with pytest.raises(ErreurContrat, match="seuil inconnu"):
        charger_atlas(a)


def test_seuil_relie_deux_fois(monde_neuf):
    a = monde_neuf["atlas"]
    atlas = lire(a)
    double = copy.deepcopy(atlas["liaisons"][0])
    double["id"] = "bis"
    atlas["liaisons"].append(double)
    a.write_text(json.dumps(atlas))
    with pytest.raises(ErreurContrat, match="relié deux fois"):
        charger_atlas(a)
