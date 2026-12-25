# -*- coding: utf-8 -*-
"""AI services over HTTP: OpenRouter, Anthropic, and any OpenAI-compatible address (OpenAI, Ollama, LM Studio...).

Maya's Python has no SDK for any of them, so this speaks HTTP with the standard library only.
"""

import json
import socket
import ssl
import time
import urllib.error
import urllib.request

from .programs import EFFORTS, Model

TURNS = 120
ANSWER_TOKENS = 32000
SILENCE = 600  # seconds without a single byte: reasoning models can be quiet for minutes
ANTHROPIC_VERSION = "2023-06-01"
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class ServiceError(RuntimeError):
    def __init__(self, text, code=0, wait=0):
        super(ServiceError, self).__init__(text)
        self.code, self.wait = code, wait


def _open(url, headers, body=None, timeout=SILENCE):
    if not url.lower().startswith(("https://", "http://")):
        raise ServiceError("The address must start with https:// or http://")
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=dict(
        headers, **{"Content-Type": "application/json", "User-Agent": "maya-plugin/1.0"}))
    try:
        return urllib.request.urlopen(request, timeout=timeout, context=ssl.create_default_context())
    except urllib.error.HTTPError as exc:
        after = exc.headers.get("Retry-After") if exc.headers else ""
        raise ServiceError(_message(exc.read(20000)) or str(exc.reason), exc.code,
                           min(120, int(after)) if after and after.isdigit() else 0)
    except (OSError, ValueError) as exc:
        raise ServiceError(str(getattr(exc, "reason", exc)))


def _message(raw):
    text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
    try:
        error = json.loads(text)
    except ValueError:
        return text[:400]
    error = error[0] if isinstance(error, list) and error else error
    error = error.get("error", error) if isinstance(error, dict) else error
    if isinstance(error, dict):
        inner = (error.get("metadata") or {}).get("raw") if isinstance(error.get("metadata"), dict) else None
        return " · ".join(str(t)[:400] for t in (error.get("message"), inner) if t)
    return str(error)[:400]


def _events(stream, ended=None):
    """The JSON objects of a server-sent event stream. `ended` gets an item when the service says it is complete."""
    data = []
    for raw in stream:
        line = raw.decode("utf-8", "replace").rstrip("\r\n")
        if line.startswith("data:"):
            data.append(line[5:].lstrip())
        elif not line and data:
            text, data = "\n".join(data), []
            if text != "[DONE]":
                yield json.loads(text)
            elif ended is not None:
                ended.append(True)
    if data == ["[DONE]"] and ended is not None:
        ended.append(True)
    elif data and data != ["[DONE]"]:
        yield json.loads("\n".join(data))


class Service(object):
    key = title = site = url = ""
    needs_key = True

    def models(self, key, url=""):
        return []

    def _headers(self, key):
        return {}


