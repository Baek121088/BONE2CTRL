# -*- coding: utf-8 -*-
"""Finding Blender and Unreal Engine, and letting them put the exported files together."""
import glob
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys

from .. import settings
from ..i18n import T

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = {"blender": "blender_build.py", "unreal": "unreal_import.py"}
OLDEST = (4, 2)
WINDOWS = sys.platform.startswith("win")


def add_script(target, folder):
    shutil.copyfile(os.path.join(HERE, SCRIPTS[target]), os.path.join(folder, SCRIPTS[target]))


def _environment():
    """Maya's Python, Qt and color settings must not reach another program."""
    env = {}
    for k, v in os.environ.items():
        if k.upper() not in ("PYTHONHOME", "PYTHONPATH", "OCIO", "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "PYTHONSTARTUP") and \
                not k.upper().startswith(("QT_", "MAYA_", "QML")):
            env[k] = v
    return env


class Stopped(RuntimeError):
    """The user pressed Esc."""


class _Esc(object):
    """Has the user pressed Esc since? Maya knows."""

    def __enter__(self):
        self.watch = None
        try:
            from maya import cmds
            import maya.OpenMaya as om1
            if not cmds.about(batch=True):
                self.watch = om1.MComputation()
                self.watch.beginComputation()
        except Exception:  # noqa - then there is no Esc
            self.watch = None
        return self

    def pressed(self):
        return bool(self.watch and self.watch.isInterruptRequested())

    def __exit__(self, *_):
        if self.watch:
            self.watch.endComputation()


def run(command, limit, log=None, silence=None):
    """(exit code, output). The window of Maya keeps breathing. `silence`: seconds without a word after which the program
    counts as stuck."""
    import tempfile
    import time

    with tempfile.TemporaryFile() as out:
        flags = {"creationflags": 0x08000000} if WINDOWS else {}  # no console window
        p = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, env=_environment(), **flags)
        end, said, last = time.time() + limit, 0, time.time()
        try:
            with _Esc() as esc:
                while p.poll() is None:
                    now, size = time.time(), os.fstat(out.fileno()).st_size
                    if size != said:
                        said, last = size, now
                    if esc.pressed():
                        raise Stopped(T("Stopped. The exported files are in the folder."))
                    if now > end or (silence and now - last > silence):
                        raise RuntimeError(T("The other program did not finish in time."))
                    time.sleep(0.05)
                    _breathe()
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
            if log:
                out.seek(0)
                with open(log, "wb") as f:
                    shutil.copyfileobj(out, f)
        out.seek(0)
        text = out.read().decode("utf-8", "replace")
    return p.returncode, text


def _arrived(report, answer):
    """What the script in the other program found out, as warnings."""
    if answer.get("unmatched"):
        report["warnings"].append(T("Without a material: {}").format(", ".join(answer["unmatched"][:5])))
    report["warnings"] += [T(w) for w in answer.get("warnings", [])]
    if answer.get("kept"):
        names = answer["kept"]
        report["warnings"].append(T("You changed these in Unreal, so they stay as they are: {}").format(
            ", ".join(names[:5]) + (" (+{})".format(len(names) - 5) if len(names) > 5 else "")))
    report["shot"] = answer.get("shot")
    report["checked"] = answer.get("apart")


def _breathe():
    try:
        from maya import cmds
        from ..qt_compat import QtCore, QtWidgets, qt_enum
        if not cmds.about(batch=True):
            QtWidgets.QApplication.processEvents(qt_enum(QtCore.QEventLoop, "ProcessEventsFlag", "ExcludeUserInputEvents"))
    except Exception:  # noqa - only drawing
        pass


# -- Blender ---------------------------------------------------------------------------------------------------
def _registry(root, key):
    """(values, names of the keys below)"""
    import winreg

    values, below = {}, []
    try:
        with winreg.OpenKey(getattr(winreg, root), key) as k:
            for i in range(winreg.QueryInfoKey(k)[1]):
                n, v, _ = winreg.EnumValue(k, i)
                values[n] = v
            for i in range(winreg.QueryInfoKey(k)[0]):
                below.append(winreg.EnumKey(k, i))
    except OSError:
        pass
    return values, below


