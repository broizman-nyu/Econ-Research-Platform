"""Read-only, evidence-backed release calendar. No provider retrieval occurs here."""
from __future__ import annotations

import csv
from datetime import date, datetime, timedelta
from io import StringIO
import json
from pathlib import Path

from .pipeline import ROOT

EASTERN = "America/New_York"


def eastern_utc_offset(day: date):
    """U.S. Eastern offset for release dates (all scheduled events are after 02:00)."""
    march = date(day.year, 3, 1)
    november = date(day.year, 11, 1)
    second_sunday_march = march + timedelta(days=(6 - march.weekday()) % 7 + 7)
    first_sunday_november = november + timedelta(days=(6 - november.weekday()) % 7)
    return timedelta(hours=-4 if second_sunday_march <= day < first_sunday_november else -5)


def parse_candidate(raw: bytes):
    """Parse an imported inventory without promoting any row to verified status."""
    text = raw.decode("utf-8-sig")
    reader = csv.DictReader(StringIO(text))
    if [name.strip() for name in (reader.fieldnames or [])] != ["Start Date", "End Date", "Start Time", "Event"]:
        raise ValueError("Unexpected candidate calendar columns")
    reader.fieldnames = [name.strip() for name in reader.fieldnames]
    rows = []
    for line, row in enumerate(reader, 2):
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"Malformed candidate row {line}")
        start = datetime.strptime(row["Start Date"], "%m/%d/%Y").date()
        end = datetime.strptime(row["End Date"], "%m/%d/%Y").date()
        if end < start:
            raise ValueError(f"Candidate end precedes start on row {line}")
        clock = row["Start Time"].strip()
        if clock:
            datetime.strptime(clock, "%H:%M")
        rows.append(dict(line=line, date=start.isoformat(), end_date=end.isoformat(),
                         time=clock or None, name=row["Event"].strip(),
                         timezone=None, verification_status="unverified candidate"))
    return rows


def candidate_conflicts(rows):
    """Flag exact duplicates and same named measures assigned conflicting dates/times."""
    groups = {}
    for row in rows:
        key = (row["date"][:7], " ".join(row["name"].casefold().split()))
        groups.setdefault(key, []).append(row)
    return [dict(name=items[0]["name"], lines=[r["line"] for r in items],
                 kind="duplicate" if len({(r["date"], r["time"]) for r in items}) == 1 else "conflict")
            for items in groups.values() if len(items) > 1]


def validate_events(events, catalog_ids):
    if not isinstance(events, list):
        raise ValueError("Calendar events must be a list")
    identities = set()
    required = {"id", "name", "category", "agency", "source_url", "source_checked_at",
                "date", "time", "timezone", "reference_period", "stage",
                "verification_status", "publication_status", "published_at",
                "provider_data_status", "data_retrieved_at", "series_ids"}
    str_fields = ("id", "name", "category", "agency", "source_url", "source_checked_at",
                  "date", "reference_period", "stage", "verification_status",
                  "publication_status", "provider_data_status")
    for event in events:
        if not isinstance(event, dict) or set(event) != required:
            raise ValueError("Calendar event fields differ from contract")
        if any(not isinstance(event[field], str) or not event[field].strip() for field in str_fields):
            raise ValueError("Calendar string field is missing or non-string")
        day = date.fromisoformat(event["date"])
        if day.isoformat() != event["date"]:
            raise ValueError("Noncanonical release date")
        if event["timezone"] not in {EASTERN, None}:
            raise ValueError("Unsupported schedule timezone")
        if event["time"] is None:
            if (event["timezone"] is not None or event["agency"] != "BLS"
                    or not event["source_url"].startswith("https://www.census.gov/economic-indicators/econcards/assets/pdf/")):
                raise ValueError("Calendar event is missing a schedule time")
        elif not isinstance(event["time"], str):
            raise ValueError("Invalid schedule time")
        else:
            datetime.strptime(event["time"], "%H:%M").time()
        if event["timezone"] is not None:
            eastern_utc_offset(day)
        identity = (event["id"], event["reference_period"], event["stage"])
        if identity in identities:
            raise ValueError("Duplicate release identity")
        identities.add(identity)
        if not event["source_url"].startswith("https://") or event["verification_status"] != "official schedule checked":
            raise ValueError("Unverified event in official calendar")
        if event["publication_status"] not in {"scheduled", "published"}:
            raise ValueError("Invalid publication status")
        if event["publication_status"] == "scheduled" and event["published_at"] is not None:
            raise ValueError("Scheduled event cannot have publication evidence")
        if event["publication_status"] == "published" and (
            not isinstance(event["published_at"], str) or not event["published_at"].strip()
        ):
            raise ValueError("Published event requires publication evidence")
        if event["provider_data_status"] not in {"unknown", "available", "unavailable"}:
            raise ValueError("Invalid provider status")
        if event["data_retrieved_at"] is not None and (
            not isinstance(event["data_retrieved_at"], str) or event["provider_data_status"] != "available"
        ):
            raise ValueError("Retrieval requires provider availability")
        if not isinstance(event["series_ids"], list) or any(not isinstance(s, str) for s in event["series_ids"]):
            raise ValueError("Invalid linked series list")
        if len(set(event["series_ids"])) != len(event["series_ids"]) or not set(event["series_ids"]) <= set(catalog_ids):
            raise ValueError("Unknown or duplicate linked series")
    return events


def calendar_payload(root: Path = ROOT, catalog_ids=None):
    document = json.loads((root / "metadata" / "CALENDAR_EVENTS.json").read_text(encoding="utf-8"))
    if document["schema_version"] != 1:
        raise ValueError("Unsupported calendar schema")
    events = validate_events(document["events"], catalog_ids or ())
    from .release_series import RELEASE_MAP
    # Reuse reviewed mappings for future dates of a known release family too.
    events = [{**e, 'series_ids': list(dict.fromkeys(e['series_ids'] + RELEASE_MAP.get(e['name'], [])))} for e in events]
    validate_events(events, catalog_ids or ())
    return {"schema_version": 1, "scope": document["scope"],
            "events": sorted(events, key=lambda e: (e["date"], e["time"] or "99:99", e["name"]))}
