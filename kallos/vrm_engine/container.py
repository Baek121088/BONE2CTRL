"""GLB / glTF container layer.

Reads the binary container (or a JSON .gltf with external / data-URI buffers)
without altering anything: the original chunk bytes are kept so the file can be
re-packed bit-for-bit (`to_glb()` with no changes returns the original bytes).
"""

import base64
import json
import os
import struct

try:  # Python 3
    from urllib.parse import unquote
except ImportError:  # pragma: no cover
    from urllib import unquote  # type: ignore

from .errors import InvalidFileError, UnsupportedFeatureError

GLB_MAGIC = b"glTF"
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942


def _decode_json(raw):
    try:
        text = bytes(raw).decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidFileError("JSON chunk is not valid UTF-8: %s" % exc)
    # GLB pads the JSON chunk with spaces; some writers wrongly pad with NULs.
    text = text.rstrip("\x00 \t\r\n")
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise InvalidFileError("JSON chunk could not be parsed: %s" % exc)
    if not isinstance(data, dict):
        raise InvalidFileError("glTF JSON root must be an object")
    return data


def _pad4(data, pad_byte):
    rem = len(data) % 4
    if rem:
        data = data + pad_byte * (4 - rem)
    return data


class GltfContainer(object):
    """Holds the parsed glTF JSON plus raw access to every buffer."""

    def __init__(self):
        self.json = {}
        self.json_bytes = b""
        self.is_glb = False
        self.glb_version = 2
        self.chunks = []          # [(chunk_type, bytes)] exactly as in the file
        self.trailing = b""       # bytes after the declared GLB length (kept verbatim)
        self.raw_file = b""
        self.source_path = None
        self.base_dir = None
        self._buffers = {}

    # ------------------------------------------------------------------ load
    @classmethod
    def load(cls, path):
        with open(path, "rb") as fh:
            data = fh.read()
        return cls.from_bytes(data, base_dir=os.path.dirname(os.path.abspath(path)),
                              source_path=os.path.abspath(path))

    @classmethod
    def from_bytes(cls, data, base_dir=None, source_path=None):
        c = cls()
        c.raw_file = bytes(data)
        c.base_dir = base_dir
        c.source_path = source_path
        if c.raw_file[:4] == GLB_MAGIC:
            c._parse_glb(c.raw_file)
        else:
            c.json_bytes = c.raw_file
            c.json = _decode_json(c.raw_file)
        asset = c.json.get("asset", {})
        version = str(asset.get("version", "2.0"))
        if not version.startswith("2"):
            raise UnsupportedFeatureError("glTF %s is not supported (VRM requires glTF 2.0)" % version)
        return c

    def _parse_glb(self, data):
        if len(data) < 20:
            raise InvalidFileError("GLB file is too small (%d bytes)" % len(data))
        _magic, version, length = struct.unpack_from("<4sII", data, 0)
        if version != 2:
            raise UnsupportedFeatureError("GLB container version %d is not supported" % version)
        if length > len(data):
            raise InvalidFileError("GLB is truncated: header says %d bytes, file has %d" % (length, len(data)))
        self.is_glb = True
        self.glb_version = version
        self.trailing = data[length:]
        offset = 12
        while offset + 8 <= length:
            clen, ctype = struct.unpack_from("<II", data, offset)
            offset += 8
            if offset + clen > length:
                raise InvalidFileError("GLB chunk at byte %d is truncated" % (offset - 8))
            self.chunks.append((ctype, data[offset:offset + clen]))
            offset += clen
        if not self.chunks or self.chunks[0][0] != CHUNK_JSON:
            raise InvalidFileError("GLB first chunk must be JSON")
        self.json_bytes = self.chunks[0][1]
        self.json = _decode_json(self.json_bytes)

    # --------------------------------------------------------------- buffers
    @property
    def bin_chunk(self):
        for ctype, cdata in self.chunks[1:]:
            if ctype == CHUNK_BIN:
                return cdata
        return None

    def buffer(self, index):
        """Return the bytes of buffer `index` (resolved and cached)."""
        if index in self._buffers:
            return self._buffers[index]
        buffers = self.json.get("buffers", [])
        if index < 0 or index >= len(buffers):
            raise InvalidFileError("buffer %d does not exist" % index)
        info = buffers[index]
        uri = info.get("uri")
        if uri is None:
            data = self.bin_chunk if (self.is_glb and index == 0) else None
            if data is None:
                ext = info.get("extensions", {})
                if "EXT_meshopt_compression" in ext or "KHR_meshopt_compression" in ext:
                    raise UnsupportedFeatureError(
                        "buffer %d is a meshopt-compressed placeholder; meshopt decoding is not supported" % index)
                raise InvalidFileError("buffer %d has no uri and no GLB BIN chunk" % index)
        else:
            data = self.read_uri(uri)
        need = int(info.get("byteLength", len(data)))
        if len(data) < need:
            raise InvalidFileError("buffer %d is %d bytes, expected %d" % (index, len(data), need))
        self._buffers[index] = data
        return data

    def read_uri(self, uri):
        """Resolve a data: URI or a path relative to the file."""
        if uri.startswith("data:"):
            head, _, payload = uri.partition(",")
            if head.endswith(";base64"):
                return base64.b64decode(payload)
            return unquote(payload).encode("latin-1")
        if self.base_dir is None:
            raise InvalidFileError("external uri %r cannot be resolved without a base directory" % uri)
        path = os.path.join(self.base_dir, unquote(uri))
        if not os.path.isfile(path):
            raise InvalidFileError("external resource not found: %s" % path)
        with open(path, "rb") as fh:
            return fh.read()

    def buffer_view(self, index):
        """Return (memoryview, byteStride or None) for bufferView `index`."""
        views = self.json.get("bufferViews", [])
        if index < 0 or index >= len(views):
            raise InvalidFileError("bufferView %d does not exist" % index)
        bv = views[index]
        ext = bv.get("extensions", {})
        for name in ("EXT_meshopt_compression", "KHR_meshopt_compression"):
            if name in ext:
                # The plain buffer is a valid fallback only when it holds real data.
                binfo = self.json["buffers"][bv["buffer"]]
                if binfo.get("extensions", {}).get(name, {}).get("fallback"):
                    raise UnsupportedFeatureError(
                        "bufferView %d is %s-compressed with no fallback data" % (index, name))
        buf = self.buffer(bv["buffer"])
        off = int(bv.get("byteOffset", 0))
        length = int(bv["byteLength"])
        if off + length > len(buf):
            raise InvalidFileError("bufferView %d exceeds its buffer" % index)
        return memoryview(buf)[off:off + length], bv.get("byteStride")

    # ---------------------------------------------------------------- write
    def to_glb(self, json_obj=None):
        """Re-pack as GLB.

        With `json_obj` None and a GLB source, the original bytes are
        reproduced exactly (lossless round trip). Otherwise a new GLB is written
        from `json_obj` (or the current JSON) and buffer 0.
        """
        if json_obj is None and self.is_glb:
            out = [struct.pack("<4sII", GLB_MAGIC, self.glb_version, 0)]
            total = 12
            for ctype, cdata in self.chunks:
                out.append(struct.pack("<II", len(cdata), ctype))
                out.append(bytes(cdata))
                total += 8 + len(cdata)
            out[0] = struct.pack("<4sII", GLB_MAGIC, self.glb_version, total)
            out.append(bytes(self.trailing))
            return b"".join(out)
        doc = self.json if json_obj is None else json_obj
        jbytes = _pad4(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), b" ")
        bin_data = None
        if doc.get("buffers") and doc["buffers"][0].get("uri") is None:
            bin_data = _pad4(bytes(self.buffer(0)), b"\x00")
        total = 12 + 8 + len(jbytes) + (8 + len(bin_data) if bin_data is not None else 0)
        parts = [struct.pack("<4sII", GLB_MAGIC, 2, total), struct.pack("<II", len(jbytes), CHUNK_JSON), jbytes]
        if bin_data is not None:
            parts += [struct.pack("<II", len(bin_data), CHUNK_BIN), bin_data]
        return b"".join(parts)
