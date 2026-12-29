# -*- coding: utf-8 -*-
"""The AI programs that can drive the rig: Claude Code, Codex, Antigravity and OpenCode.

Each one uses the account the user is already signed in with. For one run it gets BONE2CTRL's tool server and
nothing else: its own file, shell and web tools are off, and the user's settings files are never written.
"""

import glob
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

from ..i18n import T
from .link import NAME

WINDOWS = sys.platform == "win32"
TOOL_SECONDS = 1800  # a big character can take minutes to build
TOKEN_VAR = "BONE2CTRL_TOKEN"
EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra")
_SAFE = re.compile(r"^[\w./:@+~\-\[\]]+$")  # model names end up on a command line


class Model(object):
    def __init__(self, ident, label="", efforts=(), default=""):
        self.id, self.label = ident, label or ident
        self.efforts = [e for e in EFFORTS if e in efforts] + [e for e in efforts if e not in EFFORTS]
        self.default = default


def _user(*parts):
    return os.path.join(os.path.expanduser("~"), *parts)


def _env(name, *parts):
    base = os.environ.get(name)
    return os.path.join(base, *parts) if base else ""


def _which(name, *places):
    found = shutil.which(name)
    if found:
        return found
    for pattern in places:
        for path in sorted(glob.glob(pattern), key=os.path.getmtime, reverse=True) if pattern else []:
            if os.path.isfile(path):
                return path
    return ""


def child_env(**extra):
    """The user's own environment, without what Maya adds for its Python and Qt."""
    drop = ("PYTHON", "QT_", "QML", "MAYA_", "CLAUDECODE", "CLAUDE_CODE_", "LD_LIBRARY_PATH", "DYLD_")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(drop)}
    maya = os.path.normcase(os.environ.get("MAYA_LOCATION") or "\0")
    env["PATH"] = os.pathsep.join(
        p for p in env.get("PATH", "").split(os.pathsep) if not os.path.normcase(p).startswith(maya))
    env.update(extra)
    return env


def _hidden():
    return {"creationflags": 0x08000000} if WINDOWS else {"start_new_session": True}  # no console window


def ask(argv, seconds=25, cwd=None):
    """Output of a short command, or '' when it fails."""
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=seconds, env=child_env(), cwd=cwd or os.path.expanduser("~"), **_hidden())
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


class Program(object):
    """One AI program. `command` returns (arguments, environment, text for its input).

    `guide` says how to work and `prompt` what to do now.
    """

    key = title = site = ""

    def find(self):
        return ""

    def models(self):
        return []

    def command(self, exe, folder, server, guide, prompt, model, effort):
        raise NotImplementedError

    def read(self, event):
        """[(kind, text)] of one line of output: text, more (goes on), think, error."""
        return []


