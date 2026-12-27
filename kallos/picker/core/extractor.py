"""Extract visible (non-hidden) NURBS curve controllers under a selected Root."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from kallos.picker.core.maya_bridge import BaseMayaBackend, RawCurveNode, get_maya_backend


@dataclass
class ControllerInfo:
    """Normalized metadata for a single visible NURBS curve controller."""

    name: str  # Short name without namespace (portable for picker assignment)
    raw_name: str  # Original short name including namespace if present
    parent: str  # Parent short name without namespace
    world_pos: Tuple[float, float, float]
    bbox_size: Tuple[float, float, float]
    depth: int
    side_hint: str  # "left" | "right" | "center"
    curve_count: int = 1

    def to_compact_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "parent": self.parent,
            "pos": [round(self.world_pos[0], 2), round(self.world_pos[1], 2), round(self.world_pos[2], 2)],
            "size": [round(self.bbox_size[0], 2), round(self.bbox_size[1], 2), round(self.bbox_size[2], 2)],
            "side": self.side_hint,
            "depth": self.depth,
        }


@dataclass
class ExtractionResult:
    """Result of extracting visible curve controllers from a Root controller."""

    root_controller: str
    namespace: str
    visible_controllers: List[ControllerInfo] = field(default_factory=list)
    hidden_count: int = 0

    @property
    def visible_name_set(self) -> set:
        return {c.name for c in self.visible_controllers}

    def to_payload(self) -> Dict[str, Any]:
        return {
            "root_controller": self.root_controller,
            "namespace": self.namespace,
            "visible_count": len(self.visible_controllers),
            "hidden_excluded_count": self.hidden_count,
            "visible_controllers": [c.to_compact_dict() for c in self.visible_controllers],
        }


def _strip_namespace(name: str) -> Tuple[str, str]:
    """Return (namespace, bare_name) from a Maya short node name."""
    if ":" in name:
        ns, bare = name.rsplit(":", 1)
        return ns, bare
    return "", name


def _infer_side_hint(name: str, world_x: float) -> str:
    """Infer anatomical side from naming conventions and Maya +X/-X world position."""
    lower = name.lower()
    tokens = [t for t in lower.replace("-", "_").split("_") if t]

    left_tokens = {"l", "lf", "left", "lt"}
    right_tokens = {"r", "rt", "right"}

    if any(t in left_tokens for t in tokens):
        return "left"
    if any(t in right_tokens for t in tokens):
        return "right"

    if lower.startswith("l_") or lower.endswith("_l"):
        return "left"
    if lower.startswith("r_") or lower.endswith("_r"):
        return "right"

    # Standard Maya front-facing character (+Z forward, +Y up): character's Left is +X, Right is -X
    if world_x > 1.5:
        return "left"
    if world_x < -1.5:
        return "right"
    return "center"


def extract_visible_controllers(
    root_controller: Optional[str] = None,
    backend: Optional[BaseMayaBackend] = None,
) -> ExtractionResult:
    """Extract only visible NURBS curve controllers under root_controller.

    Strictly filters out any hidden curves (transform visibility, parent visibility,
    shape visibility, hidden display layers, intermediate objects, or templates).
    """
    maya_backend = backend or get_maya_backend()

    target_root = (root_controller or "").strip()
    if not target_root:
        selection = maya_backend.get_selection()
        if not selection:
            raise ValueError("Please select a Root controller in Maya first.")
        target_root = selection[0]

    raw_nodes: List[RawCurveNode] = maya_backend.collect_curve_nodes(target_root)
    root_ns, root_bare = _strip_namespace(target_root.split("|")[-1])

    visible: List[ControllerInfo] = []
    hidden_count = 0
    seen_names: set = set()

    for node in raw_nodes:
        if not node.visible:
            hidden_count += 1
            continue

        node_ns, bare_name = _strip_namespace(node.short_name)
        if not root_ns and node_ns:
            root_ns = node_ns
        _, parent_bare = _strip_namespace(node.parent_short)

        if bare_name in seen_names:
            continue
        seen_names.add(bare_name)

        visible.append(
            ControllerInfo(
                name=bare_name,
                raw_name=node.short_name,
                parent=parent_bare,
                world_pos=node.world_pos,
                bbox_size=node.bbox_size,
                depth=node.depth,
                side_hint=_infer_side_hint(bare_name, node.world_pos[0]),
                curve_count=node.curve_count,
            )
        )

    return ExtractionResult(
        root_controller=root_bare,
        namespace=root_ns,
        visible_controllers=visible,
        hidden_count=hidden_count,
    )


def extraction_of_evidence(evidence: Dict[str, Any], root: str = "", with_hidden: bool = False) -> ExtractionResult:
    """The same list from what the built-in AI has read (rig_reader), without asking the scene again."""
    rows, seen, hidden = [], set(), 0
    controls = evidence["controls"]
    for c in controls:
        switched = with_hidden and c["why"] == "switch"
        if not c["vis"] and not switched:
            hidden += 1
            continue
        if c["name"] in seen:
            continue
        seen.add(c["name"])
        rows.append(ControllerInfo(
            name=c["name"], raw_name=c["raw"], parent=c["above"][-1] if c["above"] else "", world_pos=tuple(c["pos"]),
            bbox_size=tuple(c["size"]), depth=len(c["above"]), side_hint=_infer_side_hint(c["name"], c["pos"][0]),
            curve_count=c["shapes"]))
    if not root:
        root = evidence.get("root") or (rows[0].name if rows else "")
    return ExtractionResult(root_controller=root, namespace=evidence.get("namespace", ""), visible_controllers=rows,
                            hidden_count=hidden)
