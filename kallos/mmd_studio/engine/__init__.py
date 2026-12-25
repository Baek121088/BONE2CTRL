# -*- coding: utf-8 -*-
"""Clean-room MMD model engine (PMX 2.0/2.1, PMD 1.0, DirectX .x) for BONE2CTRL."""

from __future__ import annotations

from .directx import load_x
from .model import (
    BoneFlags,
    BoneMorphOffset,
    BoneWeight,
    GroupMorphOffset,
    MmdBone,
    MmdDisplayFrame,
    MmdFormatError,
    MmdIkLink,
    MmdMaterial,
    MmdModel,
    MmdMorph,
    MmdTexture,
    MmdVertex,
    MorphType,
    UvMorphOffset,
    VertexMorphOffset,
    WeightType,
)
from .naming import to_maya_identifier, unique_identifiers
from .pmd import load_pmd
from .pmx import load_pmx, save_pmx


def load_model(path: str, legacy_encoding: str = "cp932") -> MmdModel:
    """Load a PMX, PMD, or DirectX .x model file into a unified MmdModel."""
    ext = str(path).lower().rsplit(".", 1)[-1] if "." in str(path) else ""
    if ext == "pmx":
        return load_pmx(str(path))
    if ext == "pmd":
        return load_pmd(str(path), encoding=legacy_encoding)
    if ext == "x":
        return load_x(str(path))
    raise MmdFormatError("Supported MMD model formats: PMX, PMD, X")


__all__ = [
    "BoneFlags",
    "BoneMorphOffset",
    "BoneWeight",
    "GroupMorphOffset",
    "MmdBone",
    "MmdDisplayFrame",
    "MmdFormatError",
    "MmdIkLink",
    "MmdMaterial",
    "MmdModel",
    "MmdMorph",
    "MmdTexture",
    "MmdVertex",
    "MorphType",
    "UvMorphOffset",
    "VertexMorphOffset",
    "WeightType",
    "load_model",
    "load_pmd",
    "load_pmx",
    "load_x",
    "save_pmx",
    "to_maya_identifier",
    "unique_identifiers",
]
