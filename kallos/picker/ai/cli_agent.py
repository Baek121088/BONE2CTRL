"""Local Coding Agent CLI bridge for Codex, Claude Code, Antigravity (agy), and Custom CLIs."""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class CLIAgentSpec:
    agent_id: str
    label: str
    executable: str
    description: str


CLI_AGENTS: Dict[str, CLIAgentSpec] = {
    "codex": CLIAgentSpec(
        agent_id="codex",
        label="Codex CLI (codex)",
        executable="codex",
        description="OpenAI Codex CLI non-interactive exec mode (`codex exec -`).",
    ),
    "claude": CLIAgentSpec(
        agent_id="claude",
        label="Claude Code (claude)",
        executable="claude",
        description="Anthropic Claude Code print mode (`claude -p --output-format text`).",
    ),
    "antigravity": CLIAgentSpec(
        agent_id="antigravity",
        label="Antigravity CLI (agy)",
        executable="agy",
        description="Google Antigravity CLI (`agy`), one question on stdin.",
    ),
    "custom": CLIAgentSpec(
        agent_id="custom",
        label="Custom CLI Command",
        executable="",
        description="Run any local agent command. Use {prompt_file} placeholder or read from stdin.",
    ),
}


def detect_available_cli_agents() -> Dict[str, Optional[str]]:
    """Return {agent_id: resolved_executable_path_or_None} for built-in CLI agents."""
    return {agent_id: _find(agent_id) for agent_id in CLI_AGENTS}


def _find(agent_id: str) -> Optional[str]:
    """Also looks where the installers put the program: Maya often starts without the user's PATH."""
    from kallos.autorig import programs

    kind = {"codex": programs.Codex, "claude": programs.Claude, "antigravity": programs.Antigravity}.get(agent_id)
    return (kind().find() or None) if kind else None


def build_cli_invocation(
    agent_id: str,
    prompt_file: Path,
    custom_command: str = "",
) -> Tuple[List[str], bool]:
    """Build (argv, pass_prompt_on_stdin) for the selected local coding agent."""
    aid = agent_id.lower().strip()

    if aid == "custom":
        template = custom_command.strip()
        if not template:
            raise ValueError("Please provide a Custom CLI command template.")
        uses_file = "{prompt_file}" in template
        argv = shlex.split(template, posix=(os.name != "nt"))
        # On Windows the split keeps the quotes around a path with spaces
        argv = [a[1:-1] if len(a) > 1 and a[0] == a[-1] and a[0] in "\"'" else a for a in argv]
        argv = [a.replace("{prompt_file}", str(prompt_file)) for a in argv]
        argv[0] = shutil.which(argv[0]) or argv[0]  # also finds agent.cmd when only "agent" is written
        return argv, (not uses_file)

    spec = CLI_AGENTS.get(aid)
    if not spec:
        raise ValueError(f"Unknown CLI agent: {agent_id!r}")

    exe = _find(aid)
    if not exe:
        raise FileNotFoundError(
            f"{spec.label} was not found on this computer ('{spec.executable}'). "
            "Install it or configure a Custom CLI command."
        )

    if aid == "codex":
        # Codex CLI reads prompt from stdin when passed `-`. It refuses folders without git unless told otherwise.
        return [exe, "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "-"], True

    if aid == "claude":
        # Claude Code headless print mode reading prompt from stdin
        return [exe, "-p", "--output-format", "text", "--tools", "", "--no-session-persistence"], True

    if aid == "antigravity":
        # Antigravity CLI: the prompt is too long for a command line, and stdin takes one JSON message per line
        settings = prompt_file.with_name("session.json")
        settings.write_text(json.dumps({"permissions": {"deny": [
            "command(*)", "write_file(*)", "read_file(*)", "read_url(*)", "execute_url(*)"]}}), encoding="utf-8")
        return [exe, "--input-format", "stream-json", "--output-format", "stream-json",
                "--settings", str(settings), "--mode", "default"], True

    return [exe], True


def _antigravity_answer(output: str) -> str:
    """The text of the answer in the JSON lines of `agy`."""
    from kallos.autorig import programs

    program, text = programs.Antigravity(), []
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        for kind, part in program.read(event) if isinstance(event, dict) else ():
            if kind == "error":
                raise RuntimeError(f"Antigravity CLI: {part}")
            if kind == "more":
                text.append(part)
    return "".join(text)


def run_cli_agent(
    agent_id: str,
    full_prompt: str,
    custom_command: str = "",
    timeout_sec: int = 120,
) -> str:
    """Invoke a local coding agent CLI and return its text response."""
    from kallos.autorig.programs import child_env

    with tempfile.TemporaryDirectory(prefix="arugs_cli_") as tmp_dir:
        prompt_path = Path(tmp_dir) / "prompt.txt"
        prompt_path.write_text(full_prompt, encoding="utf-8")

        argv, use_stdin = build_cli_invocation(agent_id, prompt_path, custom_command=custom_command)
        antigravity = agent_id.lower().strip() == "antigravity"
        if antigravity:
            full_prompt = json.dumps({"event": "user", "message": {"content": full_prompt}}) + "\n"

        creation_flags = 0
        if sys.platform == "win32":
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        try:
            proc = subprocess.run(
                argv,
                input=full_prompt if use_stdin else "",  # never waits for the keyboard
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec,
                creationflags=creation_flags,
                env=child_env(),  # without what Maya adds for its own Python
                cwd=None if agent_id.lower().strip() == "custom" else tmp_dir,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"CLI agent '{agent_id}' timed out after {timeout_sec}s."
            ) from exc
        except OSError as exc:
            raise RuntimeError(f"Failed to launch CLI agent '{agent_id}': {exc}") from exc

        stdout = (proc.stdout or "").strip()
        stderr = (proc.stderr or "").strip()

        if proc.returncode != 0 and not stdout:
            raise RuntimeError(
                f"CLI agent '{agent_id}' exited with code {proc.returncode}:\n{stderr or '(no output)'}"
            )

        if antigravity:
            stdout = _antigravity_answer(stdout).strip()

        if not stdout:
            raise RuntimeError(
                f"CLI agent '{agent_id}' returned empty output.\n{stderr}"
            )
        return stdout
