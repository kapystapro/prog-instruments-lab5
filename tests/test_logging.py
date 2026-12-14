"""Verify logging without changing the existing catalog behavior."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from main import parse_catalog
from test_parser import card


ROOT = Path(__file__).resolve().parents[1]


class LoggingTests(unittest.TestCase):
    def run_app(self, folder, *extra, source=None, output=None):
        source = source if source is not None else ROOT / "data/catalog.html"
        output = output if output is not None else folder / "products.csv"
        return subprocess.run(
            [sys.executable, str(ROOT / "main.py"), str(source), str(output), *extra],
            cwd=folder,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    def test_normal_run_logs_to_console_and_file(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            result = self.run_app(folder)
            self.assertEqual(result.returncode, 0, result.stderr)
            log = (folder / "logs/catalog.log").read_text(encoding="utf-8")
            for event in ("app.started", "input.loaded", "parse.started", "card.invalid",
                          "parse.finished", "csv.written", "app.finished"):
                with self.subTest(event=event):
                    self.assertIn(event, log)
                    self.assertIn(event, result.stderr)
            self.assertIn("accepted=6 diagnostics=3", log)
            self.assertEqual(log.count("card.invalid"), 3)
            self.assertNotIn("card.accepted", log)
            self.assertIn("Сохранено товаров: 6", result.stdout)
            self.assertNotIn("app.started", result.stdout)
            self.assertEqual((folder / "products.csv").read_bytes(),
                             (ROOT / "data/products.csv").read_bytes())

    def test_debug_level_and_custom_path(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            log_path = folder / "custom/events.log"
            result = self.run_app(folder, "--log-level", "DEBUG", "--log-file", str(log_path))
            self.assertEqual(result.returncode, 0, result.stderr)
            log = log_path.read_text(encoding="utf-8")
            self.assertEqual(log.count("card.accepted"), 6)
            self.assertIn("csv.started", log)
            self.assertIn("DEBUG", log)

    def test_warning_filter(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            result = self.run_app(folder, "--log-level", "WARNING")
            self.assertEqual(result.returncode, 0, result.stderr)
            log = (folder / "logs/catalog.log").read_text(encoding="utf-8")
            self.assertEqual(log.count("card.invalid"), 3)
            self.assertNotIn("app.started", log)
            self.assertNotIn("card.accepted", log)

    def test_duplicate_and_empty_catalog_warnings(self):
        with self.assertLogs("catalog_parser.parser", level="WARNING") as records:
            parse_catalog(card() + card())
            parse_catalog("<p>Пустая страница</p>")
        self.assertTrue(any("card.duplicate" in msg for msg in records.output))
        self.assertTrue(any("parse.empty" in msg for msg in records.output))

    def test_missing_input_logs_error(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            result = self.run_app(folder, source=folder / "missing.html")
            self.assertEqual(result.returncode, 1)
            log = (folder / "logs/catalog.log").read_text(encoding="utf-8")
            self.assertIn("input.failed", log)
            self.assertIn("ERROR", log)
            self.assertIn("FileNotFoundError", log)
            self.assertNotIn("app.finished", log)
            self.assertFalse((folder / "products.csv").exists())

    def test_unwritable_output_logs_error(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            result = self.run_app(folder, output=folder / "missing/products.csv")
            self.assertEqual(result.returncode, 1)
            log = (folder / "logs/catalog.log").read_text(encoding="utf-8")
            self.assertIn("csv.failed", log)
            self.assertNotIn("csv.written", log)
            self.assertNotIn("app.finished", log)

    def test_log_cannot_overwrite_input_or_output(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            source = folder / "catalog.html"
            original = (ROOT / "data/catalog.html").read_bytes()
            source.write_bytes(original)
            result = self.run_app(folder, "--log-file", str(source), source=source)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(source.read_bytes(), original)
            output = folder / "products.csv"
            result = self.run_app(folder, "--log-file", str(output), output=output)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
