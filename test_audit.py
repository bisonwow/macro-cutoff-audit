import copy
from pathlib import Path
import tempfile
import unittest
import audit

P = Path(__file__).parent / "examples"

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.s = audit.read_json(P / "snapshot.json")
        self.r = audit.read_json(P / "registry.json")
        self.a = audit.read_json(P / "adoption.json")
        self.c = P / "snapshot.csv"

    def test_reconciliation_and_missing_reasons(self):
        got = audit.audit(self.s, self.c, self.r, self.a)
        self.assertEqual((got["expected"], got["eligible"], got["adopted"]), (7, 4, 3))
        self.assertEqual(got["reported_minus_verified"], -2)
        self.assertEqual(got["eligible_not_adopted"], ["DEMO_D"])
        self.assertEqual(got["excluded"], dict(DEMO_ABSENT="absent_from_snapshot",
                         DEMO_LATE="retrieved_after_cutoff", DEMO_STALE="wrong_observation_date"))

    def test_consistent_complete(self):
        self.a["reported_adopted_count"] = 4
        self.a["series"].append("DEMO_D")
        got = audit.audit(self.s, self.c, self.r[:4], self.a)
        self.assertEqual(got["missing_from_adoption"], [])
        self.assertEqual(got["reported_minus_verified"], 0)

    def test_receipt_from_different_run(self):
        self.a["snapshot_id"] += "-other"
        with self.assertRaisesRegex(ValueError, "different snapshot"):
            audit.audit(self.s, self.c, self.r, self.a)

    def test_value_mismatch(self):
        self.s["records"][0]["value"] = "99"
        with self.assertRaisesRegex(ValueError, "mismatch"):
            audit.audit(self.s, self.c, self.r, self.a)

    def test_duplicate_series(self):
        self.s["records"].append(copy.copy(self.s["records"][0]))
        with self.assertRaisesRegex(ValueError, "unique"):
            audit.audit(self.s, self.c, self.r, self.a)

    def test_untrusted_or_unzoned(self):
        r = self.s["records"][0]
        r["quality"] = "reference"
        t = audit.timestamp(self.s["cutoff_at"])
        self.assertEqual(audit.exclude(r,t), "unqualified_source")
        r["retrieved_at_utc"] = "2000-01-04T09:25:00"
        self.assertEqual(audit.exclude(r,t), "invalid_or_missing_timestamp")

    def test_duplicate_csv_header(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.csv"
            p.write_text("series,series\n", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "header"):
                audit.audit(self.s, p, self.r, self.a)

    def test_exact_cutoff_and_one_second_after(self):
        r = self.s["records"][0]
        cutoff = audit.timestamp(self.s["cutoff_at"])
        r["retrieved_at_utc"] = "2000-01-04T09:30:00+00:00"
        self.assertIsNone(audit.exclude(r, cutoff))
        r["source_published_at_utc"] = "2000-01-04T09:30:01+00:00"
        self.assertEqual(audit.exclude(r, cutoff), "published_after_cutoff")
