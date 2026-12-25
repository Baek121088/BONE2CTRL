"""Collision primitives (Floor, Sphere, Capsule, Mesh) and Maya scene collider helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from ._np_compat import np

from ..constants import COLLIDER_GROUP_NAME, ColliderType
from .math_utils import EPS, safe_normalize


def _apply_surface_friction(
    pos: np.ndarray,
    prev_pos: np.ndarray,
    normal: np.ndarray,
    friction: float,
) -> np.ndarray:
    """Damp tangential slide along contact plane while keeping resolved normal offset."""
    friction = max(0.0, min(1.0, float(friction)))
    if friction <= 0.0:
        return pos
    disp = pos - prev_pos
    normal_comp = float(np.dot(disp, normal)) * normal
    tangential = disp - normal_comp
    return prev_pos + normal_comp + tangential * (1.0 - friction)


class BaseCollider:
    """Abstract world-space collider evaluated at a given frame index."""

    collider_type: ColliderType
    name: str

    def resolve_point(
        self,
        pos: np.ndarray,
        prev_pos: np.ndarray,
        point_radius: float,
        friction: float,
        frame_index: int = 0,
    ) -> Tuple[np.ndarray, bool]:
        raise NotImplementedError


@dataclass
class FloorCollider(BaseCollider):
    """Infinite ground plane collider (default Y-up plane at `height`)."""

    height: float = 0.0
    normal: np.ndarray = field(default_factory=lambda: np.array([0.0, 1.0, 0.0], dtype=np.float64))
    name: str = "FloorPlane"
    collider_type: ColliderType = ColliderType.FLOOR

    def resolve_point(
        self,
        pos: np.ndarray,
        prev_pos: np.ndarray,
        point_radius: float,
        friction: float,
        frame_index: int = 0,
    ) -> Tuple[np.ndarray, bool]:
        n = safe_normalize(self.normal, fallback=np.array([0.0, 1.0, 0.0]))
        plane_origin = n * self.height
        signed_dist = float(np.dot(pos - plane_origin, n))
        min_dist = max(0.0, float(point_radius))
        if signed_dist < min_dist:
            pushed = pos + n * (min_dist - signed_dist)
            return _apply_surface_friction(pushed, prev_pos, n, friction), True
        return pos, False


@dataclass
class SphereCollider(BaseCollider):
    """Static or animated sphere collider."""

    centers: List[np.ndarray]  # Per-frame centers (len=1 if static)
    radius: float = 5.0
    name: str = "SphereCollider"
    collider_type: ColliderType = ColliderType.SPHERE

    def _center_at(self, frame_index: int) -> np.ndarray:
        if not self.centers:
            return np.zeros(3, dtype=np.float64)
        idx = max(0, min(frame_index, len(self.centers) - 1))
        return self.centers[idx]

    def resolve_point(
        self,
        pos: np.ndarray,
        prev_pos: np.ndarray,
        point_radius: float,
        friction: float,
        frame_index: int = 0,
    ) -> Tuple[np.ndarray, bool]:
        c = self._center_at(frame_index)
        delta = pos - c
        dist = float(np.linalg.norm(delta))
        min_dist = max(EPS, float(self.radius) + max(0.0, float(point_radius)))
        if dist < min_dist:
            if dist < EPS:
                normal = safe_normalize(prev_pos - c, fallback=np.array([0.0, 1.0, 0.0]))
            else:
                normal = delta / dist
            pushed = c + normal * min_dist
            return _apply_surface_friction(pushed, prev_pos, normal, friction), True
        return pos, False


@dataclass
class CapsuleCollider(BaseCollider):
    """Static or animated capsule collider defined by segment endpoints (A, B) + radius."""

    points_a: List[np.ndarray]
    points_b: List[np.ndarray]
    radius: float = 3.0
    name: str = "CapsuleCollider"
    collider_type: ColliderType = ColliderType.CAPSULE

    def _endpoints_at(self, frame_index: int) -> Tuple[np.ndarray, np.ndarray]:
        idx_a = max(0, min(frame_index, len(self.points_a) - 1))
        idx_b = max(0, min(frame_index, len(self.points_b) - 1))
        return self.points_a[idx_a], self.points_b[idx_b]

    def resolve_point(
        self,
        pos: np.ndarray,
        prev_pos: np.ndarray,
        point_radius: float,
        friction: float,
        frame_index: int = 0,
    ) -> Tuple[np.ndarray, bool]:
        a, b = self._endpoints_at(frame_index)
        ab = b - a
        ab_len_sq = float(np.dot(ab, ab))
        if ab_len_sq < EPS:
            closest = a
        else:
            t = max(0.0, min(1.0, float(np.dot(pos - a, ab)) / ab_len_sq))
            closest = a + ab * t
        delta = pos - closest
        dist = float(np.linalg.norm(delta))
        min_dist = max(EPS, float(self.radius) + max(0.0, float(point_radius)))
        if dist < min_dist:
            if dist < EPS:
                normal = safe_normalize(prev_pos - closest, fallback=np.array([0.0, 1.0, 0.0]))
            else:
                normal = delta / dist
            pushed = closest + normal * min_dist
            return _apply_surface_friction(pushed, prev_pos, normal, friction), True
        return pos, False


@dataclass
class MeshCollider(BaseCollider):
    """Arbitrary surface mesh collider (uses Maya MFnMesh with per-frame world transform, or NumPy fallback)."""

    name: str = "MeshCollider"
    maya_mesh_shape: Optional[str] = None
    # Per-frame world matrices (4x4 row-major Maya format) so moving meshes collide accurately on every frame!
    world_matrices: Optional[List[np.ndarray]] = None
    inv_world_matrices: Optional[List[np.ndarray]] = None
    # Pure-NumPy fallback triangles: list of (v0, v1, v2, face_normal) for headless tests
    triangles: Optional[List[Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]]] = None
    margin: float = 0.25
    collider_type: ColliderType = ColliderType.MESH
    _cached_fn_mesh: object = field(default=None, init=False, repr=False)

    def _query_closest_point_and_normal(
        self, pos: np.ndarray, frame_index: int = 0
    ) -> Optional[Tuple[np.ndarray, np.ndarray]]:
        if self.maya_mesh_shape is not None:
            try:
                import maya.api.OpenMaya as om

                if self._cached_fn_mesh is None:
                    sel = om.MSelectionList()
                    sel.add(self.maya_mesh_shape)
                    dag = sel.getDagPath(0)
                    self._cached_fn_mesh = om.MFnMesh(dag)

                if self.world_matrices and self.inv_world_matrices:
                    idx = max(0, min(frame_index, len(self.world_matrices) - 1))
                    w_m = self.world_matrices[idx]
                    inv_m = self.inv_world_matrices[idx]
                    p_h = np.array([pos[0], pos[1], pos[2], 1.0], dtype=np.float64)
                    p_loc = (p_h @ inv_m)[:3]
                    pt = om.MPoint(float(p_loc[0]), float(p_loc[1]), float(p_loc[2]))
                    cp, normal, _ = self._cached_fn_mesh.getClosestPointAndNormal(pt, om.MSpace.kObject)
                    cp_w = (np.array([cp.x, cp.y, cp.z, 1.0], dtype=np.float64) @ w_m)[:3]
                    n_w = np.array([normal.x, normal.y, normal.z], dtype=np.float64) @ w_m[:3, :3]
                    return cp_w, safe_normalize(n_w)

                pt = om.MPoint(float(pos[0]), float(pos[1]), float(pos[2]))
                cp, normal, _ = self._cached_fn_mesh.getClosestPointAndNormal(pt, om.MSpace.kWorld)
                return (
                    np.array([cp.x, cp.y, cp.z], dtype=np.float64),
                    safe_normalize(np.array([normal.x, normal.y, normal.z], dtype=np.float64)),
                )
            except Exception:
                pass

        if self.triangles:
            best_dist_sq = float("inf")
            best_pt = None
            best_n = None
            for v0, v1, v2, n in self.triangles:
                cp = _closest_point_on_triangle(pos, v0, v1, v2)
                d2 = float(np.sum((pos - cp) ** 2))
                if d2 < best_dist_sq:
                    best_dist_sq = d2
                    best_pt = cp
                    best_n = n
            if best_pt is not None and best_n is not None:
                return best_pt, safe_normalize(best_n)
        return None

    def resolve_point(
        self,
        pos: np.ndarray,
        prev_pos: np.ndarray,
        point_radius: float,
        friction: float,
        frame_index: int = 0,
    ) -> Tuple[np.ndarray, bool]:
        res = self._query_closest_point_and_normal(pos, frame_index=frame_index)
        if res is None:
            return pos, False
        cp, normal = res
        min_dist = max(0.0, float(point_radius) + float(self.margin))
        signed_dist = float(np.dot(pos - cp, normal))
        # Only push if inside mesh (signed_dist < 0) or closer than margin along surface normal
        euclid_dist = float(np.linalg.norm(pos - cp))
        if signed_dist < min_dist and (signed_dist < 0.0 or euclid_dist < min_dist):
            pushed = cp + normal * min_dist
            return _apply_surface_friction(pushed, prev_pos, normal, friction), True
        return pos, False


def _closest_point_on_triangle(p: np.ndarray, a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    """Ericson's Voronoi-region closest point on triangle ABC to point P."""
    ab = b - a
    ac = c - a
    ap = p - a
    d1 = float(np.dot(ab, ap))
    d2 = float(np.dot(ac, ap))
    if d1 <= 0.0 and d2 <= 0.0:
        return a

    bp = p - b
    d3 = float(np.dot(ab, bp))
    d4 = float(np.dot(ac, bp))
    if d3 >= 0.0 and d4 <= d3:
        return b

    vc = d1 * d4 - d3 * d2
    if vc <= 0.0 and d1 >= 0.0 and d3 <= 0.0:
        v = d1 / max(d1 - d3, EPS)
        return a + v * ab

    cp = p - c
    d5 = float(np.dot(ab, cp))
    d6 = float(np.dot(ac, cp))
    if d6 >= 0.0 and d5 <= d6:
        return c

    vb = d5 * d2 - d1 * d6
    if vb <= 0.0 and d2 >= 0.0 and d6 <= 0.0:
        w = d2 / max(d2 - d6, EPS)
        return a + w * ac

    va = d3 * d6 - d5 * d4
    if va <= 0.0 and (d4 - d3) >= 0.0 and (d5 - d6) >= 0.0:
        w = (d4 - d3) / max((d4 - d3) + (d5 - d6), EPS)
        return b + w * (c - b)

    denom = 1.0 / max(va + vb + vc, EPS)
    v = vb * denom
    w = vc * denom
    return a + ab * v + ac * w


