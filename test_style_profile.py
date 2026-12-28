import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from style_profile import measure, profile


class StyleTests(unittest.TestCase):
    def test_protected(self):
        m = measure("«Я не знаю». Мы пришли. Вы дома?")
        self.assertEqual((m["words"], m["questions_pct"]), (4, 50))
        self.assertEqual(m["reader_per_1000"], 250)
        self.assertEqual(m["first_person_per_1000"], 250)

    def test_empty(self):
        with self.assertRaises(ValueError):
            measure("«Только цитата»")

    def test_files(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d)/"secret.txt", Path(d)/"b.md"
            a.write_text("Мастерская открыта.", encoding="utf8")
            b.write_text("Мы ждём вас завтра.", encoding="utf8")
            p = profile([a, b, a])
            self.assertEqual(p["documents"], 2)
            self.assertEqual(p["median_across_documents"]["median_sentence_words"], 3)
            self.assertNotIn("secret", str(p))
            self.assertNotIn("Мастерская", str(p))

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d)/"style.json"
            cmd = [sys.executable, "style_profile.py", "examples/workshop.txt", "--out", str(target)]
            subprocess.run(cmd, check=True)
            data = target.read_bytes()
            self.assertEqual(json.loads(data)["documents"], 1)
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 2)
            self.assertEqual(target.read_bytes(), data)
