# -*- coding: utf-8 -*-
"""AI Assistance: an AI program or service runs BONE2CTRL's own tools, from import to the final check.

    programs.py  Claude Code, Codex, Antigravity, OpenCode: find them, list models, run them
    services.py  OpenRouter, Anthropic and any OpenAI-compatible address: the tool loop over HTTP
    link.py      the tool server for the programs, and the queue that runs tools on Maya's main thread
    tools.py     what the AI may do in Maya (nothing else: it cannot run code or touch other files)
    check.py     the final check of the rig
    job.py       one run: prompt, plan, log, stop
    keys.py      API keys, encrypted for the Windows user
"""