# ---------------------------------------------------------------------------
# Maya Scene Collider Proxy Builders & Sampler
# ---------------------------------------------------------------------------

def _ensure_collider_group() -> str:
    import maya.cmds as cmds

    if not cmds.objExists(COLLIDER_GROUP_NAME):
        return cmds.group(empty=True, name=COLLIDER_GROUP_NAME)
    return COLLIDER_GROUP_NAME


def create_sphere_collider_proxy(name: str = "apexCollider_Sphere", radius: float = 5.0) -> str:
    """Create a wireframe/semi-transparent sphere collider helper inside Maya."""
    import maya.cmds as cmds

    grp = _ensure_collider_group()
    sphere = cmds.polySphere(name=name, radius=radius, sx=16, sy=12, ch=False)[0]
    sphere = cmds.parent(sphere, grp)[0]
    cmds.addAttr(sphere, ln="apexColliderType", dt="string")
    cmds.setAttr(f"{sphere}.apexColliderType", ColliderType.SPHERE.value, type="string")
    cmds.addAttr(sphere, ln="apexColliderRadius", at="double", dv=radius, min=0.01, keyable=True)
    # Wireframe display override so animators see through colliders cleanly
    shapes = cmds.listRelatives(sphere, shapes=True, fullPath=True) or []
    for sh in shapes:
        cmds.setAttr(f"{sh}.overrideEnabled", 1)
        cmds.setAttr(f"{sh}.overrideShading", 0)
        cmds.setAttr(f"{sh}.overrideColor", 18)  # Bright cyan
    return sphere


