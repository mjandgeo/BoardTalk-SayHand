# -*- coding: utf-8 -*-
"""SayHand <-> WorkBuddy (CodeBuddy) DeepSeek V4.1 Flash bridge.

A local, loopback-only Responses API server that translates SayHand's
OpenAI Responses requests into Chat Completions requests to the WorkBuddy
gateway (https://copilot.tencent.com/v2/chat/completions), streaming the
tool calls back as Responses SSE events.  It also serves /models (warmup)
and /v1/tools/asr + /audio/transcriptions using a local faster-whisper
worker.

Only the machine's already logged-in WorkBuddy/CodeBuddy credentials are
used; tokens are never logged.  Pure standard library otherwise.
"""
import argparse
import http.client
import json
import os
import queue
import re
import socket
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
UPSTREAM_HOST = "copilot.tencent.com"
UPSTREAM_PATH = "/v2/chat/completions"
MODEL = "deepseek-v4.1-flash"
AUTH_FILE = os.path.expandvars(r"%LOCALAPPDATA%\CodeBuddyExtension\Data\Public\auth\Tencent-Cloud.coding-copilot.info")
ASR_BASE = r"C:/Users/mj/Documents/deepseek-harness/default-workspace"
ASR_PY = os.path.join(ASR_BASE, "asr-env", "Scripts", "python.exe")
ASR_WORKER_DEFAULT = os.path.join(HERE, "asr_worker.py")

STATE = {
    "key": "",
    "log_dir": os.path.join(HERE, "logs", "bridge"),
    "log_lock": threading.Lock(),
    "auth_lock": threading.Lock(),
    "cached_auth": None,
    "cached_mtime": 0.0,
    "auth_file": AUTH_FILE,
    "asr": None,
    "quiet_logs": False,
}


def now_ms():
    return int(time.time() * 1000)


def log_event(kind, **fields):
    if STATE["quiet_logs"] and kind in ("req_done", "models"):
        return
    rec = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), "kind": kind}
    rec.update(fields)
    line = json.dumps(rec, ensure_ascii=False)
    try:
        os.makedirs(STATE["log_dir"], exist_ok=True)
        fn = os.path.join(STATE["log_dir"], "bridge-%s.jsonl" % time.strftime("%Y%m%d"))
        with STATE["log_lock"]:
            with open(fn, "a", encoding="utf-8") as f:
                f.write(line + "\n")
    except Exception:
        pass
    try:
        sys.stderr.write(line + "\n")
        sys.stderr.flush()
    except Exception:
        pass


