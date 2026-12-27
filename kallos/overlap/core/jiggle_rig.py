"""Clean-room Surface Jiggle / Fake Muscle Deformer & Auxiliary World-Space Overlap Controls.

Provides Maya 2025 native, zero-cycle, zero-double-transform rigging tools:
1. Surface Jiggle / Fake Muscle Controls:
   - Select any polygon vertices/edges/faces on a skinned or rigid animated mesh
   - Computes Surface (geodesic edge-path) or Volume (Euclidean) vertex falloff weights
     with Spline / Smooth / Linear / None curves (or honors Maya Soft Selection!)
   - Attaches a cycle-free Maya 2025 `uvPin` tapped strictly upstream of any jiggle clusters
   - Drives a `cluster(..., weightedNode=(ctrl, ctrl), bindState=True)` with `bindPreMatrix`
     bound to `base_grp.worldInverseMatrix[0]` -> 0.0 double-transform & 0 DG cycles
   - Supports World-Space Orientation (`pickMatrix`), live shape/size/rename, Weight Paint,
     1-click Laplacian Weight Smoothing, live Falloff Recalculation, and clean Delete.
2. Auxiliary World-Space Overlap Controls:
   - Spawns temporary Sphere/Cube/Diamond overlap controls over any existing rig control
   - Allows world-space jiggle/overlap simulation, then 1-click bake back to the original rig.
"""

from __future__ import annotations

import heapq
import json
import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from ._np_compat import HAS_NUMPY, np

from ..constants import (
    AUX_GROUP_NAME,
    ControlShape,
    FalloffCurve,
    FalloffMode,
    JIGGLE_GROUP_NAME,
)
from .math_utils import EPS
from ..i18n import msg


# ---------------------------------------------------------------------------
# Pure-Math Falloff Curves, Geodesic Surface Distance, Volume Distance & Smoothing
# ---------------------------------------------------------------------------

def evaluate_falloff_curve(norm_dist: float, curve: str) -> float:
    """Map normalized distance `d in [0, 1]` -> influence weight in `[0, 1]`."""
    d = float(norm_dist)
    if d <= 0.0:
        return 1.0
    if d >= 1.0:
        return 0.0

    c = curve.lower()
    if c == FalloffCurve.NONE.value:
        return 1.0
    if c == FalloffCurve.LINEAR.value:
        return 1.0 - d
    if c == FalloffCurve.SMOOTH.value:
        return 0.5 * (1.0 + math.cos(math.pi * d))
    # Default: SPLINE (smooth cubic Hermite S-curve with zero slope at both 0 and 1)
    u = 1.0 - d
    return u * u * (3.0 - 2.0 * u)


def compute_volume_falloff_weights(
    positions: np.ndarray,
    seed_indices: Sequence[int],
    radius: float,
    curve: str = FalloffCurve.SPLINE.value,
) -> np.ndarray:
    """3D Euclidean distance falloff from the nearest selected seed vertex."""
    n = int(positions.shape[0])
    weights = np.zeros(n, dtype=np.float64)
    seeds = [int(i) for i in seed_indices if 0 <= int(i) < n]
    if not seeds:
        return weights

    if radius <= EPS or curve.lower() == FalloffCurve.NONE.value:
        weights[seeds] = 1.0
        return weights

    if not HAS_NUMPY:
        inv_r = 1.0 / max(float(radius), EPS)
        r_sq = float(radius) * float(radius)
        pos_list = positions.tolist()
        seed_coords = [pos_list[s] for s in seeds]
        for idx, p in enumerate(pos_list):
            px, py, pz = p[0], p[1], p[2]
            best_sq = r_sq
            for sp in seed_coords:
                dx = px - sp[0]
                dy = py - sp[1]
                dz = pz - sp[2]
                d2 = dx * dx + dy * dy + dz * dz
                if d2 < best_sq:
                    best_sq = d2
            if best_sq < r_sq:
                weights[idx] = evaluate_falloff_curve(math.sqrt(best_sq) * inv_r, curve)
        weights[seeds] = 1.0
        return weights

    seed_pts = positions[seeds]  # (K, 3)
    # Compute minimum squared distance to any seed in memory-friendly chunks
    min_dists = np.full(n, float("inf"), dtype=np.float64)
    chunk = 64
    for s0 in range(0, len(seeds), chunk):
        sub = seed_pts[s0 : s0 + chunk]  # (C, 3)
        diff = positions[:, np.newaxis, :] - sub[np.newaxis, :, :]  # (N, C, 3)
        d = np.linalg.norm(diff, axis=2)
        min_dists = np.minimum(min_dists, np.min(d, axis=1))

    inv_r = 1.0 / max(float(radius), EPS)
    for idx in range(n):
        d = float(min_dists[idx])
        if d < radius:
            weights[idx] = evaluate_falloff_curve(d * inv_r, curve)
    weights[seeds] = 1.0
    return weights


def compute_surface_falloff_weights(
    positions: np.ndarray,
    adjacency: Dict[int, List[int]],
    seed_indices: Sequence[int],
    radius: float,
    curve: str = FalloffCurve.SPLINE.value,
) -> np.ndarray:
    """Multi-source Dijkstra geodesic distance falloff along mesh surface edges."""
    n = int(positions.shape[0])
    weights = np.zeros(n, dtype=np.float64)
    seeds = [int(i) for i in seed_indices if 0 <= int(i) < n]
    if not seeds:
        return weights

    if radius <= EPS or curve.lower() == FalloffCurve.NONE.value:
        weights[seeds] = 1.0
        return weights

    dist = np.full(n, float("inf"), dtype=np.float64)
    pq: List[Tuple[float, int]] = []
    for s in seeds:
        dist[s] = 0.0
        heapq.heappush(pq, (0.0, s))

    max_r = float(radius)
    while pq:
        d_cur, u = heapq.heappop(pq)
        if d_cur > dist[u] + 1e-9 or d_cur >= max_r:
            continue
        pu = positions[u]
        for v in adjacency.get(u, ()):
            edge_len = float(np.linalg.norm(positions[v] - pu))
            nd = d_cur + edge_len
            if nd < dist[v] and nd < max_r:
                dist[v] = nd
                heapq.heappush(pq, (nd, v))

    inv_r = 1.0 / max(max_r, EPS)
    for idx in range(n):
        if dist[idx] < max_r:
            weights[idx] = evaluate_falloff_curve(float(dist[idx]) * inv_r, curve)
    weights[seeds] = 1.0
    return weights


