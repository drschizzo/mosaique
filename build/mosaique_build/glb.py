"""Écriture glTF 2.0 binaire (.glb) minimale et déterministe.

Sommets : POSITION (float), COLOR_0 (uint16 normalisé, linéaire). Pas de normales :
le moteur 0.1 impose un rendu à facettes (normales dérivées dans le shader).
Instances : EXT_mesh_gpu_instancing (TRANSLATION, ROTATION, SCALE, _COLOR_0).
"""
from __future__ import annotations

import json
import struct

import numpy as np

F32, U16, U32 = 5126, 5123, 5125


def srgb_vers_lineaire(c):
    c = np.clip(np.asarray(c, dtype=np.float64), 0, 1)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


class Glb:
    def __init__(self):
        self.bin = bytearray()
        self.vues, self.accessors, self.meshes, self.nodes, self.materiaux = [], [], [], [], []
        self.idx_materiau: dict[str, int] = {}
        self.racines: list[int] = []
        self.utilise_instancing = False

    def _vue(self, data: bytes, cible: int | None = None) -> int:
        while len(self.bin) % 4:
            self.bin.append(0)
        v = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)}
        if cible:
            v["target"] = cible
        self.bin += data
        self.vues.append(v)
        return len(self.vues) - 1

    def _accessor(self, arr: np.ndarray, ctype: int, type_: str, normalise=False, cible=None, minmax=False) -> int:
        a = {"bufferView": self._vue(arr.tobytes(), cible), "componentType": ctype, "count": int(arr.shape[0]), "type": type_}
        if normalise:
            a["normalized"] = True
        if minmax:
            a["min"] = [float(x) for x in arr.min(axis=0)]
            a["max"] = [float(x) for x in arr.max(axis=0)]
        self.accessors.append(a)
        return len(self.accessors) - 1

    def materiau(self, nom: str) -> int:
        if nom not in self.idx_materiau:
            self.materiaux.append({"name": nom, "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 1}, "extras": {"mosaique": {"materiau": nom}}})
            self.idx_materiau[nom] = len(self.materiaux) - 1
        return self.idx_materiau[nom]

    def mesh(self, nom: str, primitives) -> int:
        """primitives : liste de (points (n,3), faces (m,3), couleurs sRGB (n,3), materiau)."""
        prims = []
        for pts, faces, cols, mat in primitives:
            if len(faces) == 0:
                continue
            p = np.ascontiguousarray(pts, dtype=np.float32)
            c = np.round(srgb_vers_lineaire(cols) * 65535).astype(np.uint16)
            c = np.ascontiguousarray(np.concatenate([c, np.full((len(c), 1), 65535, np.uint16)], axis=1))
            idx = np.ascontiguousarray(faces.ravel(), dtype=np.uint32 if len(p) > 65535 else np.uint16)
            prims.append(
                {
                    "attributes": {
                        "POSITION": self._accessor(p, F32, "VEC3", cible=34962, minmax=True),
                        "COLOR_0": self._accessor(c, U16, "VEC4", normalise=True, cible=34962),
                    },
                    "indices": self._accessor(idx.reshape(-1, 1), U32 if idx.dtype == np.uint32 else U16, "SCALAR", cible=34963),
                    "material": self.materiau(mat),
                    "mode": 4,
                }
            )
        if not prims:
            return -1
        self.meshes.append({"name": nom, "primitives": prims})
        return len(self.meshes) - 1

    def node(self, nom: str, mesh: int = -1, translation=None, rotation=None, scale=None, enfants=None, extras=None, instances=None, racine=False) -> int:
        n: dict = {"name": nom}
        if mesh >= 0:
            n["mesh"] = mesh
        if translation is not None and any(abs(v) > 0 for v in translation):
            n["translation"] = [float(v) for v in translation]
        if rotation is not None and any(abs(v) > 0 for v in rotation[:3]):
            n["rotation"] = [float(v) for v in rotation]
        if scale is not None and any(abs(v - 1) > 0 for v in scale):
            n["scale"] = [float(v) for v in scale]
        if enfants:
            n["children"] = list(enfants)
        if extras:
            n["extras"] = extras
        if instances is not None:
            t, r, s, col = instances
            attrs = {
                "TRANSLATION": self._accessor(np.ascontiguousarray(t, np.float32), F32, "VEC3"),
                "ROTATION": self._accessor(np.ascontiguousarray(r, np.float32), F32, "VEC4"),
                "SCALE": self._accessor(np.ascontiguousarray(s, np.float32), F32, "VEC3"),
            }
            if col is not None:
                attrs["_COLOR_0"] = self._accessor(np.ascontiguousarray(srgb_vers_lineaire(col), np.float32), F32, "VEC3")
            n["extensions"] = {"EXT_mesh_gpu_instancing": {"attributes": attrs}}
            self.utilise_instancing = True
        self.nodes.append(n)
        i = len(self.nodes) - 1
        if racine:
            self.racines.append(i)
        return i

    def octets(self) -> bytes:
        while len(self.bin) % 4:
            self.bin.append(0)
        doc = {
            "asset": {"version": "2.0", "generator": "mosaique-build 0.1"},
            "scene": 0,
            "scenes": [{"nodes": self.racines}],
            "nodes": self.nodes,
            "meshes": self.meshes,
            "materials": self.materiaux,
            "accessors": self.accessors,
            "bufferViews": self.vues,
            "buffers": [{"byteLength": len(self.bin)}],
        }
        if self.utilise_instancing:
            doc["extensionsUsed"] = ["EXT_mesh_gpu_instancing"]
        j = json.dumps(doc, separators=(",", ":"), sort_keys=True).encode()
        j += b" " * ((4 - len(j) % 4) % 4)
        total = 12 + 8 + len(j) + 8 + len(self.bin)
        return b"".join([struct.pack("<III", 0x46546C67, 2, total), struct.pack("<II", len(j), 0x4E4F534A), j, struct.pack("<II", len(self.bin), 0x004E4942), bytes(self.bin)])
