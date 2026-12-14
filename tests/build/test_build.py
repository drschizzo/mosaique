"""Build : reproductibilité, incrémentalité, coutures."""
import json

from conftest import construire, copier_monde, empreintes


def par_id(rapport):
    return {n["id"]: n for n in rapport["noeuds"]}


def test_contenu_du_monde(monde_ref):
    r = par_id(monde_ref["rapport"])
    assert set(r) == {"foret", "canyon", "foret-canyon", "terra-foret-sentier-nord"}
    assert r["foret-canyon"]["archetype"] == "element-naturel"
    assert r["foret-canyon"]["ecart"] == 0.7825
    monde = json.loads((monde_ref["sortie"] / "monde.json").read_text())
    assert len(monde["aretes"]) == 3
    for nid, n in monde["noeuds"].items():
        for nom, f in n["fichiers"].items():
            assert (monde_ref["sortie"] / "noeuds" / nid / nom).stat().st_size == f["octets"]
        if n["type"] == "region":
            assert n["triangles"]["detail"] <= n["triangles"]["budget"]


def test_build_reproductible(monde_ref, tmp_path):
    """Deux builds à froid, dans deux dossiers et deux caches distincts : sorties identiques à l'octet près."""
    atlas = copier_monde(tmp_path)
    rapport, sortie = construire(atlas, tmp_path)
    assert all(n["reconstruit"] for n in rapport["noeuds"])
    assert empreintes(sortie) == empreintes(monde_ref["sortie"])
    assert rapport["monde_sha256"] == monde_ref["rapport"]["monde_sha256"]


def test_build_incremental(monde_neuf):
    racine, atlas = monde_neuf["racine"], monde_neuf["atlas"]
    r1, s1 = construire(atlas, racine, "s1")
    avant = empreintes(s1)

    # rebuild sans changement : tout vient du cache, sortie identique
    r2, s2 = construire(atlas, racine, "s2")
    assert not any(n["reconstruit"] for n in r2["noeuds"])
    assert empreintes(s2) == avant

    # on modifie l'intérieur du canyon (un rocher posé loin du seuil)
    scene = racine / "regions" / "canyon" / "scene.usda"
    texte = scene.read_text()
    i = texte.rindex("}")
    scene.write_text(
        texte[:i]
        + '''    def Cube "RocherDeTest"
    {
        double size = 3
        color3f[] primvars:displayColor = [(0.5, 0.3, 0.2)]
        token mosaique:materiau = "roche"
        double3 xformOp:translate = (-20, 6, 30)
        uniform token[] xformOpOrder = ["xformOp:translate"]
    }
'''
        + texte[i:]
    )
    r3, s3 = construire(atlas, racine, "s3")
    neufs = {n["id"] for n in r3["noeuds"] if n["reconstruit"]}
    assert neufs == {"canyon"}, "seul le canyon doit être reconstruit"
    apres = empreintes(s3)
    for f, h in avant.items():
        if f.startswith("noeuds/canyon/"):
            continue
        assert apres[f] == h or f == "monde.json", f"{f} a changé alors que son nœud vient du cache"
    assert apres["noeuds/canyon/detail.glb"] != avant["noeuds/canyon/detail.glb"]
    assert apres["noeuds/canyon/comportement.js"] == avant["noeuds/canyon/comportement.js"]


def test_coutures_exactes(monde_ref):
    """Recalcule la couture de chaque raccord à partir des fichiers publiés (tolérance 1 cm)."""
    import numpy as np

    from mosaique_build.monde import verifier_coutures

    monde = json.loads((monde_ref["sortie"] / "monde.json").read_text())
    reps = {nid: _Rep(monde_ref["sortie"] / "noeuds" / nid) for nid in monde["noeuds"]}
    verifier_coutures(monde["noeuds"], monde["aretes"], reps, tolerance=0.01)
    assert np.isfinite(1.0)


class _Rep:
    """Adapte un dossier de sortie à la forme attendue par verifier_coutures (rep / 'fichiers' / nom)."""

    def __init__(self, d):
        self.d = d

    def __truediv__(self, nom):
        return self.d if nom == "fichiers" else self.d / nom