def blender_program(path):
    """The program itself for what the user picked: the program, its launcher, its folder or the Mac app."""
    if not path:
        return None
    path = os.path.normpath(path)
    tries = [path]
    if os.path.basename(path).lower() == "blender-launcher.exe":
        tries = [os.path.join(os.path.dirname(path), "blender.exe")]
    elif path.endswith(".app"):
        tries = [os.path.join(path, "Contents", "MacOS", "Blender")]
    elif os.path.isdir(path):
        tries = [os.path.join(path, n) for n in ("blender.exe", "blender", "Blender.app/Contents/MacOS/Blender")]
    for t in tries:
        if os.path.isfile(t) and "blender" in os.path.basename(t).lower():
            return t
    return None


def _candidates():
    if WINDOWS:
        _, names = _registry("HKEY_CLASSES_ROOT", "")
        for n in sorted((n for n in names if n.lower().startswith(("blender.", "blendfile"))), reverse=True):
            command = _registry("HKEY_CLASSES_ROOT", n + r"\shell\open\command")[0].get("", "")
            m = re.match(r'"([^"]+)"|(\S+)', command or "")
            if m:
                yield m.group(1) or m.group(2)
        for base in ("ProgramFiles", "ProgramW6432", "LOCALAPPDATA"):
            root = os.environ.get(base)
            if root:
                for d in ("Blender Foundation", "Programs/Blender Foundation"):
                    for p in glob.glob(os.path.join(root, d, "*", "blender.exe")):
                        yield p
        for steam in (r"C:\Program Files (x86)\Steam", os.path.join(os.environ.get("ProgramFiles", ""), "Steam")):
            yield os.path.join(steam, "steamapps", "common", "Blender", "blender.exe")
    elif sys.platform == "darwin":
        for p in glob.glob("/Applications/Blender*.app") + glob.glob(os.path.expanduser("~/Applications/Blender*.app")):
            yield p
    else:
        for p in glob.glob("/opt/blender*/blender") + ["/usr/bin/blender", "/snap/bin/blender"]:
            yield p
    for d in os.environ.get("PATH", "").split(os.pathsep):
        yield os.path.join(d.strip('"'), "blender.exe" if WINDOWS else "blender")


_versions = {}


def blender_version(program):
    """(5, 3), or None when this does not start."""
    key = (program, os.path.getmtime(program)) if program and os.path.isfile(program) else None
    if not key:
        return None
    if key not in _versions:
        try:
            _, text = run([program, "--background", "--factory-startup", "--version"], 60)
            m = re.search(r"Blender (\d+)\.(\d+)", text)
            _versions[key] = (int(m.group(1)), int(m.group(2))) if m else None
        except (OSError, RuntimeError):
            _versions[key] = None
    return _versions[key]


def find_blender():
    """The program chosen by the user, else the newest one on this computer, else None."""
    chosen = blender_program(settings.get("blender_path"))
    if chosen:
        return chosen
    found, seen = [], set()
    for path in _candidates():
        program = blender_program(path)
        key = os.path.normcase(program) if program else None
        if program and key not in seen:
            seen.add(key)
            version = blender_version(program)
            if version:
                found.append((version, program))
    return max(found)[1] if found else None


def _answer(folder):
    """What the script in the other program wrote about its work."""
    try:
        with io.open(os.path.join(folder, "result.json"), encoding="utf-8") as f:
            return json.load(f)
    except (IOError, OSError, ValueError):
        return None


def _forget(folder):
    try:
        os.remove(os.path.join(folder, "result.json"))
    except OSError:
        pass


def _mark(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()
    except (IOError, OSError):
        return None


def made_before(folder):
    """{.blend: mark} of the files that an earlier export left in this folder; scene.json keeps it."""
    try:
        with io.open(os.path.join(folder, "scene.json"), encoding="utf-8") as f:
            return dict(json.load(f).get("made") or {})
    except (IOError, OSError, ValueError, AttributeError, TypeError):
        return {}


def _free_blend(folder, name):
    """A .blend that is not there yet, or one that nobody has changed since it was made."""
    known, n = made_before(folder), 1
    while True:
        file = name + ("_{}".format(n) if n > 1 else "") + ".blend"
        path = os.path.join(folder, file)
        if not os.path.exists(path) or known.get(file) and known[file] == _mark(path):
            return path
        n += 1


def _remember_blend(folder, blend):
    if not os.path.isfile(blend):
        return
    path = os.path.join(folder, "scene.json")
    with io.open(path, encoding="utf-8") as f:
        data = json.load(f)
    data["made"] = dict(data.get("made") or {}, **{os.path.basename(blend): _mark(blend)})
    with open(path, "wb") as f:
        f.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))