def laplacian_smooth_weights(
    weights: np.ndarray,
    adjacency: Dict[int, List[int]],
    iterations: int = 2,
    strength: float = 0.5,
) -> np.ndarray:
    """Iterative topology-aware Laplacian smoothing of per-vertex deformer weights."""
    out = np.asarray(weights, dtype=np.float64).copy()
    alpha = max(0.0, min(1.0, float(strength)))
    if alpha <= EPS or iterations <= 0:
        return out

    n = len(out)
    for _ in range(int(iterations)):
        nxt = out.copy()
        for i in range(n):
            nbrs = adjacency.get(i)
            if not nbrs:
                continue
            avg = float(np.mean(out[nbrs]))
            nxt[i] = max(0.0, min(1.0, out[i] * (1.0 - alpha) + avg * alpha))
        out = nxt
    return out


# ---------------------------------------------------------------------------
# Custom NURBS Controller Shape Builder (Sphere, Cube, Diamond, Circle, Cross)
# ---------------------------------------------------------------------------

def _shape_curve_points(shape: str, size: float) -> List[List[Tuple[float, float, float]]]:
    """Return one or more polyline curves forming a crisp Maya NURBS control shape."""
    s = max(0.05, float(size))
    sh = shape.lower()

    if sh == ControlShape.CUBE.value:
        return [
            [
                (-s, -s, -s), (s, -s, -s), (s, -s, s), (-s, -s, s), (-s, -s, -s),
                (-s, s, -s), (s, s, -s), (s, -s, -s), (s, s, -s),
                (s, s, s), (s, -s, s), (s, s, s),
                (-s, s, s), (-s, -s, s), (-s, s, s), (-s, s, -s),
            ]
        ]

    if sh == ControlShape.DIAMOND.value:
        return [
            [
                (0, s, 0), (s, 0, 0), (0, -s, 0), (-s, 0, 0), (0, s, 0),
                (0, 0, s), (0, -s, 0), (0, 0, -s), (0, s, 0),
            ],
            [(s, 0, 0), (0, 0, s), (-s, 0, 0), (0, 0, -s), (s, 0, 0)],
        ]

    if sh == ControlShape.CROSS.value:
        return [
            [(-s, 0, 0), (s, 0, 0)],
            [(0, -s, 0), (0, s, 0)],
            [(0, 0, -s), (0, 0, s)],
        ]

    if sh == ControlShape.CIRCLE.value:
        seg = 24
        pts = [(s * math.cos(2.0 * math.pi * i / seg), 0.0, s * math.sin(2.0 * math.pi * i / seg)) for i in range(seg + 1)]
        return [pts]

    # Default: SPHERE (3 orthogonal rings)
    seg = 24
    ring_xy = [(s * math.cos(2.0 * math.pi * i / seg), s * math.sin(2.0 * math.pi * i / seg), 0.0) for i in range(seg + 1)]
    ring_xz = [(s * math.cos(2.0 * math.pi * i / seg), 0.0, s * math.sin(2.0 * math.pi * i / seg)) for i in range(seg + 1)]
    ring_yz = [(0.0, s * math.cos(2.0 * math.pi * i / seg), s * math.sin(2.0 * math.pi * i / seg)) for i in range(seg + 1)]
    return [ring_xy, ring_xz, ring_yz]


def create_control_shape(
    name: str,
    shape: str = ControlShape.SPHERE.value,
    size: float = 1.5,
    color_idx: int = 17,
) -> str:
    """Create a Maya transform containing crisp NURBS curve shapes with viewport color override."""
    import maya.cmds as cmds

    polylines = _shape_curve_points(shape, size)
    ctrl = cmds.curve(name=name, degree=1, point=polylines[0])
    for extra in polylines[1:]:
        tmp = cmds.curve(degree=1, point=extra)
        sh = cmds.listRelatives(tmp, shapes=True, fullPath=True)[0]
        cmds.parent(sh, ctrl, relative=True, shape=True)
        cmds.delete(tmp)

    for sh in cmds.listRelatives(ctrl, shapes=True, fullPath=True) or []:
        cmds.setAttr(f"{sh}.overrideEnabled", 1)
        cmds.setAttr(f"{sh}.overrideColor", int(color_idx))
    return ctrl


def rebuild_control_shape(ctrl: str, shape: str, size: float, color_idx: int = 17) -> None:
    """Replace the NURBS curve shapes on `ctrl` in-place while preserving transform/connections."""
    import maya.cmds as cmds

    old_shapes = cmds.listRelatives(ctrl, shapes=True, type="nurbsCurve", fullPath=True) or []
    polylines = _shape_curve_points(shape, size)
    for extra in polylines:
        tmp = cmds.curve(degree=1, point=extra)
        sh = cmds.listRelatives(tmp, shapes=True, fullPath=True)[0]
        cmds.setAttr(f"{sh}.overrideEnabled", 1)
        cmds.setAttr(f"{sh}.overrideColor", int(color_idx))
        cmds.parent(sh, ctrl, relative=True, shape=True)
        cmds.delete(tmp)
    if old_shapes:
        cmds.delete(old_shapes)


# ---------------------------------------------------------------------------
# Maya Mesh Inspection Helpers (Vertices, Topology, Soft Selection, Pre-Jiggle Plug)
# ---------------------------------------------------------------------------

