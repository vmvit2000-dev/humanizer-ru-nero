"""Humanizer RU (Nero) • локальный помощник редактора. Python 3.10+."""
import argparse
import difflib
import json
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

GENRES = ("general", "business", "academic", "news", "social", "fiction")
RULES = {
    "intro": (r"стоит отметить|следует подчеркнуть|важно понимать|необходимо отметить|как известно", "Начните с самого сообщения, если вводная часть лишняя."),
    "time": (r"на сегодняшний день|в наше время|в современном мире|в настоящее время", "Нужна ли дата или достаточно настоящего времени?"),
    "office": (r"осуществля\w* (?:проведение|реализацию|выполнение)|в целях обеспечения|имеет место быть|в рамках осуществления|на предмет наличия", "Назовите действие простым глаголом."),
    "scale": (r"игра\w+ ключевую роль|невозможно переоценить|открыва\w+ новые горизонты|выводит на новый уровень", "Покажите конкретное следствие, если оно известно."),
    "ad": (r"уникальн\w*|революционн\w*|передов\w+ решени\w*|не имеющ\w+ аналогов", "Уточните, чем именно отличается предмет."),
    "source": (r"уч[её]ные доказали|эксперты (?:считают|уверены)|по данным исследований|согласно статистике|исследования показывают", "Проверьте автора, первоисточник и связь ссылки с тезисом."),
    "chat": (r"вот (?:улучшенный|исправленный|переработанный) (?:текст|вариант)|надеюсь, это поможет|как языковая модель|если хотите, я могу", "Проверьте, не попал ли служебный ответ в основной текст."),
    "contrast": (r"не просто [^.!?\n]{1,90}, а\b", "Проверьте, есть ли содержательное противопоставление."),
    "ending": (r"подводя итог|в заключение хочется сказать|резюмируя вышесказанное", "Проверьте, добавляет ли концовка новую мысль."),
    "double": (r"([а-яё]{3,})[ \t]+\1", "Возможен случайный повтор."),
    "noun": (r"\w+(?:ение|ения|ению) \w+ения \w+ения", "Попробуйте заменить одно из существительных глаголом."),
    "trace": (r"turn\d+(?:search|view)\d+|oaicite:\d+|contentreference\[", "Замените служебную метку проверяемой ссылкой."),
}
SKIP = {"fiction": {"contrast", "ad", "double", "source", "time"},
        "social": {"contrast"}, "academic": {"ending"}, "business": {"noun"}}
BLOCK = re.compile(r'(?ms)^ {0,3}(?P<f>`{3,}|~{3,})[^\n]*\n.*?(?:^ {0,3}(?P=f)[ \t]*$|\Z)|'
                   r'^ {0,3}>[^\n]*|`+[^`\n]+`+|«[^»]*»|„[^“]*“|“[^”]*”|"[^"\n]*"|'
                   r'\[[^\]\n]*\]\([^)\n]*\)|\[[^\]\n]+\]|https?://[^\s<>»]+|[\w.+-]+@[\w.-]+\.\w+')
LOCKS = {
    "буква ё": re.compile(r"\b\w*[ёЁ]\w*\b"),
    "цитаты, код и ссылки": BLOCK,
    "числа и единицы": re.compile(r'[+−-]?\d+(?:[.,:/–-]\d+)*(?:[ \xa0]?(?:%|₽|°[CС]|(?:м[²³23]?|мм|см|км|кг|руб|тыс|млн|млрд|г|ч|мин)\b))?'),
    "оговорки и отрицания": re.compile(r'\b(?:не|ни|без|нельзя|только|до|после|если|возможно|вероятно|может|могут|планиру\w*|предполага\w*|обязан\w*|долж\w*|около|более|менее)\b', re.I),
    "разметка": re.compile(r'\*\*|__|^#{1,6} |^[-*+] |<[^>\n]+>', re.M),
    "атрибуция": re.compile(r'\b(?:по данным|по словам|согласно|сообщает|пишет|по мнению)\s+[А-ЯЁA-Z][\w.-]*'),
}

