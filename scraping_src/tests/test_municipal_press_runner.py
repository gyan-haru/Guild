import csv
import tempfile
import unittest
from pathlib import Path

from saga_scraping.municipal_press_runner import _load_existing_ids


class MunicipalPressRunnerCsvTestCase(unittest.TestCase):
    def test_load_existing_ids_reads_valid_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "press.csv"
            with path.open("w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=["id", "url"])
                writer.writeheader()
                writer.writerow({"id": "karatsu-1", "url": "https://example.jp/1"})

            self.assertEqual(_load_existing_ids(path), {"karatsu-1"})
            self.assertTrue(path.exists())

    def test_load_existing_ids_backs_up_nul_containing_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "press.csv"
            path.write_bytes(b"id,url\nkaratsu-1,https://example.jp/1\nbroken,\x00oops\n")

            self.assertEqual(_load_existing_ids(path), set())

            backups = list(Path(tmpdir).glob("press.csv.bak.*"))
            self.assertEqual(len(backups), 1)
            self.assertFalse(path.exists())

    def test_load_existing_ids_backs_up_binary_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "press.csv"
            path.write_bytes(b"PK\x03\x04not-a-csv")

            self.assertEqual(_load_existing_ids(path), set())

            backups = list(Path(tmpdir).glob("press.csv.bak.*"))
            self.assertEqual(len(backups), 1)
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
