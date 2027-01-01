"""The Anthropic Messages request. Only what the gateway reads is declared; every other field is forwarded as it was sent."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class MessagesRequest(BaseModel):
	model: str
	messages: list[dict[str, Any]] = Field(min_length=1)
	max_tokens: int | None = None
	system: str | list[Any] | None = None
	stream: bool = False

	model_config = ConfigDict(extra="allow")
