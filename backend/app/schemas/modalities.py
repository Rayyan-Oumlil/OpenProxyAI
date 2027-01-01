"""Request schemas for the non-chat endpoints (Phase 5). Limits are here because everything in a request is scanned by policy."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

MAX_MODEL_CHARS = 100
Model = Annotated[str, StringConstraints(min_length=1, max_length=MAX_MODEL_CHARS)]

MAX_RERANK_DOCUMENTS = 1_000
MAX_RERANK_QUERY_CHARS = 10_000
MAX_RERANK_DOCUMENT_CHARS = 50_000
MAX_RERANK_TOTAL_CHARS = 1_000_000


class RerankRequest(BaseModel):
	"""Cohere-style rerank: ``documents`` are strings (or ``{"text": ...}`` objects), returned ordered by relevance to ``query``."""

	model_config = ConfigDict(extra="forbid")

	model: Model
	query: str = Field(min_length=1, max_length=MAX_RERANK_QUERY_CHARS)
	documents: list[str | dict[str, str]] = Field(min_length=1, max_length=MAX_RERANK_DOCUMENTS)
	top_n: int | None = Field(default=None, ge=1, le=MAX_RERANK_DOCUMENTS)
	return_documents: bool = True

	@field_validator("documents")
	@classmethod
	def _sized(cls, documents: list[str | dict[str, str]]) -> list[str | dict[str, str]]:
		total = 0
		for document in documents:
			text = document if isinstance(document, str) else document.get("text")
			if not isinstance(text, str):
				raise ValueError('a document is a string or {"text": "..."}')
			if len(text) > MAX_RERANK_DOCUMENT_CHARS:
				raise ValueError(f"a document is longer than {MAX_RERANK_DOCUMENT_CHARS} characters")
			total += len(text)
		if total > MAX_RERANK_TOTAL_CHARS:
			raise ValueError(f"the documents together are longer than {MAX_RERANK_TOTAL_CHARS} characters")
		return documents

	def texts(self) -> list[str]:
		return [d if isinstance(d, str) else d["text"] for d in self.documents]


MAX_IMAGE_PROMPT_CHARS = 4_000
MAX_IMAGES_PER_REQUEST = 4
ImageSize = Literal["auto", "256x256", "512x512", "1024x1024", "1024x1536", "1536x1024", "1024x1792", "1792x1024"]


class ImageRequest(BaseModel):
	"""OpenAI-style image generation. The prompt is the only text, and it is scanned like any prompt."""

	model_config = ConfigDict(extra="forbid")

	model: Model
	prompt: str = Field(min_length=1, max_length=MAX_IMAGE_PROMPT_CHARS)
	n: int = Field(default=1, ge=1, le=MAX_IMAGES_PER_REQUEST)
	size: ImageSize | None = None
	quality: Literal["standard", "hd", "low", "medium", "high", "auto"] | None = None
	style: Literal["vivid", "natural"] | None = None
	response_format: Literal["url", "b64_json"] | None = None
	user: str | None = Field(default=None, max_length=200)


MAX_SPEECH_INPUT_CHARS = 4_096
SPEECH_FORMATS = {"mp3": "audio/mpeg", "opus": "audio/opus", "aac": "audio/aac", "flac": "audio/flac", "wav": "audio/wav", "pcm": "audio/pcm"}


class SpeechRequest(BaseModel):
	"""Text to speech. The text is scanned like any prompt; the audio that comes back is derived from it."""

	model_config = ConfigDict(extra="forbid")

	model: Model
	input: str = Field(min_length=1, max_length=MAX_SPEECH_INPUT_CHARS)
	voice: str = Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")
	response_format: Literal["mp3", "opus", "aac", "flac", "wav", "pcm"] = "mp3"
	speed: float | None = Field(default=None, ge=0.25, le=4.0)


MAX_AUDIO_BYTES = 25 * 1024 * 1024  # the limit OpenAI applies; reading stops one byte past it
AUDIO_EXTENSIONS = frozenset({"flac", "m4a", "mp3", "mp4", "mpeg", "mpga", "oga", "ogg", "wav", "webm"})
TRANSCRIPT_FORMATS = ("json", "text", "srt", "verbose_json", "vtt")


class TranscriptionRequest(BaseModel):
	"""Speech to text. ``data`` is the audio, already size-checked by the route. Its content cannot be read, so the gateway treats the
	request as uninspected for classification; only ``prompt`` (an optional text hint to the model) is scanned."""

	model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

	model: Model
	filename: str = Field(min_length=1, max_length=255)
	data: bytes = Field(repr=False)
	language: str | None = Field(default=None, pattern=r"^[a-z]{2,3}(-[A-Za-z]{2,4})?$")
	prompt: str | None = Field(default=None, max_length=1_000)
	response_format: Literal["json", "text", "srt", "verbose_json", "vtt"] = "json"
	temperature: float | None = Field(default=None, ge=0, le=1)

	@field_validator("filename")
	@classmethod
	def _audio_extension(cls, name: str) -> str:
		extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
		if extension not in AUDIO_EXTENSIONS:
			raise ValueError("the file must be audio: " + ", ".join(sorted(AUDIO_EXTENSIONS)))
		return name

	@field_validator("data")
	@classmethod
	def _not_empty(cls, data: bytes) -> bytes:
		if not data:
			raise ValueError("the audio file is empty")
		if len(data) > MAX_AUDIO_BYTES:
			raise ValueError(f"the audio file is larger than {MAX_AUDIO_BYTES} bytes")
		return data


# -- responses ---------------------------------------------------------------------------------------

MAX_RESPONSES_INPUT_ITEMS = 500
MAX_STREAMED_INPUT_ITEMS = 5_000  # a coding agent resends its whole session, every call and result, on each turn


class ResponsesRequest(BaseModel):
    """OpenAI Responses API, narrowed to what the gateway can govern.

    Unknown fields are refused rather than forwarded: this API grows quickly, and a field that makes the provider keep state, run a
    tool or fetch a URL would otherwise pass straight through. ``store`` and ``previous_response_id`` need the org to allow provider
    state; only tools the client runs are accepted. A streamed
    request, as Codex sends it, may also carry grouped and free-form tools and the reasoning fields below.
    """

    model_config = ConfigDict(extra="forbid")

    model: Model
    input: str | list[dict[str, Any]] = Field(max_length=None)
    instructions: str | None = Field(default=None, max_length=50_000)
    max_output_tokens: int | None = Field(default=None, ge=1, le=200_000)
    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, ge=0, le=1)
    tools: list[dict[str, Any]] | None = Field(default=None, max_length=128)
    tool_choice: str | dict[str, Any] | None = None
    parallel_tool_calls: bool | None = None
    text: dict[str, Any] | None = None  # output format (e.g. a JSON schema)
    metadata: dict[str, str] | None = Field(default=None, max_length=16)
    user: str | None = Field(default=None, max_length=200)
    truncation: Literal["auto", "disabled"] | None = None
    store: bool | None = None
    previous_response_id: str | None = Field(default=None, max_length=200)
    stream: bool | None = None
    include: list[Literal["reasoning.encrypted_content"]] | None = None
    reasoning: dict[str, Any] | None = None
    prompt_cache_key: str | None = Field(default=None, max_length=200)
    client_metadata: dict[str, str] | None = None  # accepted and not forwarded

    @field_validator("input")
    @classmethod
    def _bounded(cls, value: Any) -> Any:
        if isinstance(value, str):
            if not value.strip():
                raise ValueError("input cannot be blank")
            if len(value) > 500_000:
                raise ValueError("input is longer than 500000 characters")
        else:
            if not value or len(value) > MAX_STREAMED_INPUT_ITEMS:
                raise ValueError(f"input must have between 1 and {MAX_STREAMED_INPUT_ITEMS} items")
            scan = _walk_input(value)
            if scan.too_large:
                raise ValueError(f"input has more than {MAX_INPUT_NODES} fields")  # refused here so the walker's cap cannot be reached later
            if scan.malformed:
                raise ValueError("an input item has no type and is not a message with a role and content")
        return value

    @field_validator("tools")
    @classmethod
    def _client_side_tools_only(cls, tools: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
        for tool in tools or []:
            grouped = tool.get("tools") if tool.get("type") == "namespace" else [tool]
            if not isinstance(grouped, list) or any(not isinstance(t, dict) or t.get("type") not in ("function", "custom") for t in grouped):
                raise ValueError(
                    f"tool type {tool.get('type')!r} runs at the provider, or holds one that does, and is not allowed; only client-side tools are"
                )
        return tools

    @model_validator(mode="after")
    def _streamed_fields_need_a_stream(self) -> "ResponsesRequest":
        if self.stream:
            return self
        if isinstance(self.input, list) and len(self.input) > MAX_RESPONSES_INPUT_ITEMS:
            raise ValueError(f"input must have between 1 and {MAX_RESPONSES_INPUT_ITEMS} items unless the request is streamed")
        extra = [name for name in ("include", "reasoning", "prompt_cache_key", "client_metadata") if getattr(self, name) is not None]
        if extra or any(tool.get("type") != "function" for tool in self.tools or []):
            raise ValueError(f"only a streamed request may carry {', '.join(extra) or 'tools other than function tools'}")
        return self

    def has_uninspectable_input(self) -> bool:
        """True when any part of the input is content the gateway cannot read, or is of a kind it does not know. Walks the whole
        structure, every field, because the provider reads all of it, not only ``content``. An unknown part type fails closed."""
        return _walk_input(self.input).uninspectable

    def references_provider_state(self) -> bool:
        """True when the input points at something the provider is holding (a stored item or an uploaded file) instead of carrying it."""
        return _walk_input(self.input).provider_reference


# Part and item types whose content is text the gateway reads. Anything else (images, files, audio, encrypted reasoning, a type that
# does not exist yet) is treated as unreadable rather than assumed harmless.
READABLE_INPUT_TYPES = frozenset({"message", "input_text", "output_text", "text", "refusal", "function_call", "function_call_output", "summary_text"})
UNREADABLE_INPUT_KEYS = frozenset({"image_url", "file_id", "file_data", "file_url", "input_audio", "audio", "input_image", "input_file", "encrypted_content"})
PROVIDER_REFERENCE_KEYS = frozenset({"file_id"})
PROVIDER_REFERENCE_TYPES = frozenset({"item_reference"})


MAX_INPUT_NODES = 50_000
# What an item of each kind must carry inline. An item that names a stored one (an ``id``) but lacks its body is a reference to state
# the provider holds, whatever its ``type`` says.
INLINE_FIELDS = {"message": ("role", "content"), "function_call": ("call_id", "name", "arguments"), "function_call_output": ("call_id", "output")}


class _InputScan:
    __slots__ = ("uninspectable", "provider_reference", "too_large", "malformed")

    def __init__(self) -> None:
        self.uninspectable = False
        self.provider_reference = False
        self.too_large = False
        self.malformed = False


def _check_top_level_items(items: Any, scan: _InputScan) -> None:
    """Every top-level item must be a known shape carrying its own content; anything else fails closed."""
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            scan.malformed = True
            continue
        kind = item.get("type")
        if kind is None:  # the short form: {"role": ..., "content": ...}
            if "role" not in item or "content" not in item:
                scan.malformed = True
                if "id" in item:
                    scan.provider_reference = True
            continue
        required = INLINE_FIELDS.get(kind)
        if required is not None and any(field not in item for field in required):
            scan.provider_reference = scan.provider_reference or "id" in item  # names a stored item without carrying it
            scan.malformed = True


def _walk_input(value: Any) -> _InputScan:
    scan = _InputScan()
    _check_top_level_items(value, scan)
    stack: list[Any] = [value]
    visited = 0
    while stack:
        node = stack.pop()
        visited += 1
        if visited > MAX_INPUT_NODES:
            # Unreachable for a validated request (the validator refuses it); if it is ever reached, assume the worst on both counts.
            scan.too_large = scan.uninspectable = scan.provider_reference = True
            break
        if isinstance(node, list):
            stack.extend(node)
        elif isinstance(node, dict):
            kind = node.get("type")
            if kind is not None and kind not in READABLE_INPUT_TYPES:
                scan.uninspectable = True
            if kind in PROVIDER_REFERENCE_TYPES:
                scan.provider_reference = True
            for key, child in node.items():
                if key in UNREADABLE_INPUT_KEYS:
                    scan.uninspectable = True
                if key in PROVIDER_REFERENCE_KEYS:
                    scan.provider_reference = True
                if isinstance(child, (list, dict)):
                    stack.append(child)
    return scan