class Claude(Program):
    key, title, site = "claude", "Claude Code", "https://code.claude.com"

    def find(self):
        return _which("claude", _user(".local", "bin", "claude.exe" if WINDOWS else "claude"),
                      _env("APPDATA", "npm", "claude.cmd"))

    def models(self):
        """The program has no command that lists its models, so the versions stand here. A name that is not in the
        list can be typed, and "always the newest" lets Claude Code choose, so an old list never locks anybody out."""
        levels = ("low", "medium", "high", "xhigh", "max")
        rows = [Model("claude-" + ident, label, levels) for ident, label in (
            ("opus-5-6", "Opus 5.6"), ("sonnet-5-6", "Sonnet 5.6"), ("haiku-5-5", "Haiku 5.5"),
            ("fable-5-2", "Fable 5.2"), ("opus-5-5", "Opus 5.5"), ("sonnet-5-5", "Sonnet 5.5"),
            ("fable-5-1", "Fable 5.1"), ("opus-5", "Opus 5"), ("sonnet-5", "Sonnet 5"), ("fable-5", "Fable 5"),
            ("opus-4-8", "Opus 4.8"))]
        newest = T("always the newest")
        return rows + [Model(m, "{} ({})".format(label, newest), levels) for m, label in (
            ("opus", "Opus"), ("sonnet", "Sonnet"), ("haiku", "Haiku"), ("fable", "Fable"))]

    def command(self, exe, folder, server, guide, prompt, model, effort):
        config = os.path.join(folder, "tools.json")
        _write(config, {"mcpServers": {NAME: {
            "type": "http", "url": server.url, "headers": {"Authorization": "Bearer ${%s}" % TOKEN_VAR}}}})
        args = [exe, "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
                "--mcp-config", config, "--strict-mcp-config", "--tools", "", "--allowedTools", "mcp__%s__*" % NAME,
                "--setting-sources", "", "--disable-slash-commands", "--no-session-persistence",
                "--system-prompt-file", os.path.join(folder, "guide.txt")]
        with open(args[-1], "w", encoding="utf-8") as f:
            f.write(guide)
        args += (["--model", model] if model else []) + (["--effort", effort] if effort else [])
        limit = str(TOOL_SECONDS * 1000)
        return args, {"MCP_TOOL_TIMEOUT": limit, "MCP_TIMEOUT": "60000"}, prompt

    def read(self, event):
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init" and event.get("model"):
            return [("model", str(event["model"]))]  # the version behind a name such as "opus"
        if kind == "stream_event":
            part = event.get("event") or {}
            delta = part.get("delta") or {}
            if part.get("type") == "content_block_delta":
                if delta.get("type") == "text_delta":
                    return [("more", delta.get("text", ""))]
                if delta.get("type") == "thinking_delta":
                    return [("think", delta.get("thinking", ""))]
            if part.get("type") == "content_block_stop":
                return [("end", "")]
        if kind == "result" and (event.get("is_error") or event.get("subtype") != "success"):
            return [("error", event.get("result") or " ".join(map(str, event.get("errors") or []))
                     or str(event.get("subtype")))]
        return []


class Codex(Program):
    key, title, site = "codex", "Codex", "https://developers.openai.com/codex/cli"

    def find(self):
        found = shutil.which("codex")
        if found:
            return found
        # The desktop app keeps several copies. Only one with its helper next to it can use tools.
        copies = glob.glob(_env("LOCALAPPDATA", "OpenAI", "Codex", "bin", "*", "codex.exe") or "\0")
        copies = [c for c in copies if os.path.isfile(os.path.join(os.path.dirname(c), "codex-code-mode-host.exe"))]
        if copies:
            return max(copies, key=os.path.getmtime)
        return _which("codex", _env("APPDATA", "npm", "codex.cmd"), "/opt/homebrew/bin/codex", "/usr/local/bin/codex")

    def models(self):
        try:
            with open(_user(".codex", "models_cache.json"), "r", encoding="utf-8") as f:
                rows = json.load(f).get("models") or []
        except (OSError, ValueError, AttributeError):
            return []
        return [Model(m["slug"], m.get("display_name"),
                      [e.get("effort") for e in m.get("supported_reasoning_levels") or [] if e.get("effort")],
                      m.get("default_reasoning_level") or "")
                for m in rows if m.get("slug") and m.get("visibility", "list") == "list"]

    def command(self, exe, folder, server, guide, prompt, model, effort):
        table = "mcp_servers.%s." % NAME
        options = [
            ("approval_policy", '"never"'), (table + "url", json.dumps(server.url)),
            (table + "bearer_token_env_var", json.dumps(TOKEN_VAR)), (table + "required", "true"),
            (table + "default_tools_approval_mode", '"approve"'), (table + "tool_timeout_sec", str(TOOL_SECONDS)),
        ]
        if effort:
            options.append(("model_reasoning_effort", json.dumps(effort)))
        args = [exe, "exec", "--json", "--ephemeral", "--ignore-user-config", "--ignore-rules",
                "--skip-git-repo-check", "-s", "read-only", "-C", folder] + (["-m", model] if model else [])
        for name, value in options:
            args += ["-c", "{}={}".format(name, value)]
        return args + ["-"], {}, guide + "\n" + prompt

    def read(self, event):
        kind, item = event.get("type"), event.get("item") or {}
        if kind == "item.completed":
            if item.get("type") == "agent_message":
                return [("text", item.get("text", ""))]
            if item.get("type") == "reasoning":
                return [("think", item.get("text", "")), ("end", "")]
            if item.get("type") == "error" and item.get("severity") != "warning":
                return [("error", item.get("message", ""))]
        if kind == "turn.failed":
            return [("error", (event.get("error") or {}).get("message", "failed"))]
        if kind == "error":
            return [("note", event.get("message", ""))]  # also sent while it reconnects
        return []


