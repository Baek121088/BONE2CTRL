"""Exception types raised by the VRM engine."""


class VrmEngineError(Exception):
    """Base class for every error raised by the engine."""


class InvalidFileError(VrmEngineError):
    """The file is not a valid glTF / GLB / VRM file (corrupt or truncated)."""


class UnsupportedFeatureError(VrmEngineError):
    """The file uses a feature the engine cannot decode (e.g. Draco compression)."""
