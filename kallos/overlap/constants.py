"""ApexOverlap constants, enums, and Maya 2022-2027 configuration metadata."""

from __future__ import annotations

from enum import Enum

TOOL_NAME = "ApexOverlap"
TOOL_TITLE = "ApexOverlap — Maya Pro"
TOOL_VERSION = "2.0.0"
MIN_MAYA_VERSION = 2022
WORKSPACE_CONTROL_NAME = "ApexOverlapWorkspaceControl"
PLUGIN_FILENAME = "kallos_overlap_solver.py"
SOLVER_NODE_TYPE = "kallosOverlapSolver"
WIND_NODE_TYPE = "apexWindController"

SCENE_STORAGE_NODE = "apexOverlap_ChainLibrary"
PREVIEW_GROUP_NAME = "apexOverlap_LivePreview_GRP"
COLLIDER_GROUP_NAME = "apexOverlap_Colliders_GRP"
WIND_GROUP_NAME = "apexOverlap_WindRig_GRP"
JIGGLE_GROUP_NAME = "apexOverlap_JiggleRigs_GRP"
AUX_GROUP_NAME = "apexOverlap_AuxControls_GRP"
DEFAULT_ANIM_LAYER_PREFIX = "ApexOverlap"
DEFAULT_SELECTION_SET_PREFIX = "ApexOverlap_Set"

ROTATE_ORDERS = ("xyz", "yzx", "zxy", "xzy", "yxz", "zyx")
ROTATE_ORDER_TO_INDEX = {name: idx for idx, name in enumerate(ROTATE_ORDERS)}

AIM_AXIS_OVERRIDES = ("auto", "+X", "-X", "+Y", "-Y", "+Z", "-Z")


class SolverMode(str, Enum):
    """Available overlapping / secondary motion engines."""

    KINETIC = "kinetic"          # Non-dynamic Overlapper+ engine (explosion-proof)
    SPRING = "spring"            # 2nd-order Quaternion Spring-Damper engine
    VERLET = "verlet"            # Spring motion + sphere / capsule / mesh colliders
    ATTR_SPRING = "attr_spring"  # Arbitrary channel / blendshape spring filter
    STAGGER = "stagger"          # Time-offsetter key stagger down hierarchy


class BakeTarget(str, Enum):
    """Where baked overlapping keyframes are written."""

    NEW_LAYER_OVERRIDE = "new_layer_override"
    NEW_LAYER_ADDITIVE = "new_layer_additive"
    ACTIVE_LAYER = "active_layer"
    BASE_ANIMATION = "base_animation"


class ColliderType(str, Enum):
    """Supported collision primitive types."""

    FLOOR = "floor"
    SPHERE = "sphere"
    CAPSULE = "capsule"
    MESH = "mesh"


class FalloffMode(str, Enum):
    """Vertex weight falloff distance metric for Surface Jiggle / Fake Muscle rigs."""

    SURFACE = "surface"  # Geodesic shortest-path distance along mesh edges
    VOLUME = "volume"    # 3D Euclidean sphere distance


class FalloffCurve(str, Enum):
    """Falloff taper profile from 1.0 (seed) to 0.0 (radius boundary)."""

    SPLINE = "spline"    # Smooth S-bell cubic Hermite (3t^2 - 2t^3)
    SMOOTH = "smooth"    # Cosine ease 0.5*(1 + cos(pi*d))
    LINEAR = "linear"    # Linear 1 - d
    NONE = "none"        # Constant 1.0 within radius (hard selection)


class ControlShape(str, Enum):
    """NURBS curve controller presets for Jiggle & Auxiliary Overlap controls."""

    SPHERE = "sphere"
    CUBE = "cube"
    DIAMOND = "diamond"
    CIRCLE = "circle"
    CROSS = "cross"


class RampPreset(str, Enum):
    """Built-in chain falloff curve profiles."""

    EASE_IN = "ease_in"          # Stiff root -> loose tip (most natural for hair/tails)
    LINEAR_UP = "linear_up"      # Linear ramp 0.3 -> 1.0
    UNIFORM = "uniform"          # Constant 1.0 along entire chain
    S_CURVE = "s_curve"          # Smooth S-curve transition
    BELL = "bell"                # Peak in middle, calmer root and tip
    TIP_HEAVY = "tip_heavy"      # Very stiff base, dramatic tip whip
    ROOT_HEAVY = "root_heavy"    # Stronger at root, tapering off to tip
