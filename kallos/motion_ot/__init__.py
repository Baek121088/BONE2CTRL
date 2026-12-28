"""오버랩 for Autodesk Maya."""
HAS_TRAIL = True
_window = None


def show():
    global _window
    from .ui import Panel, maya_window, shiboken
    if _window is None or not shiboken.isValid(_window):
        _window = Panel(maya_window())
    _window.showNormal()
    _window.raise_()
    _window.activateWindow()
    return _window