def _extract_selected_mesh_and_vertices() -> Tuple[str, str, List[int], Optional[Dict[int, float]]]:
    """Resolve `(mesh_transform, mesh_shape, seed_vertex_indices, soft_sel_weights_or_None)`.

    Accepts vertex, edge, face, or transform mesh selections.
    """
    import maya.cmds as cmds

    sel = cmds.ls(selection=True, flatten=True) or []
    if not sel:
        raise ValueError(msg("메시의 버텍스, 페이스, 또는 메시 오브젝트를 먼저 선택하세요.", "Select mesh vertices, faces, or a mesh object first.", "メッシュの頂点・フェース、またはメッシュオブジェクトを先に選択してください。", "请先选择网格的顶点、面或网格物体。"))

    # Try capturing Maya Soft Selection weights if enabled
    soft_weights: Optional[Dict[int, float]] = None
    try:
        if cmds.softSelect(query=True, softSelectEnabled=True):
            import maya.api.OpenMaya as om

            rich = om.MGlobal.getRichSelection()
            sel_list = rich.getSelection()
            if sel_list.length() > 0:
                dag, comp = sel_list.getComponent(0)
                if not comp.isNull() and comp.apiType() == om.MFn.kMeshVertComponent:
                    fn_comp = om.MFnSingleIndexedComponent(comp)
                    if fn_comp.hasWeights:
                        soft_weights = {}
                        for k in range(fn_comp.elementCount):
                            v_idx = fn_comp.element(k)
                            w = fn_comp.weight(k).influence
                            if w > 1e-4:
                                soft_weights[int(v_idx)] = float(w)
    except Exception:
        soft_weights = None

    # Convert faces/edges/UVs cleanly to vertices
    verts = cmds.polyListComponentConversion(sel, toVertex=True) or []
    verts = cmds.ls(verts, flatten=True) or []

    if verts and ".vtx[" in verts[0]:
        mesh_node = verts[0].split(".vtx[", 1)[0]
        mesh_xform = (cmds.ls(mesh_node, long=True) or [mesh_node])[0]
        if cmds.nodeType(mesh_xform) == "mesh":
            mesh_shape = mesh_xform
            mesh_xform = (cmds.listRelatives(mesh_shape, parent=True, fullPath=True) or [mesh_shape])[0]
        else:
            shapes = cmds.listRelatives(mesh_xform, shapes=True, noIntermediate=True, type="mesh", fullPath=True) or []
            if not shapes:
                raise ValueError(msg("선택한 '{mesh_xform}'에 폴리곤 메시 셰이프가 없습니다.", "'{mesh_xform}' has no polygon mesh shape.", "選択した '{mesh_xform}' にポリゴンメッシュシェイプがありません。", "所选的 '{mesh_xform}' 没有多边形网格形状。", mesh_xform=mesh_xform))
            mesh_shape = shapes[0]

        seed_indices: List[int] = []
        for v in verts:
            if ".vtx[" in v:
                idx_str = v.split(".vtx[", 1)[1].rstrip("]")
                try:
                    seed_indices.append(int(idx_str))
                except ValueError:
                    pass
        if not seed_indices:
            raise ValueError(msg("유효한 버텍스를 찾지 못했습니다.", "No valid vertices were found.", "有効な頂点が見つかりませんでした。", "未找到有效的顶点。"))
        return mesh_xform, mesh_shape, sorted(set(seed_indices)), soft_weights

    # Whole mesh transform selected -> use all vertices
    for item in sel:
        long_item = (cmds.ls(item, long=True) or [item])[0]
        if cmds.nodeType(long_item) == "transform":
            shapes = cmds.listRelatives(long_item, shapes=True, noIntermediate=True, type="mesh", fullPath=True) or []
            if shapes:
                v_count = int(cmds.polyEvaluate(long_item, vertex=True))
                return long_item, shapes[0], list(range(v_count)), None

    raise ValueError(msg("폴리곤 메시 또는 버텍스/페이스를 선택해 주세요.", "Select a polygon mesh or vertices/faces.", "ポリゴンメッシュまたは頂点/フェースを選択してください。", "请选择多边形网格或顶点/面。"))


def _get_mesh_positions_and_adjacency(mesh_shape: str) -> Tuple[np.ndarray, Dict[int, List[int]]]:
    """Read current world-space vertex positions and vertex-to-vertex edge adjacency via OpenMaya 2.0."""
    import maya.api.OpenMaya as om

    sel = om.MSelectionList()
    sel.add(mesh_shape)
    dag = sel.getDagPath(0)
    fn_mesh = om.MFnMesh(dag)

    pts = fn_mesh.getPoints(om.MSpace.kWorld)
    positions = np.array([[p.x, p.y, p.z] for p in pts], dtype=np.float64)

    adjacency: Dict[int, List[int]] = {}
    it_vtx = om.MItMeshVertex(dag)
    while not it_vtx.isDone():
        adjacency[int(it_vtx.index())] = [int(nb) for nb in it_vtx.getConnectedVertices()]
        it_vtx.next()

    return positions, adjacency


def _find_pre_jiggle_geometry_plug(mesh_shape: str) -> Tuple[Optional[str], Optional[str]]:
    """Trace upstream from `mesh_shape.inMesh` past any `apexJiggle_` clusters to find:
    `(deformed_pre_jiggle_plug, orig_shape_outMesh_plug)`.

    Guarantees ZERO DG cycles even when stacking multiple Jiggle controllers on one skinned mesh!
    """
    import maya.cmds as cmds

    parent_xform = (cmds.listRelatives(mesh_shape, parent=True, fullPath=True) or [mesh_shape])[0]
    all_shapes = cmds.listRelatives(parent_xform, shapes=True, type="mesh", fullPath=True) or []
    orig_shapes = [s for s in all_shapes if cmds.getAttr(f"{s}.intermediateObject")]
    orig_plug = f"{orig_shapes[0]}.outMesh" if orig_shapes else None

    cur_plug = f"{mesh_shape}.inMesh"
    upstream_plug: Optional[str] = None
    visited = set()
    for _ in range(64):
        conns = cmds.listConnections(cur_plug, source=True, destination=False, plugs=True) or []
        if not conns:
            break
        src_plug = conns[0]
        src_node = src_plug.split(".", 1)[0]
        if src_node in visited:
            break
        visited.add(src_node)
        # Skip past any existing ApexOverlap jiggle cluster or groupParts so uvPin stays pre-jiggle!
        nt = cmds.nodeType(src_node)
        if nt == "cluster" and cmds.attributeQuery("apexJiggleClusterTag", node=src_node, exists=True):
            cur_plug = f"{src_node}.input[0].inputGeometry"
            continue
        if nt == "groupParts":
            cur_plug = f"{src_node}.inputGeometry"
            continue
        # If upstream resolves directly to the static intermediate orig shape (no skin/blendShape),
        # treat as a rigid mesh so stacked jiggles follow mesh_xform.worldMatrix cleanly!
        if orig_plug and src_plug == orig_plug:
            upstream_plug = None
        else:
            upstream_plug = src_plug
        break

    return upstream_plug, orig_plug


