"""Time queries inside requests and jobs and keep the slow ones.

MariaDB's slow log needs server privileges a site does not have, so the site's own
database connection is wrapped for the length of one request or job. Slow entries go
to Redis first and are saved by the scheduler, so a request never writes to the
database because of this. Nothing here may ever break the request it observes.
"""

from __future__ import annotations

import json
from time import perf_counter

import frappe
from frappe.utils import cint, now

from business_radar.database.queries import doctypes_in, normalize

QUEUE_KEY = "business_radar:slow_queries"
MAX_PER_REQUEST = 20
MAX_QUEUED = 1000
DEFAULT_THRESHOLD_MS = 1000


def start(method: str | None = None, **kwargs) -> None:
	try:
		settings = frappe.get_cached_doc("Business Radar Settings")
		if not cint(settings.get("record_slow_queries")):
			return
		db = frappe.local.db
		if db is None or "sql" in vars(db):
			return
		threshold = cint(settings.get("slow_query_ms")) or DEFAULT_THRESHOLD_MS
		original = db.sql
		slow: list = []

		def timed(query, *args, **kw):
			began = perf_counter()
			try:
				return original(query, *args, **kw)
			finally:
				elapsed = (perf_counter() - began) * 1000
				if elapsed >= threshold and len(slow) < MAX_PER_REQUEST:
					slow.append((str(query), elapsed))

		db.sql = timed
		frappe.local.br_slow = (slow, method)
	except Exception:
		frappe.logger("business_radar").warning("could not start query timing", exc_info=True)


def finish(method: str | None = None, request=None, **kwargs) -> None:
	try:
		slow, job = getattr(frappe.local, "br_slow", None) or ([], None)
		frappe.local.br_slow = None
		if frappe.local.db is not None:
			vars(frappe.local.db).pop("sql", None)
		if not slow:
			return
		source = method or job or getattr(request, "path", None) or "unknown"
		cache = frappe.cache()
		for query, elapsed in slow:
			text = normalize(query)
			cache.rpush(
				QUEUE_KEY,
				json.dumps(
					{"query": text, "ms": round(elapsed, 1), "source": str(source)[:200], "at": now(),
					 "doctypes": doctypes_in(query)}
				),
			)
		cache.ltrim(QUEUE_KEY, -MAX_QUEUED, -1)
	except Exception:
		frappe.logger("business_radar").warning("could not store slow queries", exc_info=True)


def queued_entries():
	cache = frappe.cache()
	for _index in range(MAX_QUEUED):
		raw = cache.lpop(QUEUE_KEY)
		if raw is None:
			return
		yield json.loads(raw)
