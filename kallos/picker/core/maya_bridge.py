"""Maya 2022-2027 bridge with automatic mock fallback for standalone testing."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple


def is_maya_environment() -> bool:
    """Return True if running inside an interactive Autodesk Maya session."""
    try:
        import maya.cmds as cmds  # type: ignore

        return hasattr(cmds, "ls")
    except Exception:
        return False


def get_maya_main_window():
    """Return Maya's main QWidget via PySide2/PySide6 + shiboken2/shiboken6, or None."""
    try:
        from maya import OpenMayaUI as omui  # type: ignore
        from kallos.qt_compat import QtWidgets, wrapInstance

        ptr = omui.MQtUtil.mainWindow()
        if ptr is not None:
            return wrapInstance(int(ptr), QtWidgets.QWidget)
    except Exception:
        return None
    return None


@dataclass
class RawCurveNode:
    """Intermediate representation of a transform carrying NURBS curve shapes."""

    full_path: str
    short_name: str
    parent_short: str
    visible: bool
    world_pos: Tuple[float, float, float]
    bbox_size: Tuple[float, float, float]
    curve_count: int
    depth: int


class BaseMayaBackend:
    """Interface for Maya scene queries and selection commands."""

    is_mock: bool = False

    def get_selection(self) -> List[str]:
        raise NotImplementedError

    def select_controls(
        self,
        controls: List[str],
        namespace: str = "",
        mode: str = "replace",  # "replace" | "add" | "toggle"
    ) -> List[str]:
        raise NotImplementedError

    def clear_selection(self) -> None:
        raise NotImplementedError

    def list_namespaces(self) -> List[str]:
        raise NotImplementedError

    def get_current_scene_path(self) -> str:
        raise NotImplementedError

    def collect_curve_nodes(self, root_controller: str) -> List[RawCurveNode]:
        raise NotImplementedError

    def read_rig(self, roots: List[str]) -> Dict[str, Any]:
        """Evidence for the built-in AI (rig_reader): the character of `roots`, or the main one of the scene."""
        from kallos.picker.core.rig_reader import evidence_of_nodes

        for root in roots:
            try:
                return evidence_of_nodes(self.collect_curve_nodes(root))
            except ValueError:
                continue
        return evidence_of_nodes([])

    def rig_marks(self, control: str) -> List[int]:
        """Numbers that recognise the rig of this control again."""
        return self.read_rig([control])["marks"]

    def missing_controls(self, controls: Any, namespace: str = "") -> set:
        """Those of `controls` that are not in the scene."""
        return set()

    def read_scene_note(self, key: str) -> str:
        """A text kept in the scene file, or ""."""
        return ""

    def write_scene_note(self, key: str, text: str) -> None:
        pass

    def watch_scene(self, before: Callable[[], None], leaving: Callable[[], None], opened: Callable[[], None],
                    saved: Callable[[], None]) -> List[Any]:
        """before a scene is saved, before it is left, after another one was opened, after it was saved."""
        return []

    def unwatch_scene(self, watches: List[Any]) -> None:
        pass

    def panel_under_mouse(self) -> str:
        """The viewport below the mouse, or ""."""
        return ""

    def focus_panel(self, panel: str) -> None:
        pass

    def register_selection_callback(self, callback: Callable[[], None]) -> Optional[int]:
        return None

    def remove_selection_callback(self, job_id: Optional[int]) -> None:
        pass