def read(path):
    if path.suffix.lower() != ".docx":
        return path.read_text(encoding="utf-8-sig"), []
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    lines, links = [], []
    with zipfile.ZipFile(path) as z:
        names = ["word/document.xml", "word/footnotes.xml", "word/endnotes.xml",
                 "word/_rels/document.xml.rels"]
        for name in names:
            if name not in z.namelist():
                if name == names[0]:
                    raise ValueError("Нет основного текста DOCX")
                continue
            if z.getinfo(name).file_size > 32_000_000:
                raise ValueError("Слишком большой раздел DOCX")
            xml = z.read(name)
            if b"<!DOCTYPE" in xml.upper():
                raise ValueError("DTD не поддерживается")
            root = ET.fromstring(xml)
            if name.endswith(".rels"):
                links = sorted(n.get("Target", "") for n in root if n.get("Type", "").endswith("/hyperlink"))
            else:
                for p in root.iter(w+"p"):
                    lines.append("".join(n.text or "" for n in p.iter(w+"t")))
    return "\n".join(lines), links

def audit(text, genre="general"):
    masked = BLOCK.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), text)
    results, starts = [], []
    for i, line in enumerate(masked.splitlines(), 1):
        for key, (regex, hint) in RULES.items():
            if key in SKIP.get(genre, ()):
                continue
            for m in re.finditer(r"\b(?:"+regex+r")\b", line, re.I):
                results.append((i, m.start()+1, key, m[0], hint))
        words = re.findall(r"\w+", line.lower())
        if words:
            starts.append(words[:2])
            if len(starts) >= 3 and starts[-1] == starts[-2] == starts[-3] and genre != "fiction":
                results.append((i, 1, "rhythm", " ".join(words[:2]), "Три одинаковых начала. Проверьте, намерен ли повтор."))
        for m in re.finditer(r"[^.!?]+", line):
            if len(m[0].split()) > (45 if genre == "academic" else 32) and genre != "fiction":
                results.append((i, m.start()+1, "length", m[0][:36], "Проверьте, где заканчивается первая мысль."))
    return sorted(results)

def compare(a, b):
    changes = {}
    for key, pattern in LOCKS.items():
        old, new = [[m[0] for m in pattern.finditer(t)] for t in (a, b)]
        if old != new:
            changes[key] = {"before": old, "after": new}
    return changes

def plan(text):
    for line in text.splitlines():
        if line.strip():
            parts = re.split(r"(?<=[.!?])\s+", line.strip())
            yield [len(line.split()), parts[0]] + ([parts[-1]] if len(parts)>1 else [])

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["audit", "plan", "compare"])
    parser.add_argument("file", type=Path)
    parser.add_argument("revision", nargs="?", type=Path)
    parser.add_argument("--genre", choices=GENRES, default="general")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if (args.mode == "compare") != bool(args.revision):
        parser.error("Только compare требует два файла")
    a, links = read(args.file)
    status = 0
    if args.revision:
        b, targets = read(args.revision)
        data = compare(a, b)
        if links != targets:
            data["ссылки Word"] = [links, targets]
        status = 1 if data else 0
        if not args.json:
            print("\n".join(difflib.unified_diff(a.splitlines(), b.splitlines(), "Исходник", "Правка", lineterm="")))
            print("Проверить:", ", ".join(data) or "формальных расхождений нет. Сверьте смысл вручную.")
    else:
        data = list(plan(a)) if args.mode == "plan" else audit(a, args.genre)
        if not args.json:
            for row in data:
                print(*row, sep=" | ")
            print("Записей:", len(data))
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    return status

if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except (OSError, ValueError, ET.ParseError, zipfile.BadZipFile, RuntimeError) as error:
        print("Ошибка:", error, file=sys.stderr)
        sys.exit(2)
