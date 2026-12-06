"""Map a metric to a severity using threshold bands. No Frappe imports."""

from __future__ import annotations

ABOVE = "above"  # larger metric is worse: matches when value >= threshold
BELOW = "below"  # smaller metric is worse: matches when value <= threshold


def severity_for(value: float, bands, direction: str = ABOVE) -> str | None:
	"""Return the severity of the strictest band that ``value`` reaches, or None."""
	if direction == BELOW:
		for threshold, severity in sorted(bands, key=lambda band: band[0]):
			if value <= threshold:
				return severity
		return None
	for threshold, severity in sorted(bands, key=lambda band: band[0], reverse=True):
		if value >= threshold:
			return severity
	return None