def make_blend(report, program):
    """Add the .blend to the report, or say why there is none; the files are there in any case."""
    folder = report["folder"]
    by_hand = T("Open Blender, go to Scripting, open blender_build.py from the folder and press Run.")
    if not program:
        report["warnings"].append(T("Blender was not found. Choose it on this page.") + " " + by_hand)
        return
    version = blender_version(program)
    if not version or version < OLDEST:
        report["warnings"].append(T("Blender {} or newer is needed.").format("%d.%d" % OLDEST) + " " + by_hand)
        return
    blend = _free_blend(folder, report["name"])
    _forget(folder)
    log = os.path.join(folder, "log.txt")
    try:
        _, text = run([program, "--background", "--factory-startup", "--python-exit-code", "3", "--python",
                       os.path.join(folder, SCRIPTS["blender"]), "--", folder, blend], 3600, log, 1200)
        _remember_blend(folder, blend)
    except Stopped as e:
        _remember_blend(folder, blend)  # a half-made file is ours too
        report["warnings"].append(str(e))
        return
    except (OSError, RuntimeError) as e:
        _remember_blend(folder, blend)
        report["warnings"].append(T("Blender could not make the file: {}").format(e) + " " + by_hand)
        return
    answer = _answer(folder)
    if not answer or not answer.get("ok"):
        why = (answer or {}).get("error") or T("see log.txt in the folder")
        report["warnings"].append(T("Blender could not make the file: {}").format(why) + " " + by_hand)
        return
    _forget(folder)
    os.remove(log)
    report["result"], report["program"] = blend, program
    _arrived(report, answer)
    first = report["name"] + ".blend"
    if os.path.basename(blend) != first:
        report["warnings"].append(T("You changed {} in Blender, so it stays as it is. The new file is {}.").format(
            first, os.path.basename(blend)))
        if report["shape"] == "exact":  # it reads the Alembic file next to it
            report["warnings"].append(T("The motion in {} is the new one too. Only its frame range is the old one.").format(first))
    if answer.get("apart") is not None and answer["apart"] > max(0.1, 2.0 * (report["apart"] or 0.0)):
        report["warnings"].append(T("In Blender the character differs from Maya by up to {:.2f} cm.").format(answer["apart"]))


# -- Unreal Engine ----------------------------------------------------------------------------------------------
def engines():
    """{version or id: folder} of the installed engines."""
    out = {}
    if WINDOWS:
        base = r"SOFTWARE\EpicGames\Unreal Engine"
        for v in _registry("HKEY_LOCAL_MACHINE", base)[1]:
            place = _registry("HKEY_LOCAL_MACHINE", base + "\\" + v)[0].get("InstalledDirectory")
            if place:
                out[v] = os.path.normpath(place)
        for k, place in _registry("HKEY_CURRENT_USER", r"Software\Epic Games\Unreal Engine\Builds")[0].items():
            out[k] = os.path.normpath(place)
        listing = os.path.join(os.environ.get("ProgramData", ""), "Epic", "UnrealEngineLauncher", "LauncherInstalled.dat")
    else:
        listing = os.path.expanduser("~/Library/Application Support/Epic/UnrealEngineLauncher/LauncherInstalled.dat")
        for p in glob.glob("/Users/Shared/Epic Games/UE_*"):
            out[p.rsplit("_", 1)[1]] = p
    try:
        with io.open(listing, encoding="utf-8-sig") as f:
            for row in json.load(f).get("InstallationList", []):
                if re.match(r"UE_\d", row.get("AppName", "")):
                    out.setdefault(row["AppName"][3:], os.path.normpath(row["InstallLocation"]))
    except (IOError, OSError, ValueError):
        pass
    return {k: v for k, v in out.items() if editor(v)}


def editor(engine):
    """The editor without a window."""
    folder = os.path.join(engine, "Engine", "Binaries")
    for p in ("Win64/UnrealEditor-Cmd.exe", "Mac/UnrealEditor-Cmd", "Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor", "Linux/UnrealEditor-Cmd",
              "Linux/UnrealEditor"):
        if os.path.isfile(os.path.join(folder, p)):
            return os.path.normpath(os.path.join(folder, p))
    return None


def engine_of(project):
    """Folder of the engine a project belongs to, or None."""
    try:
        with io.open(project, encoding="utf-8-sig") as f:
            wanted = str(json.load(f).get("EngineAssociation", ""))
    except (IOError, OSError, ValueError):
        raise RuntimeError(T("This is no Unreal project: {}").format(project))
    if not wanted:  # the project lives inside the engine
        place = os.path.dirname(os.path.abspath(project))
        while place != os.path.dirname(place):
            if editor(place):
                return place
            place = os.path.dirname(place)
        return None
    if re.match(r"\.\.?[\\/]", wanted):
        place = os.path.normpath(os.path.join(os.path.dirname(project), wanted))
        return place if editor(place) else None
    return engines().get(wanted)