class Antigravity(Program):
    key, title, site = "antigravity", "Antigravity", "https://antigravity.google"

    def find(self):
        return _which("agy", _env("LOCALAPPDATA", "agy", "bin", "agy.exe"), _user(".local", "bin", "agy"))

    def models(self):
        exe, rows, out = self.find(), {}, []
        for line in ask([exe, "models"]).splitlines() if exe else []:
            ident, tab, label = line.partition("\t")
            if not tab or not _SAFE.match(ident.strip()):
                continue
            base, _dash, level = ident.strip().rpartition("-")
            if level not in EFFORTS:
                base, level = ident.strip(), ""
            if base not in rows:
                rows[base] = (re.sub(r"\s*\([^()]*\)$", "", label.strip()) if level else label.strip(), [])
                out.append(base)
            rows[base][1].extend([level] if level else [])
        return [Model(b, rows[b][0], rows[b][1], "high" if "high" in rows[b][1] else "") for b in out]

    def command(self, exe, folder, server, guide, prompt, model, effort):
        os.makedirs(os.path.join(folder, ".agents"), exist_ok=True)
        _write(os.path.join(folder, ".agents", "mcp_config.json"), {"mcpServers": {NAME: {
            "serverUrl": server.url, "headers": {"Authorization": "Bearer " + server.token},
            "timeoutSeconds": TOOL_SECONDS, "tools": {t["name"]: {"eager": True} for t in server.specs}}}})
        settings = os.path.join(folder, "session.json")
        _write(settings, {"permissions": {"allow": ["mcp(%s/*)" % NAME], "deny": [
            "command(*)", "write_file(*)", "read_file(*)", "read_url(*)", "execute_url(*)"]}})
        args = [exe, "--input-format", "stream-json", "--output-format", "stream-json", "--settings", settings,
                "--mode", "default"]
        if model:
            args += ["--model", "{}-{}".format(model, effort) if effort else model]
        elif effort:
            args += ["--effort", effort]
        return args, {}, json.dumps(
            {"event": "user", "message": {"content": guide + "\n" + prompt}}) + "\n"

    def read(self, event):
        step, result = event.get("step_update") or {}, event.get("result") or {}
        if event.get("event") == "step_update" and step.get("step_type") == "agent_response":
            out = [("more", step["text_delta"])] if step.get("text_delta") else []
            return out + ([("end", "")] if step.get("state") == "DONE" else [])
        if event.get("event") == "result" and result.get("status") != "SUCCESS":
            return [("error", str(result.get("error") or result.get("status")))]
        return []


