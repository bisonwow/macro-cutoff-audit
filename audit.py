"""Read-only cutoff and adoption audit for paired macro_snapshot/1 exports."""
import argparse
import csv
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sys

META = ("snapshot_id", "report_date", "phase", "cutoff_at")
REQUIRED = ("series", "target_date", "observed", "value", "unit",
            "retrieved_at_utc", "source_url", "quality", "cutoff_status")
QUALITIES = {
    "official_exact_date", "derived_official_exact_date", "official_pe_ttm_mapped",
    "market_exact_date_verified", "market_scope_crosschecked",
    "vendor_exact_date_crosschecked", "derived_vendor_exact_date_crosschecked",
    "vendor_exact_timestamp",
}


def read_json(path):
    with path.open(encoding="utf-8-sig") as f:
        return json.load(f)


def timestamp(value):
    t = datetime.fromisoformat(value)
    if t.utcoffset() is None:
        raise ValueError("timezone offset required")
    return t


def valid_date(value):
    return date.fromisoformat(value).isoformat() == value


def keys(values, label):
    if not isinstance(values, list) or any(
        not isinstance(v, str) or not v or v.strip() != v for v in values
    ) or len(values) != len(set(values)):
        raise ValueError(f"{label}: expected unique, nonempty string keys")
    return set(values)


def csv_string(v):
    if v is None:
        return ""
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def exact_pair(snapshot, csv_file):
    if snapshot.get("schema") != "macro_snapshot/1":
        raise ValueError("unsupported snapshot schema")
    if not all(isinstance(snapshot.get(k), str) and snapshot[k] for k in META):
        raise ValueError("snapshot metadata missing")
    if not valid_date(snapshot["report_date"]) or snapshot["phase"] not in {"initial", "final"}:
        raise ValueError("invalid report date or phase")
    rows = snapshot["records"]
    indexed = keys([r.get("series") for r in rows], "JSON series")
    with csv_file.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)) or not set((*META, *REQUIRED)) <= set(headers):
            raise ValueError("invalid CSV header")
        records = list(reader)
    if indexed != keys([r.get("series") for r in records], "CSV series"):
        raise ValueError("JSON and CSV series differ")
    table = {r["series"]:r for r in records}
    for r in rows:
        c = table[r["series"]]
        expected = r | {k:snapshot[k] for k in META}
        if set(r) & set(META) or None in c or None in c.values() or not set(expected) <= set(c):
            raise ValueError("CSV row structure differs")
        if any(c[k] != csv_string(expected.get(k)) for k in headers):
            raise ValueError(f"JSON/CSV mismatch for {r['series']}")
    return {r["series"]:r for r in rows}


def exclude(row, cutoff):
    if not row:
        return "absent_from_snapshot"
    target, observed = row.get("target_date"), row.get("observed")
    if not target or not observed:
        return "missing_observation_date"
    try:
        if not valid_date(target) or not valid_date(observed):
            return "invalid_observation_date"
    except (TypeError, ValueError):
        return "invalid_observation_date"
    if target != observed:
        return "wrong_observation_date"
    try:
        if not Decimal(str(row.get("value"))).is_finite() or not row.get("unit"):
            return "invalid_value_or_unit"
    except (InvalidOperation, ValueError):
        return "invalid_value_or_unit"
    try:
        if timestamp(row.get("retrieved_at_utc")) > cutoff:
            return "retrieved_after_cutoff"
        if row.get("source_published_at_utc") and timestamp(row["source_published_at_utc"]) > cutoff:
            return "published_after_cutoff"
    except (AttributeError, TypeError, ValueError):
        return "invalid_or_missing_timestamp"
    if row.get("cutoff_status") != "retrieved_before_cutoff":
        return "not_marked_eligible"
    if row.get("quality") not in QUALITIES:
        return "unqualified_source"
    source = row.get("source_url")
    if not isinstance(source, str) or not source.startswith(("https://", "http://")):
        return "invalid_or_missing_source_url"
    return None


def audit(snapshot, csv_file, registry, adoption):
    rows = exact_pair(snapshot, csv_file)
    expected = keys(registry, "daily registry")
    if not expected or adoption.get("snapshot_id") != snapshot["snapshot_id"]:
        raise ValueError("empty registry or adoption belongs to a different snapshot")
    listed = keys(adoption["series"], "adoption list")
    claimed = adoption.get("reported_adopted_count")
    if claimed is not None and (type(claimed) is not int or claimed < 0):
        raise ValueError("reported_adopted_count must be a nonnegative integer")
    cutoff = timestamp(snapshot["cutoff_at"])
    rejected = {k:why for k in sorted(expected) if (why := exclude(rows.get(k), cutoff))}
    eligible = expected - rejected.keys()
    adopted = eligible & listed
    return {
        "snapshot_id": snapshot["snapshot_id"], "phase": snapshot["phase"],
        "expected": len(expected), "eligible": len(eligible), "adopted": len(adopted),
        "eligible_keys": sorted(eligible), "adopted_keys": sorted(adopted),
        "eligible_not_adopted": sorted(eligible - listed),
        "listed_but_ineligible": sorted(listed - eligible),
        "outside_registry": sorted(rows.keys() - expected),
        "missing_from_adoption": sorted(expected - adopted), "excluded": rejected,
        "reported_adopted_count": claimed,
        "reported_minus_verified": None if claimed is None else claimed - len(adopted),
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    for name, help_text in [
        ("snapshot", "snapshot JSON"), ("csv", "matching snapshot CSV"),
        ("registry", "JSON array of expected daily series"),
        ("adoption", "JSON manifest of series used in the report"),
    ]:
        p.add_argument(name, help=help_text, type=Path)
    args = p.parse_args(argv)
    try:
        result = audit(read_json(args.snapshot), args.csv, read_json(args.registry), read_json(args.adoption))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error) as exc:
        print(f"audit input error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(bool(result["missing_from_adoption"] or result["listed_but_ineligible"]
                    or result["reported_minus_verified"]))


if __name__ == "__main__":
    sys.exit(main())