def engine_version(engine):
    try:
        with io.open(os.path.join(engine, "Engine", "Build", "Build.version"), encoding="utf-8-sig") as f:
            v = json.load(f)
        return v["MajorVersion"], v["MinorVersion"]
    except (IOError, OSError, ValueError, KeyError):
        return 5, 0


def recent_projects():
    """The Unreal 5 projects opened last on this computer, the newest first."""
    base = os.environ.get("LOCALAPPDATA", "") if WINDOWS else os.path.expanduser("~/Library/Application Support/Epic")
    found = {}
    for ini in glob.glob(os.path.join(base, "UnrealEngine", "5.*", "Saved", "Config", "*Editor", "EditorSettings.ini")):
        try:
            with open(ini, "rb") as f:
                raw = f.read()
        except (IOError, OSError):
            continue
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "replace")
        for path, when in re.findall(r'ProjectName="([^"]+\.uproject)"(?:,LastOpenTime=([\d.\-]+))?', text):
            path = os.path.normpath(path)
            if os.path.isfile(path):
                found[path] = max(when, found.get(path, ""))
    return sorted(found, key=lambda p: found[p], reverse=True)


def show(path, program=None):
    """Open a folder or a file the way a double click does, or with a program."""
    if program:
        subprocess.Popen([program, path], env=_environment(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    elif WINDOWS:
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path], env=_environment())


def is_open(project):
    """Is an editor running with this project? The editor keeps the log of the project open."""
    if not WINDOWS:
        try:
            text = subprocess.check_output(["ps", "-axo", "command"]).decode("utf-8", "replace")
        except (OSError, subprocess.CalledProcessError):
            return False
        return any("UnrealEditor" in row and os.path.basename(project) in row for row in text.splitlines())
    name = os.path.splitext(os.path.basename(project))[0]
    log = os.path.join(os.path.dirname(project), "Saved", "Logs", name + ".log")
    if not os.path.isfile(log):
        return False
    try:
        os.rename(log, log)  # refused while the editor has it open
        return False
    except OSError:
        return True


def unreal_by_hand():
    return T("In Unreal: Tools > Execute Python Script, choose unreal_import.py from the folder (turn on the Python Editor "
             "Script Plugin first).")


def fill_project(report, project):
    """Import into a closed project. The files stay in the folder for doing it by hand."""
    folder = report["folder"]
    by_hand = unreal_by_hand()
    engine = engine_of(project)
    if engine and engine_version(engine) < (5, 0):
        report["warnings"].append(T("This project belongs to Unreal Engine 4. Version 5 is needed."))
        return
    if not engine:
        report["warnings"].append(T("The Unreal Engine of this project was not found.") + " " + by_hand)
        return
    if is_open(project):
        report["warnings"].append(T("The project is open in Unreal. Close it and export again, or do it there.") + " " + by_hand)
        return
    _forget(folder)
    log = os.path.join(folder, "log.txt")
    script = os.path.join(folder, SCRIPTS["unreal"])
    try:
        _, text = run([editor(engine), os.path.normpath(project), "-run=pythonscript", "-script=" + script,
                       "-EnablePlugins=PythonScriptPlugin,EditorScriptingUtilities,SequencerScripting", "-unattended", "-nosplash",
                       "-AllowCommandletRendering", "-stdout", "-FullStdOutLogOutput"], 7200, log, 1200)
    except Stopped as e:
        report["warnings"].append(str(e))
        return
    except (OSError, RuntimeError) as e:
        report["warnings"].append(T("Unreal could not import the files: {}").format(e) + " " + by_hand)
        return
    answer = _answer(folder)
    if not answer or not answer.get("ok"):
        why = (answer or {}).get("error") or T("see log.txt in the folder")
        report["warnings"].append(T("Unreal could not import the files: {}").format(why) + " " + by_hand)
        return
    _forget(folder)
    os.remove(log)
    report["result"], report["content"] = project, answer.get("content")
    _arrived(report, answer)
    if report["checked"] is not None and report["checked"] > 0.1:
        report["warnings"].append(T("In Unreal the bones differ from Maya by up to {:.2f} cm.").format(report["checked"]))
