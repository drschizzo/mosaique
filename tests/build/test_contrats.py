"""Le build refuse ce qui casserait le monde, avec un message qui dit quoi corriger."""
import copy
import json

import pytest

from conftest import construire
from mosaique_build.commun import ErreurContrat


def editer_json(p, f):
    d = json.loads(p.read_text(encoding="utf-8"))
    f(d)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1))


def test_raccord_supprime(monde_neuf):
    """Le générateur ne raccorde plus le terrain au seuil : il s'écarte du profil déclaré."""
    g = monde_neuf["racine"] / "regions" / "canyon" / "generateur.py"
    texte = g.read_text()
    assert "t.raccorder_seuil(" in texte
    g.write_text(texte.replace("t.raccorder_seuil(", "(lambda *a, **k: None)("))
    with pytest.raises(ErreurContrat, match="s'écarte du profil"):
        construire(monde_neuf["atlas"], monde_neuf["racine"])


@pytest.mark.parametrize(
    "code,motif",
    [
        ('fetch("https://exemple.org");', "réseau"),
        ("const t = Date.now();", "horloge|Date"),
        ("const x = Math.random();", "Math.random"),
        ('eval("1");', "eval"),
        ('import "three";\n', "import"),
    ],
)
def test_comportement_interdit(monde_neuf, code, motif):
    c = monde_neuf["racine"] / "regions" / "foret" / "comportement.ts"
    c.write_text(c.read_text() + "\n" + code + "\n")
    with pytest.raises(ErreurContrat, match=motif):
        construire(monde_neuf["atlas"], monde_neuf["racine"])


def test_budget_depasse(monde_neuf):
    m = monde_neuf["racine"] / "regions" / "foret" / "manifeste.json"
    editer_json(m, lambda d: d["emprise"]["budget"].update(triangles=10000))
    with pytest.raises(ErreurContrat, match="budget"):
        construire(monde_neuf["atlas"], monde_neuf["racine"])


def test_seuil_hors_bord(monde_neuf):
    m = monde_neuf["racine"] / "regions" / "canyon" / "manifeste.json"
    editer_json(m, lambda d: d["seuils"][0]["pose"].update(pos=[70, 4, 0]))
    with pytest.raises(ErreurContrat, match="bord"):
        construire(monde_neuf["atlas"], monde_neuf["racine"])


def test_seuil_absent_de_la_scene(monde_neuf):
    s = monde_neuf["racine"] / "regions" / "canyon" / "scene.usda"
    s.write_text(s.read_text().replace('string mosaique:id = "piste-est"', 'string mosaique:id = "autre"'))
    with pytest.raises(ErreurContrat, match="absent de la scène"):
        construire(monde_neuf["atlas"], monde_neuf["racine"])


def test_genres_incompatibles(monde_ref):
    from mosaique_build.marche import construire_marche

    monde = json.loads((monde_ref["sortie"] / "monde.json").read_text())
    pa = monde["noeuds"]["foret"]["ports"]["sentier-ouest"]
    pb = copy.deepcopy(monde["noeuds"]["canyon"]["ports"]["piste-est"])
    pb["descripteur"]["genre"] = "ciel"
    with pytest.raises(ErreurContrat, match="incompatibles"):
        construire_marche({"id": "x", "a": {}, "b": {}}, pa, pb, monde_ref["racine"] / "cache-x")


def test_memoire_depassee(monde_neuf):
    m = monde_neuf["racine"] / "regions" / "canyon" / "manifeste.json"
    editer_json(m, lambda d: d["emprise"]["budget"].update(memoireMo=4))
    with pytest.raises(ErreurContrat, match="budget mémoire"):
        construire(monde_neuf["atlas"], monde_neuf["racine"])
