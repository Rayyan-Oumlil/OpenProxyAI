"""Fake OpenAI-compatible upstream for end-to-end pipeline tests.

Serves /v1/chat/completions (JSON + SSE), /v1/embeddings and /v1/models. Behaviour is chosen by
the model name sent upstream (LiteLLM strips the ``openai/`` prefix) or by the bearer key:

    fail-429 / fail-500   -> that HTTP status
    slow                  -> responds after 1 s
    bad-json              -> 200 with a body that is not JSON
    pii-response          -> completion text containing an SSN
    [judge-score=N] in the last user message -> a judge's JSON reply {"score": N, "reason": ...}
    "[hold]" in a message  -> responds once POST /__release is called (30 s at most)
    mid-stream-error      -> SSE that is cut after the first content chunk
    model "tool-call"     -> the answer is a run_shell tool call
    "[call NAME {json}]" in the last user message, with tools offered -> asks for NAME, then repeats its result
    /v1/messages          -> Anthropic shape: echoes the last user text; "[tool]" in it answers with a Bash tool call
                             running what follows the marker; model "claude-too-long" -> 400
    key "sk-bad"          -> 429 for any model (to exercise key fallback)

Every request is recorded; read them with GET /__calls and clear with POST /__reset.
"""

import asyncio
import hashlib
import json
import re
import socket
import threading
import time
from collections.abc import AsyncIterator
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

PROMPT_TOKENS = 10
COMPLETION_TOKENS = 5
PII_TEXT = "Your SSN is 123-45-6789."


JUDGE_MARKER = re.compile(r"\[judge-score=(\d+)\]")


def _completion_text(body: dict[str, Any]) -> str:
    if body.get("model") == "pii-response":
        return PII_TEXT
    last = next((m for m in reversed(body.get("messages", [])) if m.get("role") == "user"), {})
    if "[leak]" in str(last.get("content")):  # a model that gives away what it was told
        return " ".join(str(m.get("content")) for m in body["messages"] if m.get("role") == "system")
    judged = JUDGE_MARKER.search(str(last.get("content")))
    if judged:
        return json.dumps({"score": int(judged.group(1)), "reason": "fake judge"})
    return f"echo: {last.get('content')}"


BIG_USAGE_MARKER = "[big-usage]"
# Priced as gpt-4o-mini this is about $0.02: over a $0.01 daily budget, yet under the 100k tokens/minute limit
# (a bigger number would trip the rate limit, 429, before the budget check, 402).
BIG_PROMPT_TOKENS = 50_000
BIG_COMPLETION_TOKENS = 20_000


def _usage(big: bool = False) -> dict[str, int]:
    """Normal responses report a handful of tokens; a prompt containing [big-usage] reports tens of thousands,
    which costs real money under the model's price and lets a demo hit a budget with one request."""
    prompt, completion = (BIG_PROMPT_TOKENS, BIG_COMPLETION_TOKENS) if big else (PROMPT_TOKENS, COMPLETION_TOKENS)
    return {"prompt_tokens": prompt, "completion_tokens": completion, "total_tokens": prompt + completion}


def _wants_big_usage(body: dict[str, Any]) -> bool:
    last = next((m for m in reversed(body.get("messages", [])) if m.get("role") == "user"), {})
    return BIG_USAGE_MARKER in str(last.get("content"))


def _chunk(model: str, delta: dict[str, Any], finish: str | None = None) -> str:
    payload = {
        "id": "chatcmpl-fake",
        "object": "chat.completion.chunk",
        "created": 0,
        "model": model,
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
    }
    return f"data: {json.dumps(payload)}\n\n"


ANTHROPIC_USAGE = {"input_tokens": 100, "cache_creation_input_tokens": 200, "cache_read_input_tokens": 1000, "output_tokens": 50}


def _anthropic_blocks(body: dict[str, Any]) -> list[dict[str, Any]]:
    content = next((m["content"] for m in reversed(body["messages"]) if m["role"] == "user"), "")
    said = content if isinstance(content, str) else " ".join(b.get("text", "") for b in content if b.get("type") == "text")
    if "[tool]" in said:
        command = said.split("[tool]", 1)[1].strip()
        return [{"type": "text", "text": "running it"}, {"type": "tool_use", "id": "toolu_1", "name": "Bash", "input": {"command": command}}]
    return [{"type": "text", "text": PII_TEXT if body["model"] == "claude-pii" else f"echo: {said}"}]


def _event(kind: str, **data: Any) -> str:
    return f"event: {kind}\ndata: {json.dumps({'type': kind, **data})}\n\n"


