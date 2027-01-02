"""What is read out of an uploaded file, and what is refused."""

import io
import zipfile

import pytest

from app.services import text_extraction
from app.services.text_extraction import Unreadable, extract


def docx_bytes(*paragraphs: str, table: list[str] | None = None) -> bytes:
	import docx

	document = docx.Document()
	for paragraph in paragraphs:
		document.add_paragraph(paragraph)
	if table:
		cells = document.add_table(rows=1, cols=len(table)).rows[0].cells
		for cell, value in zip(cells, table, strict=True):
			cell.text = value
	out = io.BytesIO()
	document.save(out)
	return out.getvalue()


def pdf_bytes(*pages: str) -> bytes:
	"""A small real PDF with one line of Helvetica text per page."""
	objects = ["<< /Type /Catalog /Pages 2 0 R >>", "", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
	kids = []
	for text in pages:
		stream = f"BT /F1 12 Tf 40 700 Td ({text}) Tj ET" if text else ""
		objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
		content = len(objects)
		objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {content} 0 R /Resources << /Font << /F1 3 0 R >> >> >>")
		kids.append(f"{len(objects)} 0 R")
	objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
	out, offsets = io.BytesIO(), []
	out.write(b"%PDF-1.4\n")
	for number, body in enumerate(objects, 1):
		offsets.append(out.tell())
		out.write(f"{number} 0 obj\n{body}\nendobj\n".encode())
	start = out.tell()
	out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
	out.write("".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode())
	out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode())
	return out.getvalue()


def test_plain_text_is_read_as_utf8():
	assert extract("a.txt", "Congé payé".encode("utf-8-sig")) == "Congé payé"


def test_a_pdf_gives_the_text_of_each_page():
	assert extract("a.PDF", pdf_bytes("Refunds take ten days.", "Appeals go to Legal.")).split("\f") == [
		"Refunds take ten days.", "Appeals go to Legal.",
	]


def test_a_word_file_gives_its_paragraphs_and_tables():
	text = extract("a.docx", docx_bytes("Refunds take ten days.", table=["Level", "Gold"]))
	assert "Refunds take ten days." in text and "Level | Gold" in text


@pytest.mark.parametrize(
	("name", "data"),
	[
		("a.txt", b"\xff\xfe\x00broken\x80"),
		("a.pdf", b"not a pdf"),
		("a.docx", b"not a zip"),
		("a.exe", b"MZ"),
		("scan.pdf", pdf_bytes("")),
		("empty.txt", b"   \n "),
	],
)
def test_what_cannot_be_read_is_refused_with_a_reason(name, data):
	with pytest.raises(Unreadable) as refused:
		extract(name, data)
	assert str(refused.value).endswith(".")


def test_a_word_file_that_unpacks_too_large_is_refused_before_it_is_opened(monkeypatch):
	monkeypatch.setattr(text_extraction, "MAX_UNPACKED_BYTES", 1000)
	out = io.BytesIO()
	with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
		archive.writestr("word/document.xml", "a" * 5000)
	with pytest.raises(Unreadable, match="too large"):
		extract("bomb.docx", out.getvalue())


def test_too_much_text_is_refused(monkeypatch):
	monkeypatch.setattr(text_extraction, "MAX_CHARS", 10)
	with pytest.raises(Unreadable, match="too much text"):
		extract("a.txt", b"x" * 11)
