"""Pure helpers for recorded SQL. No Frappe imports."""

from __future__ import annotations

import hashlib
import re

_COMMENT = re.compile(r"/\*.*?\*/|--[^\n]*|#[^\n]*", re.S)
_STRING = re.compile(r"'(?:\\.|''|[^'\\])*'|\"(?:\\.|\"\"|[^\"\\])*\"", re.S)
_NUMBER = re.compile(r"(?<![\w`])-?\d+(?:\.\d+)?(?![\w`])")
_PLACEHOLDER = re.compile(r"%\([^)]*\)s|%s")
_LIST = re.compile(r"\(\s*\?(?:\s*,\s*\?)+\s*\)")
_TABLE = re.compile(r"`tab([^`]+)`")


def normalize(query: str) -> str:
	"""Replace every literal with ``?`` so no stored text contains business data."""
	# Strings go first, so a "#" or "--" inside a value is not read as a comment.
	text = _STRING.sub("?", query)
	text = _COMMENT.sub(" ", text)
	text = _PLACEHOLDER.sub("?", text)
	text = _NUMBER.sub("?", text)
	text = _LIST.sub("(?)", text)
	return " ".join(text.split())[:4000]


def fingerprint(text: str) -> str:
	return hashlib.sha256(text.encode()).hexdigest()


def doctypes_in(query: str) -> list[str]:
	return list(dict.fromkeys(_TABLE.findall(query)))


def severity_for_duration(ms: float) -> str:
	if ms >= 10000:
		return "Critical"
	if ms >= 5000:
		return "High"
	if ms >= 2000:
		return "Medium"
	return "Low"


def suggestion_for(normalized: str) -> str:
	lowered = normalized.lower()
	if lowered.startswith("select") and " where " not in lowered:
		return "This query reads the whole table. Add filters or a limit where it is built."
	if " like " in lowered:
		return "Text search with LIKE cannot use an index when it starts with a wildcard. Narrow it with other filters."
	return "Run EXPLAIN on the query and check that the filtered and sorted columns are indexed."
