"""Fixtures communes : un monde de prototype copié dans un dossier temporaire, construit à la demande."""
import hashlib
import shutil
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RACINE / "build"), str(RACINE / "moteur" / "py")]

from mosaique_build.commun import activer_schemas_usd  # noqa: E402

activer_schemas_usd()


def copier_monde(dest: Path) -> Path:
    """Copie l'atlas et les régions du prototype ; renvoie le chemin de l'atlas copié."""
    ignorer = shutil.ignore_patterns("__pycache__")
    shutil.copytree(RACINE / "regions", dest / "regions", ignore=ignorer)
    shutil.copytree(RACINE / "atlas", dest / "atlas", ignore=ignorer)
    return dest / "atlas" / "proto.json"


def construire(atlas: Path, racine: Path, nom: str = "sortie", cache: str = "cache"):
    from mosaique_build.monde import construire_monde

    sortie = racine / nom
    rapport = construire_monde(atlas, sortie, racine / cache, journal=lambda *_: None)
    return rapport, sortie


def empreintes(dossier: Path) -> dict[str, str]:
    return {p.relative_to(dossier).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(dossier.rglob("*")) if p.is_file()}


@pytest.fixture(scope="session")
def monde_ref(tmp_path_factory):
    """Un monde construit une fois pour toute la session (lecture seule)."""
    racine = tmp_path_factory.mktemp("ref")
    atlas = copier_monde(racine)
    rapport, sortie = construire(atlas, racine)
    return {"racine": racine, "atlas": atlas, "rapport": rapport, "sortie": sortie, "cache": racine / "cache"}


@pytest.fixture
def monde_neuf(tmp_path):
    """Une copie modifiable du monde, non construite."""
    return {"racine": tmp_path, "atlas": copier_monde(tmp_path)}
