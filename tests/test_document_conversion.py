"""Worker-owned checks for document conversion failure boundaries."""
from __future__ import annotations

from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from EVALS import benchmark_documents
from relay_spike.document_conversion import TextSegment, convert_document
from relay_spike.personal_brain import BrainStore
from relay_spike.resume_candidates import ReviewGateway


WHEN = "2026-10-22T12:00:00-05:00"


class DocumentConversionUnitTests(unittest.TestCase):
    def test_native_parser_failure_does_not_echo_source_bytes(self):
        sentinel = b"PRIVATE-SYNTHETIC-FAILURE-SENTINEL"

        result = convert_document(sentinel, file_type="pdf")

        self.assertIn(result.status, {"invalid", "unsupported", "unavailable"})
        self.assertEqual(result.text, "")
        self.assertEqual(result.segments, ())
        self.assertNotIn(sentinel.decode("ascii"), result.reason or "")

    def test_document_vendor_integration_cases_are_opt_in_for_base_ci(self):
        environment = os.environ.copy()
        environment.pop("RELAY_DOCUMENT_INTEGRATION", None)
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        completed = subprocess.run(
            [
                sys.executable,
                "-S",
                "-m",
                "unittest",
                "discover",
                "-s",
                "tests",
                "-p",
                "test_document_conversion_integration.py",
                "-v",
            ],
            cwd=Path(__file__).parent.parent,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
        output = completed.stdout + completed.stderr
        self.assertEqual(completed.returncode, 0, output)
        self.assertRegex(output, r"OK \(skipped=[1-9][0-9]*\)")

    def test_old_gateway_selection_still_uses_derived_text_checksum(self):
        text = "I built a synthetic API."
        with BrainStore() as brain:
            host = object()
            gateway = ReviewGateway(brain, host_capability=host)
            source = gateway.select_source(
                text,
                observed_at=WHEN,
                capability=host,
            )

            row = brain.db.execute(
                "SELECT external_ref, checksum FROM source WHERE id=?", (source,)
            ).fetchone()
            self.assertIsNone(row["external_ref"])
            self.assertEqual(row["checksum"], sha256(text.encode("utf-8")).hexdigest())

    def test_benchmark_location_support_counts_distinct_matches_per_segment(self):
        claim = "I implemented a synthetic SQL reporting service."
        cases = {
            "same_locator": ("synthetic-duplicate.docx", "docx", "native", "dup_same", "paragraph"),
            "diff_locator": ("synthetic-duplicate.docx", "docx", "native", "dup_diff", "paragraph"),
        }
        manifest = {
            "dup_same": [
                {"text": claim, "paragraph": 2},
                {"text": claim, "paragraph": 2},
            ],
            "dup_diff": [
                {"text": claim, "paragraph": 2},
                {"text": claim, "paragraph": 3},
            ],
        }
        one_match = SimpleNamespace(
            status="converted",
            reason=None,
            text=claim + "\n" + claim,
            segments=(TextSegment(text=claim, start=0, end=len(claim), page=None, paragraph=2),),
        )
        two_matches = SimpleNamespace(
            status="converted",
            reason=None,
            text=claim + "\n" + claim,
            segments=(
                TextSegment(text=claim, start=0, end=len(claim), page=None, paragraph=2),
                TextSegment(text=claim, start=len(claim) + 1, end=len(claim) * 2 + 1, page=None, paragraph=3),
            ),
        )
        with patch.dict(benchmark_documents.CASES, cases, clear=True), \
             patch.dict(benchmark_documents.MANIFEST, manifest, clear=True):
            with patch("relay_spike.document_conversion.convert_document", return_value=one_match):
                same_row, same_exit = benchmark_documents._run_case("same_locator")
                diff_row, diff_exit = benchmark_documents._run_case("diff_locator")
            with patch("relay_spike.document_conversion.convert_document", return_value=two_matches):
                ok_row, ok_exit = benchmark_documents._run_case("diff_locator")

        self.assertFalse(same_row["source_location_support"])
        self.assertEqual(same_exit, 1)
        self.assertFalse(diff_row["source_location_support"])
        self.assertEqual(diff_exit, 1)
        self.assertTrue(ok_row["source_location_support"])
        self.assertEqual(ok_exit, 0)


if __name__ == "__main__":
    unittest.main()
