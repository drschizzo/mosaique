"""Assemblage d'un monde : atlas → régions, marches, terra incognita → monde.json + chunks."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from . import VERSION
from .commun import SCHEMAS, ErreurContrat, ecrire, json_stable, sha256
from .region import construire_region

TICK_HZ = 30


def _validateurs():
    reg = Registry()
    schemas = {}
    for nom in ("seuil", "manifeste", "atlas"):
        s = json.loads((SCHEMAS / f"{nom}.schema.json").read_text(encoding="utf-8"))
        reg = reg.with_resource(s["$id"], Resource.from_contents(s))
        schemas[nom] = s
    return {k: Draft202012Validator(v, registry=reg) for k, v in schemas.items()}


def valider(validateur, doc, nom):
    erreurs = sorted(validateur.iter_errors(doc), key=lambda e: list(e.path))
    if erreurs:
        e = erreurs[0]
        raise ErreurContrat(f"{nom} invalide en /{'/'.join(map(str, e.path))} : {e.message}")


def charger_atlas(chemin: Path):
    v = _validateurs()
    atlas = json.loads(chemin.read_text(encoding="utf-8"))
    valider(v["atlas"], atlas, str(chemin))
    regions = {}
    for r in atlas["regions"]:
        dossier = (chemin.parent / r["chemin"]).resolve()
        m = json.loads((dossier / "manifeste.json").read_text(encoding="utf-8"))
        valider(v["manifeste"], m, str(dossier / "manifeste.json"))
        if m["id"] != r["id"]:
            raise ErreurContrat(f"l'atlas nomme {r['id']} une région dont le manifeste dit {m['id']}")
        regions[r["id"]] = (dossier, m)
    utilises = set()
    for l in atlas["liaisons"]:
        for bout in (l["a"], l["b"]):
            if bout["region"] not in regions:
                raise ErreurContrat(f"liaison {l['id']} : région inconnue {bout['region']}")
            seuils = {s["id"] for s in regions[bout["region"]][1]["seuils"]}
            if bout["seuil"] not in seuils:
                raise ErreurContrat(f"liaison {l['id']} : seuil inconnu {bout['region']}/{bout['seuil']}")
            k = (bout["region"], bout["seuil"])
            if k in utilises:
                raise ErreurContrat(f"seuil {k[0]}/{k[1]} relié deux fois")
            utilises.add(k)
    return atlas, regions, utilises


def construire_monde(chemin_atlas: Path, sortie: Path, cache: Path, journal=print) -> dict:
    atlas, regions, utilises = charger_atlas(chemin_atlas)
    cache.mkdir(parents=True, exist_ok=True)
    noeuds, aretes, rapport = {}, [], {"noeuds": [], "atlas": atlas["id"], "build": VERSION}
    reps = {}

    for rid, (dossier, _m) in sorted(regions.items()):
        noeud, rep, neuf = construire_region(dossier, cache, journal)
        noeuds[rid], reps[rid] = noeud, rep
        rapport["noeuds"].append({"id": rid, "type": "region", "reconstruit": neuf, "triangles": noeud["triangles"]["detail"], "uniques": noeud["triangles"]["uniques"], "gpuMo": round(noeud["charge"]["gpuOctets"] / 2**20, 1), "instances": noeud["charge"]["instances"], "tuiles": noeud["charge"]["tuiles"]})

    try:
        from .marche import construire_marche, construire_terra
    except ImportError:  # jalons précédents : pas encore de marches
        construire_marche = construire_terra = None

    if construire_marche:
        for l in atlas["liaisons"]:
            a, b = l["a"], l["b"]
            noeud, rep, neuf = construire_marche(l, noeuds[a["region"]]["ports"][a["seuil"]], noeuds[b["region"]]["ports"][b["seuil"]], cache, journal, atlas["monde"]["heure"])
            noeuds[noeud["id"]], reps[noeud["id"]] = noeud, rep
            aretes.append({"a": {"noeud": a["region"], "port": a["seuil"]}, "b": {"noeud": noeud["id"], "port": "a"}})
            aretes.append({"a": {"noeud": noeud["id"], "port": "b"}, "b": {"noeud": b["region"], "port": b["seuil"]}})
            rapport["noeuds"].append({"id": noeud["id"], "type": "marche", "reconstruit": neuf, "triangles": noeud["triangles"]["detail"], "uniques": noeud["triangles"]["uniques"], "gpuMo": round(noeud["charge"]["gpuOctets"] / 2**20, 1), "instances": noeud["charge"]["instances"], "tuiles": noeud["charge"]["tuiles"], "archetype": noeud["archetype"], "ecart": noeud["ecart"]})
        for rid, (_d, m) in sorted(regions.items()):
            for s in m["seuils"]:
                if (rid, s["id"]) in utilises:
                    continue
                noeud, rep, neuf = construire_terra(rid, noeuds[rid]["ports"][s["id"]], cache, journal)
                noeuds[noeud["id"]], reps[noeud["id"]] = noeud, rep
                aretes.append({"a": {"noeud": rid, "port": s["id"]}, "b": {"noeud": noeud["id"], "port": "a"}})
                rapport["noeuds"].append({"id": noeud["id"], "type": "terra", "reconstruit": neuf, "triangles": noeud["triangles"]["detail"], "uniques": noeud["triangles"]["uniques"], "gpuMo": round(noeud["charge"]["gpuOctets"] / 2**20, 1), "instances": noeud["charge"]["instances"], "tuiles": noeud["charge"]["tuiles"]})

    verifier_coutures(noeuds, aretes, reps)
    composer_usd(cache, reps, noeuds)

    # --- sortie : tout est réécrit, dans un ordre stable
    if sortie.exists():
        shutil.rmtree(sortie)
    for nid, rep in sorted(reps.items()):
        for nom in noeuds[nid]["fichiers"]:
            ecrire(sortie / "noeuds" / nid / nom, (rep / "fichiers" / nom).read_bytes())
    monde = {
        "format": "mosaique-monde/0.1",
        "protocole": "0.1",
        "atlas": {"id": atlas["id"], "version": atlas["version"]},
        "graine": atlas["monde"]["graine"],
        "heure": atlas["monde"]["heure"],
        "tickHz": atlas["monde"].get("tickHz", TICK_HZ),
        "depart": atlas["depart"],
        "noeuds": noeuds,
        "aretes": aretes,
    }
    texte = json_stable(monde)
    ecrire(sortie / "monde.json", texte)
    rapport["monde_sha256"] = sha256(texte.encode())
    return rapport


def composer_usd(cache: Path, reps: dict, noeuds: dict):
    """Stage du monde : chaque nœud en payload sous /Monde/<Regions|Marches>/<id>, dans son propre repère.

    Il n'y a pas de placement global (le monde est un graphe) : la composition sert à
    vérifier que tout se résout et à offrir une vue d'ensemble aux outils USD.
    """
    from pxr import Tf, Usd, UsdGeom

    chemin = cache / "monde.usda"
    if chemin.exists():
        chemin.unlink()
    stage = Usd.Stage.CreateNew(str(chemin))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    stage.SetDefaultPrim(UsdGeom.Scope.Define(stage, "/Monde").GetPrim())
    for nid in sorted(reps):
        groupe = {"region": "Regions", "marche": "Marches", "terra": "TerraIncognita"}[noeuds[nid]["type"]]
        p = UsdGeom.Xform.Define(stage, f"/Monde/{groupe}/{Tf.MakeValidIdentifier(nid)}").GetPrim()
        rel = (reps[nid] / "usd" / "region.usda").relative_to(cache)
        p.GetPayloads().AddPayload(f"./{rel.as_posix()}")
    stage.GetRootLayer().Save()
    stage = Usd.Stage.Open(str(chemin))  # charge tous les payloads : vérifie que tout se résout
    for p in stage.GetPrimAtPath("/Monde").GetChildren():
        for n in p.GetChildren():
            if not n.GetChildren():
                raise ErreurContrat(f"composition : {n.GetPath()} ne se résout pas")
    return chemin


def verifier_coutures(noeuds: dict, aretes: list, reps: dict, tolerance: float = 0.01):
    """Chaque raccord région ↔ marche : le terrain de la marche reprend exactement le profil du seuil."""
    import numpy as np

    from .marche import accoler, tourner_y
    from .region import hauteur_grille, points_profil

    for ar in aretes:
        reg, marc = (ar["a"], ar["b"]) if noeuds[ar["a"]["noeud"]]["type"] == "region" else (ar["b"], ar["a"])
        R, M = noeuds[reg["noeud"]], noeuds[marc["noeud"]]
        pr, pm = R["ports"][reg["port"]], M["ports"][marc["port"]]
        theta, t = accoler(pm, pr)
        pts = np.array([tourner_y(theta, p) + t for p in points_profil(pr["descripteur"])])
        sol = dict(M["sol"])
        sol["hauteurs"] = np.frombuffer((reps[M["id"]] / "fichiers" / "sol.bin").read_bytes(), dtype="<f4")
        ecart = float(np.abs(hauteur_grille(sol, pts[:, 0], pts[:, 2]) - pts[:, 1]).max())
        if ecart > tolerance:
            raise ErreurContrat(f"couture {R['id']}/{reg['port']} ↔ {M['id']}/{marc['port']} : écart de {ecart:.3f} m")
