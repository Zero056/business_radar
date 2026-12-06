"""A rule finding and its stable identity."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field


@dataclass
class Finding:
	entity_key: str
	title: str
	severity: str
	explanation: str = ""
	potential_impact: str = ""
	recommended_actions: list = field(default_factory=list)
	evidence_type: str = "Fact"
	evidence: list = field(default_factory=list)
	detected_value: float | None = None
	expected_value: float | None = None
	unit: str | None = None
	related_doctype: str | None = None
	related_name: str | None = None
	affected_customer: str | None = None
	affected_item: str | None = None
	snapshot: dict = field(default_factory=dict)


def build_fingerprint(rule_code: str, entity_key: str) -> str:
	"""One alert per rule and entity. Changing this format would duplicate every stored alert."""
	return hashlib.sha256(f"{rule_code}|{entity_key}".encode()).hexdigest()
