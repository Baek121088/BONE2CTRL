"""vrm_engine - Maya-independent VRM (0.x / 1.0-beta / 1.0 / VRMA) import engine.

    from vrm_engine import load, ImportOptions
    doc = load("avatar.vrm", ImportOptions(scale=100.0))
    doc.kind, doc.scene.meshes, doc.vrm.humanoid.bones, doc.vrm.expressions ...

Pure Python 3.7+ (runs inside mayapy), no third-party dependencies.
"""

from .document import ENGINE_VERSION, VrmDocument, load, load_bytes
from .errors import InvalidFileError, UnsupportedFeatureError, VrmEngineError
from .ir import ImportOptions

__version__ = ENGINE_VERSION
__all__ = ["load", "load_bytes", "ImportOptions", "VrmDocument", "VrmEngineError", "InvalidFileError",
           "UnsupportedFeatureError", "__version__"]
