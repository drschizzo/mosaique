"""python -m mosaique_build --atlas atlas/proto.json --sortie dist/monde"""
import argparse
import sys
import time
from pathlib import Path

from .commun import RACINE, activer_schemas_usd


def main(argv=None):
    activer_schemas_usd()
    sys.path.insert(0, str(RACINE / "moteur" / "py"))
    ap = argparse.ArgumentParser(prog="mosaique_build", description="Construit un monde Mosaïque à partir d'un atlas.")
    ap.add_argument("--atlas", default=str(RACINE / "atlas" / "proto.json"))
    ap.add_argument("--sortie", default=str(RACINE / "dist" / "monde"))
    ap.add_argument("--cache", default=str(RACINE / "build" / ".cache"))
    ap.add_argument("--rapport", help="écrit le rapport de build (JSON) à cet endroit")
    a = ap.parse_args(argv)
    from .monde import construire_monde
    from .commun import ErreurContrat

    t0 = time.time()
    try:
        rapport = construire_monde(Path(a.atlas), Path(a.sortie), Path(a.cache))
    except ErreurContrat as e:
        print(f"ÉCHEC : {e}", file=sys.stderr)
        sys.exit(2)
    if a.rapport:
        import json

        Path(a.rapport).write_text(json.dumps(rapport, ensure_ascii=False, indent=1, sort_keys=True))
    print(f"monde construit en {time.time() - t0:.1f} s → {a.sortie}")
    for n in rapport["noeuds"]:
        print(f"  {n['id']:<26} {n['type']:<7} {'reconstruit' if n['reconstruit'] else 'cache':<11} {n['triangles']:>9} tri. ({n['uniques']:>7} uniques)  {n['instances']:>6} instances  {n['tuiles']:>3} tuiles  {n['gpuMo']:>6} Mo GPU")