def load_env_file(path):
    out = {}
    if not path or not os.path.exists(path):
        return out
    with open(path, "r", encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip().strip('"').strip("'")
            out[k.strip()] = v
    return out


def read_auth(force=False):
    """Read accessToken/uid from the local CodeBuddy/WorkBuddy auth file. Never log values."""
    with STATE["auth_lock"]:
        path = STATE["auth_file"]
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            raise RuntimeError("auth file not found: %s" % path)
        if not force and STATE["cached_auth"] and STATE["cached_mtime"] == mtime:
            return STATE["cached_auth"]
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        tok = d.get("auth", {}).get("accessToken")
        uid = d.get("account", {}).get("uid")
        if not tok or not uid:
            raise RuntimeError("auth file has no token/uid")
        STATE["cached_auth"] = (tok, uid)
        STATE["cached_mtime"] = mtime
        return tok, uid


def refresh_auth_via_cli():
    """Ask the CodeBuddy CLI for a trivial completion; it refreshes the shared auth file when needed."""
    cmd = os.path.join(os.environ.get("APPDATA", ""), "npm", "codebuddy.cmd")
    if not os.path.exists(cmd):
        return False
    try:
        subprocess.run(
            [cmd, "-p", "OK", "--model", MODEL, "--tools", "", "--output-format", "json", "--no-session-persistence"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45, shell=False,
        )
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Responses request -> Chat Completions request
# ---------------------------------------------------------------------------

def _text_of_content(content):
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for p in content:
            if isinstance(p, dict):
                t = p.get("text")
                if isinstance(t, str):
                    parts.append(t)
            elif isinstance(p, str):
                parts.append(p)
        return "".join(parts)
    return str(content)


def _convert_user_parts(content):
    """Returns a list of Chat content parts for a user message."""
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    parts = []
    if not isinstance(content, list):
        return [{"type": "text", "text": str(content)}]
    for p in content:
        if isinstance(p, str):
            parts.append({"type": "text", "text": p})
            continue
        if not isinstance(p, dict):
            continue
        ty = p.get("type", "")
        if ty in ("input_text", "output_text", "text"):
            parts.append({"type": "text", "text": p.get("text", "")})
        elif ty in ("input_image", "image_url"):
            url = p.get("image_url", p.get("url", ""))
            if isinstance(url, dict):
                url = url.get("url", "")
            if not url:
                continue
            # SayHand sends detail:"original"; the gateway accepts detail omitted or "high".
            # Omit it (smaller request, measured slightly faster; same image token count).
            parts.append({"type": "image_url", "image_url": {"url": url}})
        elif ty == "input_file":
            # not used by SayHand; skip safely
            continue
        else:
            t = p.get("text")
            if isinstance(t, str):
                parts.append({"type": "text", "text": t})
    return parts


def _reasoning_text(item):
    out = []
    for key in ("content", "summary"):
        v = item.get(key)
        if isinstance(v, list):
            for p in v:
                if isinstance(p, dict):
                    t = p.get("text") or p.get("reasoning_text")
                    if isinstance(t, str):
                        out.append(t)
                elif isinstance(p, str):
                    out.append(p)
    if not out:
        for key in ("text", "reasoning_content", "content"):
            v = item.get(key)
            if isinstance(v, str) and v:
                out.append(v)
                break
    return "".join(out)


def convert_request(req, model=MODEL):
    """Convert a Responses API request dict into a Chat Completions request dict."""
    messages = []
    add_stat = {"unknown_items": [], "images": 0, "texts": 0}

    instructions = req.get("instructions")
    if isinstance(instructions, str) and instructions:
        messages.append({"role": "system", "content": instructions})

    inp = req.get("input")
    pending_calls = []        # assistant tool_calls being collected
    pending_reasoning = []    # reasoning text that belongs to the pending assistant turn
    pending_text = []         # assistant text messages before/inside pending group

    def flush_calls():
        nonlocal pending_calls, pending_reasoning
        if pending_calls:
            msg = {"role": "assistant", "content": "" if not pending_text else "".join(pending_text), "tool_calls": pending_calls}
            rtext = "".join(pending_reasoning)
            if rtext:
                msg["reasoning_content"] = rtext
            messages.append(msg)
            pending_calls = []
            pending_reasoning = []
            pending_text.clear()

    def flush_pending_text():
        nonlocal pending_text
        if pending_text:
            text = "".join(pending_text)
            pending_text = []
            if text:
                messages.append({"role": "assistant", "content": text})

    def handle_item(item):
        if isinstance(item, str):
            messages.append({"role": "user", "content": item})
            add_stat["texts"] += 1
            return
        if not isinstance(item, dict):
            return
        ty = item.get("type")
        role = item.get("role")
        if ty == "function_call_output" or (ty is None and "call_id" in item and "output" in item):
            flush_calls()
            flush_pending_text()
            out = item.get("output", "")
            if not isinstance(out, str):
                out = json.dumps(out, ensure_ascii=False)
            messages.append({"role": "tool", "tool_call_id": item.get("call_id") or item.get("id") or "", "content": out})
            return
        if ty == "function_call" or (ty is None and role == "assistant" and "name" in item and "arguments" in item):
            flush_pending_text()
            args = item.get("arguments", "")
            if not isinstance(args, str):
                args = json.dumps(args, ensure_ascii=False)
            pending_calls.append({
                "id": item.get("call_id") or item.get("id") or ("call_" + uuid.uuid4().hex[:24]),
                "type": "function",
                "function": {"name": item.get("name", ""), "arguments": args},
            })
            return
        if ty == "reasoning":
            r = _reasoning_text(item)
            if r:
                pending_reasoning.append(r)
            return
        if role in ("user", "developer", "system"):
            flush_calls()
            flush_pending_text()
            content = item.get("content")
            if role == "user":
                parts = [p for p in _convert_user_parts(content) if p.get("type") != "text" or p.get("text")]
                if not parts:
                    return
                # count images for logging
                for p in parts:
                    if p.get("type") == "image_url":
                        add_stat["images"] += 1
                if all(p.get("type") == "text" for p in parts):
                    # plain text: send a single string (widest compatibility)
                    txt = "".join(p["text"] for p in parts)
                    messages.append({"role": "user", "content": txt})
                    add_stat["texts"] += 1
                else:
                    messages.append({"role": "user", "content": parts})
                    add_stat["texts"] += 1
            else:
                messages.append({"role": role, "content": _text_of_content(content)})
            return
        if role == "assistant" or ty == "message":
            content = item.get("content")
            txt = _text_of_content(content)
            if pending_calls:
                # assistant text that belongs to the same turn as calls
                if txt:
                    pending_text.append(txt)
            elif txt:
                messages.append({"role": "assistant", "content": txt})
            return
        if ty in ("configuration_update", None):
            if ty:
                add_stat["unknown_items"].append(ty)
            return
        add_stat["unknown_items"].append(str(ty))

    if isinstance(inp, str):
        messages.append({"role": "user", "content": inp})
        add_stat["texts"] += 1
    elif isinstance(inp, list):
        for it in inp:
            handle_item(it)
    elif inp is not None:
        messages.append({"role": "user", "content": str(inp)})
    flush_calls()
    flush_pending_text()

    body = {"model": model, "messages": messages}
    effort = "none"
    r = req.get("reasoning")
    if isinstance(r, dict):
        e = r.get("effort")
        if isinstance(e, str) and e:
            effort = e
    elif isinstance(req.get("reasoning_effort"), str):
        effort = req["reasoning_effort"]
    body["reasoning_effort"] = effort

    tools = req.get("tools")
    if isinstance(tools, list) and tools:
        ctools = []
        for t in tools:
            if not isinstance(t, dict):
                continue
            if t.get("type") == "function" and "function" in t:
                ctools.append(t)
                continue
            fn = {"name": t.get("name", ""), "description": t.get("description", "")}
            if "parameters" in t:
                fn["parameters"] = t["parameters"]
            if "strict" in t:
                fn["strict"] = t["strict"]
            ctools.append({"type": "function", "function": fn})
        if ctools:
            body["tools"] = ctools
            body["tool_choice"] = req.get("tool_choice", "auto")
    elif req.get("tool_choice") not in (None, "auto", "none"):
        # tools omitted on a continuation request: leave tool_choice out
        pass

    if req.get("max_output_tokens") is not None:
        body["max_tokens"] = req["max_output_tokens"]
    elif req.get("max_tokens") is not None:
        body["max_tokens"] = req["max_tokens"]
    body["stream"] = True
    body["stream_options"] = {"include_usage": True}
    return body, add_stat


# ---------------------------------------------------------------------------
# Chat Completions SSE -> Responses SSE translator
# ---------------------------------------------------------------------------

class ClientGone(Exception):
    pass


def _new_id(prefix):
    return prefix + uuid.uuid4().hex[:24]


def map_usage(u):
    u = u or {}
    ptd = u.get("prompt_tokens_details") or {}
    ctd = u.get("completion_tokens_details") or {}
    cached = ptd.get("cached_tokens")
    if cached is None:
        cached = u.get("prompt_cache_hit_tokens", 0)
    written = ptd.get("cache_write_tokens")
    if written is None:
        written = u.get("prompt_cache_write_tokens", 0)
    reasoning = ctd.get("reasoning_tokens")
    if reasoning is None:
        reasoning = u.get("completion_thinking_tokens", 0)
    out = {
        "input_tokens": u.get("prompt_tokens", 0),
        "input_tokens_details": {"cached_tokens": cached or 0, "cache_write_tokens": written or 0},
        "output_tokens": u.get("completion_tokens", 0),
        "output_tokens_details": {"reasoning_tokens": reasoning or 0},
        "total_tokens": u.get("total_tokens", (u.get("prompt_tokens", 0) or 0) + (u.get("completion_tokens", 0) or 0)),
    }
    return out


class Translator:
    """Consumes Chat Completions stream chunks and produces Responses events / a final response."""

    def __init__(self, emit, model=MODEL):
        self.emit = emit  # callable(dict) -> None, or None for silent aggregation
        self.model = model
        self.response_id = _new_id("resp_")
        self.created_at = int(time.time())
        self.first_event_ms = None
        self.t0 = time.time()
        self.reasoning_parts = []
        self.reasoning_item_id = None
        self.reasoning_done = False
        self.content_parts = []
        self.message_item_id = None
        self.message_done = False
        self.calls = {}          # index -> dict
        self.call_order = []
        self.finish_reason = None
        self.usage_raw = None
        self.usage = None
        self.final = None
        self.completed = False
        self._idx = {}

    # -- event emitting ------------------------------------------------------
    def _emit(self, ev):
        if self.first_event_ms is None:
            self.first_event_ms = int((time.time() - self.t0) * 1000)
        if self.emit is not None:
            self.emit(ev)

    def _out_index(self, kind, key=None):
        # stable output index; SayHand ignores it, included for protocol completeness
        k = (kind, key)
        if k not in self._idx:
            self._idx[k] = len(self._idx)
        return self._idx[k]

    def _ensure_reasoning_item(self):
        if self.reasoning_item_id is None:
            self.reasoning_item_id = _new_id("rs_")
            self._emit({
                "type": "response.output_item.added",
                "output_index": self._out_index("reasoning"),
                "item": {"id": self.reasoning_item_id, "type": "reasoning", "summary": [], "content": []},
            })

    def _ensure_message_item(self):
        if self.message_item_id is None:
            self.message_item_id = _new_id("msg_")
            self._emit({
                "type": "response.output_item.added",
                "output_index": self._out_index("message"),
                "item": {"id": self.message_item_id, "type": "message", "role": "assistant", "status": "in_progress", "content": []},
            })

    def _ensure_call_added(self, st):
        if st["added"]:
            return
        if not st["name"]:
            return
        if not st["call_id"]:
            st["call_id"] = _new_id("call_")
        st["added"] = True
        self._emit({
            "type": "response.output_item.added",
            "output_index": self._out_index("call", st["index"]),
            "item": {
                "id": st["item_id"], "type": "function_call",
                "call_id": st["call_id"], "name": st["name"],
                "arguments": "", "status": "in_progress",
            },
        })
        if st["sent_len"] < len(st["args"]):
            delta = st["args"][st["sent_len"]:]
            st["sent_len"] = len(st["args"])
            self._emit({"type": "response.function_call_arguments.delta", "item_id": st["item_id"], "output_index": self._out_index("call", st["index"]), "delta": delta})

    # -- consume one upstream chunk ------------------------------------------
    def feed_chunk(self, obj):
        if self.usage_raw is None and obj.get("usage"):
            self.usage_raw = obj.get("usage")
        for ch in obj.get("choices") or []:
            if not isinstance(ch, dict):
                continue
            delta = ch.get("delta") or {}
            if not isinstance(delta, dict):
                delta = {}
            rc = delta.get("reasoning_content")
            if isinstance(rc, str) and rc:
                self.reasoning_parts.append(rc)
                self._ensure_reasoning_item()
                self._emit({"type": "response.reasoning_text.delta", "item_id": self.reasoning_item_id, "output_index": self._out_index("reasoning"), "delta": rc})
            ct = delta.get("content")
            if isinstance(ct, str) and ct:
                self._ensure_message_item()
                self.content_parts.append(ct)
                self._emit({"type": "response.output_text.delta", "item_id": self.message_item_id, "output_index": self._out_index("message"), "delta": ct})
            for tc in delta.get("tool_calls") or []:
                if not isinstance(tc, dict):
                    continue
                idx = tc.get("index", 0)
                st = self.calls.get(idx)
                if st is None:
                    st = {"index": idx, "item_id": _new_id("fc_"), "call_id": "", "name": "", "args": "", "sent_len": 0, "added": False, "done": False, "emitted_done": False}
                    self.calls[idx] = st
                    self.call_order.append(idx)
                if tc.get("id"):
                    st["call_id"] = tc["id"]
                fn = tc.get("function") or {}
                if isinstance(fn, dict):
                    name = fn.get("name")
                    if isinstance(name, str) and name and not st["name"]:
                        st["name"] = name
                    arg = fn.get("arguments")
                    if isinstance(arg, str) and arg:
                        st["args"] += arg
                if st["name"]:
                    self._ensure_call_added(st)
                    if st["added"] and st["sent_len"] < len(st["args"]):
                        delta_arg = st["args"][st["sent_len"]:]
                        st["sent_len"] = len(st["args"])
                        self._emit({"type": "response.function_call_arguments.delta", "item_id": st["item_id"], "output_index": self._out_index("call", st["index"]), "delta": delta_arg})
            fr = ch.get("finish_reason")
            if fr:
                self.finish_reason = fr

    # -- finish --------------------------------------------------------------
    def finish(self, error=None):
        if self.completed:
            return self.final
        if error is not None:
            self._emit({"type": "response.failed", "response": {"id": self.response_id, "object": "response", "status": "failed", "error": error}})
            self._emit({"type": "error", "message": error.get("message", "upstream error")})
            self.completed = True
            self.final = None
            return None

        # finalize reason / message items
        if self.reasoning_item_id is not None:
            self._emit({"type": "response.reasoning_text.done", "item_id": self.reasoning_item_id, "text": "".join(self.reasoning_parts)})
        if self.message_item_id is not None:
            self._emit({"type": "response.output_text.done", "item_id": self.message_item_id, "text": "".join(self.content_parts)})

        output = []
        if self.reasoning_item_id is not None:
            output.append({
                "id": self.reasoning_item_id, "type": "reasoning",
                "summary": [],
                "content": [{"type": "reasoning_text", "text": "".join(self.reasoning_parts)}],
            })
        if self.message_item_id is not None:
            output.append({
                "id": self.message_item_id, "type": "message", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "text": "".join(self.content_parts), "annotations": []}],
            })
        for idx in sorted(self.call_order):
            st = self.calls[idx]
            if not st["added"]:
                if not st["name"]:
                    continue
                self._ensure_call_added(st)
            full = st["args"]
            self._emit({"type": "response.function_call_arguments.done", "item_id": st["item_id"], "output_index": self._out_index("call", idx), "name": st["name"], "arguments": full})
            st["done"] = True
            if not st["call_id"]:
                st["call_id"] = _new_id("call_")
            output.append({
                "id": st["item_id"], "type": "function_call",
                "call_id": st["call_id"], "name": st["name"], "arguments": full, "status": "completed",
            })

        self.usage = map_usage(self.usage_raw)
        extra_usage = {}
        if self.usage_raw and "credit" in self.usage_raw:
            extra_usage["credit"] = self.usage_raw.get("credit")
        resp = {
            "id": self.response_id, "object": "response", "created_at": self.created_at,
            "status": "completed", "model": self.model, "output": output,
            "usage": self.usage, "service_tier": "default",
        }
        self._emit({"type": "response.completed", "response": resp})
        self.completed = True
        self.final = resp
        return resp


