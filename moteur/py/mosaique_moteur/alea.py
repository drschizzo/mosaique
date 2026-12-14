import hashlib

import numpy as np


def graine_de(*parties) -> int:
    """Graine 63 bits dérivée d'un nom (stable entre machines et versions de Python)."""
    h = hashlib.sha256("/".join(str(p) for p in parties).encode()).digest()
    return int.from_bytes(h[:8], "little") & ((1 << 63) - 1)


def alea(*parties) -> np.random.Generator:
    """Générateur numpy PCG64 seedé par un nom : même nom, même suite partout."""
    return np.random.Generator(np.random.PCG64(graine_de(*parties)))
