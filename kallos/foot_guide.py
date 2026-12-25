"""Optional foot guides for the Quick Menu.

The rig finds the heel, toe tip, shoe edges and toe joint by itself. These guides show what it
found as a simple outline under each shoe, so that anyone can slide a wrong point into place.
They set WHERE the foot rolls. The height of the sole is measured from the mesh either way.
"""

import contextlib

from maya import cmds

from . import character
from . import limb_rig as limb
from . import motion
from .i18n import T
from .math_utils import short_name

SOLE_CAMERA = "Kallos_sole_camera"
_VIEW = {}  # model panel -> (camera, {display option: value}) it showed before
_PLAIN = {"joints": False, "grid": False, "displayAppearance": "smoothShaded"}


@contextlib.contextmanager
def _view_only():
    """Looking around is not a scene edit: keep it out of Ctrl+Z and keep the redo steps."""
    recording = cmds.undoInfo(q=True, state=True)
    if recording:
        cmds.undoInfo(stateWithoutFlush=False)
    try:
        yield
    finally:
        if recording:
            cmds.undoInfo(stateWithoutFlush=True)


def _name(side):
    return T("left foot") if side == "L" else T("right foot")


def _root(node):
    return "|" + cmds.ls(node, long=True)[0].split("|")[1]


def feet(detection=None):
    """{"L"/"R": (guide owner, detected leg or None)}. A finished rig comes before the skeleton."""
    rigs = [n["node"] for n in limb.list_ball_roll_controls() if limb.foot_pivot_controls(n["node"])]
    people = character.find() if rigs else []
    if len(people) > 1:
        # The feet of the detected character, not those of a rig on somebody else.
        me = next((p for p in people if (detection or {}).get("top_root") in p), None) or character.meant(people)
        if me:
            rigs = [n for n in rigs if set(character._joints_meant(cmds.ls(n, long=True)[0])) & set(me)]
    if len({_root(n) for n in rigs}) > 1:
        chosen = {_root(n) for n in cmds.ls(selection=True, long=True) or []}
        rigs = [n for n in rigs if _root(n) in chosen]
        if not rigs:
            raise ValueError(T("There are several rigs in the scene. Select any control of the character first."))
    out = {}
    for foot in rigs:
        side = "L" if limb._foot_shape_info(foot)[3] >= 0 else "R"
        out.setdefault(side, (cmds.ls(foot, long=True)[0], None))
    if out:
        return out
    for side, leg in ((detection or {}).get("legs") or {}).items():
        if leg and cmds.objExists(leg["end"]):
            out[side] = (leg["end"], leg)
    return out


def state(detection=None):
    """("none" | "ready" | "build" | "apply") for the status line and the buttons."""
    try:
        found = feet(detection)
    except ValueError:
        return "ready"
    if not found:
        return "none"
    if not any(motion.guides(owner) for owner, _leg in found.values()):
        return "ready"
    return "build" if any(leg for _owner, leg in found.values()) else "apply"


def _ready(foot):
    """Plain-language version of the checks that placing pivots needs."""
    if motion.space_lock(foot):
        raise ValueError(T("Unlock the foot first (Arms & Legs page), then try again."))
    try:
        motion.check_neutral(foot)
    except ValueError:
        raise ValueError(T("Set the roll and bank sliders of both feet back to 0 first, then try again."))


def create(detection=None):
    found = feet(detection)
    if not found:
        raise ValueError(T("No legs found. Import a character first."))
    for owner, leg in found.values():
        if leg is None:
            _ready(owner)
    for owner, leg in found.values():
        for bone in [leg["end"]] if leg else character._joints_meant(owner)[:1]:
            character.fix_meshes(character.bones_of(bone))  # the shoes are measured from the mesh
    for side, (owner, leg) in found.items():
        motion.make_guides(owner, leg, floor_only=True, title=_name(side))
    owner = found.get("L", next(iter(found.values())))[0]
    cmds.select(motion.guides(owner)["ToeTip"])  # one guide, so the first drag moves one guide
    try:
        cmds.setToolTo("moveSuperContext")
    except Exception:
        pass
    return len(found)


def _with_guides(detection):
    found = {s: owner for s, (owner, _leg) in feet(detection).items() if motion.guides(owner)}
    if not found:
        raise ValueError(T("Press 'Show foot guides' first."))
    return found


def copy_side(source, detection=None):
    """Mirror one foot's guides to the other foot."""
    target = "R" if source == "L" else "L"
    found = feet(detection)
    if source not in found or target not in found or not motion.guides(found[source][0]):
        raise ValueError(T("Press 'Show foot guides' first."))
    owner, leg = found[target]
    chosen = cmds.ls(selection=True, long=True)
    motion.make_guides(owner, leg, floor_only=True, title=_name(target))
    motion.guide_action(found[source][0], "Mirror", owner)
    cmds.select(chosen) if chosen else cmds.select(clear=True)