class Maya2025Backend(BaseMayaBackend):
    """Production Maya 2022-2027 backend using maya.cmds."""

    is_mock: bool = False

    def __init__(self) -> None:
        import maya.cmds as cmds  # type: ignore

        self.cmds = cmds

    def get_selection(self) -> List[str]:
        return list(self.cmds.ls(selection=True, long=False) or [])

    def _resolve_with_namespace(self, control: str, namespace: str) -> Optional[str]:
        cmds = self.cmds
        base = control.split(":")[-1]
        candidates: List[str] = []
        if namespace:
            ns = namespace.rstrip(":")
            candidates.append(f"{ns}:{base}")
        candidates.append(control)
        candidates.append(base)
        for cand in candidates:
            if cmds.objExists(cand):
                return cand
        return None

    def select_controls(
        self,
        controls: List[str],
        namespace: str = "",
        mode: str = "replace",
    ) -> List[str]:
        cmds = self.cmds
        resolved: List[str] = []
        for ctrl in controls:
            found = self._resolve_with_namespace(ctrl, namespace)
            if found and found not in resolved:
                resolved.append(found)

        if not resolved:
            if mode == "replace":
                cmds.select(clear=True)
            return []

        if mode == "add":
            cmds.select(resolved, add=True)
        elif mode == "toggle":
            cmds.select(resolved, toggle=True)
        else:
            cmds.select(resolved, replace=True)
        return resolved

    def missing_controls(self, controls: Any, namespace: str = "") -> set:
        return {c for c in controls if self._resolve_with_namespace(c, namespace) is None}

    def read_scene_note(self, key: str) -> str:
        try:
            return "".join(self.cmds.fileInfo(key, query=True) or [])
        except Exception:
            return ""

    def write_scene_note(self, key: str, text: str) -> None:
        state = self.cmds.undoInfo(query=True, state=True)
        try:
            self.cmds.undoInfo(stateWithoutFlush=False)  # it is no step of the animator
            self.cmds.fileInfo(key, text)
        except Exception:
            pass
        finally:
            self.cmds.undoInfo(stateWithoutFlush=state)

    def watch_scene(self, before: Callable[[], None], leaving: Callable[[], None], opened: Callable[[], None],
                    saved: Callable[[], None]) -> List[Any]:
        import maya.api.OpenMaya as om

        def safe(call):
            def run(*_args):
                try:
                    call()
                except Exception as exc:  # opening and saving a scene must never fail because of the picker
                    print("BONE2CTRL picker: %s" % exc)
            return run

        m = om.MSceneMessage
        return [m.addCallback(kind, safe(call)) for kind, call in (
            (m.kBeforeSave, before), (m.kBeforeNew, leaving), (m.kBeforeOpen, leaving),
            (m.kAfterNew, opened), (m.kAfterOpen, opened), (m.kAfterSave, saved))]

    def unwatch_scene(self, watches: List[Any]) -> None:
        import maya.api.OpenMaya as om
        for w in watches:
            try:
                om.MMessage.removeCallback(w)
            except Exception:
                pass

    def clear_selection(self) -> None:
        self.cmds.select(clear=True)

    def list_namespaces(self) -> List[str]:
        cmds = self.cmds
        ignored = {"UI", "shared"}
        namespaces = [
            ns for ns in (cmds.namespaceInfo(listOnlyNamespaces=True, recurse=True) or [])
            if ns not in ignored
        ]
        return sorted(set(namespaces))

    def get_current_scene_path(self) -> str:
        try:
            return str(self.cmds.file(query=True, sceneName=True) or "")
        except Exception:
            return ""

    def _is_node_visible_locally(self, node: str) -> bool:
        """Check visibility, lodVisibility, template, override, and display layer."""
        cmds = self.cmds
        if cmds.attributeQuery("intermediateObject", node=node, exists=True):
            if cmds.getAttr(f"{node}.intermediateObject"):
                return False
        if cmds.attributeQuery("visibility", node=node, exists=True):
            if not cmds.getAttr(f"{node}.visibility"):
                return False
        if cmds.attributeQuery("lodVisibility", node=node, exists=True):
            if not cmds.getAttr(f"{node}.lodVisibility"):
                return False
        if cmds.attributeQuery("template", node=node, exists=True):
            if cmds.getAttr(f"{node}.template"):
                return False
        if cmds.attributeQuery("overrideEnabled", node=node, exists=True):
            if cmds.getAttr(f"{node}.overrideEnabled"):
                if cmds.attributeQuery("overrideVisibility", node=node, exists=True):
                    if not cmds.getAttr(f"{node}.overrideVisibility"):
                        return False
                if cmds.attributeQuery("overrideDisplayType", node=node, exists=True):
                    # 1 = Template
                    if cmds.getAttr(f"{node}.overrideDisplayType") == 1:
                        return False

        # Check connected displayLayer visibility
        layers = cmds.listConnections(node, type="displayLayer") or []
        for layer in layers:
            if cmds.attributeQuery("visibility", node=layer, exists=True):
                if not cmds.getAttr(f"{layer}.visibility"):
                    return False
            if cmds.attributeQuery("displayType", node=layer, exists=True):
                if cmds.getAttr(f"{layer}.displayType") == 1:
                    return False
        return True

    def _is_hierarchy_visible(self, full_path: str) -> bool:
        """Verify every transform from world root down to full_path is visible."""
        parts = [p for p in full_path.split("|") if p]
        running = ""
        for part in parts:
            running = f"{running}|{part}"
            if not self._is_node_visible_locally(running):
                return False
        return True

    def _curve_transforms_under(self, root_long: str) -> List[str]:
        """Every transform OR joint below `root_long` (joints can carry controller curves too)."""
        cmds = self.cmds
        descendants = cmds.listRelatives(root_long, allDescendents=True, fullPath=True) or []
        nodes = set(cmds.ls(descendants, type=["transform", "joint"], long=True) or [])
        seen = set()
        ordered = []
        for n in reversed(descendants):
            if n in nodes and n not in seen:
                seen.add(n)
                ordered.append(n)
        return ordered

    def collect_curve_nodes(self, root_controller: str) -> List[RawCurveNode]:
        cmds = self.cmds
        if not root_controller or not cmds.objExists(root_controller):
            raise ValueError(f"Root controller does not exist in scene: {root_controller!r}")

        long_roots = cmds.ls(root_controller, long=True) or []
        if not long_roots:
            raise ValueError(f"Could not resolve root controller: {root_controller!r}")
        root_long = long_roots[0]
        root_depth = len([p for p in root_long.split("|") if p])

        candidates = [root_long] + self._curve_transforms_under(root_long)
        # BONE2CTRL: many rigs keep the controllers beside the root (constrained offset groups in a
        # separate "controls" group) instead of below it. If nothing but the root itself was
        # found, widen the search to the whole rig (top-level group), then to every curve
        # controller in the root's namespace, so the AI can see the full rig.
        if len(candidates) <= 1:
            top = "|" + [p for p in root_long.split("|") if p][0]
            if top != root_long:
                candidates = [root_long] + [c for c in self._curve_transforms_under(top) if c != root_long]
        if len(candidates) <= 1:
            short = root_long.rsplit("|", 1)[-1]
            ns = short.rsplit(":", 1)[0] + ":" if ":" in short else ""
            shapes = cmds.ls((ns + "*") if ns else "*", type="nurbsCurve", long=True) or []
            others = []
            for shp in shapes:
                par = (cmds.listRelatives(shp, parent=True, fullPath=True) or [None])[0]
                if par and par != root_long and par not in others:
                    if not ns and ":" in par.rsplit("|", 1)[-1]:
                        continue
                    others.append(par)
            candidates = [root_long] + others

        results: List[RawCurveNode] = []
        for node_path in candidates:
            shapes = cmds.listRelatives(
                node_path, shapes=True, fullPath=True, type="nurbsCurve"
            ) or []
            if not shapes:
                continue

            visible_shapes = [s for s in shapes if self._is_node_visible_locally(s)]
            hierarchy_visible = self._is_hierarchy_visible(node_path)
            is_visible = hierarchy_visible and len(visible_shapes) > 0

            parts = [p for p in node_path.split("|") if p]
            short_name = parts[-1]
            parent_short = parts[-2] if len(parts) >= 2 else ""
            depth = max(0, len(parts) - root_depth)

            try:
                pos = cmds.xform(node_path, query=True, worldSpace=True, rotatePivot=True)
                world_pos = (round(float(pos[0]), 3), round(float(pos[1]), 3), round(float(pos[2]), 3))
            except Exception:
                world_pos = (0.0, 0.0, 0.0)

            try:
                bb = cmds.exactWorldBoundingBox(node_path)
                bbox_size = (
                    round(abs(float(bb[3]) - float(bb[0])), 3),
                    round(abs(float(bb[4]) - float(bb[1])), 3),
                    round(abs(float(bb[5]) - float(bb[2])), 3),
                )
            except Exception:
                bbox_size = (0.0, 0.0, 0.0)

            results.append(
                RawCurveNode(
                    full_path=node_path,
                    short_name=short_name,
                    parent_short=parent_short,
                    visible=is_visible,
                    world_pos=world_pos,
                    bbox_size=bbox_size,
                    curve_count=len(visible_shapes) if is_visible else len(shapes),
                    depth=depth,
                )
            )
        return results

    def read_rig(self, roots: List[str]) -> Dict[str, Any]:
        from kallos.picker.core.rig_reader import read_rig

        return read_rig([r for r in roots if r and self.cmds.objExists(r)])

    def rig_marks(self, control: str) -> List[int]:
        from kallos.picker.core.rig_reader import rig_marks

        return rig_marks(control)

    def panel_under_mouse(self) -> str:
        try:
            panel = self.cmds.getPanel(underPointer=True) or ""
            return panel if panel and self.cmds.getPanel(typeOf=panel) == "modelPanel" else ""
        except Exception:
            return ""

    def focus_panel(self, panel: str) -> None:
        try:
            self.cmds.setFocus(panel)
        except Exception:
            pass

    def register_selection_callback(self, callback: Callable[[], None]) -> Optional[int]:
        try:
            return int(self.cmds.scriptJob(event=["SelectionChanged", callback], protected=True))
        except Exception:
            return None

    def remove_selection_callback(self, job_id: Optional[int]) -> None:
        if job_id is None:
            return
        try:
            if self.cmds.scriptJob(exists=job_id):
                self.cmds.scriptJob(kill=job_id, force=True)
        except Exception:
            pass


