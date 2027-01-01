"""A sealed file shows whether anyone touched it."""

import copy
import json

from app.services import sealed_export

RECORDS = [{"type": "case", "title": "Blocks", "severity": "high"}, {"type": "event", "text": "Key revoked"}, {"type": "alert", "count": 5.0}]


def test_an_untouched_file_checks_even_after_a_round_trip_that_rewrites_numbers():
	document = json.loads(json.dumps(sealed_export.seal(RECORDS)).replace("5.0", "5"))

	assert sealed_export.check(document) == (True, None)


def test_an_edit_is_located():
	document = copy.deepcopy(sealed_export.seal(RECORDS))
	document["records"][1]["record"]["text"] = "Nothing done"

	assert sealed_export.check(document) == (False, 1)


def test_removing_the_last_record_or_rehashing_without_the_key_fails_the_signature():
	document = sealed_export.seal(RECORDS)
	cut = {**document, "records": document["records"][:-1]}
	forged = {**sealed_export.seal([{"type": "case", "title": "Other"}]), "signature": document["signature"]}

	assert sealed_export.check(cut) == (False, None)
	assert sealed_export.check(forged) == (False, None)
	assert sealed_export.check({}) == (False, None)