def reset(detection=None):
    for owner in _with_guides(detection).values():
        motion.guide_action(owner, "Reset")


def remove(detection=None):
    for owner, _leg in feet(detection).values():
        motion.delete_guides(owner)


def check(owner, side):
    """Stop obvious slips, such as the toe guide behind the heel guide."""
    items = motion.guides(owner)
    if any(k not in items for k in ("Heel", "ToeTip", "BankIn", "BankOut", "Ball")):
        raise ValueError(T("A foot guide was deleted. Remove the guides and show them again."))
    now = {k: motion.pos(g) for k, g in items.items()}
    rest = {k: motion.guide_rest(g) for k, g in items.items()}

    def across(p, a, b):
        return (p[b][0] - p[a][0], p[b][2] - p[a][2])

    for a, b, message in (("Heel", "ToeTip", T("The heel and toe guides of the {} are swapped or too close.")),
                          ("BankIn", "BankOut", T("The inner and outer guides of the {} are swapped or too close."))):
        v, r = across(now, a, b), across(rest, a, b)
        if v[0] * r[0] + v[1] * r[1] < 0.15 * (r[0] * r[0] + r[1] * r[1]):
            raise ValueError(message.format(_name(side)))


def check_all(detection=None):
    for side, (owner, _leg) in feet(detection).items():
        if motion.guides(owner):
            check(owner, side)


def apply(detection=None):
    """Move the pivots of a finished rig onto the guides."""
    found = _with_guides(detection)
    for side, owner in found.items():
        _ready(owner)
        check(owner, side)
    for owner in found.values():
        motion.apply_guides(owner)
    return len(found)


# -- looking at the soles from below ------------------------------------------------
def _model_panel():
    panels = [cmds.getPanel(withFocus=True)] + (cmds.getPanel(visiblePanels=True) or [])
    return next((p for p in panels if p and cmds.getPanel(typeOf=p) == "modelPanel"), None)


def viewing_soles():
    return bool(_VIEW) and cmds.objExists(SOLE_CAMERA)


def view_soles(detection=None):
    """Look straight up at both soles, toes at the top. Call again to go back."""
    if viewing_soles():
        restore_view()
        return False
    restore_view()  # the scene was replaced while looking: put the old display options back first
    pts = [motion.pos(g) for owner in _with_guides(detection).values() for g in motion.guides(owner).values()]
    panel = _model_panel()
    if not panel:
        raise ValueError(T("Click a 3D viewport first."))
    lo, hi = [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]
    size = max(hi[0] - lo[0], hi[2] - lo[2], 1.0e-3)
    before = cmds.modelPanel(panel, q=True, camera=True)
    options = {k: cmds.modelEditor(panel, q=True, **{k: True}) for k in _PLAIN}
    keep = cmds.ls(selection=True, long=True)
    with _view_only():
        cam, shape = cmds.camera(orthographic=True, orthographicWidth=size * 1.7)
        cam = cmds.rename(cam, SOLE_CAMERA)
        shape = cmds.listRelatives(cam, shapes=True, fullPath=True)[0]
        cmds.setAttr(shape + ".nearClipPlane", size * 0.01)
        cmds.setAttr(shape + ".farClipPlane", size * 3.35)  # only the shoes, nothing above them
        cmds.setAttr(cam + ".translate", (lo[0] + hi[0]) / 2.0, lo[1] - size * 3.0, (lo[2] + hi[2]) / 2.0)
        cmds.setAttr(cam + ".rotateX", 90.0)
        cmds.setAttr(cam + ".visibility", False)
        cmds.modelPanel(panel, e=True, camera=cam)
        cmds.modelEditor(panel, e=True, **_PLAIN)
        cmds.select(keep) if keep else cmds.select(clear=True)
    _VIEW.clear()
    _VIEW[panel] = (before, options)
    return True


def restore_view():
    with _view_only():
        for panel, (camera, options) in list(_VIEW.items()):
            if cmds.modelPanel(panel, exists=True):
                cmds.modelEditor(panel, e=True, **options)
                if viewing_soles():
                    cmds.modelPanel(panel, e=True, camera=camera if cmds.objExists(camera) else "persp")
        _VIEW.clear()
        if cmds.objExists(SOLE_CAMERA):  # also one that was saved with the scene
            for panel in cmds.getPanel(type="modelPanel") or []:
                if (cmds.modelPanel(panel, q=True, camera=True) or "").split("|")[-1] == SOLE_CAMERA:
                    cmds.modelPanel(panel, e=True, camera="persp")
                    cmds.modelEditor(panel, e=True, joints=True, grid=True)
            cmds.delete(SOLE_CAMERA)


def refresh_view(detection=None):
    """Go back to the normal view when the guides are gone (undo, new scene)."""
    if _VIEW and (not viewing_soles() or state(detection) not in ("build", "apply")):
        restore_view()
