"""glTF accessor decoding.

Handles every case the glTF 2.0 spec allows: all component types, normalized
integers (incl. KHR_mesh_quantization data), interleaved / strided buffer
views, matrix column padding, accessors without a bufferView and sparse
accessors. Values come back as flat Python lists (count * components).
"""

import struct

from .errors import InvalidFileError

COMPONENT_FORMATS = {
    5120: ("b", 1),  # BYTE
    5121: ("B", 1),  # UNSIGNED_BYTE
    5122: ("h", 2),  # SHORT
    5123: ("H", 2),  # UNSIGNED_SHORT
    5125: ("I", 4),  # UNSIGNED_INT
    5126: ("f", 4),  # FLOAT
}

TYPE_SHAPES = {  # type -> (columns, rows)
    "SCALAR": (1, 1),
    "VEC2": (1, 2),
    "VEC3": (1, 3),
    "VEC4": (1, 4),
    "MAT2": (2, 2),
    "MAT3": (3, 3),
    "MAT4": (4, 4),
}


def _normalizer(ctype):
    if ctype == 5120:
        return lambda v: max(v / 127.0, -1.0)
    if ctype == 5121:
        return lambda v: v / 255.0
    if ctype == 5122:
        return lambda v: max(v / 32767.0, -1.0)
    if ctype == 5123:
        return lambda v: v / 65535.0
    if ctype == 5125:
        return lambda v: v / 4294967295.0
    return None


def _align4(n):
    return (n + 3) & ~3


class AccessorReader(object):
    def __init__(self, container):
        self.c = container
        self.accessors = container.json.get("accessors", [])
        self._cache = {}

    def info(self, index):
        if index is None or index < 0 or index >= len(self.accessors):
            raise InvalidFileError("accessor %r does not exist" % (index,))
        return self.accessors[index]

    def num_components(self, index):
        cols, rows = TYPE_SHAPES[self.info(index)["type"]]
        return cols * rows

    def count(self, index):
        return int(self.info(index)["count"])

    def read(self, index, normalize=True):
        """Flat list of values for accessor `index` (cached, do not mutate)."""
        key = (index, bool(normalize))
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        acc = self.info(index)
        ctype = acc["componentType"]
        if ctype not in COMPONENT_FORMATS:
            raise InvalidFileError("accessor %d has invalid componentType %r" % (index, ctype))
        if acc["type"] not in TYPE_SHAPES:
            raise InvalidFileError("accessor %d has invalid type %r" % (index, acc["type"]))
        count = int(acc["count"])
        cols, rows = TYPE_SHAPES[acc["type"]]
        ncomp = cols * rows

        if "bufferView" in acc and acc["bufferView"] is not None:
            mv, stride = self.c.buffer_view(acc["bufferView"])
            values = self._decode(mv, int(acc.get("byteOffset", 0)), count, ctype, cols, rows, stride, index)
        else:
            values = [0] * (count * ncomp)

        sparse = acc.get("sparse")
        if sparse:
            values = list(values)
            n = int(sparse["count"])
            ii = sparse["indices"]
            ifmt, _ = COMPONENT_FORMATS[ii["componentType"]]
            imv, _ = self.c.buffer_view(ii["bufferView"])
            ioff = int(ii.get("byteOffset", 0))
            if ioff + n * struct.calcsize("<" + ifmt) > len(imv):
                raise InvalidFileError("sparse indices of accessor %d overflow" % index)
            indices = struct.unpack_from("<%d%s" % (n, ifmt), imv, ioff)
            vv = sparse["values"]
            vmv, _ = self.c.buffer_view(vv["bufferView"])
            svals = self._decode(vmv, int(vv.get("byteOffset", 0)), n, ctype, cols, rows, None, index)
            for k, i in enumerate(indices):
                if i >= count:
                    raise InvalidFileError("sparse index %d out of range in accessor %d" % (i, index))
                values[i * ncomp:(i + 1) * ncomp] = svals[k * ncomp:(k + 1) * ncomp]

        if normalize and acc.get("normalized") and ctype != 5126:
            norm = _normalizer(ctype)
            values = [norm(v) for v in values]
        elif not isinstance(values, list):
            values = list(values)
        self._cache[key] = values
        return values

    def read_grouped(self, index, normalize=True):
        """List of tuples, one per element."""
        flat = self.read(index, normalize)
        n = self.num_components(index)
        if n == 1:
            return list(flat)
        return [tuple(flat[i:i + n]) for i in range(0, len(flat), n)]

    @staticmethod
    def _decode(mv, offset, count, ctype, cols, rows, stride, index):
        fmt, csize = COMPONENT_FORMATS[ctype]
        ncomp = cols * rows
        if count == 0:
            return []
        col_bytes = rows * csize
        col_pad = cols > 1 and (col_bytes % 4) != 0
        col_stride = _align4(col_bytes) if col_pad else col_bytes
        elem_size = col_stride * cols
        if not stride:
            stride = elem_size
        end = offset + stride * (count - 1) + elem_size
        if end > len(mv):
            raise InvalidFileError("accessor %d reads past the end of its bufferView (%d > %d)"
                                   % (index, end, len(mv)))
        if not col_pad and stride == elem_size:
            return struct.unpack_from("<%d%s" % (count * ncomp, fmt), mv, offset)
        # Strided / padded: gather the tightly-packed bytes first, then unpack once.
        if col_pad:
            pieces = []
            for i in range(count):
                base = offset + i * stride
                for c in range(cols):
                    s = base + c * col_stride
                    pieces.append(mv[s:s + col_bytes])
        else:
            pieces = [mv[offset + i * stride: offset + i * stride + elem_size] for i in range(count)]
        packed = b"".join(pieces)
        return struct.unpack("<%d%s" % (count * ncomp, fmt), packed)