class OpenCode(Program):
    key, title, site = "opencode", "OpenCode", "https://opencode.ai"
    _one = threading.Lock()

    def find(self):
        # The .cmd of npm cannot take every argument, so the program behind it is used.
        return _which("opencode.exe" if WINDOWS else "opencode",
                      _env("APPDATA", "npm", "node_modules", "@opencode", "cli", "bin", "opencode.exe"),
                      _env("APPDATA", "npm", "node_modules", "opencode-ai", "bin", "opencode.exe"),
                      _user(".opencode", "bin", "opencode.exe" if WINDOWS else "opencode")) or _which("opencode")

    def models(self):
        exe = self.find()
        if not exe:
            return []
        with self._one:  # a second question must not take the server of the first one for the user's
            return self._ask_models(exe)

    def _ask_models(self, exe):
        rows, count, began = [], -1, time.time()
        # Asking starts a background server that stays. It is ended again unless it was there before.
        running = "http" in ask([exe, "service", "status"])
        try:
            for _ in range(16):
                rows = json.loads(ask([exe, "api", "GET", "/api/model"]))["data"]
                if rows and (running or len(rows) == count and time.time() - began > 5):
                    break  # for the first seconds a new server answers with an unfinished list
                count = len(rows)
                time.sleep(0.7)
        except (ValueError, KeyError, TypeError):
            rows = []
        finally:
            if not running:
                ask([exe, "service", "stop"])
        out = [Model("{}/{}".format(m["providerID"], m["id"]), "",
                     [v.get("id") for v in m.get("variants") or [] if isinstance(v, dict) and v.get("id")])
               for m in rows if m.get("id") and m.get("providerID") and m.get("enabled", True)
               and (m.get("capabilities") or {}).get("tools", True)]
        if not out:
            out = [Model(line.strip()) for line in ask([exe, "models", "--standalone"]).splitlines()
                   if "/" in line and _SAFE.match(line.strip())]
        return sorted(out, key=lambda m: m.id)

    def command(self, exe, folder, server, guide, prompt, model, effort):
        rules = [{"action": "*", "resource": "*", "effect": "deny"},
                 {"action": NAME + "_*", "resource": "*", "effect": "allow"}]
        _write(os.path.join(folder, "opencode.json"), {
            "$schema": "https://opencode.ai/config.json",
            "mcp": {"servers": {NAME: {
                "type": "remote", "url": server.url, "oauth": False, "codemode": False,
                "headers": {"Authorization": "Bearer {env:%s}" % TOKEN_VAR},
                "timeout": {"execution": TOOL_SECONDS * 1000}}}},
            "permissions": rules,
            # An agent of its own: the usual one is told about skills and files, and small models then call them.
            "agents": {NAME: {"description": "Rigs a character in Maya", "mode": "primary", "system": guide,
                              "permissions": rules}}})
        args = [exe, "run", "--standalone", "--format", "json", "--thinking", "--agent", NAME]
        if model:
            args += ["--model", "{}#{}".format(model, effort) if effort else model]
        return args, {}, prompt

    def read(self, event):
        kind, part = event.get("type"), event.get("part") or {}
        if kind in ("text", "reasoning"):
            return [("text" if kind == "text" else "think", part.get("text", "")), ("end", "")]
        if kind in ("error", "retry"):
            error = event.get("error") or {}
            data = error.get("data") or {}
            text = error.get("message") or data.get("message") or error.get("name") or str(error)
            return [("error" if kind == "error" else "note", text)]
        return []


ALL = (Claude(), Codex(), Antigravity(), OpenCode())


def _write(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)


class Running(object):
    """A program at work. `on_event(kind, text)` is called on a reader thread, `wait()` returns the exit code."""

    def __init__(self, program, exe, folder, server, guide, prompt, model="", effort="", on_event=None):
        for value in (model, effort):
            if value and not _SAFE.match(value):
                raise ValueError("This is not a model name: {}".format(value))
        args, extra, text = program.command(exe, folder, server, guide, prompt, model, effort)
        extra[TOKEN_VAR] = server.token
        self._program, self._emit = program, on_event or (lambda *_a: None)
        self.stopped, self.failed, self._errors = False, "", []
        self.process = subprocess.Popen(
            args, cwd=folder, env=child_env(**extra), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, **_hidden())
        self._threads = [threading.Thread(target=fn, args=a, daemon=True) for fn, a in (
            (self._feed, (text.encode("utf-8"),)), (self._read_out, ()), (self._read_err, ()))]
        for t in self._threads:
            t.start()

    def _feed(self, data):
        try:
            self.process.stdin.write(data)
            self.process.stdin.close()
        except OSError:
            pass  # it ended before reading everything; its exit code tells why

    def _read_out(self):
        for raw in iter(self.process.stdout.readline, b""):
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("{"):
                continue
            try:
                for kind, text in self._program.read(json.loads(line)):
                    if kind == "error":
                        self.failed = text or self.failed
                    self._emit(kind, text)
            except (ValueError, TypeError, AttributeError, KeyError):
                pass  # an event this version does not know

    def _read_err(self):
        for raw in iter(self.process.stderr.readline, b""):
            self._errors = (self._errors + [raw.decode("utf-8", "replace").rstrip()])[-12:]

    def wait(self):
        code = self.process.wait()
        for t in self._threads[1:]:
            t.join(5)
        if code and not self.failed and not self.stopped:
            self.failed = "\n".join(e for e in self._errors if e)[-600:] or "exit code {}".format(code)
        return code

    def stop(self):
        """End the program and everything it started, and nothing else."""
        self.stopped = True
        if self.process.poll() is not None:
            return
        try:
            if WINDOWS:
                subprocess.run(["taskkill", "/PID", str(self.process.pid), "/T", "/F"], timeout=10,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **_hidden())
            else:
                os.killpg(self.process.pid, signal.SIGTERM)
        except (OSError, subprocess.SubprocessError):
            pass
        if self.process.poll() is None:
            self.process.kill()