class MockMayaBackend(BaseMayaBackend):
    """Standalone mock Maya backend for local development, demos, and automated tests."""

    is_mock: bool = True

    def __init__(self, demo_nodes: Optional[List[RawCurveNode]] = None) -> None:
        self._selection: List[str] = ["Main_Ctrl"]
        self._namespaces: List[str] = ["Hero", "Enemy"]
        self._scene_path: str = ""
        self._nodes: List[RawCurveNode] = demo_nodes if demo_nodes is not None else self._build_demo_rig()

    @staticmethod
    def _build_demo_rig() -> List[RawCurveNode]:
        """Realistic humanoid demo rig containing visible IK/FK + hidden + secondary controls."""
        return [
            RawCurveNode("|Main_Ctrl", "Main_Ctrl", "", True, (0.0, 0.0, 0.0), (80.0, 2.0, 80.0), 1, 0),
            RawCurveNode("|Main_Ctrl|COG_Ctrl", "COG_Ctrl", "Main_Ctrl", True, (0.0, 95.0, 0.0), (38.0, 8.0, 32.0), 1, 1),
            RawCurveNode("|Main_Ctrl|COG_Ctrl|Spine1_Ctrl", "Spine1_Ctrl", "COG_Ctrl", True, (0.0, 108.0, 0.0), (30.0, 5.0, 24.0), 1, 2),
            RawCurveNode("|Main_Ctrl|COG_Ctrl|Spine1_Ctrl|Spine2_Ctrl", "Spine2_Ctrl", "Spine1_Ctrl", True, (0.0, 122.0, 0.0), (30.0, 5.0, 24.0), 1, 3),
            RawCurveNode("|Main_Ctrl|COG_Ctrl|Spine1_Ctrl|Spine2_Ctrl|Chest_Ctrl", "Chest_Ctrl", "Spine2_Ctrl", True, (0.0, 138.0, 0.0), (36.0, 8.0, 26.0), 1, 4),
            RawCurveNode("|Main_Ctrl|COG_Ctrl|Spine1_Ctrl|Spine2_Ctrl|Chest_Ctrl|Neck_Ctrl", "Neck_Ctrl", "Chest_Ctrl", True, (0.0, 154.0, 0.0), (14.0, 4.0, 14.0), 1, 5),
            RawCurveNode("|Main_Ctrl|COG_Ctrl|Spine1_Ctrl|Spine2_Ctrl|Chest_Ctrl|Neck_Ctrl|Head_Ctrl", "Head_Ctrl", "Neck_Ctrl", True, (0.0, 168.0, 0.0), (22.0, 22.0, 22.0), 1, 6),
            # Clavicles
            RawCurveNode("|Main_Ctrl|COG_Ctrl|Chest_Ctrl|L_Clavicle_Ctrl", "L_Clavicle_Ctrl", "Chest_Ctrl", True, (14.0, 146.0, 0.0), (14.0, 6.0, 10.0), 1, 5),
            RawCurveNode("|Main_Ctrl|COG_Ctrl|Chest_Ctrl|R_Clavicle_Ctrl", "R_Clavicle_Ctrl", "Chest_Ctrl", True, (-14.0, 146.0, 0.0), (14.0, 6.0, 10.0), 1, 5),
            # Visible IK Arms & Legs
            RawCurveNode("|Main_Ctrl|L_Hand_IK_Ctrl", "L_Hand_IK_Ctrl", "Main_Ctrl", True, (52.0, 108.0, 0.0), (12.0, 12.0, 12.0), 1, 1),
            RawCurveNode("|Main_Ctrl|L_Elbow_PV_Ctrl", "L_Elbow_PV_Ctrl", "Main_Ctrl", True, (34.0, 124.0, -35.0), (6.0, 6.0, 6.0), 1, 1),
            RawCurveNode("|Main_Ctrl|R_Hand_IK_Ctrl", "R_Hand_IK_Ctrl", "Main_Ctrl", True, (-52.0, 108.0, 0.0), (12.0, 12.0, 12.0), 1, 1),
            RawCurveNode("|Main_Ctrl|R_Elbow_PV_Ctrl", "R_Elbow_PV_Ctrl", "Main_Ctrl", True, (-34.0, 124.0, -35.0), (6.0, 6.0, 6.0), 1, 1),
            RawCurveNode("|Main_Ctrl|L_Foot_IK_Ctrl", "L_Foot_IK_Ctrl", "Main_Ctrl", True, (14.0, 5.0, 4.0), (14.0, 8.0, 26.0), 1, 1),
            RawCurveNode("|Main_Ctrl|L_Knee_PV_Ctrl", "L_Knee_PV_Ctrl", "Main_Ctrl", True, (14.0, 48.0, 42.0), (6.0, 6.0, 6.0), 1, 1),
            RawCurveNode("|Main_Ctrl|R_Foot_IK_Ctrl", "R_Foot_IK_Ctrl", "Main_Ctrl", True, (-14.0, 5.0, 4.0), (14.0, 8.0, 26.0), 1, 1),
            RawCurveNode("|Main_Ctrl|R_Knee_PV_Ctrl", "R_Knee_PV_Ctrl", "Main_Ctrl", True, (-14.0, 48.0, 42.0), (6.0, 6.0, 6.0), 1, 1),
            # Hidden FK arm controls (must be skipped!)
            RawCurveNode("|Main_Ctrl|L_Shoulder_FK_Ctrl", "L_Shoulder_FK_Ctrl", "Main_Ctrl", False, (24.0, 140.0, 0.0), (14.0, 14.0, 14.0), 1, 2),
            RawCurveNode("|Main_Ctrl|L_Elbow_FK_Ctrl", "L_Elbow_FK_Ctrl", "L_Shoulder_FK_Ctrl", False, (38.0, 124.0, 0.0), (12.0, 12.0, 12.0), 1, 3),
            # Secondary tweak control (visible, but AI prompt instructs to ignore secondaries)
            RawCurveNode("|Main_Ctrl|L_Bendy_Tweak_01_Ctrl", "L_Bendy_Tweak_01_Ctrl", "Main_Ctrl", True, (30.0, 132.0, 0.0), (4.0, 4.0, 4.0), 1, 2),
        ]

    def get_selection(self) -> List[str]:
        return list(self._selection)

    def select_controls(
        self,
        controls: List[str],
        namespace: str = "",
        mode: str = "replace",
    ) -> List[str]:
        formatted = [f"{namespace}:{c.split(':')[-1]}" if namespace else c for c in controls]
        if mode == "add":
            for item in formatted:
                if item not in self._selection:
                    self._selection.append(item)
        elif mode == "toggle":
            for item in formatted:
                if item in self._selection:
                    self._selection.remove(item)
                else:
                    self._selection.append(item)
        else:
            self._selection = list(formatted)
        return list(self._selection)

    def clear_selection(self) -> None:
        self._selection = []

    def list_namespaces(self) -> List[str]:
        return list(self._namespaces)

    def get_current_scene_path(self) -> str:
        return self._scene_path

    def collect_curve_nodes(self, root_controller: str) -> List[RawCurveNode]:
        root_clean = root_controller.split("|")[-1]
        matched = [
            n for n in self._nodes
            if root_clean == n.short_name or f"|{root_clean}|" in n.full_path
        ]
        if not matched:
            raise ValueError(f"Root controller not found in mock scene: {root_controller!r}")
        return matched

    def read_rig(self, roots: List[str]) -> Dict[str, Any]:
        from kallos.picker.core.rig_reader import evidence_of_nodes

        return evidence_of_nodes(self._nodes)


_DEFAULT_BACKEND: Optional[BaseMayaBackend] = None


def get_maya_backend() -> BaseMayaBackend:
    """Return a singleton Maya2025Backend in Maya, or MockMayaBackend outside Maya."""
    global _DEFAULT_BACKEND
    if _DEFAULT_BACKEND is None:
        if is_maya_environment():
            _DEFAULT_BACKEND = Maya2025Backend()
        else:
            _DEFAULT_BACKEND = MockMayaBackend()
    return _DEFAULT_BACKEND
