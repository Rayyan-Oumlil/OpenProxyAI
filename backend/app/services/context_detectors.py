"""Names and health data, found by the words around them. English and French, rules only, no model.

A name is a capitalized word that a title or a phrase introduces: a name written with neither is missed. A health term counts only in a
sentence that is about someone; the whole sentence is reported, because the term alone is not what has to be hidden.
"""

from collections.abc import Iterator

import regex

_WORD = r"\p{Lu}[\p{Ll}'’-]+"
_UP_TO_FOUR = rf"{_WORD}(?:[ ]{_WORD}){{0,3}}"
_TWO_TO_FOUR = rf"{_WORD}(?:[ ]{_WORD}){{1,3}}"  # after a role, one capital word is usually not a name
_NAMES = (
	regex.compile(rf"(?<!\w)(?:(?:Mr|Mrs|Ms|Mx|Dr|Prof|Mme|Mlle)\.?|M\.)[ ]+({_UP_TO_FOUR})"),
	regex.compile(rf"(?<!\w)(?i:my name is|je m['’]appelle)[ ]+({_UP_TO_FOUR})"),
	regex.compile(rf"(?<!\w)(?i:patient|patiente|client|cliente|employee|employé|employée)[ ]+({_TWO_TO_FOUR})"),
)

_HEALTH = regex.compile(
	r"(?i)(?<!\w)(?:diagnosed with|HIV|VIH|cancer|chemotherapy|chimiothérapie|diabet\w+|diabète|diabétique|"
	r"depression|dépression|anxiety disorder|bipolar|schizophren\w+|pregnan\w+|enceinte|grossesse|miscarriage|prescription|ordonnance|"
	r"medication|médicaments?|insulin|antidepressants?|antidépresseurs?|sick leave|arrêt maladie|disability|handicap|surgery|chirurgie|"
	r"asthma|asthme|epilepsy|épilepsie|hepatitis|hépatite)(?!\w)"
)
_SOMEONE = regex.compile(
	r"(?<!\w)(?:I(?:['’](?:m|ve)| am| have| was| had| take| got)|(?i:my|he|she|his|her|patient|patiente|employee|employé|employée|client|"
	r"je|j['’]ai|mon|ma|mes|il|elle))(?!\w)"
)
_SENTENCE = regex.compile(r"[^.!?\n]*(?:(?<=\b(?:Mr|Mrs|Ms|Mx|Dr|Prof|Mme|Mlle|M))\.[^.!?\n]*)*[.!?]?")


def names(text: str) -> Iterator[tuple[int, int, str]]:
	found = {match.span(1) for pattern in _NAMES for match in pattern.finditer(text)}
	for start, end in sorted(found):
		yield start, end, "name"


def health(text: str) -> Iterator[tuple[int, int, str]]:
	for sentence in _SENTENCE.finditer(text):
		said = sentence.group()
		if _HEALTH.search(said) and (_SOMEONE.search(said) or next(names(said), None)):
			yield sentence.start() + len(said) - len(said.lstrip()), sentence.end(), "health"


DETECTORS = {"names": names, "health": health}
