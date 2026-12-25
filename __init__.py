# -*- coding: utf-8 -*-
"""Makes `import BONE2CTRL; BONE2CTRL.show()` work in a new Maya session.

Maya looks for modules in its scripts folder, where BONE2CTRL is a folder. Without this file Python
takes that folder for an empty package that has no show().
"""

import importlib.util as _util
import os as _os
import sys as _sys

_spec = _util.spec_from_file_location(
    "BONE2CTRL", _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "BONE2CTRL.py"))
_module = _util.module_from_spec(_spec)
_sys.modules[__name__] = _sys.modules["BONE2CTRL"] = _module
_spec.loader.exec_module(_module)
