"""Exercise version checks with only local, synthetic files."""

import tempfile
import unittest
from pathlib import Path

import bill_check
import replay_headers as replay


class HeaderTests(unittest.TestCase):
    def test_recognize_columns_by_name(self):
        extras = ["Extra" + str(index) for index in range(98)]
        names = [*extras, bill_check.ALLOCATION_FIELD, *reversed(bill_check.REQUIRED)]
        for seconds in (False, True):
            with self.subTest(seconds=seconds):
                replay.exercise(names, seconds)

    def test_unknown_metadata_is_rejected_before_parsing(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "example.json"
            file.write_bytes(b"Example only. Not JSON.")
            for version in replay.LAYOUTS:
                with self.subTest(version=version):
                    with self.assertRaisesRegex(SystemExit, "original Microsoft toolkit v15"):
                        replay.fields(file, version)

    def test_no_implicit_metadata_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "no metadata here"
            with self.assertRaisesRegex(SystemExit, "two public metadata files"):
                replay.fields(missing, "1.0")
            self.assertFalse(missing.exists())