class _Loop(object):
    """Ask, run the tools the model wants, ask again, until it answers without a tool."""

    def __init__(self, service, key, url, model, effort, system, tools, run_tool, emit):
        self.service, self.key, self.url = service, key, url.rstrip("/")
        self.model, self.effort, self.system, self.tools = model, effort, system, tools
        self.run_tool, self.emit = run_tool, emit
        self.stopped, self._stream, self._dropped = False, None, set()
        self.messages = []

    def stop(self):
        self.stopped = True
        stream = self._stream
        if stream is not None:
            try:  # an ordinary close waits for the thread that is reading
                sock = stream.fp.raw._sock
                sock.shutdown(socket.SHUT_RDWR)
                socket.close(sock.detach())
            except (OSError, AttributeError, ValueError):
                pass

    def run(self, prompt):
        self.messages.append({"role": "user", "content": prompt})
        for _ in range(TURNS):
            calls = self._turn()
            if self.stopped or calls is None:
                return
            results = []
            for ident, name, arguments in calls:
                if self.stopped:
                    return
                if arguments is None:
                    text, failed = "The arguments are not valid JSON. Send this call again.", True
                else:
                    text, failed = self.run_tool(name, arguments)
                results.append((ident, text, failed))
            self._add_results(results)
        raise ServiceError("Stopped after {} rounds without finishing.".format(TURNS))

    def _turn(self):
        """One request, tried again when the service is busy or the connection breaks."""
        pause = 2.0
        for attempt in range(8):
            try:
                return self._request()
            except (ServiceError, OSError, ValueError, AttributeError) as exc:
                if self.stopped:
                    return None
                known = isinstance(exc, ServiceError)
                code = exc.code if known else 503  # the stream broke in the middle
                option = self._refused_option(str(exc)) if code in (400, 404, 422) else ""
                if option:
                    self._dropped.add(option)
                    self.emit("note", "{}: {}".format(self.model, _WITHOUT[option]))
                    continue
                again = 1 if code == 0 else 5 if code in _BUSY else 0  # 0: nobody answers at that address
                if attempt >= again:
                    raise exc if known else ServiceError(str(exc) or type(exc).__name__)
                wait = (exc.wait if known else 0) or pause
                self.emit("end", "")
                self.emit("note", "{} · {:.0f}s".format(str(exc)[:200], wait))
                until = time.time() + wait
                while time.time() < until and not self.stopped:
                    time.sleep(0.1)
                pause = min(pause * 2, 40)
        raise ServiceError("The service did not accept the request.")

    def _refused_option(self, text):
        text = text.lower()
        for option in self._options:
            if option not in self._dropped and any(word in text for word in _WORDS[option]):
                return option
        return ""

    def _use(self, option):
        return option not in self._dropped

    def _post(self, url, headers, body):
        self._stream = _open(url, headers, body)
        return self._stream


_BUSY = (408, 409, 429, 500, 502, 503, 504, 520, 522, 524, 529)
_WORDS = {"effort": ("reasoning", "effort"), "thinking": ("thinking",), "fallbacks": ("fallback",),
          "cache": ("cache_control",)}
_WITHOUT = {"effort": "no effort setting, sent without it", "thinking": "sent without the thinking setting",
            "fallbacks": "sent without a fallback model", "cache": "sent without caching"}


