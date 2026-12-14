import hashlib
import json
import os
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
SCHEMAS = RACINE / "protocole" / "schemas"
PLUGIN_USD = RACINE / "protocole" / "usd"
MOTEUR_PY = RACINE / "moteur" / "py"


def activer_schemas_usd():
    """Doit être appelé avant le premier import de pxr."""
    chemins = os.environ.get("PXR_PLUGINPATH_NAME", "")
    if str(PLUGIN_USD) not in chemins.split(os.pathsep):
        os.environ["PXR_PLUGINPATH_NAME"] = os.pathsep.join(filter(None, [str(PLUGIN_USD), chemins]))


def json_stable(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1) + "\n"


def ecrire(chemin: Path, contenu) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(contenu, str):
        contenu = contenu.encode()
    chemin.write_bytes(contenu)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def empreinte_fichiers(fichiers, base: Path = RACINE) -> str:
    h = hashlib.sha256()
    for f in sorted(Path(x) for x in fichiers):
        h.update(f.relative_to(base).as_posix().encode())
        h.update(b"\0")
        h.update(f.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def sources_python(dossier: Path):
    return [p for p in dossier.rglob("*.py") if "__pycache__" not in p.parts]


class ErreurContrat(Exception):
    pass
