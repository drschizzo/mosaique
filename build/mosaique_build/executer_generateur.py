"""Exécute le générateur d'une région dans un processus séparé (temps limité).

Usage : python -m mosaique_build.executer_generateur <manifeste.json> <scene.usda> <generateur.py> <sortie.usda>
"""
import importlib.util
import json
import sys

from .commun import activer_schemas_usd

activer_schemas_usd()

from pxr import Usd  # noqa: E402

from mosaique_moteur.generation import Generation  # noqa: E402
from mosaique_moteur import usd as musd  # noqa: E402


def main(manifeste, scene, generateur, sortie):
    m = json.load(open(manifeste, encoding="utf-8"))
    auteur = Usd.Stage.Open(scene)
    racine = auteur.GetDefaultPrim().GetPath().pathString
    stage = musd.nouveau_layer(sortie, racine)
    spec = importlib.util.spec_from_file_location("generateur_region", generateur)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.generer(Generation(m, auteur, stage, racine))
    stage.GetRootLayer().Save()


if __name__ == "__main__":
    main(*sys.argv[1:5])