# -- OpenAI style: OpenRouter, OpenAI, Ollama, LM Studio and many others ----------------------------
class _ChatLoop(_Loop):
    _options = ("effort",)

    def _request(self):
        body = {
            "model": self.model, "stream": True,
            "messages": [{"role": "system", "content": self.system}] + self.messages,
            "tools": [{"type": "function", "function": {
                "name": t["name"], "description": t["description"], "parameters": t["schema"]}} for t in self.tools],
        }
        if self.effort and self._use("effort"):
            if self.service.key == "openrouter":
                body["reasoning"] = {"effort": self.effort}
            else:
                body["reasoning_effort"] = self.effort
        text, calls, details, finish, other, ended = [], {}, [], "", {}, []
        for event in _events(self._post(self.url + "/chat/completions", self.service._headers(self.key), body), ended):
            if event.get("error"):
                error = event["error"]
                raise ServiceError(_message(json.dumps({"error": error})),
                                   error.get("code") if isinstance(error, dict)
                                   and isinstance(error.get("code"), int) else 500)
            choice = (event.get("choices") or [{}])[0]
            delta = choice.get("delta") or {}
            finish = choice.get("finish_reason") or finish
            if delta.get("content"):
                text.append(delta["content"])
                self.emit("more", delta["content"])
            thought = delta.get("reasoning") or delta.get("reasoning_content")
            if isinstance(thought, str) and thought:
                self.emit("think", thought)
                if delta.get("reasoning_content") and not delta.get("reasoning_details"):
                    other["reasoning_content"] = other.get("reasoning_content", "") + thought
            _merge_details(details, delta.get("reasoning_details") or [])
            for part in delta.get("tool_calls") or []:
                place = part.get("index", len(calls))
                call = calls.setdefault(place, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                call["id"] = part.get("id") or call["id"]
                call.update({k: v for k, v in part.items() if k not in ("index", "id", "type", "function")})
                fn = part.get("function") or {}
                call["function"]["name"] = fn.get("name") or call["function"]["name"]
                call["function"]["arguments"] += fn.get("arguments") or ""
        if text or calls:
            self.emit("end", "")
        calls = [calls[k] for k in sorted(calls)]
        if finish == "length":
            raise ServiceError("The answer was cut off: the model reached its length limit.", 413)
        if finish == "content_filter":
            raise ServiceError("The service declined to answer.", 451)
        if not finish and not ended:
            raise ServiceError("The connection ended before the answer was complete.", 503)
        for n, call in enumerate(calls):
            call["id"] = call["id"] or "call_{}_{}".format(len(self.messages), n)
        answer = dict(other, role="assistant", content="".join(text) or None)
        if details:
            answer["reasoning_details"] = details  # sent back exactly as they came
        if calls:
            answer["tool_calls"] = calls
        self.messages.append(answer)
        return [(c["id"], c["function"]["name"], _arguments(c["function"]["arguments"])) for c in calls] or None

    def _add_results(self, results):
        self.messages += [{"role": "tool", "tool_call_id": ident, "content": text} for ident, text, _failed in results]


def _merge_details(rows, parts):
    """Reasoning blocks arrive in pieces that carry the same index."""
    for part in parts:
        last = next((r for r in rows if r.get("index") == part.get("index") and r.get("type") == part.get("type")
                     and part.get("index") is not None), None)
        if last is None:
            rows.append(dict(part))
            continue
        for k, v in part.items():
            if k in ("text", "summary", "data") and isinstance(v, str) and isinstance(last.get(k), str):
                last[k] += v
            elif v is not None:
                last[k] = v


def _arguments(text):
    try:
        value = json.loads(text) if text and text.strip() else {}
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


class OpenRouter(Service):
    key, title, site = "openrouter", "API · OpenRouter", "https://openrouter.ai/keys"
    url = "https://openrouter.ai/api/v1"
    loop = _ChatLoop

    def _headers(self, key):
        return {"Authorization": "Bearer " + key} if key else {}

    def models(self, key, url=""):
        with _open(self.url + "/models", {}, timeout=20) as stream:
            rows = json.loads(stream.read().decode("utf-8"))["data"]
        out = []
        for m in rows:
            if "tools" not in (m.get("supported_parameters") or []) or str(m["id"]).endswith(":batch"):
                continue
            reasoning = m.get("reasoning") or {}
            out.append(Model(m["id"], m.get("name"), reasoning.get("supported_efforts") or [],
                             reasoning.get("default_effort") or ""))
        return sorted(out, key=lambda m: m.id)


class Custom(Service):
    key, title, site = "custom", "API · OpenAI-compatible", ""
    url = "http://localhost:11434/v1"
    needs_key = False
    loop = _ChatLoop

    def _headers(self, key):
        return {"Authorization": "Bearer " + key} if key else {}

    def models(self, key, url=""):
        with _open((url or self.url).rstrip("/") + "/models", self._headers(key), timeout=10) as stream:
            rows = json.loads(stream.read().decode("utf-8"))["data"]
        return sorted((Model(m["id"], "", ("low", "medium", "high")) for m in rows if m.get("id")), key=lambda m: m.id)


# -- Anthropic ---------------------------------------------------------------------------------------
class _MessagesLoop(_Loop):
    _options = ("fallbacks", "effort", "thinking", "cache")

    def _request(self):
        body = {
            "model": self.model, "max_tokens": ANSWER_TOKENS, "stream": True, "system": self.system,
            "messages": self.messages,
            "tools": [{"name": t["name"], "description": t["description"], "input_schema": t["schema"]}
                      for t in self.tools],
        }
        if self._use("thinking"):
            body["thinking"] = {"type": "adaptive", "display": "summarized"}
        if self._use("cache"):
            body["cache_control"] = {"type": "ephemeral"}
        if self.effort and self._use("effort"):
            body["output_config"] = {"effort": self.effort}
        headers = self.service._headers(self.key)
        if self._use("fallbacks"):
            body["fallbacks"] = "default"  # another Claude model answers when this one declines by mistake
            headers["anthropic-beta"] = FALLBACK_BETA
        blocks, raw, stop = {}, {}, ""
        for event in _events(self._post(self.url + "/messages", headers, body)):
            kind, place = event.get("type"), event.get("index")
            if kind == "error":
                raise ServiceError(_message(json.dumps(event)), 529)
            if kind == "content_block_start":
                blocks[place] = dict(event["content_block"])
                raw[place] = ""
            elif kind == "content_block_delta":
                delta, block = event["delta"], blocks[place]
                if delta["type"] == "text_delta":
                    block["text"] = block.get("text", "") + delta["text"]
                    self.emit("more", delta["text"])
                elif delta["type"] == "thinking_delta":
                    block["thinking"] = block.get("thinking", "") + delta["thinking"]
                    self.emit("think", delta["thinking"])
                elif delta["type"] == "signature_delta":
                    block["signature"] = delta["signature"]
                elif delta["type"] == "input_json_delta":
                    raw[place] += delta["partial_json"]
            elif kind == "content_block_stop":
                self.emit("end", "")
            elif kind == "message_delta":
                stop = (event.get("delta") or {}).get("stop_reason") or stop
        if not stop:
            raise ServiceError("The connection ended before the answer was complete.", 503)
        calls = []
        for place in sorted(blocks):
            block = blocks[place]
            if block.get("type") == "tool_use":
                arguments = _arguments(raw[place]) if raw[place] else block.get("input") or {}
                block["input"] = arguments if arguments is not None else {}
                calls.append((block["id"], block["name"], arguments))
        if stop == "refusal":
            raise ServiceError("The model declined this request.", 451)
        if stop in ("max_tokens", "model_context_window_exceeded"):
            raise ServiceError("The answer was cut off: the model reached its length limit.", 413)
        # Blocks go back exactly as they came; an empty text block is refused, so it is left out.
        content = [blocks[k] for k in sorted(blocks) if blocks[k].get("type") != "text" or blocks[k].get("text")]
        if content:
            self.messages.append({"role": "assistant", "content": content})
        if stop == "tool_use":
            return calls
        return [] if stop == "pause_turn" else None

    def _add_results(self, results):
        if results:
            self.messages.append({"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": ident, "content": text, "is_error": failed}
                for ident, text, failed in results]})