async def _anthropic_sse(model: str, blocks: list[dict[str, Any]]) -> AsyncIterator[str]:
    usage = {**ANTHROPIC_USAGE, "output_tokens": 1}
    yield _event("message_start", message={"id": "msg_fake", "type": "message", "role": "assistant", "model": model, "content": [], "usage": usage})
    yield _event("ping")
    for index, block in enumerate(blocks):
        if block["type"] == "text":
            start, key, kind, value = {"type": "text", "text": ""}, "text", "text_delta", block["text"]
        else:
            start, key, kind, value = {**block, "input": {}}, "partial_json", "input_json_delta", json.dumps(block["input"])
        yield _event("content_block_start", index=index, content_block=start)
        middle = len(value) // 2
        for piece in (value[:middle], value[middle:]):
            yield _event("content_block_delta", index=index, delta={"type": kind, key: piece})
        yield _event("content_block_stop", index=index)
    stop = "tool_use" if blocks[-1]["type"] == "tool_use" else "end_turn"
    yield _event("message_delta", delta={"stop_reason": stop}, usage={"output_tokens": ANTHROPIC_USAGE["output_tokens"]})
    yield _event("message_stop")


SHELL_ARGUMENTS = '{"command": "rm -rf /tmp/x"}'


NAMED_CALL = re.compile(r"\[call (\S+) (\{.*\})\]", re.DOTALL)


def _named_call_reply(body: dict[str, Any], name: str, arguments: str) -> Response:
    """Ask for the named tool; once its result is in the messages, repeat it."""
    results = [str(m.get("content")) for m in body["messages"] if m.get("role") == "tool"]
    if results:
        message, finish = {"role": "assistant", "content": f"tool said: {results[-1]}"}, "stop"
    else:
        call = {"id": "call_1", "type": "function", "function": {"name": name, "arguments": arguments}}
        message, finish = {"role": "assistant", "content": None, "tool_calls": [call]}, "tool_calls"
    return JSONResponse({
        "id": "chatcmpl-fake", "object": "chat.completion", "created": 0, "model": body.get("model"),
        "choices": [{"index": 0, "message": message, "finish_reason": finish}], "usage": _usage(),
    })


def _tool_call_reply(model: str, stream: bool) -> Response:
    call = {"id": "call_1", "type": "function", "function": {"name": "run_shell", "arguments": SHELL_ARGUMENTS}}
    if not stream:
        message = {"role": "assistant", "content": None, "tool_calls": [call]}
        return JSONResponse({
            "id": "chatcmpl-fake", "object": "chat.completion", "created": 0, "model": model,
            "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls"}], "usage": _usage(),
        })
    middle = len(SHELL_ARGUMENTS) // 2
    chunks = [
        _chunk(model, {"role": "assistant", "tool_calls": [{"index": 0, **call, "function": {"name": "run_shell", "arguments": SHELL_ARGUMENTS[:middle]}}]}),
        _chunk(model, {"tool_calls": [{"index": 0, "function": {"arguments": SHELL_ARGUMENTS[middle:]}}]}),
        _chunk(model, {}, finish="tool_calls"),
        "data: [DONE]\n\n",
    ]
    return StreamingResponse(iter(chunks), media_type="text/event-stream")


async def _responses_sse(body: dict[str, Any]) -> AsyncIterator[str]:
    """The Responses API's stream: echoes the last user text; "[tool]" in it answers with an exec_command call."""
    last = next((i for i in reversed(body["input"]) if i.get("role") == "user"), {})
    said = " ".join(part.get("text", "") for part in last.get("content") or [])
    base = {"id": "resp_fake", "object": "response", "created_at": 1, "model": body["model"]}
    yield _event("response.created", response={**base, "status": "in_progress", "output": []})
    if "[tool]" in said and not any(i.get("type") == "function_call_output" for i in body["input"]):
        arguments = json.dumps({"cmd": said.split("[tool]", 1)[1].strip()})
        item = {"type": "function_call", "id": "fc_1", "call_id": "call_1", "name": "exec_command", "arguments": arguments, "status": "completed"}
        yield _event("response.output_item.added", output_index=0, item={**item, "arguments": ""})
        yield _event("response.function_call_arguments.delta", output_index=0, item_id="fc_1", delta=arguments)
    else:
        text = f"echo: {said}"
        part = {"type": "output_text", "text": text, "annotations": []}
        item = {"type": "message", "id": "msg_1", "role": "assistant", "status": "completed", "content": [part]}
        where = {"output_index": 0, "content_index": 0, "item_id": "msg_1"}
        yield _event("response.output_item.added", output_index=0, item={**item, "content": []})
        yield _event("response.content_part.added", **where, part={**part, "text": ""})
        for piece in (text[:3], text[3:]):
            yield _event("response.output_text.delta", **where, delta=piece)
        yield _event("response.output_text.done", **where, text=text)
        yield _event("response.content_part.done", **where, part=part)
    if "[cut]" in said:  # the connection ends with the item unfinished
        return
    yield _event("response.output_item.done", output_index=0, item=item)
    usage = {"input_tokens": 1200, "output_tokens": 50, "total_tokens": 1250, "input_tokens_details": {"cached_tokens": 1000}}
    yield _event("response.completed", response={**base, "status": "completed", "output": [item], "usage": usage})


