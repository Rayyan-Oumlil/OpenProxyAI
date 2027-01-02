"""The text of an uploaded or fetched file: plain text, PDF or Word. Pure, and CPU bound: call it off the event loop.

Pages of a PDF are separated by a form feed, which ``corpus.clean`` uses to find headers and footers that repeat.
A file with no text to read (a scanned page, say) is refused: there is no character recognition here.
"""

from __future__ import annotations

import io
import zipfile

MAX_TEXT_BYTES = 1_000_000
MAX_FILE_BYTES = 10_000_000  # a PDF or Word file
MAX_UNPACKED_BYTES = 50_000_000  # what a Word file may unpack to
MAX_PAGES = 1000
MAX_CHARS = 3_000_000
TEXT_SUFFIXES = (".txt", ".md", ".csv", ".log", ".json")


class Unreadable(ValueError):
	"""Why a file was not read, in one sentence that may be shown to the person who sent it."""


def suffix_of(name: str) -> str:
	dot = name.rfind(".")
	return name[dot:].lower() if dot >= 0 else ""


def size_limit(name: str) -> int:
	return MAX_FILE_BYTES if suffix_of(name) in (".pdf", ".docx") else MAX_TEXT_BYTES


def supported(name: str) -> bool:
	return suffix_of(name) in (*TEXT_SUFFIXES, ".pdf", ".docx", "")


def _pdf(data: bytes) -> str:
	from pypdf import PdfReader

	reader = PdfReader(io.BytesIO(data))
	if reader.is_encrypted:
		raise Unreadable("The PDF is protected by a password.")
	if len(reader.pages) > MAX_PAGES:
		raise Unreadable(f"The PDF has more than {MAX_PAGES} pages.")
	pages, size = [], 0
	for page in reader.pages:
		pages.append(page.extract_text() or "")
		size += len(pages[-1])
		if size > MAX_CHARS:
			raise Unreadable("The file holds too much text.")
	return "\f".join(pages)


def _docx(data: bytes) -> str:
	with zipfile.ZipFile(io.BytesIO(data)) as archive:
		if sum(entry.file_size for entry in archive.infolist()) > MAX_UNPACKED_BYTES:
			raise Unreadable("The Word file is too large once unpacked.")
	import docx
	from docx.table import Table

	blocks = []
	for block in docx.Document(io.BytesIO(data)).iter_inner_content():
		if isinstance(block, Table):
			blocks += [" | ".join(cell.text.strip() for cell in row.cells) for row in block.rows]
		else:
			blocks.append(block.text)
	return "\n\n".join(b for b in blocks if b.strip())


def extract(name: str, data: bytes) -> str:
	if len(data) > size_limit(name):
		raise Unreadable(f"The file is larger than {size_limit(name) // 1_000_000} MB.")
	suffix = suffix_of(name)
	if not supported(name):
		raise Unreadable("Only text, PDF and Word (.docx) files can be read.")
	try:
		if suffix == ".pdf":
			text = _pdf(data)
		elif suffix == ".docx":
			text = _docx(data)
		else:
			text = data.decode("utf-8-sig")
	except Unreadable:
		raise
	except UnicodeDecodeError as exc:
		raise Unreadable("The file must be UTF-8 text.") from exc
	except Exception as exc:  # a parser fed a broken file can raise almost anything
		raise Unreadable("The file is damaged or is not what its name says.") from exc
	if len(text) > MAX_CHARS:
		raise Unreadable("The file holds too much text.")
	if not text.strip():
		raise Unreadable("No text was found in the file; scanned pages are not read.")
	return text