def create_capsule_collider_proxy(
    name: str = "apexCollider_Capsule",
    radius: float = 3.0,
    height: float = 12.0,
) -> str:
    """Create a capsule collider helper (cylinder + two end locators) inside Maya."""
    import maya.cmds as cmds

    grp = _ensure_collider_group()
    root = cmds.group(empty=True, name=name)
    root = cmds.parent(root, grp)[0]
    cmds.addAttr(root, ln="apexColliderType", dt="string")
    cmds.setAttr(f"{root}.apexColliderType", ColliderType.CAPSULE.value, type="string")
    cmds.addAttr(root, ln="apexColliderRadius", at="double", dv=radius, min=0.01, keyable=True)
    cmds.addAttr(root, ln="apexColliderHeight", at="double", dv=height, min=0.1, keyable=True)

    viz = cmds.polyCylinder(name=f"{name}_viz", radius=radius, height=height, sx=14, sy=1, ch=False)[0]
    viz = cmds.ls(cmds.parent(viz, root), long=True)[0]  # the short name repeats with a second capsule
    for sh in cmds.listRelatives(viz, shapes=True, fullPath=True) or []:
        cmds.setAttr(f"{sh}.overrideEnabled", 1)
        cmds.setAttr(f"{sh}.overrideShading", 0)
        cmds.setAttr(f"{sh}.overrideColor", 17)  # Yellow-gold
    return root