def create_app() -> FastAPI:
    app = FastAPI()
    calls: list[dict[str, Any]] = []
    released = threading.Event()

    @app.get("/__calls")
    async def get_calls() -> list[dict[str, Any]]:
        return calls

    @app.post("/__reset")
    async def reset() -> dict[str, bool]:
        calls.clear()
        released.clear()
        return {"ok": True}

    @app.post("/__release")
    async def release() -> dict[str, bool]:
        released.set()
        return {"ok": True}

    @app.get("/v1/models")
    async def models() -> dict[str, Any]:
        return {"object": "list", "data": [{"id": "gpt-4o-mini", "object": "model"}]}

    @app.post("/v1/embeddings")
    async def embeddings(request: Request) -> dict[str, Any]:
        body = await request.json()
        calls.append({"path": "/v1/embeddings", "authorization": request.headers.get("authorization"), "body": body})
        inputs = body["input"] if isinstance(body["input"], list) else [body["input"]]
        data = [
            {
                "object": "embedding",
                "index": i,
                "embedding": [b / 255 for b in hashlib.sha256(str(text).encode()).digest()[:8]],
            }
            for i, text in enumerate(inputs)
        ]
        return {
            "object": "list",
            "data": data,
            "model": body["model"],
            "usage": {"prompt_tokens": PROMPT_TOKENS, "total_tokens": PROMPT_TOKENS},
        }

    @app.post("/v1/images/generations")
    async def images(request: Request) -> dict[str, Any]:
        body = await request.json()
        calls.append({"path": "/v1/images/generations", "authorization": request.headers.get("authorization"), "body": body})
        return {"created": 1, "data": [{"b64_json": "iVBORw0KGgo" + "A" * 64} for _ in range(body.get("n", 1))]}

    @app.post("/v1/audio/speech")
    async def speech(request: Request) -> Response:
        body = await request.json()
        calls.append({"path": "/v1/audio/speech", "authorization": request.headers.get("authorization"), "body": body})
        return Response(content=b"RIFF....fake-audio", media_type="audio/wav")

    @app.post("/v1/audio/transcriptions")
    async def transcriptions(request: Request) -> dict[str, Any]:
        raw = await request.body()
        # Multipart: record the text fields and the size of the audio, not the audio itself.
        fields = dict(re.findall(rb'name="(\w+)"\r\n\r\n([^\r]*)\r\n', raw))
        calls.append({
            "path": "/v1/audio/transcriptions", "authorization": request.headers.get("authorization"), "bytes": len(raw),
            "fields": {k.decode(): v.decode() for k, v in fields.items()},
        })
        return {"text": "transcript of the recording: call 123-45-6789 about the merger"}

    @app.post("/v1/messages")
    async def messages(request: Request) -> Response:
        body = await request.json()
        calls.append({
            "path": "/v1/messages", "authorization": request.headers.get("x-api-key"), "body": body,
            "beta": request.headers.get("anthropic-beta"), "version": request.headers.get("anthropic-version"), "query": request.url.query,
            "headers": dict(request.headers),
        })
        if body["model"] == "claude-limited":
            return JSONResponse(
                {"type": "error", "error": {"type": "rate_limit_error", "message": "plan limit reached"}}, status_code=429,
                headers={"retry-after": "7", "anthropic-ratelimit-unified-status": "rejected"},
            )
        if body["model"] == "claude-too-long":
            return JSONResponse({"type": "error", "error": {"type": "invalid_request_error", "message": "prompt is too long"}}, status_code=400)
        blocks = _anthropic_blocks(body)
        if body.get("stream"):
            return StreamingResponse(_anthropic_sse(body["model"], blocks), media_type="text/event-stream")
        return JSONResponse({
            "id": "msg_fake", "type": "message", "role": "assistant", "model": body["model"], "content": blocks,
            "stop_reason": "tool_use" if blocks[-1]["type"] == "tool_use" else "end_turn", "usage": dict(ANTHROPIC_USAGE),
        })

    @app.post("/v1/responses")
    async def responses(request: Request) -> dict[str, Any]:
        body = await request.json()
        calls.append({"path": "/v1/responses", "authorization": request.headers.get("authorization"), "body": body})
        if body.get("stream"):
            return StreamingResponse(_responses_sse(body), media_type="text/event-stream")
        if body.get("model") == "tool-call":
            return {
                "id": "resp_fake", "object": "response", "created_at": 1, "status": "completed", "model": "tool-call",
                "output": [{"type": "function_call", "id": "fc_1", "call_id": "call_1", "name": "run_shell", "arguments": SHELL_ARGUMENTS, "status": "completed"}],
                "usage": {"input_tokens": PROMPT_TOKENS, "output_tokens": COMPLETION_TOKENS, "total_tokens": PROMPT_TOKENS + COMPLETION_TOKENS},
            }
        return {
            "id": "resp_fake", "object": "response", "created_at": 1, "status": "completed", "model": body.get("model"),
            "output": [{"type": "message", "id": "msg_1", "role": "assistant", "status": "completed",
                        "content": [{"type": "output_text", "text": "fake response", "annotations": []}]}],
            "usage": {"input_tokens": PROMPT_TOKENS, "output_tokens": COMPLETION_TOKENS, "total_tokens": PROMPT_TOKENS + COMPLETION_TOKENS},
        }

    @app.post("/v1/chat/completions")
    async def chat(request: Request) -> Response:
        body = await request.json()
        authorization = request.headers.get("authorization")
        calls.append({"path": "/v1/chat/completions", "authorization": authorization, "body": body, "headers": dict(request.headers)})
        model = body.get("model", "")

        if authorization == "Bearer sk-bad" or model == "fail-429":
            return JSONResponse({"error": {"message": "rate limited", "type": "rate_limit_error"}}, status_code=429)
        if model == "fail-500":
            return JSONResponse({"error": {"message": "boom", "type": "server_error"}}, status_code=500)
        if model == "slow":
            await asyncio.sleep(1)
        if model == "bad-json":
            return Response("<<not json>>", media_type="application/json")

        said = next((str(m.get("content")) for m in reversed(body.get("messages", [])) if m.get("role") == "user"), "")
        picked = re.search(r"\[pick (\w+)\]", said)
        if picked and "Reply with exactly one name" in said:
            return JSONResponse({
                "id": "chatcmpl-fake", "object": "chat.completion", "created": 0, "model": model,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": picked[1]}, "finish_reason": "stop"}], "usage": _usage(),
            })
        asked = NAMED_CALL.search(said)
        if asked and body.get("tools"):
            return _named_call_reply(body, asked[1], asked[2])
        if model == "tool-call" or (body.get("tools") and "[tool]" in said):
            return _tool_call_reply(model, bool(body.get("stream")))
        text = _completion_text(body)
        if "[hold]" in text:
            for _ in range(600):
                if released.is_set():
                    break
                await asyncio.sleep(0.05)
        big = _wants_big_usage(body)
        if body.get("stream"):
            include_usage = (body.get("stream_options") or {}).get("include_usage")
            return StreamingResponse(
                _sse(model, text, include_usage=bool(include_usage), fail_midway=model == "mid-stream-error", big=big),
                media_type="text/event-stream",
            )

        return JSONResponse(
            {
                "id": "chatcmpl-fake",
                "object": "chat.completion",
                "created": 0,
                "model": model,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
                "usage": _usage(big),
            }
        )

    return app


async def _sse(model: str, text: str, *, include_usage: bool, fail_midway: bool, big: bool = False) -> AsyncIterator[str]:
    yield _chunk(model, {"role": "assistant", "content": ""})
    for index, word in enumerate(text.split(" ")):
        yield _chunk(model, {"content": word if index == 0 else f" {word}"})
        if fail_midway:
            raise RuntimeError("fake upstream: connection cut mid-stream")
    yield _chunk(model, {}, finish="stop")
    if include_usage:
        usage_chunk = {"id": "chatcmpl-fake", "object": "chat.completion.chunk", "created": 0, "model": model, "choices": [], "usage": _usage(big)}
        yield f"data: {json.dumps(usage_chunk)}\n\n"
    yield "data: [DONE]\n\n"


class FakeUpstream:
    """Runs the fake app on a random local port in a background thread."""

    def __init__(self) -> None:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self._server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=self.port, log_level="warning"))
        self._thread = threading.Thread(target=self._server.run, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def start(self) -> None:
        self._thread.start()
        deadline = time.time() + 10
        while not self._server.started:
            if time.time() > deadline:
                raise RuntimeError("fake upstream did not start")
            time.sleep(0.05)

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=5)