# ---------------------------------------------------------------------------
# Upstream HTTP client (per-thread keep-alive)
# ---------------------------------------------------------------------------

_tls = threading.local()


def _new_upstream_conn():
    conn = http.client.HTTPSConnection(UPSTREAM_HOST, timeout=15)
    conn.connect()
    conn.sock.settimeout(90)
    return conn


def _upstream_post_once(tok, uid, payload_bytes, request_id):
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "Accept-Encoding": "identity",
        "Authorization": "Bearer " + tok,
        "User-Agent": "CLI/2.192.0 CodeBuddy/2.192.0",
        "x-domain": "www.codebuddy.cn",
        "x-product": "SaaS",
        "x-user-id": uid,
        "x-request-id": request_id,
    }
    last_err = None
    for attempt in (0, 1):
        conn = getattr(_tls, "conn", None)
        fresh = conn is None
        try:
            if conn is None:
                conn = _new_upstream_conn()
                _tls.conn = conn
            conn.request("POST", UPSTREAM_PATH, body=payload_bytes, headers=headers)
            resp = conn.getresponse()
            return conn, resp, fresh
        except Exception as e:  # stale keep-alive connection: drop and retry once
            last_err = e
            try:
                if conn is not None:
                    conn.close()
            except Exception:
                pass
            _tls.conn = None
            if attempt == 0:
                continue
            raise
    raise last_err