def _get_uv_for_world_point(mesh_shape: str, world_pt: np.ndarray) -> Tuple[float, float]:
    """Query closest UV coordinate `(u, v)` on `mesh_shape` for `uvPin` attachment."""
    import maya.api.OpenMaya as om

    sel = om.MSelectionList()
    sel.add(mesh_shape)
    dag = sel.getDagPath(0)
    fn_mesh = om.MFnMesh(dag)
    pt = om.MPoint(float(world_pt[0]), float(world_pt[1]), float(world_pt[2]))
    try:
        u, v, _ = fn_mesh.getUVAtPoint(pt, om.MSpace.kWorld)
        return float(u), float(v)
    except Exception:
        return 0.5, 0.5


def _apply_cluster_weights(cluster_node: str, mesh_xform: str, weights: np.ndarray) -> None:
    """Write per-vertex weights cleanly onto `cluster_node` in Maya 2025."""
    import maya.cmds as cmds

    n = len(weights)
    # Fast batch write using setAttr on weightList[0].weights[0:N-1]
    w_list = [max(0.0, min(1.0, float(v))) for v in weights]
    try:
        cmds.setAttr(f"{cluster_node}.weightList[0].weights[0:{n - 1}]", *w_list, size=n)
    except Exception:
        # Fallback to cmds.percent for non-contiguous component sets
        for idx, val in enumerate(w_list):
            if val > 1e-5:
                cmds.percent(cluster_node, f"{mesh_xform}.vtx[{idx}]", value=val)


def _read_cluster_weights(cluster_node: str, vertex_count: int) -> np.ndarray:
    import maya.cmds as cmds

    raw = cmds.getAttr(f"{cluster_node}.weightList[0].weights[0:{vertex_count - 1}]")
    if isinstance(raw, (list, tuple)) and len(raw) == 1 and isinstance(raw[0], (list, tuple)):
        raw = raw[0]
    if isinstance(raw, (list, tuple)) and len(raw) == vertex_count:
        return np.asarray(raw, dtype=np.float64)
    out = np.zeros(vertex_count, dtype=np.float64)
    for i in range(vertex_count):
        try:
            out[i] = float(cmds.getAttr(f"{cluster_node}.weightList[0].weights[{i}]"))
        except Exception:
            out[i] = 0.0
    return out


# ---------------------------------------------------------------------------
# Surface Jiggle / Fake Muscle Controller API (Clean-Room Overlap Helper+)
# ---------------------------------------------------------------------------

@dataclass
class JiggleControlInfo:
    """Metadata describing a managed Surface Jiggle or Auxiliary Overlap control."""

    ctrl: str
    kind: str               # "surface" or "aux"
    mesh: str = ""
    cluster: str = ""
    radius: float = 5.0
    falloff_mode: str = FalloffMode.SURFACE.value
    falloff_curve: str = FalloffCurve.SPLINE.value
    world_orient: bool = True
    shape: str = ControlShape.SPHERE.value
    size: float = 1.5
    target_rig_ctrl: str = ""


def _ensure_jiggle_group() -> str:
    import maya.cmds as cmds

    if not cmds.objExists(JIGGLE_GROUP_NAME):
        return cmds.group(empty=True, name=JIGGLE_GROUP_NAME)
    return JIGGLE_GROUP_NAME


