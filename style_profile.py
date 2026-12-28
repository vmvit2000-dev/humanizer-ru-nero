"""Produce a local style summary without exporting the source text."""
import argparse
import json
import re
import sys
import zipfile
from pathlib import Path
from statistics import median
from xml.etree import ElementTree as ET

from humanizer_ru_nero import BLOCK, read


def measure(text):
    text = BLOCK.sub(" ", text)
    lines = [s for s in text.splitlines() if re.search("[А-Яа-яЁё]", s)]
    sentences = [s.strip() for line in lines for s in
                 re.findall(r"[^.!?…]+[.!?…]*", line) if re.search("[А-Яа-яЁё]", s)]
    if not sentences:
        raise ValueError("Нет русского текста для анализа")
    words = [re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", s.lower()) for s in sentences]
    tokens = [w for group in words for w in group]
    return {
        "words": len(tokens),
        "sentences": len(sentences),
        "median_sentence_words": median(map(len, words)),
        "questions_pct": round(100 * sum("?" in s for s in sentences) / len(words), 1),
        "first_person_per_1000": round(1000 * sum(w in {"я", "мы"} for w in tokens) / len(tokens), 1),
        "reader_per_1000": round(1000 * sum(w in {"ты", "вы"} for w in tokens) / len(tokens), 1),
    }


def profile(paths):
    rows = []
    for path in dict.fromkeys(p.resolve() for p in paths):
        if path.suffix.lower() not in {".txt", ".md", ".docx"}:
            raise ValueError("Допустимы TXT, MD и DOCX")
        rows.append(measure(read(path)[0]))
    if not rows:
        raise ValueError("Нужен хотя бы один образец")
    return {"schema": "nero-style-1", "documents": len(rows),
            "words_total": sum(row["words"] for row in rows),
            "per_document": rows,
            "median_across_documents": {k: median(r[k] for r in rows) for k in rows[0]}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, help="Новый файл JSON, без перезаписи")
    args = parser.parse_args()
    try:
        data = json.dumps(profile(args.files), ensure_ascii=False, indent=2)
        if args.out:
            with args.out.open("x", encoding="utf-8") as out:
                out.write(data + "\n")
        else:
            print(data)
    except (OSError, ValueError, ET.ParseError, zipfile.BadZipFile, RuntimeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