def drop_upstream_conn():
    conn = getattr(_tls, "conn", None)
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass
    _tls.conn = None


def safe_error_text(s, tok=None):
    if tok:
        s = s.replace(tok, "[redacted]")
    s = re.sub(r"Bearer\s+[A-Za-z0-9._\-]+", "Bearer [redacted]", s)
    return s[:400]


# ---------------------------------------------------------------------------
# Local ASR worker client
# ---------------------------------------------------------------------------

class AsrManager:
    def __init__(self, py, worker, enabled=True):
        self.py = py
        self.worker = worker
        self.enabled = enabled
        self.proc = None
        self.q = None
        self.lock = threading.Lock()
        self.ready = threading.Event()
        self.state = {"ready": False, "device": None, "load_ms": None, "warm_ms": None, "error": None}

    def start(self):
        if not self.enabled or self.proc is not None:
            return
        if not os.path.exists(self.py) or not os.path.exists(self.worker):
            self.state["error"] = "asr python/worker missing: %s / %s" % (self.py, self.worker)
            log_event("asr_start_error", error=self.state["error"])
            return
        try:
            errlog_path = os.path.join(STATE["log_dir"], "asr_worker.stderr.log")
            os.makedirs(STATE["log_dir"], exist_ok=True)
            errf = open(errlog_path, "a", encoding="utf-8", errors="replace")
            self.proc = subprocess.Popen(
                [self.py, "-I", "-X", "utf8", self.worker], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=errf, bufsize=0, cwd=ASR_BASE if os.path.isdir(ASR_BASE) else HERE,
            )
            self.q = queue.Queue()

            def reader():
                stream = self.proc.stdout
                while True:
                    line = stream.readline()
                    if not line:
                        self.q.put(None)
                        break
                    try:
                        self.q.put(json.loads(line.decode("utf-8", "replace")))
                    except Exception:
                        continue

            threading.Thread(target=reader, daemon=True).start()
            # wait for ready line (model load + CUDA warm-up)
            first = self.q.get(timeout=150)
            if isinstance(first, dict) and first.get("ready"):
                self.state.update({"ready": True, "device": first.get("device"), "load_ms": first.get("load_ms"), "warm_ms": first.get("warm_ms"), "error": None})
                self.ready.set()
                log_event("asr_ready", device=first.get("device"), load_ms=first.get("load_ms"), warm_ms=first.get("warm_ms"))
            else:
                self.state["error"] = str(first)[:200]
                self.ready.set()
                log_event("asr_start_error", error=self.state["error"])
        except Exception as e:
            self.state["error"] = "%s: %s" % (type(e).__name__, e)
            self.ready.set()
            log_event("asr_start_error", error=self.state["error"])

    def _alive(self):
        return self.proc is not None and self.proc.poll() is None

    def transcribe(self, wav_path, language=None, prompt=None, timeout=60):
        if not self.enabled:
            return None, "asr disabled"
        with self.lock:
            if not self._alive():
                if self.proc is not None:
                    # previous worker died: clean up and restart
                    try:
                        self.proc.kill()
                    except Exception:
                        pass
                    self.proc = None
                    self.ready.clear()
                self.start()
                if not self._alive():
                    return None, self.state.get("error") or "asr worker not started"
            if not self.ready.is_set():
                self.ready.wait(150)
            req = {"path": wav_path}
            if language:
                req["language"] = language
            if prompt:
                req["prompt"] = prompt
            try:
                self.proc.stdin.write((json.dumps(req, ensure_ascii=False) + "\n").encode("utf-8"))
                self.proc.stdin.flush()
                resp = self.q.get(timeout=timeout)
            except queue.Empty:
                return None, "asr timeout"
            except Exception as e:
                return None, "asr write failed: %s" % e
            if resp is None:
                return None, "asr worker exited"
            if not resp.get("ok"):
                return None, resp.get("error", "asr failed")
            return resp, None