def create_surface_jiggle_control(
    name: str = "apexJiggle",
    radius: float = 5.0,
    falloff_mode: str = FalloffMode.SURFACE.value,
    falloff_curve: str = FalloffCurve.SPLINE.value,
    shape: str = ControlShape.SPHERE.value,
    size: float = 1.5,
    orient_to_world: bool = True,
    use_soft_selection: bool = True,
    color_idx: int = 17,
) -> JiggleControlInfo:
    """Create a cycle-free, zero-double-transform Surface Jiggle / Fake Muscle controller on selected mesh vertices."""
    import maya.cmds as cmds

    mesh_xform, mesh_shape, seed_indices, soft_weights = _extract_selected_mesh_and_vertices()
    positions, adjacency = _get_mesh_positions_and_adjacency(mesh_shape)
    centroid = np.mean(positions[seed_indices], axis=0)

    # 1. Compute initial per-vertex deformer weights
    if use_soft_selection and soft_weights:
        weights = np.zeros(positions.shape[0], dtype=np.float64)
        for v_idx, w in soft_weights.items():
            if 0 <= v_idx < positions.shape[0]:
                weights[v_idx] = w
    elif falloff_mode == FalloffMode.VOLUME.value:
        weights = compute_volume_falloff_weights(positions, seed_indices, radius=radius, curve=falloff_curve)
    else:
        weights = compute_surface_falloff_weights(positions, adjacency, seed_indices, radius=radius, curve=falloff_curve)

    # 2. Ensure unique control name
    clean_base = (name or "apexJiggle").strip().replace(" ", "_")
    ctrl_name = f"{clean_base}_CTRL"
    idx = 1
    while cmds.objExists(ctrl_name):
        ctrl_name = f"{clean_base}_{idx:02d}_CTRL"
        idx += 1
    prefix = ctrl_name[: -len("_CTRL")]

    cmds.undoInfo(openChunk=True, chunkName="ApexCreateJiggleControl")
    try:
        grp = _ensure_jiggle_group()
        base_grp = cmds.group(empty=True, name=f"{prefix}_Base_GRP")
        base_grp = cmds.parent(base_grp, grp)[0]

        pre_deform_plug, orig_plug = _find_pre_jiggle_geometry_plug(mesh_shape)
        pin_node = ""
        pick_mat = ""

        if pre_deform_plug and orig_plug:
            # Skinned / deformed mesh -> GPU-accelerated Maya 2025 `uvPin` strictly pre-jiggle!
            seed_pts = positions[seed_indices]
            pin_world_pt = seed_pts[int(np.argmin(np.linalg.norm(seed_pts - centroid, axis=1)))]
            u, v = _get_uv_for_world_point(mesh_shape, pin_world_pt)
            pin_node = cmds.createNode("uvPin", name=f"{prefix}_uvPin")
            cmds.connectAttr(pre_deform_plug, f"{pin_node}.deformedGeometry", force=True)
            cmds.connectAttr(orig_plug, f"{pin_node}.originalGeometry", force=True)
            cmds.setAttr(f"{pin_node}.coordinate[0]", u, v, type="double2")

            pick_mat = cmds.createNode("pickMatrix", name=f"{prefix}_orientPM")
            cmds.setAttr(f"{pick_mat}.useTranslate", 1)
            cmds.setAttr(f"{pick_mat}.useRotate", 0 if orient_to_world else 1)
            cmds.setAttr(f"{pick_mat}.useScale", 0)
            cmds.setAttr(f"{pick_mat}.useShear", 0)
            cmds.connectAttr(f"{pin_node}.outputMatrix[0]", f"{pick_mat}.inputMatrix", force=True)
            cmds.connectAttr(f"{pick_mat}.outputMatrix", f"{base_grp}.offsetParentMatrix", force=True)
        else:
            # Rigid / undeformed mesh -> follow mesh transform cleanly with rest-pose centroid offset
            inv_m = np.asarray(cmds.getAttr(f"{mesh_xform}.worldInverseMatrix[0]"), dtype=np.float64).reshape(4, 4)
            loc_pt = (np.array([centroid[0], centroid[1], centroid[2], 1.0]) @ inv_m)[:3]
            offset_m = np.eye(4, dtype=np.float64)
            offset_m[3, :3] = loc_pt

            mm = cmds.createNode("multMatrix", name=f"{prefix}_followMM")
            cmds.setAttr(f"{mm}.matrixIn[0]", offset_m.reshape(16).tolist(), type="matrix")
            cmds.connectAttr(f"{mesh_xform}.worldMatrix[0]", f"{mm}.matrixIn[1]", force=True)

            pick_mat = cmds.createNode("pickMatrix", name=f"{prefix}_orientPM")
            cmds.setAttr(f"{pick_mat}.useTranslate", 1)
            cmds.setAttr(f"{pick_mat}.useRotate", 0 if orient_to_world else 1)
            cmds.setAttr(f"{pick_mat}.useScale", 0)
            cmds.setAttr(f"{pick_mat}.useShear", 0)
            cmds.connectAttr(f"{mm}.matrixSum", f"{pick_mat}.inputMatrix", force=True)
            cmds.connectAttr(f"{pick_mat}.outputMatrix", f"{base_grp}.offsetParentMatrix", force=True)
            pin_node = mm

        # 3. Create custom NURBS Jiggle Controller cleanly zeroed under base_grp
        ctrl = create_control_shape(ctrl_name, shape=shape, size=size, color_idx=color_idx)
        ctrl = cmds.parent(ctrl, base_grp)[0]
        cmds.setAttr(f"{ctrl}.translate", 0.0, 0.0, 0.0)
        cmds.setAttr(f"{ctrl}.rotate", 0.0, 0.0, 0.0)
        cmds.setAttr(f"{ctrl}.scale", 1.0, 1.0, 1.0)

        # 4. Create zero-double-transform Cluster driven directly by `ctrl` (`weightedNode=(ctrl, ctrl)`)!
        cl_node = cmds.cluster(mesh_xform, name=f"apexJiggle_{prefix}_CL", weightedNode=(ctrl, ctrl), bindState=True)[0]
        cmds.addAttr(cl_node, ln="apexJiggleClusterTag", at="bool", dv=True)
        cmds.connectAttr(f"{base_grp}.worldInverseMatrix[0]", f"{cl_node}.bindPreMatrix", force=True)
        _apply_cluster_weights(cl_node, mesh_xform, weights)

        # 5. Store persistent metadata on controller so UI always rediscovers it cleanly
        meta_strings = {
            "apexJiggleKind": "surface",
            "apexJiggleMesh": mesh_xform,
            "apexJiggleMeshShape": mesh_shape,
            "apexJiggleCluster": cl_node,
            "apexJiggleBase": base_grp,
            "apexJigglePin": pin_node,
            "apexJigglePickMat": pick_mat,
            "apexJiggleFalloffMode": falloff_mode,
            "apexJiggleFalloffCurve": falloff_curve,
            "apexJiggleShape": shape,
            "apexJiggleSeedsJson": json.dumps(seed_indices[:4096]),
        }
        cmds.addAttr(ctrl, ln="apexJiggleRig", at="bool", dv=True)
        for attr_name, val in meta_strings.items():
            cmds.addAttr(ctrl, ln=attr_name, dt="string")
            cmds.setAttr(f"{ctrl}.{attr_name}", str(val), type="string")
        cmds.addAttr(ctrl, ln="apexJiggleRadius", at="double", dv=float(radius), min=0.01)
        cmds.addAttr(ctrl, ln="apexJiggleSize", at="double", dv=float(size), min=0.05)
        cmds.addAttr(ctrl, ln="apexJiggleWorldOrient", at="bool", dv=bool(orient_to_world))

        cmds.select(ctrl, replace=True)
    finally:
        cmds.undoInfo(closeChunk=True)

    return JiggleControlInfo(
        ctrl=ctrl,
        kind="surface",
        mesh=mesh_xform,
        cluster=cl_node,
        radius=float(radius),
        falloff_mode=falloff_mode,
        falloff_curve=falloff_curve,
        world_orient=bool(orient_to_world),
        shape=shape,
        size=float(size),
    )


