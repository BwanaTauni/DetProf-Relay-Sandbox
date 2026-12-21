"""site_check — проверка ассетов сайта «Магма» (только стандартная библиотека).

Узел стенда: run(данные) -> отчёт по одному ассету; обход src/web; кодировка
UTF-8, переводы строк LF, лимиты строк и ширины (по расширению — limits_for);
правила HTML/JS/CSS — в src/site_rules.py.

Запуск: python src/nodes/site_check.py [--root <путь>]
Коды выхода: 0 — чисто, 10 — замечания, 20 — нарушения (КРАСНЫЙ).
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from src.site_rules import check_asset, limits_for

ASSET_DIR = "src/web"
ASSET_EXT = (".html", ".css", ".js", ".sql")
SKIP_NAMES = ("config.local.js",)
TAB_SIZE = 4
THEME_IDS = ("cloud", "strict", "slate", "editorial")
THEME_RE = re.compile(r'\[data-theme="([a-z0-9-]+)"\]')


def parse_args(argv):
    """Разобрать аргументы: --root <путь>; иначе текущий каталог."""
    root = Path(".")
    rest = list(argv)
    while rest:
        item = rest.pop(0)
        if item == "--root" and rest:
            root = Path(rest.pop(0))
        elif item in ("-h", "--help"):
            print(__doc__)
            raise SystemExit(0)
        else:
            print(f"site_check: неизвестный аргумент {item}")
            raise SystemExit(20)
    return root.resolve()


def text_width(line):
    """Ширина строки в символах; табуляция считается как TAB_SIZE."""
    return len(line.replace("\t", " " * TAB_SIZE))


def asset_paths(root):
    """Список ассетов сайта: файлы ASSET_EXT внутри ASSET_DIR, по алфавиту."""
    base = root / ASSET_DIR
    if not base.is_dir():
        return []
    return sorted(p for p in base.rglob("*")
                  if p.is_file() and p.suffix.lower() in ASSET_EXT
                  and p.name not in SKIP_NAMES)


def theme_issues(rel, text):
    """В CSS селекторы [data-theme=...] допускают только четыре светлые темы."""
    if not rel.endswith(".css"):
        return []
    issues = []
    for num, line in enumerate(text.splitlines(), 1):
        for match in THEME_RE.finditer(line):
            theme = match.group(1)
            if theme not in THEME_IDS:
                issues.append(f"строка {num}: неизвестная тема «{theme}»")
    return issues


def inspect_file(path, root):
    """Проверить файл: кодировка, LF, финальный перевод, лимиты строк и ширины."""
    rel = path.relative_to(root).as_posix()
    data = path.read_bytes()
    issues, notes = [], []
    if b"\r" in data:
        issues.append("переводы строк не LF (найден CR)")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as err:
        issues.append(f"не UTF-8: байт {err.start}")
        return {"rel": rel, "loc": 0, "issues": issues, "notes": notes}
    if text and not text.endswith("\n"):
        issues.append("нет перевода строки в конце файла")
    lines = text.splitlines()
    loc = len(lines)
    max_lines, max_cols = limits_for(rel)
    if loc == 0:
        notes.append("пустой файл")
    if loc > max_lines:
        issues.append(f"строк {loc} > {max_lines}")
    for num, line in enumerate(lines, 1):
        width = text_width(line)
        if width > max_cols:
            issues.append(f"строка {num}: ширина {width} > {max_cols}")
    issues.extend(check_asset(rel, text))
    issues.extend(theme_issues(rel, text))
    return {"rel": rel, "loc": loc, "issues": issues, "notes": notes}


def scan(root):
    """Проверить все ассеты сайта: список результатов по файлам."""
    return [inspect_file(path, root) for path in asset_paths(root)]


def totals(results):
    """Суммарные числа: (файлов, строк, нарушений, замечаний)."""
    files = len(results)
    loc = sum(item["loc"] for item in results)
    bad = sum(len(item["issues"]) for item in results)
    notes = sum(len(item["notes"]) for item in results)
    return files, loc, bad, notes


def format_report(results):
    """Текстовый отчёт: строка на файл плюс итог."""
    out = []
    for item in results:
        mark = "OK " if not item["issues"] else "BAD"
        out.append(f"{mark} {item['rel']} loc={item['loc']}")
        out.extend(f"     - {msg}" for msg in item["issues"])
        out.extend(f"     ~ {msg}" for msg in item["notes"])
    files, loc, bad, notes = totals(results)
    out.append(f"ИТОГ: файлов {files}, строк {loc}, "
               f"нарушений {bad}, замечаний {notes}")
    return "\n".join(out)


def run(data):
    """Эталонный вход: первая строка «# <путь>», далее текст ассета -> отчёт.

    Отчёт: «OK» или по строке на нарушение, байты UTF-8.
    Негодный вход — ValueError (для отравленных проб).
    """
    try:
        text = data.decode("utf-8") if isinstance(data, bytes) else str(data)
    except UnicodeDecodeError:
        raise ValueError("site_check: вход не UTF-8")
    head, sep, body = text.partition("\n")
    rel = head.strip().lstrip("#").strip()
    if not sep or not rel:
        raise ValueError("site_check: нет пути файла в первой строке")
    issues = check_asset(rel, body)
    report = "OK" if not issues else "\n".join(issues)
    return (report + "\n").encode("utf-8")


def write_out(data):
    """Отчёт в поток байтов: только LF, без замен на CRLF (важно для эталонов)."""
    stream = getattr(sys.stdout, "buffer", None)
    if stream is None:
        sys.stdout.write(data.decode("utf-8"))
        return
    stream.write(data)
    stream.flush()


def stdin_asset():
    """Образец ассета, поданный на входной поток (для сборки и эталонов)."""
    stream = getattr(sys.stdin, "buffer", None)
    if stream is None or sys.stdin.isatty():
        return None
    data = stream.read()
    return data or None


def main(argv=None):
    """Точка входа: образец из потока или обход src/web."""
    root = parse_args(sys.argv[1:] if argv is None else argv)
    sample = stdin_asset()
    if sample:
        try:
            report = run(sample)
        except ValueError as error:
            write_out(f"{error}\n".encode("utf-8"))
            return 20
        write_out(report)
        return 0 if report.startswith(b"OK") else 20
    if not (root / ASSET_DIR).is_dir():
        print(f"site_check: нет каталога {ASSET_DIR}")
        return 20
    results = scan(root)
    print(format_report(results))
    _files, _loc, bad, notes = totals(results)
    if bad:
        return 20
    if not results:
        print(f"site_check: в {ASSET_DIR} нет ассетов")
        return 10
    return 10 if notes else 0


if __name__ == "__main__":
    raise SystemExit(main())
