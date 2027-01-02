"""Reading an uploaded text, PDF or Word file, for the routes that take one."""

from __future__ import annotations

import asyncio

from fastapi import HTTPException, UploadFile

from app.services import text_extraction


async def read_upload(file: UploadFile) -> tuple[str, bytes, str]:
	"""The file's name, bytes and text. 413 when it is too large, 422 when it cannot be read."""
	name = (file.filename or "document")[:200]
	limit = text_extraction.size_limit(name)
	data = await file.read(limit + 1)
	if len(data) > limit:
		raise HTTPException(
			status_code=413, detail={"error": "file_too_large", "detail": f"This kind of file must be {limit // 1_000_000} MB or smaller"},
		)
	try:
		content = await asyncio.to_thread(text_extraction.extract, name, data)
	except text_extraction.Unreadable as exc:
		raise HTTPException(status_code=422, detail={"error": "invalid_file", "detail": str(exc)}) from exc
	return name, data, content