def list_jiggle_controls() -> List[JiggleControlInfo]:
    """Discover all Surface Jiggle & Auxiliary Overlap controls stored in the active Maya scene."""
    import maya.cmds as cmds

    found: List[JiggleControlInfo] = []
    mine = set(cmds.ls("*.apexJiggleRig", recursive=True, objectsOnly=True, long=True) or [])
    for node in [n for n in cmds.ls(type="transform", long=True) or [] if n in mine] if mine else []:
        def _g(a: str, default=""):
            return cmds.getAttr(f"{node}.{a}") if cmds.attributeQuery(a, node=node, exists=True) else default

        found.append(
            JiggleControlInfo(
                ctrl=node,
                kind=str(_g("apexJiggleKind", "surface")),
                mesh=str(_g("apexJiggleMesh", "")),
                cluster=str(_g("apexJiggleCluster", "")),
                radius=float(_g("apexJiggleRadius", 5.0)),
                falloff_mode=str(_g("apexJiggleFalloffMode", FalloffMode.SURFACE.value)),
                falloff_curve=str(_g("apexJiggleFalloffCurve", FalloffCurve.SPLINE.value)),
                world_orient=bool(_g("apexJiggleWorldOrient", True)),
                shape=str(_g("apexJiggleShape", ControlShape.SPHERE.value)),
                size=float(_g("apexJiggleSize", 1.5)),
                target_rig_ctrl=str(_g("apexAuxTargetCtrl", "")),
            )
        )
    return found


def recalculate_jiggle_weights(
    ctrl: str,
    radius: float,
    falloff_mode: str,
    falloff_curve: str,
) -> int:
    """Recompute vertex weights on an existing Surface Jiggle controller from its seed vertices."""
    import maya.cmds as cmds

    if not cmds.objExists(ctrl) or not cmds.attributeQuery("apexJiggleCluster", node=ctrl, exists=True):
        raise ValueError(msg("유효한 Surface Jiggle 컨트롤러가 아닙니다.", "Not a valid Surface Jiggle controller.", "有効な Surface Jiggle コントローラーではありません。", "不是有效的 Surface Jiggle 控制器。"))

    cl_node = str(cmds.getAttr(f"{ctrl}.apexJiggleCluster"))
    mesh_xform = str(cmds.getAttr(f"{ctrl}.apexJiggleMesh"))
    mesh_shape = str(cmds.getAttr(f"{ctrl}.apexJiggleMeshShape"))
    seeds = json.loads(str(cmds.getAttr(f"{ctrl}.apexJiggleSeedsJson") or "[]"))
    if not cmds.objExists(cl_node) or not cmds.objExists(mesh_shape) or not seeds:
        raise ValueError(msg("클러스터 또는 원본 메시를 찾을 수 없습니다.", "Cluster or source mesh not found.", "クラスターまたは元のメッシュが見つかりません。", "找不到簇或原始网格。"))

    positions, adjacency = _get_mesh_positions_and_adjacency(mesh_shape)
    if falloff_mode == FalloffMode.VOLUME.value:
        weights = compute_volume_falloff_weights(positions, seeds, radius=radius, curve=falloff_curve)
    else:
        weights = compute_surface_falloff_weights(positions, adjacency, seeds, radius=radius, curve=falloff_curve)

    cmds.undoInfo(openChunk=True, chunkName="ApexRecalcJiggleWeights")
    try:
        _apply_cluster_weights(cl_node, mesh_xform, weights)
        cmds.setAttr(f"{ctrl}.apexJiggleRadius", float(radius))
        cmds.setAttr(f"{ctrl}.apexJiggleFalloffMode", str(falloff_mode), type="string")
        cmds.setAttr(f"{ctrl}.apexJiggleFalloffCurve", str(falloff_curve), type="string")
    finally:
        cmds.undoInfo(closeChunk=True)

    return int(np.count_nonzero(weights > 1e-4))


def smooth_jiggle_weights(ctrl: str, iterations: int = 2, strength: float = 0.5) -> int:
    """Apply 1-click Laplacian vertex weight smoothing to a Surface Jiggle cluster."""
    import maya.cmds as cmds

    cl_node = str(cmds.getAttr(f"{ctrl}.apexJiggleCluster"))
    mesh_xform = str(cmds.getAttr(f"{ctrl}.apexJiggleMesh"))
    mesh_shape = str(cmds.getAttr(f"{ctrl}.apexJiggleMeshShape"))
    positions, adjacency = _get_mesh_positions_and_adjacency(mesh_shape)
    cur = _read_cluster_weights(cl_node, positions.shape[0])
    smoothed = laplacian_smooth_weights(cur, adjacency, iterations=iterations, strength=strength)

    cmds.undoInfo(openChunk=True, chunkName="ApexSmoothJiggleWeights")
    try:
        _apply_cluster_weights(cl_node, mesh_xform, smoothed)
    finally:
        cmds.undoInfo(closeChunk=True)
    return int(np.count_nonzero(smoothed > 1e-4))


def open_paint_weights_tool(ctrl: str, mode: str = "paint") -> None:
    """Launch Maya's native Paint Cluster Weights Artisan brush on `ctrl`'s deformer.

    Args:
        ctrl: Surface Jiggle controller transform name.
        mode: `"paint"` (replace/add weight = 1.0) or `"remove"` (replace weight = 0.0).
    """
    import maya.cmds as cmds
    import maya.mel as mel

    cl_node = str(cmds.getAttr(f"{ctrl}.apexJiggleCluster"))
    mesh_xform = str(cmds.getAttr(f"{ctrl}.apexJiggleMesh"))
    if not cmds.objExists(mesh_xform) or not cmds.objExists(cl_node):
        raise ValueError(msg("메시 또는 클러스터 노드가 존재하지 않습니다.", "Mesh or cluster node does not exist.", "メッシュまたはクラスターノードが存在しません。", "网格或簇节点不存在。"))

    cmds.select(mesh_xform, replace=True)
    mel.eval(f'artAttrToolScript 4 "cluster"; artSetToolAndSelectAttr("artAttrCtx", "cluster.{cl_node}.weights");')
    try:
        ctx = cmds.currentCtx()
        if mode == "remove":
            cmds.artAttrCtx(ctx, edit=True, selectedattroper="absolute", value=0.0)
        else:
            cmds.artAttrCtx(ctx, edit=True, selectedattroper="additive", value=0.25)
    except Exception:
        pass


