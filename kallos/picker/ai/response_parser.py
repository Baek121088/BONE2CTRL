"""Robust parser for AI Agent, CLI Agent, and Chatbot responses."""

from __future__ import annotations

import ast
import json
import re
from typing import Any, Dict, List, Optional


_FENCE_RE = re.compile(r"```(?:json|python|py)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)


def _extract_candidate_blocks(raw_text: str) -> List[str]:
    """Return candidate structured text snippets from an LLM response."""
    text = (raw_text or "").strip()
    if not text:
        return []

    candidates: List[str] = []
    for match in _FENCE_RE.finditer(text):
        snippet = match.group(1).strip()
        if snippet:
            candidates.append(snippet)

    # Fallback to outermost {...} block in raw text
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        candidates.append(text[first_brace : last_brace + 1].strip())

    candidates.append(text)
    return candidates


def _safe_parse_object(snippet: str) -> Optional[Dict[str, Any]]:
    """Parse JSON or a safe Python dict literal (never uses eval/exec)."""
    # 1. Direct JSON
    try:
        parsed = json.loads(snippet)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass

    # 2. Strip leading Python assignment like `assignments = {...}` or `PICKER = {...}`
    cleaned = snippet.strip()
    assign_match = re.match(r"^[A-Za-z_][A-Za-z0-9_]*\s*=\s*(\{.*\})\s*;?$", cleaned, re.DOTALL)
    if assign_match:
        cleaned = assign_match.group(1)

    # 3. Safe Python literal_eval (handles single quotes / trailing commas)
    try:
        parsed = ast.literal_eval(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass

    # 4. Last-ditch JSON trailing comma cleanup
    no_trailing = re.sub(r",\s*([}\]])", r"\1", cleaned)
    try:
        parsed = json.loads(no_trailing)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass

    return None


def _normalize_slot_map(raw_map: Dict[str, Any]) -> Dict[str, List[str]]:
    """Normalize {slot_id: str | list[str]} into {slot_id: [clean_short_names]}."""
    normalized: Dict[str, List[str]] = {}
    for slot_id, value in raw_map.items():
        if value is None:
            continue
        if isinstance(value, str):
            items = [value]
        elif isinstance(value, (list, tuple)):
            items = [str(v) for v in value if v is not None]
        else:
            continue

        clean_items: List[str] = []
        for item in items:
            cleaned = item.strip().split("|")[-1].split(":")[-1].strip()
            if cleaned and cleaned not in clean_items:
                clean_items.append(cleaned)
        if clean_items:
            normalized[str(slot_id).strip()] = clean_items
    return normalized


def parse_ai_assignments(
    raw_text: str,
    target_preset_ids: List[str],
) -> Dict[str, Dict[str, List[str]]]:
    """Parse AI/Chatbot output into {preset_id: {slot_id: [controller_names]}}.

    Supports:
      - {"presets": {"ik_biped": {"head": ["Head_Ctrl"]}, "fk_biped": {...}}}
      - {"ik_biped": {"head": ["Head_Ctrl"]}}
      - Flat {"head": ["Head_Ctrl"], "cog": "COG_Ctrl"} (applied to first target preset)
    """
    parsed_obj: Optional[Dict[str, Any]] = None
    for candidate in _extract_candidate_blocks(raw_text):
        parsed_obj = _safe_parse_object(candidate)
        if parsed_obj is not None:
            break

    if parsed_obj is None:
        raise ValueError(
            "Could not parse a valid JSON or Python dictionary from the AI/Chatbot response."
        )

    result: Dict[str, Dict[str, List[str]]] = {}

    # Case 1: {"presets": {preset_id: {slot_id: [...]}}}
    if isinstance(parsed_obj.get("presets"), dict):
        for pid, slot_map in parsed_obj["presets"].items():
            if isinstance(slot_map, dict):
                result[str(pid)] = _normalize_slot_map(slot_map)
        if result:
            return result

    # Case 2: Top-level keys match target preset IDs directly
    matching_presets = [
        pid for pid in target_preset_ids
        if pid in parsed_obj and isinstance(parsed_obj[pid], dict)
    ]
    if matching_presets:
        for pid in matching_presets:
            result[pid] = _normalize_slot_map(parsed_obj[pid])
        return result

    # Case 3: Flat slot map -> assign to the primary target preset
    if target_preset_ids:
        flat = _normalize_slot_map(parsed_obj)
        if flat:
            result[target_preset_ids[0]] = flat
            return result

    raise ValueError("Parsed response did not contain any recognizable preset slot assignments.")
