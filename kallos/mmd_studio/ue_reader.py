"""UEFORMAT model reader. Independent of Maya, including inspection on a worker."""
import ctypes
import gzip
import io
import struct
from pathlib import Path
from types import SimpleNamespace
import os
from ctypes.util import find_library


class Reader:
    def __init__(self, data):
        self.data = memoryview(data)
        self.pos = 0

    def take(self, n):
        if n < 0 or self.pos + n > len(self.data):
            raise ValueError('Invalid UEFormat block size at byte %d' % self.pos)
        self.pos += n
        return self.data[self.pos-n:self.pos]

    def count(self):
        n = struct.unpack('<i', self.take(4))[0]
        if n < 0:
            raise ValueError('Negative array length')
        return n

    def string(self):
        n = struct.unpack('<i', self.take(4))[0]
        return (bytes(self.take(n)).decode('utf8') if n >= 0 else
                bytes(self.take(-2*n)).decode('utf-16-le')).rstrip('\0')

    def records(self, count, layout):
        record = struct.Struct('<' + layout)
        return list(record.iter_unpack(self.take(record.size * count)))

    def array(self, n, dtype='<f4', width=1):
        kind = {'<f4':'f', '<i4':'i', 'u1':'B'}[dtype]
        if width == 1:
            return struct.unpack('<%d%s' % (n, kind), self.take(n * struct.calcsize('<'+kind)))
        return self.records(n, str(width)+kind)

    def sections(self, version):
        left = self.count() if version >= 10 else None
        while left if left is not None else self.pos < len(self.data):
            key = self.string()
            count = None if left is not None else self.count()
            sub = Reader(self.take(self.count()))
            if left is not None:
                left -= 1
                if key in ('LODS','COLLISION','BONES','SOCKETS','VIRTUALBONES','VERTICES',
                           'INDICES','NORMALS','TEXCOORDS','VERTEXCOLORS','MATERIALS','WEIGHTS','MORPHTARGETS'):
                    count = sub.count()
            yield key, count, sub


def decompress(r):
    method, size, packed = r.string(), r.count(), bytes(r.take(r.count()))
    if size > 1024**3:
        raise ValueError('UEModel exceeds 1 GiB decompression limit')
    if method == 'GZIP':
        with gzip.GzipFile(fileobj=io.BytesIO(packed)) as f:
            data = f.read(size+1)
    elif method == 'ZSTD':
        library = str(Path(__file__).with_name('libzstd.dll')) if os.name == 'nt' else find_library('zstd')
        if not library:
            raise RuntimeError('ZSTD-compressed UEModel requires libzstd on this platform')
        lib = ctypes.CDLL(library)
        fn = lib.ZSTD_decompress
        fn.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t]
        fn.restype = ctypes.c_size_t
        data = ctypes.create_string_buffer(size)
        if fn(data, size, packed, len(packed)) != size:
            raise ValueError('Invalid ZSTD data')
        data = data.raw
    else:
        raise ValueError('Unknown UE compression '+method)
    if len(data) != size:
        raise ValueError('Incorrect UE data length')
    return Reader(data)


def read(path):
    r = Reader(Path(path).read_bytes())
    if r.take(8) != b'UEFORMAT' or r.string() != 'UEMODEL':
        raise ValueError('Expected a UEFORMAT UEMODEL file')
    v = r.take(1)[0]
    if v > 10:
        raise ValueError('Unsupported UEFormat version %d' % v)
    model = SimpleNamespace(path=Path(path), version=v, name=r.string(), bones=[], sockets=[],
                            virtual=[], lods=[], collisions=[], source=r.string() if v>=10 else '')
    if r.take(1)[0]:
        r = decompress(r)

    def sections(stream, lod=None):
        for key,n,b in stream.sections(v):
            if key == 'LODS':
                for i in range(n):
                    name = b.string()
                    add_lod(name, b if v>=10 else Reader(b.take(b.count())))
            elif key == 'SKELETON':
                sections(b)
            elif key == 'BONES':
                for i in range(n):
                    name, parent = b.string(), struct.unpack('<i', b.take(4))[0]
                    if parent < -1 or parent >= i:
                        raise ValueError('Invalid parent for '+name)
                    model.bones.append((name,parent,b.array(3),b.array(4),b.array(3) if v>=10 else (1.,1.,1.)))
            elif key == 'SOCKETS':
                model.sockets.extend((b.string(),b.string(),b.array(3),b.array(4),b.array(3)) for _ in range(n))
            elif key == 'VIRTUALBONES':
                model.virtual.extend((b.string(),b.string(),b.string()) for _ in range(n))
            elif key == 'COLLISION':
                for _ in range(n):
                    model.collisions.append((b.string(),b.array(b.count(),width=3),b.array(b.count(),'<i4')))
            elif key == 'VERTICES':
                lod.points = b.array(n,width=3)
            elif key == 'INDICES':
                lod.indices = b.array(n,'<i4')
            elif key == 'NORMALS':
                lod.normals = [row[-3:] for row in b.array(n,width=4 if v else 3)]
            elif key == 'TEXCOORDS':
                for i in range(n):
                    lod.uvs.append((b.string() if v>=10 else 'UV%d'%i,b.array(b.count(),width=2)))
            elif key == 'VERTEXCOLORS':
                if v<2:
                    lod.colors.append(('COL0',b.array(n,'u1',4)))
                else:
                    lod.colors.extend((b.string(),b.array(b.count(),'u1',4)) for _ in range(n))
            elif key == 'MATERIALS':
                lod.materials.extend((b.string(),b.string() if v>=6 else '',b.count(),b.count()) for _ in range(n))
            elif key == 'WEIGHTS':
                lod.weights = b.records(n,'Hif')
            elif key == 'MORPHTARGETS':
                for _ in range(n):
                    lod.morphs.append((b.string(),b.records(b.count(),'6fI')))
    def add_lod(name,stream):
        lod = SimpleNamespace(name=name,points=[],indices=[],normals=[],colors=[],uvs=[],materials=[],weights=[],morphs=[])
        sections(stream,lod)
        if len(lod.indices)%3 or (len(lod.indices) and (min(lod.indices)<0 or max(lod.indices)>=len(lod.points))):
            raise ValueError('Invalid triangle indices in '+name)
        model.lods.append(lod)

    if v<4:
        add_lod('LOD0',r)
    else:
        sections(r)
    if not model.lods and not model.bones:
        raise ValueError('No model or skeleton data')
    return model
