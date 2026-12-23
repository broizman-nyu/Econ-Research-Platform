"""Same-observation Real GDP (GDPC1) vintage revision analysis over ALFRED snapshots."""
from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path

from .fred import ResearchError
from .storage import replay

__all__ = [
    "VERIFIED_SNAPSHOT_ID",
    "VERIFIED_RELATIVE_PATH",
    "BUNDLED_SAMPLE_PATH",
    "compare_vintages",
    "verified_gdpc1_revision",
    "latest_gdpc1_revision",
]

VERIFIED_SNAPSHOT_ID = "e1933c931b205f0a0bd078b0ed70da05afb756ed2b44c8b63db77211f6790774"
VERIFIED_RELATIVE_PATH = Path("exports/gdpc1-live/snapshot.json")
BUNDLED_SAMPLE_PATH = Path("data/samples/gdpc1-vintages.json")


def growth_revision(rows, period):
    """Compare annualized growth using each release's own prior quarter."""
    year, month = map(int, period.split("-")[:2])
    prior = f"{year - 1}-10-01" if month == 1 else f"{year}-{month - 3:02d}-01"

    def growth(field):
        numerator = rows[period][field]
        denominator = rows.get(prior, {}).get(field)
        if numerator in (None, ".") or denominator in (None, ".") or Decimal(denominator) <= 0:
            return None
        return ((Decimal(numerator) / Decimal(denominator)) ** 4 - 1) * 100

    first, last = growth("earlier_value"), growth("later_value")
    change = last - first if first is not None and last is not None else None
    return {name: float(value) if value is not None else None for name, value in
            (("earlier_growth", first), ("later_growth", last), ("growth_revision_pp", change))}


def compare_vintages(data: dict, snapshot_id: str) -> dict:
    """Compare two saved, compatible GDPC1 native-level vintage observation sets."""
    if data.get("series_id") != "GDPC1":
        raise ResearchError("This revision view supports only GDPC1 native observations.")
    vintages = sorted(data.get("selected_vintages", []))
    if len(vintages) != 2 or len(set(vintages)) != 2:
        raise ResearchError(
            "Two retrieved GDPC1 vintage observation sets are required; a vintage-date list is insufficient."
        )
    earlier, later = vintages
    metadata = data["metadata"]
    required = ("id", "units", "frequency", "seasonal_adjustment", "source_agency", "source_url")
    if any(metadata[v].get(key) != metadata[earlier].get(key) for v in vintages for key in required):
        raise ResearchError("Vintage metadata differ; values cannot be subtracted without review.")
    if metadata[earlier]["id"] != "GDPC1":
        raise ResearchError("Saved series identity differs from GDPC1.")

    by_vintage: dict[str, dict[str, dict]] = {v: {} for v in vintages}
    for observation in data["observations"]:
        vintage = observation["vintage_date"]
        if (
            vintage not in by_vintage
            or observation["series_id"] != "GDPC1"
            or observation["units"] != metadata[vintage]["units"]
        ):
            raise ResearchError("Saved observation identity or units differ.")
        period = observation["observation_date"]
        if period in by_vintage[vintage]:
            raise ResearchError("Duplicate observation period within a vintage.")
        by_vintage[vintage][period] = observation

    rows = []
    for period in sorted(set(by_vintage[earlier]) | set(by_vintage[later])):
        first, second = by_vintage[earlier].get(period), by_vintage[later].get(period)
        if (
            first
            and second
            and first["original_value"] not in (None, ".")
            and second["original_value"] not in (None, ".")
        ):
            difference = Decimal(second["original_value"]) - Decimal(first["original_value"])
            revision = ("+" if difference >= 0 else "") + format(difference, "f")
            pct_revision = (
                float((difference / Decimal(first["original_value"])) * Decimal("100"))
                if Decimal(first["original_value"]) != 0
                else None
            )
            status = "comparable"
        else:
            revision = None
            pct_revision = None
            status = "observation unavailable in one or both saved vintages"
        selected = first if first else second
        rows.append(
            dict(
                observation_date=period,
                period=selected.get("quarter", selected.get("period")),
                earlier_value=first["original_value"] if first else None,
                later_value=second["original_value"] if second else None,
                signed_revision=revision,
                percent_revision=round(pct_revision, 4) if pct_revision is not None else None,
                status=status,
                earlier_retrieved_at=first["retrieved_at"] if first else None,
                later_retrieved_at=second["retrieved_at"] if second else None,
                earlier_response_sha256=first["response_sha256"] if first else None,
                later_response_sha256=second["response_sha256"] if second else None,
            )
        )

    quarters = {row["observation_date"]: row for row in rows}
    for period, row in quarters.items():
        row.update(growth_revision(quarters, period))

    return dict(
        series_id="GDPC1",
        title=metadata[earlier]["title"],
        source_agency=metadata[earlier]["source_agency"],
        source_url=metadata[earlier]["source_url"],
        provider="FRED/ALFRED",
        units=metadata[earlier]["units"],
        frequency=metadata[earlier]["frequency"],
        seasonal_adjustment=metadata[earlier]["seasonal_adjustment"],
        earlier_vintage=earlier,
        later_vintage=later,
        snapshot_id=snapshot_id,
        publication_time=None,
        publication_note=(
            "Exact historical publication timestamps are unknown. ALFRED vintage dates are series change dates; "
            "the observations were retrieved later."
        ),
        method=(
            "Signed revision = later-vintage level minus earlier-vintage level for the same observation quarter. "
            "This is not a change between quarters."
        ),
        rows=rows,
    )


def verified_gdpc1_revision(root: Path) -> dict:
    """Load the baseline two-vintage GDPC1 snapshot from local exports or bundled samples."""
    path = root / VERIFIED_RELATIVE_PATH
    if not path.is_file():
        path = root / BUNDLED_SAMPLE_PATH
    if not path.is_file():
        raise ResearchError("The verified two-vintage GDPC1 snapshot is unavailable here; no revision can be shown.")
    snapshot_id, payload, normalized = replay(path)
    if (
        snapshot_id != VERIFIED_SNAPSHOT_ID
        or payload.get("schema_version") != 1
        or payload.get("evidence_kind") != "live API"
    ):
        raise ResearchError("The saved GDPC1 snapshot does not match the verified baseline evidence.")
    return compare_vintages(normalized, snapshot_id)


def latest_gdpc1_revision(root: Path) -> dict:
    """Prefer the newest valid explicit refresh in data/revisions; pre-check schema before replay."""
    candidates = []
    revisions_dir = root / "data/revisions"
    if revisions_dir.is_dir():
        for path in sorted(revisions_dir.glob("*.json")):
            try:
                if path.stat().st_size > 16_000_000:
                    continue
                raw_bundle = json.loads(path.read_bytes())
                if not isinstance(raw_bundle, dict):
                    continue
                raw_payload = raw_bundle.get("payload")
                if (
                    not isinstance(raw_payload, dict)
                    or raw_payload.get("schema_version") != 2
                    or raw_payload.get("series_id") != "GDPC1"
                    or raw_payload.get("evidence_kind") != "live API"
                ):
                    continue
                snapshot_id, payload, normalized = replay(path)
                report = compare_vintages(normalized, snapshot_id)
                candidates.append((report["later_vintage"], payload["created_at"], report))
            except (ResearchError, OSError, ValueError, KeyError, TypeError):
                continue
    return max(candidates, key=lambda item: (item[0], item[1]))[2] if candidates else verified_gdpc1_revision(root)
