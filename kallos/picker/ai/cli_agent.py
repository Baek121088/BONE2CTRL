"""Local Coding Agent CLI bridge for Codex, Claude Code, Antigravity (agy), and Custom CLIs."""

from __future__ import annotations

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
        description="Google Antigravity CLI (`agy`). Customize args via Custom CLI if needed.",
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
    found: Dict[str, Optional[str]] = {}
    for agent_id, spec in CLI_AGENTS.items():
        if not spec.executable:
            found[agent_id] = None
            continue
        found[agent_id] = shutil.which(spec.executable)
    return found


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
        rendered = template.replace("{prompt_file}", str(prompt_file))
        argv = shlex.split(rendered, posix=(os.name != "nt"))
        return argv, (not uses_file)

    spec = CLI_AGENTS.get(aid)
    if not spec:
        raise ValueError(f"Unknown CLI agent: {agent_id!r}")

    exe = shutil.which(spec.executable)
    if not exe:
        raise FileNotFoundError(
            f"{spec.label} was not found on your system PATH ('{spec.executable}'). "
            "Install it or configure a Custom CLI command."
        )

    if aid == "codex":
        # Codex CLI reads prompt from stdin when passed `-`
        return [exe, "exec", "-"], True

    if aid == "claude":
        # Claude Code headless print mode reading prompt from stdin
        return [exe, "-p", "--output-format", "text"], True

    if aid == "antigravity":
        # Antigravity CLI non-interactive prompt invocation
        return [exe, "chat", "-p", str(prompt_file)], False

    return [exe], True


def run_cli_agent(
    agent_id: str,
    full_prompt: str,
    custom_command: str = "",
    timeout_sec: int = 120,
) -> str:
    """Invoke a local coding agent CLI and return its text response."""
    with tempfile.TemporaryDirectory(prefix="arugs_cli_") as tmp_dir:
        prompt_path = Path(tmp_dir) / "prompt.txt"
        prompt_path.write_text(full_prompt, encoding="utf-8")

        argv, use_stdin = build_cli_invocation(agent_id, prompt_path, custom_command=custom_command)

        creation_flags = 0
        if sys.platform == "win32":
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        try:
            proc = subprocess.run(
                argv,
                input=full_prompt if use_stdin else None,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec,
                creationflags=creation_flags,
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

        if not stdout:
            raise RuntimeError(
                f"CLI agent '{agent_id}' returned empty output.\n{stderr}"
            )
        return stdout