class Anthropic(Service):
    key, title, site = "anthropic", "API · Anthropic", "https://platform.claude.com/settings/keys"
    url = "https://api.anthropic.com/v1"
    loop = _MessagesLoop
    USUAL = (Model("claude-opus-5-6", "Claude Opus 5.6", EFFORTS[2:7], "medium"),
             Model("claude-sonnet-5-6", "Claude Sonnet 5.6", EFFORTS[2:7], "medium"),
             Model("claude-haiku-5-5", "Claude Haiku 5.5", EFFORTS[2:7], "medium"))

    def _headers(self, key):
        return {"x-api-key": key, "anthropic-version": ANTHROPIC_VERSION}

    def models(self, key, url=""):
        if not key:
            return list(self.USUAL)
        with _open(self.url + "/models?limit=100", self._headers(key), timeout=20) as stream:
            rows = json.loads(stream.read().decode("utf-8"))["data"]
        out = []
        for m in rows:
            effort = (m.get("capabilities") or {}).get("effort") or {}
            levels = [e for e in EFFORTS if isinstance(effort.get(e), dict) and effort[e].get("supported")]
            usual = next((u for u in self.USUAL if u.id == m["id"]), None)
            out.append(Model(m["id"], m.get("display_name"), levels or (usual.efforts if usual else ()),
                             usual.default if usual else ""))
        return out or list(self.USUAL)


ALL = (OpenRouter(), Anthropic(), Custom())