# ---------------------------------------------------------------------------
# HTTP server
# ---------------------------------------------------------------------------

def parse_multipart(content_type, body):
    """Return (fields dict[str, list[str]], file bytes or None)."""
    m = re.search(r'boundary=(?:"([^"]+)"|([^;]+))', content_type or "")
    if not m:
        return {}, None
    boundary = (m.group(1) or m.group(2)).strip().encode("utf-8")
    delim = b"--" + boundary
    parts = body.split(delim)
    fields = {}
    filedata = None
    for p in parts[1:]:
        if p.startswith(b"--"):
            break
        if p.startswith(b"\r\n"):
            p = p[2:]
        hdr_end = p.find(b"\r\n\r\n")
        if hdr_end < 0:
            continue
        headers = p[:hdr_end].decode("utf-8", "replace")
        data = p[hdr_end + 4:]
        if data.endswith(b"\r\n"):
            data = data[:-2]
        nm = re.search(r'name="([^"]*)"', headers)
        name = nm.group(1) if nm else ""
        if "filename=" in headers or name == "file":
            filedata = data
        else:
            fields.setdefault(name, []).append(data.decode("utf-8", "replace"))
    return fields, filedata


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "SayHandWorkBuddyBridge/1.0"

    def log_message(self, fmt, *args):
        if os.environ.get("BRIDGE_VERBOSE"):
            sys.stderr.write("[http] " + (fmt % args) + "\n")

    # --- helpers -------------------------------------------------------------
    def _check_guard(self):
        if self.headers.get("Origin"):
            self._send_json(403, {"error": {"message": "browser origins are not allowed"}})
            return False
        if STATE["key"]:
            auth = self.headers.get("Authorization", "")
            if auth != "Bearer " + STATE["key"]:
                self._send_json(401, {"error": {"message": "unauthorized (local bridge key mismatch)"}})
                return False
        return True

    def _send_json(self, status, obj, close=True):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Connection", "close" if close else "keep-alive")
            self.end_headers()
            self.wfile.write(data)
            self.wfile.flush()
        except Exception:
            pass
        if close:
            self.close_connection = True

    def _read_body(self):
        te = (self.headers.get("Transfer-Encoding") or "").lower()
        if "chunked" in te:
            chunks = []
            while True:
                line = self.rfile.readline()
                if not line:
                    break
                size = int(line.split(b";")[0].strip() or b"0", 16)
                if size == 0:
                    self.rfile.readline()
                    break
                chunks.append(self.rfile.read(size))
                self.rfile.read(2)
            return b"".join(chunks)
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n > 0 else b""

    # --- GET -----------------------------------------------------------------
    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/health", "/healthz"):
            self._send_json(200, {"ok": True, "model": MODEL, "asr": STATE["asr"].state if STATE["asr"] else None}, close=False)
            return
        if not self._check_guard():
            return
        if path.rstrip("/").endswith("/models") or path == "/models":
            self._send_json(200, {"object": "list", "data": [{"id": MODEL, "object": "model", "owned_by": "workbuddy"}]}, close=False)
            return
        self._send_json(404, {"error": {"message": "not found: " + path}}, close=False)

    # --- POST ----------------------------------------------------------------
    def do_POST(self):
        path = self.path.split("?")[0]
        if not self._check_guard():
            return
        try:
            body = self._read_body()
        except Exception as e:
            self._send_json(400, {"error": {"message": "bad request body: %s" % e}})
            return

        if path in ("/v1/tools/asr", "/audio/transcriptions", "/v1/audio/transcriptions"):
            self._handle_asr(path, body)
            return
        if path in ("/responses", "/v1/responses", "/beta/responses"):
            self._handle_responses(path, body)
            return
        self._send_json(404, {"error": {"message": "unknown path " + path}})

    # --- ASR -----------------------------------------------------------------
    def _handle_asr(self, path, body):
        t0 = time.time()
        fields, wav = parse_multipart(self.headers.get("Content-Type", ""), body)
        if not wav:
            self._send_json(400, {"error": {"message": "no audio file in multipart body"}})
            return
        lang = None
        for k in ("language", "languages[]", "languages"):
            if fields.get(k):
                v = fields[k][0].strip().lower()
                if v and v != "auto":
                    lang = v
                break
        if lang is None:
            # SayHand's DeepSeek ASR route sends only the wav. The user speaks Chinese by default;
            # pass zh explicitly so the worker skips unreliable language detection on 1-4 s pieces.
            lang = os.environ.get("SAYHAND_ASR_DEFAULT_LANG", "zh") or None
        prompt = None
        if fields.get("keywords[]"):
            prompt = "以下是普通话或英文的电脑操作指令，可能提到：" + "、".join(fields["keywords[]"][:10])
        tmpdir = os.path.join(STATE["log_dir"], "tmp")
        os.makedirs(tmpdir, exist_ok=True)
        wav_path = os.path.join(tmpdir, "asr-%s.wav" % uuid.uuid4().hex[:12])
        try:
            with open(wav_path, "wb") as f:
                f.write(wav)
            asr = STATE["asr"]
            resp, err = asr.transcribe(wav_path, language=lang, prompt=prompt) if asr else (None, "asr not configured")
        finally:
            try:
                os.remove(wav_path)
            except Exception:
                pass
        ms = int((time.time() - t0) * 1000)
        if err:
            log_event("asr_error", path=path, error=str(err)[:300], bytes=len(wav), ms=ms)
            self._send_json(500, {"error": {"message": "asr failed: " + str(err)[:200]}})
            return
        text = (resp or {}).get("text", "").strip()
        log_event("asr_done", path=path, bytes=len(wav), ms=ms, worker_ms=(resp or {}).get("ms"), chars=len(text), lang=(resp or {}).get("lang"))
        self._send_json(200, {"text": text, "usage": {"type": "duration", "seconds": round(len(wav) / 2.0 / 16000.0, 2)}})

    # --- Responses -----------------------------------------------------------
    def _handle_responses(self, path, body):
        t0 = time.time()
        try:
            req = json.loads(body.decode("utf-8"))
            if not isinstance(req, dict):
                raise ValueError("not a JSON object")
        except Exception as e:
            self._send_json(400, {"error": {"message": "invalid JSON: %s" % e}})
            return
        model = req.get("model") or MODEL
        if model != MODEL:
            log_event("model_override", requested=model, used=MODEL)
            model = MODEL
        stream = bool(req.get("stream", False))
        chat, stat = convert_request(req, model=model)
        payload = json.dumps(chat, ensure_ascii=False).encode("utf-8")
        tool_names = [t.get("function", {}).get("name") for t in chat.get("tools", [])]

        # For streaming, answer headers immediately so SayHand sees no request-phase stall;
        # any upstream failure is reported as an SSE error event.
        translator = None
        if stream:
            try:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
            except Exception:
                self.close_connection = True
                return

            def sse_emit(ev):
                data = ("data: " + json.dumps(ev, ensure_ascii=False) + "\n\n").encode("utf-8")
                try:
                    self.wfile.write(data)
                    self.wfile.flush()
                except Exception as e:
                    raise ClientGone(str(e))

            translator = Translator(sse_emit, model=model)
            emit_for_client = True
        else:
            translator = Translator(None, model=model)
            emit_for_client = False

        upstream_ok = False
        err_msg = None
        attempts = 0
        while True:
            attempts += 1
            try:
                tok, uid = read_auth(force=(attempts > 1))
            except Exception as e:
                err_msg = "auth error: %s" % e
                break
            req_id = uuid.uuid4().hex
            try:
                conn, resp, fresh = _upstream_post_once(tok, uid, payload, req_id)
            except Exception as e:
                err_msg = "upstream connect failed: %s: %s" % (type(e).__name__, e)
                break
            if resp.status == 401 and attempts == 1:
                try:
                    resp.read()
                except Exception:
                    pass
                drop_upstream_conn()
                log_event("auth_401_refreshing")
                refresh_auth_via_cli()
                continue
            if resp.status != 200:
                raw = b""
                try:
                    raw = resp.read()
                except Exception:
                    pass
                drop_upstream_conn()
                err_msg = "upstream HTTP %d: %s" % (resp.status, safe_error_text(raw.decode("utf-8", "replace"), tok))
                break

            # read upstream SSE
            try:
                while True:
                    line = resp.readline()
                    if not line:
                        break
                    s = line.strip()
                    if not s.startswith(b"data:"):
                        continue
                    data = s[5:].strip()
                    if data == b"[DONE]":
                        break
                    try:
                        obj = json.loads(data.decode("utf-8", "replace"))
                    except Exception:
                        continue
                    translator.feed_chunk(obj)
                upstream_ok = True
            except ClientGone:
                # downstream went away (cancel / hedge loser): stop reading and drop upstream conn
                err_msg = "__client_gone__"
                drop_upstream_conn()
                break
            except (socket.timeout, TimeoutError) as e:
                err_msg = "upstream read timeout"
                drop_upstream_conn()
                break
            except Exception as e:
                err_msg = "upstream stream failed: %s: %s" % (type(e).__name__, e)
                drop_upstream_conn()
                break

            # if connection closed cleanly, response can be reused; if response had Connection: close, drop
            try:
                if resp.will_close:
                    drop_upstream_conn()
            except Exception:
                drop_upstream_conn()
            break

        ms_total = int((time.time() - t0) * 1000)

        if err_msg == "__client_gone__":
            log_event("req_cancelled", path=path, stream=stream, ms=ms_total, tools=tool_names)
            return

        if not upstream_ok or err_msg:
            log_event("req_error", path=path, stream=stream, ms=ms_total, error=err_msg[:400], tools=tool_names)
            if stream:
                try:
                    translator.finish(error={"message": err_msg[:300], "code": "upstream_error"})
                except ClientGone:
                    pass
            else:
                self._send_json(502, {"error": {"message": err_msg[:300], "type": "upstream_error"}})
            return

        if stream:
            try:
                final = translator.finish()
            except ClientGone:
                log_event("req_cancelled", path=path, stream=stream, ms=ms_total, tools=tool_names)
                return
            if final:
                calls = [(o.get("name"), len(o.get("arguments", ""))) for o in final["output"] if o.get("type") == "function_call"]
                log_event(
                    "req_done", path=path, stream=True, ms_first=translator.first_event_ms, ms=ms_total,
                    tools=calls or tool_names, finish=translator.finish_reason,
                    in_tok=final["usage"]["input_tokens"], out_tok=final["usage"]["output_tokens"],
                    cached=final["usage"]["input_tokens_details"]["cached_tokens"],
                    credit=(translator.usage_raw or {}).get("credit"),
                )
            return
        final = translator.finish()
        if not final:
            self._send_json(502, {"error": {"message": "upstream returned no response"}})
            return
        # strip fields SayHand doesn't need but keep standard shape
        log_event(
            "req_done", path=path, stream=False, ms=ms_total, finish=translator.finish_reason,
            tools=[(o.get("name"), len(o.get("arguments", ""))) for o in final["output"] if o.get("type") == "function_call"] or tool_names,
            in_tok=final["usage"]["input_tokens"], out_tok=final["usage"]["output_tokens"],
            cached=final["usage"]["input_tokens_details"]["cached_tokens"],
            credit=(translator.usage_raw or {}).get("credit"),
        )
        self._send_json(200, final)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=49831)
    ap.add_argument("--env-file", default=os.path.join(HERE, ".env"))
    ap.add_argument("--log-dir", default=os.path.join(HERE, "logs", "bridge"))
    ap.add_argument("--asr-python", default=ASR_PY)
    ap.add_argument("--asr-worker", default=ASR_WORKER_DEFAULT)
    ap.add_argument("--no-asr", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    env = load_env_file(args.env_file)
    STATE["key"] = os.environ.get("SAYHAND_BRIDGE_KEY") or env.get("SAYHAND_BRIDGE_KEY", "")
    if not STATE["key"]:
        sys.stderr.write("ERROR: SAYHAND_BRIDGE_KEY not found in %s\n" % args.env_file)
        return 2
    STATE["log_dir"] = args.log_dir
    STATE["quiet_logs"] = args.quiet
    STATE["auth_file"] = os.environ.get("SAYHAND_AUTH_FILE", AUTH_FILE)

    asr = AsrManager(args.asr_python, args.asr_worker, enabled=not args.no_asr)
    STATE["asr"] = asr
    if not args.no_asr:
        threading.Thread(target=asr.start, daemon=True).start()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    log_event("bridge_start", host=args.host, port=args.port, model=MODEL, asr=not args.no_asr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
