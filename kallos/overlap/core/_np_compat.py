# -*- coding: utf-8 -*-
"""NumPy compatibility wrapper for ApexOverlap (Maya 2022-2027).

Uses the native `numpy` package whenever installed (Maya 2025-2027 and any Maya
2022-2024 installation that includes numpy). When `numpy` is absent (for example,
a stock Maya 2022 install), transparently provides a verified pure-Python array
backend covering every operation used by `kallos.overlap.core`.
"""

from __future__ import annotations

import math
from typing import Any, Iterable, List, Optional, Sequence, Tuple, Union

try:
    import numpy as np  # type: ignore

    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

    def _prod(shape: Tuple[int, ...]) -> int:
        out = 1
        for dim in shape:
            out *= dim
        return out

    def _strides(shape: Tuple[int, ...]) -> Tuple[int, ...]:
        if not shape:
            return ()
        st = [1] * len(shape)
        for i in range(len(shape) - 2, -1, -1):
            st[i] = st[i + 1] * shape[i + 1]
        return tuple(st)

    def _unravel(flat_idx: int, shape: Tuple[int, ...]) -> Tuple[int, ...]:
        if not shape:
            return ()
        coords = [0] * len(shape)
        rem = flat_idx
        for i in range(len(shape) - 1, -1, -1):
            dim = shape[i]
            coords[i] = rem % dim
            rem //= dim
        return tuple(coords)

    def _ravel(coords: Sequence[int], strides: Tuple[int, ...]) -> int:
        idx = 0
        for c, s in zip(coords, strides):
            idx += c * s
        return idx

    def _broadcast_shapes(s1: Tuple[int, ...], s2: Tuple[int, ...]) -> Tuple[int, ...]:
        ndim = max(len(s1), len(s2))
        p1 = (1,) * (ndim - len(s1)) + s1
        p2 = (1,) * (ndim - len(s2)) + s2
        out = []
        for a, b in zip(p1, p2):
            if a == b:
                out.append(a)
            elif a == 1:
                out.append(b)
            elif b == 1:
                out.append(a)
            else:
                raise ValueError(f"Operands could not be broadcast together with shapes {s1} {s2}")
        return tuple(out)

    def _infer_nested(obj: Any) -> Tuple[Tuple[int, ...], List[Any]]:
        if isinstance(obj, _MiniArray):
            return obj._shape, list(obj._data)
        if isinstance(obj, (list, tuple)):
            if not obj:
                return (0,), []
            first_shape, first_flat = _infer_nested(obj[0])
            flat = list(first_flat)
            for item in obj[1:]:
                sub_shape, sub_flat = _infer_nested(item)
                if sub_shape != first_shape:
                    raise ValueError(f"Inhomogeneous array shape: {first_shape} vs {sub_shape}")
                flat.extend(sub_flat)
            return (len(obj),) + first_shape, flat
        return (), [obj]

    def _cast_value(val: Any, dtype: Any) -> Any:
        if dtype is bool:
            return bool(val)
        if dtype is int:
            return int(val)
        return float(val)

    def _infer_dtype(flat: List[Any], dtype: Any = None) -> Any:
        if dtype is not None:
            return dtype
        if not flat:
            return float
        if all(isinstance(v, bool) for v in flat):
            return bool
        if all(isinstance(v, int) and not isinstance(v, bool) for v in flat):
            return int
        return float

    def _result_dtype(d1: Any, d2: Any) -> Any:
        if d1 is float or d2 is float:
            return float
        if d1 is int or d2 is int:
            return int
        return bool

    def _ensure_array(obj: Any, dtype: Any = None) -> "_MiniArray":
        if isinstance(obj, _MiniArray):
            if dtype is None or obj._dtype is dtype:
                return obj
            return _MiniArray([_cast_value(v, dtype) for v in obj._data], obj._shape, dtype)
        shape, flat = _infer_nested(obj)
        dt = _infer_dtype(flat, dtype)
        return _MiniArray([_cast_value(v, dt) for v in flat], shape, dt)

    def _is_int_seq(obj: Any) -> bool:
        if isinstance(obj, _MiniArray):
            return obj.ndim == 1 and obj._dtype is int
        if isinstance(obj, list):
            return all(isinstance(v, int) and not isinstance(v, bool) for v in obj)
        return False

    class _MiniArray:
        """Pure-Python N-dimensional array supporting NumPy semantics used by ApexOverlap."""

        __slots__ = ("_data", "_shape", "_dtype")

        def __init__(self, data: List[Any], shape: Tuple[int, ...], dtype: Any = float) -> None:
            self._data = data
            self._shape = tuple(int(d) for d in shape)
            self._dtype = dtype

        @property
        def shape(self) -> Tuple[int, ...]:
            return self._shape

        @property
        def ndim(self) -> int:
            return len(self._shape)

        @property
        def size(self) -> int:
            return len(self._data)

        @property
        def dtype(self) -> Any:
            return self._dtype

        @property
        def T(self) -> "_MiniArray":
            if self.ndim <= 1:
                return self.copy()
            new_shape = tuple(reversed(self._shape))
            old_st = _strides(self._shape)
            out_len = _prod(new_shape)
            out = [None] * out_len
            for flat_i in range(out_len):
                coords = _unravel(flat_i, new_shape)
                orig_coords = tuple(reversed(coords))
                out[flat_i] = self._data[_ravel(orig_coords, old_st)]
            return _MiniArray(out, new_shape, self._dtype)

        def copy(self) -> "_MiniArray":
            return _MiniArray(list(self._data), self._shape, self._dtype)

        def reshape(self, *shape: Any) -> "_MiniArray":
            if len(shape) == 1 and isinstance(shape[0], (tuple, list)):
                dims = list(shape[0])
            else:
                dims = list(shape)
            neg = [i for i, d in enumerate(dims) if d == -1]
            if len(neg) > 1:
                raise ValueError("Can only specify one unknown dimension")
            if neg:
                known = _prod(tuple(d for d in dims if d != -1))
                dims[neg[0]] = self.size // max(1, known)
            new_shape = tuple(int(d) for d in dims)
            if _prod(new_shape) != self.size:
                raise ValueError(f"Cannot reshape array of size {self.size} into shape {new_shape}")
            return _MiniArray(list(self._data), new_shape, self._dtype)

        def tolist(self) -> Any:
            if not self._shape:
                return self._data[0]
            def _build(offset: int, depth: int) -> Tuple[List[Any], int]:
                dim = self._shape[depth]
                if depth == len(self._shape) - 1:
                    return list(self._data[offset : offset + dim]), offset + dim
                res = []
                cur = offset
                for _ in range(dim):
                    sub, cur = _build(cur, depth + 1)
                    res.append(sub)
                return res, cur
            nested, _ = _build(0, 0)
            return nested

        def __len__(self) -> int:
            if not self._shape:
                raise TypeError("len() of unsized object")
            return self._shape[0]

        def __iter__(self):
            for i in range(len(self)):
                yield self[i]

        def __float__(self) -> float:
            if self.size != 1:
                raise TypeError("Only size-1 arrays can be converted to Python scalars")
            return float(self._data[0])

        def __int__(self) -> int:
            if self.size != 1:
                raise TypeError("Only size-1 arrays can be converted to Python scalars")
            return int(self._data[0])

        def __bool__(self) -> bool:
            if self.size == 1:
                return bool(self._data[0])
            raise ValueError("The truth value of an array with more than one element is ambiguous")

        def __repr__(self) -> str:
            return f"MiniArray({self.tolist()!r})"

        # ---- Indexing & Slicing ----

        def _normalize_key(self, key: Any) -> Tuple[Any, ...]:
            if isinstance(key, tuple):
                return key
            return (key,)

        def _expand_index_spec(
            self, key_tuple: Tuple[Any, ...]
        ) -> Tuple[Tuple[int, ...], List[List[int]], List[bool]]:
            """Return `(result_shape, per_orig_axis_indices, is_scalar_axis)` for slice/int/newaxis indexing."""
            orig_axis = 0
            axis_indices: List[List[int]] = []
            result_dims: List[int] = []
            for k in key_tuple:
                if k is None:
                    result_dims.append(1)
                    continue
                if orig_axis >= self.ndim:
                    raise IndexError("Too many indices for array")
                dim = self._shape[orig_axis]
                if isinstance(k, int) and not isinstance(k, bool):
                    idx = k + dim if k < 0 else k
                    if idx < 0 or idx >= dim:
                        raise IndexError(f"Index {k} out of bounds for axis {orig_axis} with size {dim}")
                    axis_indices.append([idx])
                elif isinstance(k, slice):
                    idxs = list(range(*k.indices(dim)))
                    axis_indices.append(idxs)
                    result_dims.append(len(idxs))
                else:
                    raise IndexError(f"Unsupported index type: {type(k)}")
                orig_axis += 1

            while orig_axis < self.ndim:
                dim = self._shape[orig_axis]
                axis_indices.append(list(range(dim)))
                result_dims.append(dim)
                orig_axis += 1

            return tuple(result_dims), axis_indices, []

        def _iter_coords(self, axis_indices: List[List[int]]) -> Iterable[Tuple[int, ...]]:
            if not axis_indices:
                yield ()
                return
            total = 1
            for idxs in axis_indices:
                total *= len(idxs)
            if total == 0:
                return
            lens = [len(idxs) for idxs in axis_indices]
            for flat_i in range(total):
                pos = _unravel(flat_i, tuple(lens))
                yield tuple(axis_indices[a][pos[a]] for a in range(len(axis_indices)))

        def __getitem__(self, key: Any) -> Any:
            # Fast path: single integer index on 1D array
            if isinstance(key, int) and not isinstance(key, bool):
                dim = self._shape[0]
                idx = key + dim if key < 0 else key
                if idx < 0 or idx >= dim:
                    raise IndexError(f"Index {key} out of bounds for size {dim}")
                if self.ndim == 1:
                    return self._data[idx]
                stride0 = _prod(self._shape[1:])
                start = idx * stride0
                return _MiniArray(self._data[start : start + stride0], self._shape[1:], self._dtype)

            # Boolean mask indexing (e.g. frames[frames < now])
            if isinstance(key, _MiniArray) and key._dtype is bool:
                if key._shape != self._shape:
                    raise IndexError(f"Boolean index shape {key._shape} does not match {self._shape}")
                picked = [v for v, m in zip(self._data, key._data) if m]
                return _MiniArray(picked, (len(picked),), self._dtype)

            # Fancy 1D integer indexing along axis 0 (e.g. arr[idx_arr], positions[seeds])
            if _is_int_seq(key):
                seq = key._data if isinstance(key, _MiniArray) else key
                dim0 = self._shape[0]
                stride0 = _prod(self._shape[1:]) if self.ndim > 1 else 1
                out: List[Any] = []
                for raw_i in seq:
                    idx = raw_i + dim0 if raw_i < 0 else raw_i
                    if idx < 0 or idx >= dim0:
                        raise IndexError(f"Index {raw_i} out of bounds for axis 0 with size {dim0}")
                    if stride0 == 1 and self.ndim == 1:
                        out.append(self._data[idx])
                    else:
                        start = idx * stride0
                        out.extend(self._data[start : start + stride0])
                return _MiniArray(out, (len(seq),) + self._shape[1:], self._dtype)

            # Fast path: 2-int or 3-int indexing on 2D/3D arrays
            if isinstance(key, tuple) and len(key) == self.ndim and all(
                isinstance(k, int) and not isinstance(k, bool) for k in key
            ):
                st = _strides(self._shape)
                flat = 0
                for a, k in enumerate(key):
                    dim = self._shape[a]
                    idx = k + dim if k < 0 else k
                    if idx < 0 or idx >= dim:
                        raise IndexError(f"Index {k} out of bounds for axis {a} with size {dim}")
                    flat += idx * st[a]
                return self._data[flat]

            key_tuple = self._normalize_key(key)
            res_shape, axis_indices, _ = self._expand_index_spec(key_tuple)
            st = _strides(self._shape)
            out_data = [self._data[_ravel(c, st)] for c in self._iter_coords(axis_indices)]
            if not res_shape:
                return out_data[0]
            return _MiniArray(out_data, res_shape, self._dtype)

        def __setitem__(self, key: Any, value: Any) -> None:
            # Fancy 1D integer indexing along axis 0 (e.g. weights[seeds] = 1.0)
            if _is_int_seq(key):
                seq = key._data if isinstance(key, _MiniArray) else key
                dim0 = self._shape[0]
                stride0 = _prod(self._shape[1:]) if self.ndim > 1 else 1
                val_arr = _ensure_array(value, dtype=self._dtype)
                target_shape = (len(seq),) + self._shape[1:]
                b_val = _broadcast_to(val_arr, target_shape)
                for row_k, raw_i in enumerate(seq):
                    idx = raw_i + dim0 if raw_i < 0 else raw_i
                    if idx < 0 or idx >= dim0:
                        raise IndexError(f"Index {raw_i} out of bounds for axis 0 with size {dim0}")
                    if self.ndim == 1:
                        self._data[idx] = _cast_value(b_val._data[row_k], self._dtype)
                    else:
                        dst0 = idx * stride0
                        src0 = row_k * stride0
                        for j in range(stride0):
                            self._data[dst0 + j] = _cast_value(b_val._data[src0 + j], self._dtype)
                return

            # Fast path: single integer on 1D
            if isinstance(key, int) and not isinstance(key, bool) and self.ndim == 1:
                dim = self._shape[0]
                idx = key + dim if key < 0 else key
                self._data[idx] = _cast_value(value, self._dtype)
                return

            key_tuple = self._normalize_key(key)
            res_shape, axis_indices, _ = self._expand_index_spec(key_tuple)
            st = _strides(self._shape)
            val_arr = _ensure_array(value, dtype=self._dtype)
            b_val = _broadcast_to(val_arr, res_shape)
            for out_i, coords in enumerate(self._iter_coords(axis_indices)):
                self._data[_ravel(coords, st)] = _cast_value(b_val._data[out_i], self._dtype)

        # ---- Elementwise Operations with Broadcasting ----

        def _binary(self, other: Any, fn: Any, force_dtype: Any = None, reverse: bool = False) -> "_MiniArray":
            o = _ensure_array(other)
            a, b = (o, self) if reverse else (self, o)
            out_shape = _broadcast_shapes(a._shape, b._shape)
            dt = force_dtype if force_dtype is not None else _result_dtype(a._dtype, b._dtype)
            if a._shape == b._shape:
                return _MiniArray([_cast_value(fn(x, y), dt) for x, y in zip(a._data, b._data)], out_shape, dt)
            if b.size == 1:
                s = b._data[0]
                return _MiniArray([_cast_value(fn(x, s), dt) for x in a._data], out_shape, dt)
            if a.size == 1:
                s = a._data[0]
                return _MiniArray([_cast_value(fn(s, y), dt) for y in b._data], out_shape, dt)
            ba = _broadcast_to(a, out_shape)
            bb = _broadcast_to(b, out_shape)
            return _MiniArray([_cast_value(fn(x, y), dt) for x, y in zip(ba._data, bb._data)], out_shape, dt)

        def __neg__(self) -> "_MiniArray":
            return _MiniArray([-v for v in self._data], self._shape, self._dtype)

        def __pos__(self) -> "_MiniArray":
            return self.copy()

        def __abs__(self) -> "_MiniArray":
            return _MiniArray([abs(v) for v in self._data], self._shape, self._dtype)

        def __add__(self, other: Any) -> "_MiniArray":
            return self._binary(other, lambda x, y: x + y)

        def __radd__(self, other: Any) -> "_MiniArray":
            return self._binary(other, lambda x, y: x + y, reverse=True)

        def __sub__(self, other: Any) -> "_MiniArray":
            return self._binary(other, lambda x, y: x - y)

        def __rsub__(self, other: Any) -> "_MiniArray":
            return self._binary(other, lambda x, y: x - y, reverse=True)

        def __mul__(self, other: Any) -> "_MiniArray":
            return self._binary(other, lambda x, y: x * y)

        def __rmul__(self, other: Any) -> "_MiniArray":
            return self._binary(other, lambda x, y: x * y, reverse=True)

        def __truediv__(self, other: Any) -> "_MiniArray":
            return self._binary(other, lambda x, y: x / y, force_dtype=float)

        def __rtruediv__(self, other: Any) -> "_MiniArray":
            return self._binary(other, lambda x, y: x / y, force_dtype=float, reverse=True)

        def __pow__(self, other: Any) -> "_MiniArray":
            return self._binary(other, lambda x, y: x ** y, force_dtype=float)

        def __rpow__(self, other: Any) -> "_MiniArray":
            return self._binary(other, lambda x, y: x ** y, force_dtype=float, reverse=True)

        def __iadd__(self, other: Any) -> "_MiniArray":
            res = self + other
            self._data = [_cast_value(v, self._dtype) for v in res._data]
            return self

        def __isub__(self, other: Any) -> "_MiniArray":
            res = self - other
            self._data = [_cast_value(v, self._dtype) for v in res._data]
            return self

        def __imul__(self, other: Any) -> "_MiniArray":
            res = self * other
            self._data = [_cast_value(v, self._dtype) for v in res._data]
            return self

        def __itruediv__(self, other: Any) -> "_MiniArray":
            res = self / other
            self._data = [_cast_value(v, self._dtype) for v in res._data]
            return self

        def __lt__(self, other: Any) -> "_MiniArray":
            return self._binary(other, lambda x, y: x < y, force_dtype=bool)

        def __le__(self, other: Any) -> "_MiniArray":
            return self._binary(other, lambda x, y: x <= y, force_dtype=bool)

        def __gt__(self, other: Any) -> "_MiniArray":
            return self._binary(other, lambda x, y: x > y, force_dtype=bool)

        def __ge__(self, other: Any) -> "_MiniArray":
            return self._binary(other, lambda x, y: x >= y, force_dtype=bool)

        def __matmul__(self, other: Any) -> Any:
            b = _ensure_array(other, dtype=float)
            a = _ensure_array(self, dtype=float)
            if a.ndim == 1 and b.ndim == 1:
                return sum(x * y for x, y in zip(a._data, b._data))
            if a.ndim == 1 and b.ndim == 2:
                k, n = b._shape
                if a._shape[0] != k:
                    raise ValueError(f"matmul shape mismatch: {a._shape} @ {b._shape}")
                out = [0.0] * n
                for j in range(n):
                    s = 0.0
                    for p in range(k):
                        s += a._data[p] * b._data[p * n + j]
                    out[j] = s
                return _MiniArray(out, (n,), float)
            if a.ndim == 2 and b.ndim == 1:
                m, k = a._shape
                if b._shape[0] != k:
                    raise ValueError(f"matmul shape mismatch: {a._shape} @ {b._shape}")
                out = [0.0] * m
                for i in range(m):
                    row0 = i * k
                    s = 0.0
                    for p in range(k):
                        s += a._data[row0 + p] * b._data[p]
                    out[i] = s
                return _MiniArray(out, (m,), float)
            if a.ndim == 2 and b.ndim == 2:
                m, k = a._shape
                k2, n = b._shape
                if k != k2:
                    raise ValueError(f"matmul shape mismatch: {a._shape} @ {b._shape}")
                out = [0.0] * (m * n)
                for i in range(m):
                    row0 = i * k
                    out0 = i * n
                    for j in range(n):
                        s = 0.0
                        for p in range(k):
                            s += a._data[row0 + p] * b._data[p * n + j]
                        out[out0 + j] = s
                return _MiniArray(out, (m, n), float)
            raise ValueError(f"Unsupported matmul shapes: {a._shape} @ {b._shape}")

    def _broadcast_to(arr: _MiniArray, target_shape: Tuple[int, ...]) -> _MiniArray:
        if arr._shape == target_shape:
            return arr
        if arr.size == 1:
            return _MiniArray([arr._data[0]] * _prod(target_shape), target_shape, arr._dtype)
        ndim_t = len(target_shape)
        pad_shape = (1,) * (ndim_t - arr.ndim) + arr._shape
        pad_strides = (0,) * (ndim_t - arr.ndim) + _strides(arr._shape)
        eff_strides = tuple(0 if d == 1 else s for d, s in zip(pad_shape, pad_strides))
        total = _prod(target_shape)
        out = [None] * total
        for flat_i in range(total):
            coords = _unravel(flat_i, target_shape)
            src_i = 0
            for c, s in zip(coords, eff_strides):
                src_i += c * s
            out[flat_i] = arr._data[src_i]
        return _MiniArray(out, target_shape, arr._dtype)

    def _reduce_axis(arr: _MiniArray, axis: Optional[int], fn: Any, init: Any = None) -> Any:
        if axis is None:
            if not arr._data:
                if init is not None:
                    return init
                raise ValueError("Reduction on empty array")
            val = fn(arr._data)
            return fn([val, init]) if init is not None else val
        ax = axis + arr.ndim if axis < 0 else axis
        if ax < 0 or ax >= arr.ndim:
            raise ValueError(f"axis {axis} is out of bounds for array of dimension {arr.ndim}")
        out_shape = arr._shape[:ax] + arr._shape[ax + 1 :]
        st = _strides(arr._shape)
        dim_ax = arr._shape[ax]
        total = _prod(out_shape) if out_shape else 1
        out = [0.0] * total
        for flat_i in range(total):
            base_coords = _unravel(flat_i, out_shape) if out_shape else ()
            vals = []
            for k in range(dim_ax):
                full_c = base_coords[:ax] + (k,) + base_coords[ax:]
                vals.append(arr._data[_ravel(full_c, st)])
            out[flat_i] = fn(vals)
        if not out_shape:
            return out[0]
        return _MiniArray(out, out_shape, float)

    class _MiniLinalg:
        @staticmethod
        def norm(v: Any, axis: Optional[int] = None) -> Any:
            arr = _ensure_array(v, dtype=float)
            if axis is None:
                return math.sqrt(sum(x * x for x in arr._data))
            return _reduce_axis(arr, axis, lambda vals: math.sqrt(sum(x * x for x in vals)))

        @staticmethod
        def det(m: Any) -> float:
            arr = _ensure_array(m, dtype=float)
            if arr._shape == (3, 3):
                d = arr._data
                return (
                    d[0] * (d[4] * d[8] - d[5] * d[7])
                    - d[1] * (d[3] * d[8] - d[5] * d[6])
                    + d[2] * (d[3] * d[7] - d[4] * d[6])
                )
            if arr._shape == (2, 2):
                d = arr._data
                return d[0] * d[3] - d[1] * d[2]
            if arr._shape == (1, 1):
                return float(arr._data[0])
            # General Gaussian elimination fallback for 4x4+
            n = arr._shape[0]
            mat = [[arr._data[i * n + j] for j in range(n)] for i in range(n)]
            det_val = 1.0
            for i in range(n):
                piv = max(range(i, n), key=lambda r: abs(mat[r][i]))
                if abs(mat[piv][i]) < 1e-15:
                    return 0.0
                if piv != i:
                    mat[i], mat[piv] = mat[piv], mat[i]
                    det_val = -det_val
                det_val *= mat[i][i]
                for r in range(i + 1, n):
                    fac = mat[r][i] / mat[i][i]
                    for c in range(i + 1, n):
                        mat[r][c] -= fac * mat[i][c]
            return det_val

    class _MiniNumPy:
        ndarray = _MiniArray
        float64 = float
        int64 = int
        newaxis = None
        pi = math.pi
        linalg = _MiniLinalg()

        @staticmethod
        def array(obj: Any, dtype: Any = None) -> _MiniArray:
            a = _ensure_array(obj, dtype=dtype)
            return a.copy()

        @staticmethod
        def asarray(obj: Any, dtype: Any = None) -> _MiniArray:
            return _ensure_array(obj, dtype=dtype)

        @staticmethod
        def zeros(shape: Union[int, Sequence[int]], dtype: Any = float) -> _MiniArray:
            sh = (int(shape),) if isinstance(shape, int) else tuple(int(d) for d in shape)
            z = _cast_value(0, dtype)
            return _MiniArray([z] * _prod(sh), sh, dtype)

        @staticmethod
        def zeros_like(arr: Any, dtype: Any = None) -> _MiniArray:
            a = _ensure_array(arr)
            dt = a._dtype if dtype is None else dtype
            return _MiniNumPy.zeros(a._shape, dtype=dt)

        @staticmethod
        def ones(shape: Union[int, Sequence[int]], dtype: Any = float) -> _MiniArray:
            sh = (int(shape),) if isinstance(shape, int) else tuple(int(d) for d in shape)
            o = _cast_value(1, dtype)
            return _MiniArray([o] * _prod(sh), sh, dtype)

        @staticmethod
        def full(shape: Union[int, Sequence[int]], fill_value: Any, dtype: Any = None) -> _MiniArray:
            sh = (int(shape),) if isinstance(shape, int) else tuple(int(d) for d in shape)
            dt = _infer_dtype([fill_value], dtype)
            v = _cast_value(fill_value, dt)
            return _MiniArray([v] * _prod(sh), sh, dt)

        @staticmethod
        def eye(n: int, dtype: Any = float) -> _MiniArray:
            z = _cast_value(0, dtype)
            o = _cast_value(1, dtype)
            data = [z] * (n * n)
            for i in range(n):
                data[i * n + i] = o
            return _MiniArray(data, (n, n), dtype)

        @staticmethod
        def arange(start: Any, stop: Any = None, step: Any = 1, dtype: Any = None) -> _MiniArray:
            if stop is None:
                start, stop = 0, start
            vals: List[Any] = []
            cur = start
            if step > 0:
                while cur < stop:
                    vals.append(cur)
                    cur += step
            elif step < 0:
                while cur > stop:
                    vals.append(cur)
                    cur += step
            dt = _infer_dtype(vals, dtype)
            return _MiniArray([_cast_value(v, dt) for v in vals], (len(vals),), dt)

        @staticmethod
        def tile(arr: Any, reps: Union[int, Sequence[int]]) -> _MiniArray:
            a = _ensure_array(arr)
            rep_t = (int(reps),) if isinstance(reps, int) else tuple(int(r) for r in reps)
            ndim = max(a.ndim, len(rep_t))
            pad_a = (1,) * (ndim - a.ndim) + a._shape
            pad_r = (1,) * (ndim - len(rep_t)) + rep_t
            out_shape = tuple(da * dr for da, dr in zip(pad_a, pad_r))
            a_st = _strides(pad_a)
            total = _prod(out_shape)
            out = [None] * total
            for flat_i in range(total):
                coords = _unravel(flat_i, out_shape)
                src_c = tuple(c % d for c, d in zip(coords, pad_a))
                out[flat_i] = a._data[_ravel(src_c, a_st)]
            return _MiniArray(out, out_shape, a._dtype)

        @staticmethod
        def stack(arrays: Sequence[Any], axis: int = 0) -> _MiniArray:
            arrs = [_ensure_array(a) for a in arrays]
            base_shape = arrs[0]._shape
            dt = arrs[0]._dtype
            for a in arrs[1:]:
                dt = _result_dtype(dt, a._dtype)
            ax = axis + (len(base_shape) + 1) if axis < 0 else axis
            out_shape = base_shape[:ax] + (len(arrs),) + base_shape[ax:]
            base_st = _strides(base_shape)
            total = _prod(out_shape)
            out = [None] * total
            for flat_i in range(total):
                coords = _unravel(flat_i, out_shape)
                src_idx = coords[ax]
                inner_c = coords[:ax] + coords[ax + 1 :]
                out[flat_i] = _cast_value(arrs[src_idx]._data[_ravel(inner_c, base_st)], dt)
            return _MiniArray(out, out_shape, dt)

        @staticmethod
        def vstack(arrays: Sequence[Any]) -> _MiniArray:
            arrs = [_ensure_array(a) for a in arrays]
            rows: List[Any] = []
            dt = arrs[0]._dtype
            cols = None
            total_rows = 0
            for a in arrs:
                dt = _result_dtype(dt, a._dtype)
                if a.ndim == 1:
                    r_count, c_count = 1, a._shape[0]
                elif a.ndim == 2:
                    r_count, c_count = a._shape
                else:
                    raise ValueError(f"vstack expects 1D/2D arrays, got {a._shape}")
                if cols is None:
                    cols = c_count
                elif cols != c_count:
                    raise ValueError(f"vstack column mismatch: {cols} vs {c_count}")
                total_rows += r_count
                rows.extend(a._data)
            return _MiniArray([_cast_value(v, dt) for v in rows], (total_rows, cols or 0), dt)

        @staticmethod
        def column_stack(arrays: Sequence[Any]) -> _MiniArray:
            return _MiniNumPy.stack(arrays, axis=1)

        @staticmethod
        def dot(a: Any, b: Any) -> float:
            aa = _ensure_array(a, dtype=float)
            bb = _ensure_array(b, dtype=float)
            return float(sum(x * y for x, y in zip(aa._data, bb._data)))

        @staticmethod
        def cross(a: Any, b: Any) -> _MiniArray:
            aa = _ensure_array(a, dtype=float)._data
            bb = _ensure_array(b, dtype=float)._data
            return _MiniArray(
                [
                    aa[1] * bb[2] - aa[2] * bb[1],
                    aa[2] * bb[0] - aa[0] * bb[2],
                    aa[0] * bb[1] - aa[1] * bb[0],
                ],
                (3,),
                float,
            )

        @staticmethod
        def abs(a: Any) -> Any:
            if isinstance(a, (int, float)):
                return abs(a)
            arr = _ensure_array(a)
            return _MiniArray([abs(v) for v in arr._data], arr._shape, arr._dtype)

        @staticmethod
        def cos(a: Any) -> Any:
            if isinstance(a, (int, float)):
                return math.cos(a)
            arr = _ensure_array(a, dtype=float)
            return _MiniArray([math.cos(v) for v in arr._data], arr._shape, float)

        @staticmethod
        def round(a: Any) -> Any:
            if isinstance(a, (int, float)):
                return float(round(a))
            arr = _ensure_array(a, dtype=float)
            return _MiniArray([float(round(v)) for v in arr._data], arr._shape, float)

        @staticmethod
        def degrees(a: Any) -> Any:
            if isinstance(a, (int, float)):
                return math.degrees(a)
            arr = _ensure_array(a, dtype=float)
            return _MiniArray([math.degrees(v) for v in arr._data], arr._shape, float)

        @staticmethod
        def mod(a: Any, b: Any) -> _MiniArray:
            return _ensure_array(a, dtype=float)._binary(b, lambda x, y: x % y, force_dtype=float)

        @staticmethod
        def clip(a: Any, a_min: Any, a_max: Any) -> _MiniArray:
            arr = _ensure_array(a, dtype=float)
            lo = float(a_min)
            hi = float(a_max)
            return _MiniArray([lo if v < lo else (hi if v > hi else v) for v in arr._data], arr._shape, float)

        @staticmethod
        def minimum(a: Any, b: Any) -> _MiniArray:
            return _ensure_array(a, dtype=float)._binary(b, lambda x, y: x if x < y else y, force_dtype=float)

        @staticmethod
        def sum(a: Any, axis: Optional[int] = None) -> Any:
            return _reduce_axis(_ensure_array(a, dtype=float), axis, sum)

        @staticmethod
        def mean(a: Any, axis: Optional[int] = None) -> Any:
            return _reduce_axis(_ensure_array(a, dtype=float), axis, lambda vals: sum(vals) / float(len(vals)))

        @staticmethod
        def min(a: Any, axis: Optional[int] = None) -> Any:
            return _reduce_axis(_ensure_array(a, dtype=float), axis, min)

        @staticmethod
        def max(a: Any, axis: Optional[int] = None, initial: Any = None) -> Any:
            return _reduce_axis(_ensure_array(a, dtype=float), axis, max, init=initial)

        @staticmethod
        def any(a: Any) -> bool:
            arr = _ensure_array(a)
            return any(bool(v) for v in arr._data)

        @staticmethod
        def argmax(a: Any) -> int:
            arr = _ensure_array(a, dtype=float)
            best_i = 0
            best_v = arr._data[0]
            for i, v in enumerate(arr._data[1:], 1):
                if v > best_v:
                    best_v = v
                    best_i = i
            return best_i

        @staticmethod
        def argmin(a: Any) -> int:
            arr = _ensure_array(a, dtype=float)
            best_i = 0
            best_v = arr._data[0]
            for i, v in enumerate(arr._data[1:], 1):
                if v < best_v:
                    best_v = v
                    best_i = i
            return best_i

        @staticmethod
        def nonzero(a: Any) -> Tuple[_MiniArray, ...]:
            arr = _ensure_array(a)
            if arr.ndim == 1:
                return (_MiniArray([i for i, v in enumerate(arr._data) if v], (sum(1 for v in arr._data if v),), int),)
            cols: List[List[int]] = [[] for _ in range(arr.ndim)]
            for flat_i, v in enumerate(arr._data):
                if v:
                    coords = _unravel(flat_i, arr._shape)
                    for d, c in enumerate(coords):
                        cols[d].append(c)
            return tuple(_MiniArray(col, (len(col),), int) for col in cols)

        @staticmethod
        def count_nonzero(a: Any) -> int:
            arr = _ensure_array(a)
            return sum(1 for v in arr._data if v)

        @staticmethod
        def where(cond: Any, x: Any, y: Any) -> _MiniArray:
            c = _ensure_array(cond, dtype=bool)
            xa = _ensure_array(x)
            ya = _ensure_array(y)
            shape = _broadcast_shapes(_broadcast_shapes(c._shape, xa._shape), ya._shape)
            bc = _broadcast_to(c, shape)
            bx = _broadcast_to(xa, shape)
            by = _broadcast_to(ya, shape)
            dt = _result_dtype(bx._dtype, by._dtype)
            return _MiniArray(
                [_cast_value(xv if cv else yv, dt) for cv, xv, yv in zip(bc._data, bx._data, by._data)],
                shape,
                dt,
            )

        @staticmethod
        def interp(x: Any, xp: Any, fp: Any) -> _MiniArray:
            xa = _ensure_array(x, dtype=float)
            xpa = _ensure_array(xp, dtype=float)._data
            fpa = _ensure_array(fp, dtype=float)._data
            n = len(xpa)
            out: List[float] = []
            for q in xa._data:
                if q <= xpa[0]:
                    out.append(fpa[0])
                elif q >= xpa[-1]:
                    out.append(fpa[-1])
                else:
                    lo, hi = 0, n - 1
                    while hi - lo > 1:
                        mid = (lo + hi) // 2
                        if xpa[mid] <= q:
                            lo = mid
                        else:
                            hi = mid
                    dx = xpa[hi] - xpa[lo]
                    t = (q - xpa[lo]) / dx if abs(dx) > 1e-15 else 0.0
                    out.append(fpa[lo] + t * (fpa[hi] - fpa[lo]))
            return _MiniArray(out, xa._shape, float)

    np = _MiniNumPy()  # type: ignore
