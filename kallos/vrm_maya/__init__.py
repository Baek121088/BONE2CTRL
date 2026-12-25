"""vrm_maya - builds a Maya scene from vrm_engine output.

    import vrm_maya
    vrm_maya.import_vrm(r"C:/path/avatar.vrm")
"""

from .importer import import_vrm

__all__ = ["import_vrm"]
