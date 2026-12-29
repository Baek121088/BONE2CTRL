# -*- coding: utf-8 -*-
"""Colors of the controls by side, the way 3ds Max colors a Biped: the character's left is blue, its right is green."""

LEFT, RIGHT, CENTER = (0.16, 0.42, 1.0), (0.10, 0.76, 0.20), (1.0, 0.88, 0.18)
SIDE = {"L": LEFT, "R": RIGHT, "C": CENTER}
# Lighter, for what lies on or inside other controls of the same side: FK rings and fingers.
SOFT = {"L": (0.38, 0.72, 1.0), "R": (0.50, 0.94, 0.40), "C": CENTER}
SHOULDER = {"L": (0.28, 0.58, 1.0), "R": (0.30, 0.86, 0.32), "C": CENTER}
