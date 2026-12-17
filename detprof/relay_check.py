"""DetProf Relay — `relay check`: проверка сессии docs/relay/<SealName>/ (волна 3).

Проверки по порядку: привязка ветки и папка; WRITE GUARD по git status (чужие
папки docs/relay/* и .detprof/* не трогаем); разделы RELAY.md по порядку; непустой
JOURNAL.md; [ATTACH: ...] указывают на существующие файлы (YELLOW); каждый
artifacts/*.html имеет одноимённый PNG (RED); картинки JOURNAL существуют (YELLOW).
Коды: 0 GREEN, 10 YELLOW, 20 RED (через verdict -> cli.EXIT_OF).
"""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

from detprof import config, relay, seals

ATTACH_RE = re.compile(r"\[ATTACH:\s*([^\]]+?)\s*\]")
IMG_RE = re.compile(r"!\[[^\]]*\]\((artifacts/[^)\s]+)\)")


def _git_changes(root: Path):
    """Пути из git status (вкл. неотслеживаемые) или None без git."""
    try:
        res = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"],
                             cwd=root, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    paths = []
    for line in res.stdout.splitlines():
        path = line[3:]
        paths.append(path.split(" -> ")[-1].strip('"'))
    return paths


def _guard(root: Path, name: str):
    """WRITE GUARD: изменения в docs/relay и .detprof — только в своей сессии."""
    changes = _git_changes(root)
    if changes is None:
        return [], ["git недоступен: write guard не проверен"]
    own = f"{config.RELAY_ROOT}/{name}/"
    red = []
    for path in changes:
        if path.startswith(config.RELAY_ROOT + "/") and not path.startswith(own):
            red.append(f"чужая папка: {path}")
        if path.startswith(".detprof/") and path != config.RELAY_STATE:
            red.append(f"чужой служебный файл: {path}")
    return red, []


def _sections_ok(text: str):
    """Разделы RELAY_SECTIONS присутствуют и идут по порядку."""
    heads = [ln.strip() for ln in text.splitlines() if ln.startswith("## ")]
    want = [h for h in heads if h in relay.RELAY_SECTIONS]
    return want == list(relay.RELAY_SECTIONS)


def _refs(folder: Path, text: str):
    """Ссылки: [ATTACH] и картинки JOURNAL (жёлтые); PNG у HTML (красные)."""
    yellow, red = [], []
    for ref in ATTACH_RE.findall(text):
        if not (folder / ref).is_file():
            yellow.append(f"[ATTACH] нет файла: {ref}")
    art = folder / "artifacts"
    for html in sorted(art.glob("*.html")) if art.is_dir() else []:
        if not html.with_suffix(".png").is_file():
            red.append(f"нет PNG-скриншота для {html.name}")
    journal = folder / "JOURNAL.md"
    if journal.is_file():
        for ref in IMG_RE.findall(journal.read_text(encoding="utf-8")):
            if not (folder / ref).is_file():
                yellow.append(f"в JOURNAL нет картинки: {ref}")
    return yellow, red


def _check_session(root: Path, branch: str):
    """Ядро проверки: (красные, жёлтые, заметки) для ветки branch."""
    try:
        state = relay.load_state(root)
    except ValueError as exc:
        return [f"реестр сессий повреждён: {exc}"], [], []
    rec = state["sessions"].get(branch)
    if rec is None:
        return ["сессия не создана: relay init"], [], []
    name = rec["seal_name"]
    folder = root / config.RELAY_ROOT / name
    if not folder.is_dir():
        return [f"нет папки сессии: {name}"], [], []
    red, notes = _guard(root, name)
    lex = seals.load_lexicon()
    system, _, ship = name.partition("-")
    if not lex or system not in lex[0] or ship not in lex[1]:
        red.append(f"имя сессии не из словаря: {name}")
    if config.RELAY_ROOT not in config.RELAY_EXEMPT:
        red.append("исключение docs/relay не объявлено в config.RELAY_EXEMPT")
    relay_md = folder / "RELAY.md"
    journal = folder / "JOURNAL.md"
    text = relay_md.read_text(encoding="utf-8") if relay_md.is_file() else ""
    if not relay_md.is_file() or not _sections_ok(text):
        red.append("RELAY.md: нет всех разделов по порядку")
    if not journal.is_file() or not journal.read_text(encoding="utf-8").strip():
        red.append("JOURNAL.md отсутствует или пуст")
    yellow, more_red = _refs(folder, text)
    return red + more_red, yellow, notes


def _verdict(red, yellow, notes, name):
    """Вердикт: RED > YELLOW > GREEN; имя сессии в сводке."""
    if red:
        return relay.verdict("RED", "OK", f"{name}: нарушений {len(red)} | "
                             + "; ".join(red[:3]), "исправить и повторить relay check",
                             red + yellow + notes)
    if yellow:
        return relay.verdict("YELLOW", "OK", f"{name}: замечаний {len(yellow)}",
                             "проверить [ATTACH] и картинки", yellow + notes)
    return relay.verdict("GREEN", "OK", f"{name}: сессия в порядке",
                         "можно коммитить", notes)


def check(root: Path) -> dict:
    """relay check: вердикт для текущей ветки (cli.verdict-форма)."""
    branch = relay.branch_name(root)
    red, yellow, notes = _check_session(root, branch)
    state_name = (relay.load_state(root)["sessions"].get(branch) or {})
    return _verdict(red, yellow, notes, state_name.get("seal_name", "-"))


def _init_repo(tmp: Path) -> None:
    """Временный git-репозиторий (без коммитов): только untracked-файлы."""
    subprocess.run(["git", "init", "-q"], cwd=tmp, check=True,
                   capture_output=True)


def selftest() -> int:
    """Контрольные значения: GREEN, чужая папка -> RED, html без png -> RED."""
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _init_repo(root)
        relay.init_session(root)
        red, yellow, _ = _check_session(root, relay.branch_name(root))
        results.append(not red and not yellow)
        other = root / config.RELAY_ROOT / "Foreign-Ship"
        other.mkdir(parents=True)
        (other / "x.txt").write_text("x\n", encoding="utf-8", newline="\n")
        red, _, _ = _check_session(root, relay.branch_name(root))
        results.append(any("чужая папка" in r for r in red))
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _init_repo(root)
        out = relay.init_session(root)
        name = out["summary"].split(": ")[1].split(" (")[0]
        art = root / config.RELAY_ROOT / name / "artifacts"
        (art / "bench.html").write_text("<p>x</p>\n", encoding="utf-8", newline="\n")
        red, _, _ = _check_session(root, relay.branch_name(root))
        results.append(any("bench.html" in r for r in red))
    return sum(1 for r in results if r), len(results)


if __name__ == "__main__":
    ok, total = selftest()
    print(f"контрольные значения relay_check: {ok}/{total}")
    sys.exit(0 if ok == total else config.EXIT_RED)