def sample_maya_colliders(
    collider_nodes: Sequence[str],
    frames: Sequence[float],
    floor_enabled: bool = False,
    floor_height: float = 0.0,
) -> List[BaseCollider]:
    """Sample all registered Maya collider nodes across `frames` into solver-ready colliders."""
    import maya.cmds as cmds

    colliders: List[BaseCollider] = []
    if floor_enabled:
        colliders.append(FloorCollider(height=floor_height))

    sphere_nodes: List[Tuple[str, float]] = []
    capsule_nodes: List[Tuple[str, float, float]] = []
    mesh_nodes: List[str] = []

    for node in collider_nodes:
        if not cmds.objExists(node):
            continue
        if cmds.attributeQuery("apexColliderType", node=node, exists=True):
            ctype = cmds.getAttr(f"{node}.apexColliderType")
            if ctype == ColliderType.SPHERE.value:
                rad = cmds.getAttr(f"{node}.apexColliderRadius")
                sphere_nodes.append((node, float(rad)))
                continue
            if ctype == ColliderType.CAPSULE.value:
                rad = cmds.getAttr(f"{node}.apexColliderRadius")
                h = cmds.getAttr(f"{node}.apexColliderHeight")
                capsule_nodes.append((node, float(rad), float(h)))
                continue
        # Otherwise treat as polygon mesh collider
        shapes = cmds.listRelatives(node, shapes=True, type="mesh", fullPath=True) or []
        if shapes:
            mesh_nodes.append(shapes[0])
        elif cmds.nodeType(node) == "mesh":
            mesh_nodes.append(node)

    sphere_centers: Dict[str, List[np.ndarray]] = {n: [] for n, _ in sphere_nodes}
    cap_a: Dict[str, List[np.ndarray]] = {n: [] for n, _, _ in capsule_nodes}
    cap_b: Dict[str, List[np.ndarray]] = {n: [] for n, _, _ in capsule_nodes}
    mesh_w_mats: Dict[str, List[np.ndarray]] = {n: [] for n in mesh_nodes}
    mesh_inv_mats: Dict[str, List[np.ndarray]] = {n: [] for n in mesh_nodes}

    if sphere_nodes or capsule_nodes or mesh_nodes:
        saved_time = cmds.currentTime(query=True)
        cmds.refresh(suspend=True)
        try:
            for frame in frames:
                cmds.currentTime(float(frame), edit=True)
                for node, _ in sphere_nodes:
                    pos = cmds.xform(node, q=True, ws=True, rp=True)
                    sphere_centers[node].append(np.array(pos, dtype=np.float64))
                for node, _, h in capsule_nodes:
                    mat = np.asarray(cmds.xform(node, q=True, ws=True, matrix=True), dtype=np.float64).reshape(4, 4)
                    center = mat[3, :3]
                    up = safe_normalize(mat[1, :3])
                    half = 0.5 * h * float(np.linalg.norm(mat[1, :3]))
                    cap_a[node].append(center - up * half)
                    cap_b[node].append(center + up * half)
                for mesh_shape in mesh_nodes:
                    w_m = np.asarray(cmds.getAttr(f"{mesh_shape}.worldMatrix[0]"), dtype=np.float64).reshape(4, 4)
                    inv_m = np.asarray(cmds.getAttr(f"{mesh_shape}.worldInverseMatrix[0]"), dtype=np.float64).reshape(4, 4)
                    mesh_w_mats[mesh_shape].append(w_m)
                    mesh_inv_mats[mesh_shape].append(inv_m)
        finally:
            cmds.currentTime(saved_time, edit=True)
            cmds.refresh(suspend=False)

    for node, rad in sphere_nodes:
        sx = abs(float(cmds.getAttr(f"{node}.scaleX")))
        colliders.append(SphereCollider(centers=sphere_centers[node], radius=rad * sx, name=node))
    for node, rad, _ in capsule_nodes:
        sx = abs(float(cmds.getAttr(f"{node}.scaleX")))
        colliders.append(CapsuleCollider(points_a=cap_a[node], points_b=cap_b[node], radius=rad * sx, name=node))
    for mesh_shape in mesh_nodes:
        colliders.append(
            MeshCollider(
                name=mesh_shape,
                maya_mesh_shape=mesh_shape,
                world_matrices=mesh_w_mats[mesh_shape],
                inv_world_matrices=mesh_inv_mats[mesh_shape],
            )
        )

    return colliders
