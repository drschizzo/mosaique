"""Construction d'une région : générateur, composition, contrats, export, comportement."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

from .commun import MOTEUR_PY, PLUGIN_USD, RACINE, ErreurContrat, ecrire, empreinte_fichiers, json_stable, sha256, sources_python

TEMPS_MAX_GENERATEUR = 120  # secondes
INTERDITS_COMPORTEMENT = [
    (r"\beval\s*\(", "eval"),
    (r"\bFunction\s*\(", "Function("),
    (r"\bimport\s*\(", "import() dynamique"),
    (r"\b(fetch|XMLHttpRequest|WebSocket|EventSource|importScripts|indexedDB|caches|BroadcastChannel|SharedWorker)\b", "API réseau ou stockage"),
    (r"https?://", "adresse réseau"),
    (r"\bMath\.random\b", "Math.random (utiliser ctx.alea())"),
    (r"\b(Date\.now|performance\.now|new Date)\b", "horloge (utiliser ctx.temps)"),
]
IMPORTS_PERMIS = {"@mosaique/moteur"}
TAILLE_MAX_COMPORTEMENT = 256 * 1024


def cle_region(dossier: Path) -> str:
    """Clé de cache : contenu du dossier de la région (indépendant de son emplacement) + outillage."""
    propres = [p for p in dossier.rglob("*") if p.is_file() and "__pycache__" not in p.relative_to(dossier).parts]
    fichiers = sources_python(MOTEUR_PY) + sources_python(Path(__file__).parent) + list(PLUGIN_USD.iterdir())
    fichiers += list((RACINE / "moteur" / "src").rglob("*.ts"))
    return sha256((empreinte_fichiers(propres, dossier) + empreinte_fichiers(fichiers)).encode())


def env_build():
    env = dict(os.environ)
    env["PXR_PLUGINPATH_NAME"] = str(PLUGIN_USD)
    env["PYTHONPATH"] = os.pathsep.join([str(MOTEUR_PY), str(RACINE / "build")])
    env["PYTHONHASHSEED"] = "0"
    return env


def executer_generateur(manifeste: Path, scene: Path, generateur: Path, sortie: Path):
    r = subprocess.run(
        [sys.executable, "-m", "mosaique_build.executer_generateur", str(manifeste), str(scene), str(generateur), str(sortie)],
        env=env_build(),
        cwd=str(sortie.parent),
        capture_output=True,
        text=True,
        timeout=TEMPS_MAX_GENERATEUR,
    )
    if r.returncode != 0:
        raise ErreurContrat(f"générateur {generateur} en échec :\n{r.stderr[-4000:]}")


def verifier_comportement(source: Path):
    texte = source.read_text(encoding="utf-8")
    for motif, nom in INTERDITS_COMPORTEMENT:
        if re.search(motif, texte):
            raise ErreurContrat(f"{source} : {nom} interdit dans le code d'une région")
    for m in re.finditer(r"""^\s*import\s[^'"]*['"]([^'"]+)['"]""", texte, re.M):
        if m.group(1) not in IMPORTS_PERMIS:
            raise ErreurContrat(f"{source} : import non autorisé « {m.group(1)} » (permis : {', '.join(sorted(IMPORTS_PERMIS))})")


def empaqueter_comportement(source: Path, sortie: Path):
    verifier_comportement(source)
    esbuild = RACINE / "node_modules" / ".bin" / "esbuild"
    r = subprocess.run(
        [str(esbuild), str(source), "--bundle", "--format=esm", "--platform=neutral", "--target=es2022", "--legal-comments=none", "--charset=utf8", f"--outfile={sortie}", "--log-level=warning", f"--alias:@mosaique/moteur={RACINE / 'moteur' / 'src' / 'index.ts'}"],
        cwd=str(source.parent),
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        raise ErreurContrat(f"empaquetage de {source} en échec :\n{r.stderr}")
    # esbuild marque chaque module source par un commentaire « // chemin » : on les retire,
    # pour que la sortie ne dépende pas de l'emplacement des dossiers (build reproductible).
    js = re.sub(r"^// [^\n]*\.(?:ts|js)\n", "", sortie.read_text(encoding="utf-8"), flags=re.M)
    sortie.write_text(js, encoding="utf-8")
    if sortie.stat().st_size > TAILLE_MAX_COMPORTEMENT:
        raise ErreurContrat(f"{source} : comportement trop gros ({sortie.stat().st_size} octets)")


# ----------------------------------------------------------------- contrats


def verifier_seuils_scene(manifeste: dict, ports: dict):
    for s in manifeste["seuils"]:
        p = ports.get(s["id"])
        if p is None:
            raise ErreurContrat(f"seuil {s['id']} déclaré dans le manifeste mais absent de la scène (prim MosaiqueSeuil)")
        if np.max(np.abs(np.array(p["pos"]) - np.array(s["pose"]["pos"]))) > 1e-3:
            raise ErreurContrat(f"seuil {s['id']} : position de la scène {p['pos']} ≠ manifeste {s['pose']['pos']}")
        if np.max(np.abs(np.array(p["dir"]) - np.array(s["pose"]["dir"]))) > 1e-3 or p["genre"] != s["genre"] or abs(p["largeur"] - s["pose"]["largeur"]) > 1e-6:
            raise ErreurContrat(f"seuil {s['id']} : direction, genre ou largeur incohérents entre scène et manifeste")
    en_trop = set(ports) - {s["id"] for s in manifeste["seuils"]}
    if en_trop:
        raise ErreurContrat(f"seuils présents dans la scène mais pas dans le manifeste : {sorted(en_trop)}")


def verifier_bordure(manifeste: dict):
    sx, _, sz = manifeste["emprise"]["taille"]
    for s in manifeste["seuils"]:
        x, _, z = s["pose"]["pos"]
        d = s["pose"]["dir"]
        attendu = {(-1, 0, 0): abs(x + sx / 2), (1, 0, 0): abs(x - sx / 2), (0, 0, -1): abs(z + sz / 2), (0, 0, 1): abs(z - sz / 2)}
        cle = tuple(int(round(v)) for v in d)
        if cle not in attendu or abs(sum(v * v for v in d) - 1) > 1e-6:
            raise ErreurContrat(f"seuil {s['id']} : le moteur 0.1 exige une direction sur un axe horizontal")
        if attendu[cle] > 1e-6:
            raise ErreurContrat(f"seuil {s['id']} : n'est pas sur le bord de l'emprise du côté de sa direction")


def hauteur_grille(sol: dict, x, z):
    nx, nz = sol["dims"]
    h = sol["hauteurs"].reshape(nz, nx).astype(np.float64)
    fx = np.clip((np.asarray(x) - sol["origine"][0]) / sol["pas"], 0, nx - 1.000001)
    fz = np.clip((np.asarray(z) - sol["origine"][1]) / sol["pas"], 0, nz - 1.000001)
    ix, iz = np.floor(fx).astype(int), np.floor(fz).astype(int)
    tx, tz = fx - ix, fz - iz
    a = h[iz, ix] * (1 - tx) + h[iz, ix + 1] * tx
    b = h[iz + 1, ix] * (1 - tx) + h[iz + 1, ix + 1] * tx
    return a * (1 - tz) + b * tz


def points_profil(seuil: dict):
    """Points (x, y, z) du profil d'un seuil, de gauche à droite en regardant vers l'extérieur."""
    pos = np.array(seuil["pose"]["pos"], dtype=np.float64)
    d = np.array(seuil["pose"]["dir"], dtype=np.float64)
    gauche = np.array([d[2], 0.0, -d[0]])
    prof = np.array(seuil["profil"]["hauteurs"], dtype=np.float64)
    pas = seuil["profil"]["pas"]
    demi = (len(prof) - 1) / 2
    lat = (demi - np.arange(len(prof))) * pas
    pts = pos[None, :] + lat[:, None] * gauche[None, :]
    pts[:, 1] = pos[1] + prof
    return pts


def verifier_profils(manifeste: dict, sol: dict, tolerance: float = 0.01):
    for s in manifeste["seuils"]:
        pts = points_profil(s)
        h = hauteur_grille(sol, pts[:, 0], pts[:, 2])
        ecart = np.max(np.abs(h - pts[:, 1]))
        if ecart > tolerance:
            raise ErreurContrat(f"seuil {s['id']} : le terrain s'écarte du profil déclaré de {ecart:.3f} m (tolérance {tolerance} m)")


def verifier_accessibilite(manifeste: dict, sol: dict, pente_max_deg: float = 40.0):
    """Chaque seuil est atteignable à pied depuis le départ (remplissage sur la grille)."""
    nx, nz = sol["dims"]
    h = sol["hauteurs"].reshape(nz, nx).astype(np.float64)
    pas = sol["pas"]
    lim = np.tan(np.radians(pente_max_deg)) * pas

    def cellule(x, z):
        return int(round((z - sol["origine"][1]) / pas)), int(round((x - sol["origine"][0]) / pas))

    vu = np.zeros((nz, nx), dtype=bool)
    dep = cellule(manifeste["depart"]["pos"][0], manifeste["depart"]["pos"][2])
    pile = [dep]
    vu[dep] = True
    while pile:
        iz, ix = pile.pop()
        for dz, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            jz, jx = iz + dz, ix + dx
            if 0 <= jz < nz and 0 <= jx < nx and not vu[jz, jx] and abs(h[jz, jx] - h[iz, ix]) <= lim:
                vu[jz, jx] = True
                pile.append((jz, jx))
    for s in manifeste["seuils"]:
        c = cellule(s["pose"]["pos"][0], s["pose"]["pos"][2])
        if not vu[c]:
            raise ErreurContrat(f"seuil {s['id']} inatteignable à pied depuis le départ (pente > {pente_max_deg}°)")
    return float(vu.mean())


# ----------------------------------------------------------------- build


def construire_region(dossier: Path, cache: Path, journal=print) -> tuple[dict, Path, bool]:
    """Construit la région (ou reprend le cache). Renvoie (descripteur de nœud, dossier des fichiers, reconstruite ?)."""
    manifeste = json.loads((dossier / "manifeste.json").read_text(encoding="utf-8"))
    rid = manifeste["id"]
    cle = cle_region(dossier)
    rep = cache / "regions" / rid
    if (rep / "cle").exists() and (rep / "cle").read_text() == cle and (rep / "noeud.json").exists():
        return json.loads((rep / "noeud.json").read_text(encoding="utf-8")), rep, False

    journal(f"  région {rid} : construction")
    if rep.exists():
        shutil.rmtree(rep)
    (rep / "fichiers").mkdir(parents=True)
    travail = rep / "usd"
    travail.mkdir()
    verifier_bordure(manifeste)

    # 1. scène de l'auteur + couche générée, composées en un layer de région
    scene = travail / "scene.usda"
    shutil.copyfile(dossier / manifeste["fichiers"]["scene"], scene)
    gen = manifeste["fichiers"].get("generateur")
    sous_layers = ["./scene.usda"]
    if gen:
        executer_generateur(dossier / "manifeste.json", scene, dossier / gen, travail / "genere.usda")
        sous_layers.append("./genere.usda")
    from pxr import Sdf, Usd

    couche = Sdf.Layer.CreateNew(str(travail / "region.usda"))
    couche.subLayerPaths = sous_layers  # l'auteur est plus fort que le générateur
    stage_auteur = Usd.Stage.Open(str(scene))
    racine = stage_auteur.GetDefaultPrim().GetPath().pathString
    couche.defaultPrim = racine.strip("/")
    couche.Save()

    stage = Usd.Stage.Open(str(travail / "region.usda"))
    from .export import Exporteur, lointain

    ex = Exporteur(stage, racine)
    detail = ex.detail()
    if ex.sol is None:
        raise ErreurContrat(f"région {rid} : aucun terrain (Mesh avec grille de hauteurs)")
    verifier_seuils_scene(manifeste, ex.ports)
    verifier_profils(manifeste, ex.sol)
    praticable = verifier_accessibilite(manifeste, ex.sol)
    budget = manifeste["emprise"]["budget"]["triangles"]
    if ex.triangles > budget:
        raise ErreurContrat(f"région {rid} : {ex.triangles} triangles pour un budget de {budget}")
    memoire_mo = ex.octets_gpu / 2**20
    if memoire_mo > manifeste["emprise"]["budget"]["memoireMo"]:
        raise ErreurContrat(f"région {rid} : {memoire_mo:.1f} Mo de géométrie GPU pour un budget mémoire de {manifeste['emprise']['budget']['memoireMo']} Mo")
    loin, tri_loin = lointain(stage, racine)

    f = rep / "fichiers"
    ecrire(f / "detail.glb", detail)
    ecrire(f / "lointain.glb", loin)
    ecrire(f / "sol.bin", ex.sol["hauteurs"].astype("<f4").tobytes())
    empaqueter_comportement(dossier / manifeste["fichiers"]["comportement"], f / "comportement.js")

    sx, _, sz = manifeste["emprise"]["taille"]
    zone = ex.zone([[-sx / 2, -sz / 2], [sx / 2, -sz / 2], [sx / 2, sz / 2], [-sx / 2, sz / 2]])
    noeud = {
        "id": rid,
        "type": "region",
        "nom": manifeste["nom"],
        "version": manifeste["version"],
        "auteurs": manifeste["auteurs"],
        "licence": manifeste["licence"],
        "manifeste": {
            "id": rid,
            "version": manifeste["version"],
            "protocole": manifeste["protocole"],
            "evenements": manifeste["evenements"],
            "ecrit": manifeste.get("ecrit", []),
            "lit": manifeste.get("lit", []),
            "parametres": manifeste.get("parametres", {}),
            "budget": manifeste["emprise"]["budget"],
        },
        "ambiance": manifeste["ambiance"],
        "depart": manifeste["depart"],
        "zone": zone,
        "sol": {k: v for k, v in ex.sol.items() if k != "hauteurs"} | {"fichier": "sol.bin"},
        "obstacles": ex.obstacles,
        "ports": {s["id"]: ex.ports[s["id"]] | {"descripteur": s} for s in manifeste["seuils"]},
        "chemins": ex.chemins,
        "interactifs": ex.interactifs,
        "instances": ex.instances,
        "triangles": {"detail": ex.triangles, "uniques": ex.triangles_uniques, "lointain": tri_loin, "budget": budget},
        "charge": {"instances": ex.nb_instances, "tuiles": ex.nb_tuiles, "gpuOctets": ex.octets_gpu},
        "praticable": round(praticable, 3),
        "fichiers": {n: {"chemin": n, "sha256": sha256((f / n).read_bytes()), "octets": (f / n).stat().st_size} for n in ("detail.glb", "lointain.glb", "sol.bin", "comportement.js")},
    }
    ecrire(rep / "noeud.json", json_stable(noeud))
    ecrire(rep / "cle", cle)
    return noeud, rep, True