def open_paint_tool_settings() -> None:
    """Open Maya's native Tool Settings window for Artisan brush controls."""
    import maya.mel as mel

    mel.eval("ToolSettingsWindow;")


def set_jiggle_world_orient(ctrl: str, orient_to_world: bool) -> None:
    """Toggle between World-Space Orientation and Surface-Aligned Orientation live."""
    import maya.cmds as cmds

    if cmds.attributeQuery("apexJigglePickMat", node=ctrl, exists=True):
        pm = str(cmds.getAttr(f"{ctrl}.apexJigglePickMat"))
        if pm and cmds.objExists(pm):
            cmds.setAttr(f"{pm}.useRotate", 0 if orient_to_world else 1)
    if cmds.attributeQuery("apexJiggleWorldOrient", node=ctrl, exists=True):
        cmds.setAttr(f"{ctrl}.apexJiggleWorldOrient", bool(orient_to_world))


def update_jiggle_appearance(ctrl: str, shape: str, size: float, new_name: Optional[str] = None) -> str:
    """Resize, change curve shape, and optionally rename a Jiggle/Aux control."""
    import maya.cmds as cmds

    cmds.undoInfo(openChunk=True, chunkName="ApexUpdateJiggleControl")
    try:
        rebuild_control_shape(ctrl, shape=shape, size=size)
        if cmds.attributeQuery("apexJiggleShape", node=ctrl, exists=True):
            cmds.setAttr(f"{ctrl}.apexJiggleShape", str(shape), type="string")
        if cmds.attributeQuery("apexJiggleSize", node=ctrl, exists=True):
            cmds.setAttr(f"{ctrl}.apexJiggleSize", float(size))
        if new_name and new_name.strip():
            clean = new_name.strip().replace(" ", "_")
            if clean != ctrl.rsplit("|", 1)[-1]:
                ctrl = cmds.rename(ctrl, clean)
    finally:
        cmds.undoInfo(closeChunk=True)
    return ctrl


def delete_jiggle_control(ctrl: str, open_undo_chunk: bool = True) -> None:
    """Cleanly delete a Surface Jiggle or Auxiliary control and all its supporting nodes."""
    import maya.cmds as cmds

    if not cmds.objExists(ctrl):
        return

    if open_undo_chunk:
        cmds.undoInfo(openChunk=True, chunkName="ApexDeleteJiggleControl")
    try:
        for attr in ("apexJiggleCluster", "apexJigglePin", "apexJigglePickMat", "apexAuxConstraint", "apexJiggleBase"):
            if cmds.attributeQuery(attr, node=ctrl, exists=True):
                n = str(cmds.getAttr(f"{ctrl}.{attr}"))
                if n and cmds.objExists(n):
                    try:
                        cmds.delete(n)
                    except Exception:
                        pass
        if cmds.objExists(ctrl):
            cmds.delete(ctrl)
    finally:
        if open_undo_chunk:
            cmds.undoInfo(closeChunk=True)


# ---------------------------------------------------------------------------
# Auxiliary World-Space Temp Overlap Controls for Existing Rig Controllers
# ---------------------------------------------------------------------------

def _ensure_aux_group() -> str:
    import maya.cmds as cmds

    if not cmds.objExists(AUX_GROUP_NAME):
        return cmds.group(empty=True, name=AUX_GROUP_NAME)
    return AUX_GROUP_NAME


def create_aux_overlap_control(
    target_rig_ctrl: str,
    shape: str = ControlShape.CUBE.value,
    size: float = 2.5,
    orient_to_world: bool = True,
    color_idx: int = 18,
) -> JiggleControlInfo:
    """Spawn a non-destructive Auxiliary World-Space control tracking `target_rig_ctrl`."""
    import maya.cmds as cmds

    if not cmds.objExists(target_rig_ctrl):
        raise ValueError(msg("대상 컨트롤러 '{target_rig_ctrl}'을 찾을 수 없습니다.", "Target controller '{target_rig_ctrl}' not found.", "対象コントローラー '{target_rig_ctrl}' が見つかりません。", "找不到目标控制器 '{target_rig_ctrl}'。", target_rig_ctrl=target_rig_ctrl))

    long_tgt = (cmds.ls(target_rig_ctrl, long=True) or [target_rig_ctrl])[0]
    short = long_tgt.rsplit("|", 1)[-1].replace(":", "_")
    base_name = f"{short}_AuxOverlap"
    ctrl_name = f"{base_name}_CTRL"
    idx = 1
    while cmds.objExists(ctrl_name):
        ctrl_name = f"{base_name}_{idx:02d}_CTRL"
        idx += 1
    prefix = ctrl_name[: -len("_CTRL")]

    cmds.undoInfo(openChunk=True, chunkName="ApexCreateAuxControl")
    try:
        grp = _ensure_aux_group()
        base_grp = cmds.group(empty=True, name=f"{prefix}_Base_GRP")
        base_grp = cmds.parent(base_grp, grp)[0]

        pm = cmds.createNode("pickMatrix", name=f"{prefix}_orientPM")
        cmds.setAttr(f"{pm}.useTranslate", 1)
        cmds.setAttr(f"{pm}.useRotate", 0 if orient_to_world else 1)
        cmds.setAttr(f"{pm}.useScale", 0)
        cmds.setAttr(f"{pm}.useShear", 0)
        cmds.connectAttr(f"{long_tgt}.worldMatrix[0]", f"{pm}.inputMatrix", force=True)
        cmds.connectAttr(f"{pm}.outputMatrix", f"{base_grp}.offsetParentMatrix", force=True)

        ctrl = create_control_shape(ctrl_name, shape=shape, size=size, color_idx=color_idx)
        ctrl = cmds.parent(ctrl, base_grp)[0]
        cmds.setAttr(f"{ctrl}.translate", 0.0, 0.0, 0.0)
        cmds.setAttr(f"{ctrl}.rotate", 0.0, 0.0, 0.0)

        cmds.addAttr(ctrl, ln="apexJiggleRig", at="bool", dv=True)
        for k, v in {
            "apexJiggleKind": "aux",
            "apexAuxTargetCtrl": long_tgt,
            "apexJiggleBase": base_grp,
            "apexJigglePickMat": pm,
            "apexJiggleShape": shape,
        }.items():
            cmds.addAttr(ctrl, ln=k, dt="string")
            cmds.setAttr(f"{ctrl}.{k}", str(v), type="string")
        cmds.addAttr(ctrl, ln="apexJiggleSize", at="double", dv=float(size), min=0.05)
        cmds.addAttr(ctrl, ln="apexJiggleWorldOrient", at="bool", dv=bool(orient_to_world))

        cmds.select(ctrl, replace=True)
    finally:
        cmds.undoInfo(closeChunk=True)

    return JiggleControlInfo(
        ctrl=ctrl,
        kind="aux",
        world_orient=bool(orient_to_world),
        shape=shape,
        size=float(size),
        target_rig_ctrl=long_tgt,
    )


