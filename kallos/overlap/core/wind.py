"""3D Viewport keyable Wind Direction Arrow controller for Maya 2025."""

from __future__ import annotations

from ..constants import WIND_GROUP_NAME


def create_wind_arrow_rig(
    name: str = "apexWind_CTRL",
    strength: float = 2.0,
    frequency: float = 1.5,
    turbulence: float = 0.35,
    scale: float = 10.0,
) -> str:
    """Create a 3D viewport NURBS wind arrow pointing along local +Z with keyable wind attrs."""
    import maya.cmds as cmds

    if not cmds.objExists(WIND_GROUP_NAME):
        grp = cmds.group(empty=True, name=WIND_GROUP_NAME)
    else:
        grp = WIND_GROUP_NAME

    s = float(scale)
    # Bold 3D arrow silhouette pointing along +Z
    arrow_pts = [
        (0.0, 0.0, -0.5 * s),
        (0.18 * s, 0.0, -0.5 * s),
        (0.18 * s, 0.0, 0.35 * s),
        (0.42 * s, 0.0, 0.35 * s),
        (0.0, 0.0, 1.0 * s),
        (-0.42 * s, 0.0, 0.35 * s),
        (-0.18 * s, 0.0, 0.35 * s),
        (-0.18 * s, 0.0, -0.5 * s),
        (0.0, 0.0, -0.5 * s),
    ]
    ctrl = cmds.curve(name=name, degree=1, point=arrow_pts)
    ctrl = cmds.parent(ctrl, grp)[0]

    # Add a vertical fin shape parented into the same transform for clear 3D readability
    fin_pts = [
        (0.0, 0.0, -0.5 * s),
        (0.0, 0.25 * s, 0.35 * s),
        (0.0, 0.0, 1.0 * s),
        (0.0, -0.25 * s, 0.35 * s),
        (0.0, 0.0, -0.5 * s),
    ]
    fin_tmp = cmds.curve(degree=1, point=fin_pts)
    fin_shape = cmds.listRelatives(fin_tmp, shapes=True, fullPath=True)[0]
    cmds.parent(fin_shape, ctrl, relative=True, shape=True)
    cmds.delete(fin_tmp)

    # Color all shapes bright sky-cyan (Maya index color 18)
    for sh in cmds.listRelatives(ctrl, shapes=True, fullPath=True) or []:
        cmds.setAttr(f"{sh}.overrideEnabled", 1)
        cmds.setAttr(f"{sh}.overrideColor", 18)

    # Custom keyable wind attributes directly in Maya Channel Box
    cmds.addAttr(ctrl, ln="apexWindRig", at="bool", dv=True)
    cmds.addAttr(ctrl, ln="windStrength", at="double", dv=strength, min=0.0, keyable=True)
    cmds.addAttr(ctrl, ln="windFrequency", at="double", dv=frequency, min=0.05, keyable=True)
    cmds.addAttr(ctrl, ln="windTurbulence", at="double", dv=turbulence, min=0.0, max=2.0, keyable=True)

    cmds.select(ctrl, replace=True)
    return ctrl


def is_wind_rig(node: str) -> bool:
    import maya.cmds as cmds

    return bool(node and cmds.objExists(node) and cmds.attributeQuery("apexWindRig", node=node, exists=True))
