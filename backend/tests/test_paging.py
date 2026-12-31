"""The query parameters and cursor every list screen shares."""

import uuid
from datetime import datetime

import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.schemas.paging import ListParams, decode_cursor, encode_cursor, list_params

app = FastAPI()


@app.get("/things")
def things(params: ListParams = Depends(list_params)) -> dict:
	return {"q": params.q, "limit": params.limit, "start": params.range.start, "end": params.range.end}


client = TestClient(app)


def test_a_cursor_round_trips():
	at, row_id = datetime(2026, 3, 4, 5, 6, 7, 890123), uuid.uuid4()
	assert decode_cursor(encode_cursor(at, row_id)) == (at, row_id)


@pytest.mark.parametrize("cursor", ["", "nonsense", "éé", "bm90IGEgY3Vyc29y", "MjAyNi0wMS0wMXxub3QtYS11dWlk"])
def test_a_bad_cursor_is_a_400(cursor):
	with pytest.raises(HTTPException) as raised:
		decode_cursor(cursor)
	assert raised.value.status_code == 400


def test_a_cursor_with_a_timezone_is_a_400():
	with pytest.raises(HTTPException):
		decode_cursor(encode_cursor(datetime.fromisoformat("2026-01-01T00:00:00+00:00"), uuid.uuid4()))


def test_the_limit_is_capped_at_200():
	assert client.get("/things").json()["limit"] == 50
	assert client.get("/things?limit=5000").json()["limit"] == 200
	assert client.get("/things?limit=0").status_code == 422


def test_from_and_to_are_read_by_the_shared_parser():
	body = client.get("/things?from=2026-03-01&to=2026-03-02&q=abc").json()
	assert (body["q"], body["start"], body["end"]) == ("abc", "2026-03-01T00:00:00", "2026-03-03T00:00:00")
	assert client.get("/things?from=yesterday").status_code == 400