def bake_aux_to_rig_and_cleanup(aux_ctrl: str, start_frame: float, end_frame: float) -> str:
    """Bake an Auxiliary World-Space control's motion back onto its original rig controller and remove the aux rig."""
    import maya.cmds as cmds

    if not cmds.objExists(aux_ctrl) or not cmds.attributeQuery("apexAuxTargetCtrl", node=aux_ctrl, exists=True):
        raise ValueError(msg("유효한 보조(Aux) 컨트롤러가 아닙니다.", "Not a valid Aux controller.", "有効な補助 (Aux) コントローラーではありません。", "不是有效的辅助 (Aux) 控制器。"))
    tgt = str(cmds.getAttr(f"{aux_ctrl}.apexAuxTargetCtrl"))
    if not cmds.objExists(tgt):
        raise ValueError(msg("원본 리그 컨트롤러 '{tgt}'가 존재하지 않습니다.", "Source rig controller '{tgt}' does not exist.", "元のリグコントローラー '{tgt}' が存在しません。", "原始绑定控制器 '{tgt}' 不存在。", tgt=tgt))

    if end_frame < start_frame:
        start_frame, end_frame = end_frame, start_frame

    orient_to_world = bool(
        cmds.getAttr(f"{aux_ctrl}.apexJiggleWorldOrient")
        if cmds.attributeQuery("apexJiggleWorldOrient", node=aux_ctrl, exists=True)
        else False
    )

    # Sample world transforms of aux_ctrl (and tgt for world-orient rotation preservation)
    frames = [start_frame + i for i in range(int(round(end_frame - start_frame)) + 1)]
    saved_time = cmds.currentTime(query=True)
    baked_world_mats: List[List[float]] = []
    cmds.refresh(suspend=True)
    try:
        for f in frames:
            cmds.currentTime(float(f), edit=True)
            aux_m = np.asarray(cmds.xform(aux_ctrl, query=True, worldSpace=True, matrix=True), dtype=np.float64).reshape(4, 4)
            tgt_m = np.asarray(cmds.xform(tgt, query=True, worldSpace=True, matrix=True), dtype=np.float64).reshape(4, 4)

            # Extract orthonormal rotation & scale of tgt so scale is never clobbered
            tgt_rot = tgt_m[:3, :3].copy()
            tgt_scales = np.array([
                max(1e-6, float(np.linalg.norm(tgt_rot[0]))),
                max(1e-6, float(np.linalg.norm(tgt_rot[1]))),
                max(1e-6, float(np.linalg.norm(tgt_rot[2]))),
            ])
            tgt_rot[0] /= tgt_scales[0]
            tgt_rot[1] /= tgt_scales[1]
            tgt_rot[2] /= tgt_scales[2]

            aux_rot = aux_m[:3, :3].copy()
            for r_i in range(3):
                n_len = float(np.linalg.norm(aux_rot[r_i]))
                if n_len > 1e-6:
                    aux_rot[r_i] /= n_len

            if orient_to_world:
                # Preserve tgt's original rotation and layer aux_ctrl's world-space rotation delta on top
                final_rot = tgt_rot @ aux_rot
            else:
                final_rot = aux_rot

            out_m = np.eye(4, dtype=np.float64)
            out_m[0, :3] = final_rot[0] * tgt_scales[0]
            out_m[1, :3] = final_rot[1] * tgt_scales[1]
            out_m[2, :3] = final_rot[2] * tgt_scales[2]
            out_m[3, :3] = aux_m[3, :3]
            baked_world_mats.append(out_m.reshape(16).tolist())
    finally:
        cmds.currentTime(saved_time, edit=True)
        cmds.refresh(suspend=False)

    cmds.undoInfo(openChunk=True, chunkName="ApexBakeAuxToRig")
    cmds.refresh(suspend=True)
    try:
        # Remove aux tracking rig before baking back onto target rig
        delete_jiggle_control(aux_ctrl, open_undo_chunk=False)
        t_unlocked = not all(cmds.getAttr(f"{tgt}.{a}", lock=True) for a in ("tx", "ty", "tz"))
        r_unlocked = not all(cmds.getAttr(f"{tgt}.{a}", lock=True) for a in ("rx", "ry", "rz"))
        for f, mat in zip(frames, baked_world_mats):
            cmds.currentTime(float(f), edit=True)
            if t_unlocked and r_unlocked:
                cmds.xform(tgt, worldSpace=True, matrix=mat)
            else:
                if t_unlocked:
                    cmds.xform(tgt, worldSpace=True, translation=(mat[12], mat[13], mat[14]))
                if r_unlocked:
                    cmds.xform(tgt, worldSpace=True, matrix=mat)
            for attr in ("tx", "ty", "tz", "rx", "ry", "rz"):
                if not cmds.getAttr(f"{tgt}.{attr}", lock=True) and cmds.getAttr(f"{tgt}.{attr}", keyable=True):
                    cmds.setKeyframe(tgt, time=float(f), attribute=attr)
        try:
            cmds.filterCurve(f"{tgt}.rx", f"{tgt}.ry", f"{tgt}.rz", filter="euler")
        except Exception:
            pass
    finally:
        cmds.currentTime(saved_time, edit=True)
        cmds.refresh(suspend=False)
        cmds.undoInfo(closeChunk=True)

    return tgt
