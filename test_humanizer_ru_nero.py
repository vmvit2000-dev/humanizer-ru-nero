import unittest
import tempfile
import zipfile
import subprocess
import sys
from pathlib import Path
from humanizer_ru_nero import audit, compare, plan, read, GENRES

class Tests(unittest.TestCase):
    def test_rules(self):
        for phrase in ("Стоит отметить", "на сегодняшний день", "имеет место быть",
                       "открывает новые горизонты", "уникальный", "учёные доказали",
                       "вот исправленный текст", "не просто дом, а крепость",
                       "подводя итог", "дом дом", "изменение решения управления", "turn1search0"):
            with self.subTest(phrase=phrase):
                self.assertTrue(audit(phrase))

    def test_protected(self):
        for phrase in ('«Стоит отметить»', '„Стоит отметить“', '"Стоит отметить"',
                       '`Стоит отметить`', '```py\nСтоит отметить\n```',
                       '> Стоит отметить', '[Стоит отметить](https://example.org)', 'https://example.org/turn1search0'):
            self.assertFalse(audit(phrase), phrase)
        self.assertEqual(audit('«Текст» Стоит отметить')[0][:2], (1,9))

    def test_genres(self):
        for g in GENRES:
            self.assertFalse(audit("Мы открыли мастерскую в мае.", g))
        self.assertFalse(audit("Ждал ждал", "fiction"))
        self.assertTrue(audit("Ждал ждал"))
        self.assertFalse(audit("слово раз " * 18, "academic"))
        self.assertTrue(audit("слово раз " * 18))
        self.assertEqual(audit("Мы решили уйти\nМы решили ждать\nМы решили вернуться")[0][2], "rhythm")

    def test_locks(self):
        for a,b in [('«Фёдор ждёт»','«Федор ждет»'),('`x ** 2`','`x 2`'),
                    ('**Все**','Все'),('всё','все'),('10 м²','10 м³'),('−8','8'),('1,5','15'),
                    ('не готов','готов'),('если','когда'),('планируем','сделаем'),
                    ('[1]','[2]'),('https://a.ru','https://b.ru'),('по словам Анны','по словам Иры'),
                    ('12.04.2026','12.05.2026'),('1 300 ₽','1 300 %')]:
            with self.subTest(a=a):
                self.assertTrue(compare(a,b))
                self.assertFalse(compare(a,a))

    def test_plan(self):
        self.assertEqual(list(plan("Раз. Два. Три!\n\nДом")), [[3,"Раз.","Три!"],[1,"Дом"]])

    def test_word(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"sample.docx"
            with zipfile.ZipFile(p, "w") as z:
                for k,v in [("document","<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Все или </w:t><w:t>всё</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"),
                            ("footnotes","<w:p><w:r><w:t>Примечание</w:t></w:r></w:p>")]:
                    z.writestr("word/"+k+".xml", '<w:root xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'+v+'</w:root>')
                z.writestr("word/_rels/document.xml.rels", '<Relationships><Relationship Type="r/hyperlink" Target="https://example.org"/></Relationships>')
            original = p.read_bytes()
            self.assertEqual(read(p), ("Все или всё\nПримечание", ["https://example.org"]))
            self.assertEqual(original,p.read_bytes())

    def test_cli(self):
        for f,code in [("after",0),("risky",1),("missing",2)]:
            proc = subprocess.run([sys.executable,"humanizer_ru_nero.py","compare","examples/before.md","examples/"+f+".md","--json"],capture_output=True)
            self.assertEqual(proc.returncode,code,proc.stderr)
            if f == "risky":
                self.assertIn("900 ₽", proc.stdout.decode("utf-8"))
