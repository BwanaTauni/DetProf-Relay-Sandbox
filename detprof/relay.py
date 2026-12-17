"""DetProf Relay — имена сессий docs/relay/<SealName>/ и привязка к ветке.

SealName = «Система-Корабль» из detprof/eve_lexicon.json (без hex и random).
Перебор детерминирован по ветке: sha256(f"{ветка}|{n}"). Имя занято, если есть
папка docs/relay/<имя> или запись в .detprof/session_relay.json (любая ветка).
Ничего не удаляется и не перезаписывается: файлы создаются режимом «x».
Команды: relay init | relay check (проверка — relay_check.check, волна 3).
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from detprof import config, seals

RELAY_SECTIONS = ("## META", "## FILE_MAP", "## DIFFS", "## BENCH",
                  "## NEXT_PROMPT", "## ATTACH")
JOURNAL_TITLE = "# JOURNAL — журнал сессии (простым русским языком)"


def now_iso() -> str:
    """Момент события в ISO-8601 (I-11)."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def verdict(color, status, summary, next_, warnings=None) -> dict:
    """Вердикт в форме cli.verdict (для RESULT.json и печати)."""
    return {"color": color, "status": status, "summary": summary,
            "next": next_, "warnings": warnings or [], "gates": {},
            "stand": False}


def _git(root: Path, *args: str):
    """Вывод git (строка) или None, если git недоступен."""
    try:
        res = subprocess.run(["git", *args], cwd=root, capture_output=True,
                             text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return res.stdout.strip()


def branch_name(root: Path) -> str:
    """Ветка для привязки; detached -> 'detached:<sha>'; без git -> 'nogit'."""
    name = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    if name is None:
        return "nogit"
    if name == "HEAD":
        return "detached:" + (_git(root, "rev-parse", "HEAD") or "none")
    return name


def load_state(root: Path) -> dict:
    """Реестр привязок; файла нет -> пустой. Битый JSON -> ValueError."""
    path = root / config.RELAY_STATE
    if not path.is_file():
        return {"v": 1, "sessions": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("sessions", {})
    return data


def save_state(root: Path, state: dict) -> None:
    """Атомарная запись реестра: tmp-файл, затем os.replace."""
    path = root / config.RELAY_STATE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def name_for(attempt: int, branch: str, lexicon) -> str:
    """Кандидат номер attempt: «Система-Корабль» из sha256(ветка|n)."""
    systems, ships = lexicon
    h = int(hashlib.sha256(f"{branch}|{attempt}".encode("utf-8")).hexdigest(), 16)
    return f"{systems[h % len(systems)]}-{ships[(h >> 16) % len(ships)]}"


def taken_names(root: Path, state: dict) -> set:
    """Занятые имена в casefold: папки docs/relay/* и реестр всех веток."""
    names = {s["seal_name"].casefold() for s in state["sessions"].values()}
    base = root / config.RELAY_ROOT
    if base.is_dir():
        names |= {p.name.casefold() for p in base.iterdir() if p.is_dir()}
    return names


def pick_name(root: Path, branch: str, state: dict, lexicon):
    """Первое свободное имя по последовательности; None — перебор исчерпан."""
    taken = taken_names(root, state)
    for n in range(config.RELAY_MAX_TRIES):
        name = name_for(n, branch, lexicon)
        if name.casefold() not in taken:
            return name
    return None


def seed_session(folder: Path) -> None:
    """Каркас RELAY.md и JOURNAL.md; режим «x» — существующее не трогаем."""
    relay = "\n".join(["# RELAY — транспорт передачи (машинный формат)", ""]
                      + [f"{sec}\n" for sec in RELAY_SECTIONS]) + "\n"
    for name, text in (("RELAY.md", relay),
                       ("JOURNAL.md", JOURNAL_TITLE + "\n\n## Журнал\n")):
        with open(folder / name, "x", encoding="utf-8", newline="\n") as fh:
            fh.write(text)


def init_session(root: Path) -> dict:
    """relay init: привязка ветки к имени; повторный вызов — та же сессия."""
    lexicon = seals.load_lexicon()
    if not lexicon:
        return verdict("RED", "ERROR", "словарь detprof/eve_lexicon.json не читается",
                       "восстановить словарь (волна REPAIR)")
    branch = branch_name(root)
    try:
        state = load_state(root)
    except ValueError as exc:
        return verdict("RED", "ERROR", f"реестр сессий повреждён: {exc}",
                       "заказчик решает, что делать с реестром")
    rec = state["sessions"].get(branch)
    if rec:
        name = rec["seal_name"]
        if not (root / config.RELAY_ROOT / name).is_dir():
            return verdict("RED", "ERROR", f"сессия повреждена: нет папки {name}",
                           "не пересоздавать молча; решает заказчик")
        return verdict("GREEN", "OK", f"сессия уже привязана: {name}", "relay check")
    name = pick_name(root, branch, state, lexicon)
    if name is None:
        return verdict("RED", "ERROR", "нет свободного имени сессии",
                       "очистка имён — решение заказчика")
    folder = root / config.RELAY_ROOT / name
    folder.mkdir(parents=True)  # exist_ok=False: чужую папку не занимаем
    (folder / "artifacts").mkdir()
    seed_session(folder)
    state["sessions"][branch] = {"seal_name": name, "created": now_iso()}
    save_state(root, state)
    return verdict("GREEN", "OK", f"сессия создана: {name} (ветка {branch})",
                   "заполнить RELAY.md и JOURNAL.md; затем relay check")


def cmd(root, ns) -> dict:
    """Точка входа `relay <init|check>`: диспетчер cli.dispatch -> detprof.relay."""
    sub = getattr(ns, "relay_cmd", None)
    if sub == "init":
        return init_session(Path(root))
    if sub == "check":
        from detprof import relay_check  # волна 3
        return relay_check.check(Path(root))
    return verdict("RED", "ERROR", f"неизвестная подкоманда relay: {sub!r}",
                   "relay init | relay check")


def selftest() -> int:
    """Контрольные значения: имена, перебор, сохранность соседей; число пройденных."""
    lex = seals.load_lexicon()
    results = []
    names = [name_for(n, "main", lex) for n in range(3)]
    results.append(len(set(names)) == 3 and all("-" in x for x in names))
    results.append(name_for(0, "main", lex) == name_for(0, "main", lex))
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        first = name_for(0, "b1", lex)
        sib = root / config.RELAY_ROOT / first.upper()
        sib.mkdir(parents=True)
        (sib / "keep.txt").write_text("x\n", encoding="utf-8", newline="\n")
        results.append(pick_name(root, "b1", load_state(root), lex) != first)
        out = init_session(root)
        results.append(out["color"] == "GREEN")
        again = init_session(root)
        results.append(again["color"] == "GREEN" and "уже привязана" in again["summary"])
        results.append((sib / "keep.txt").is_file())
    return sum(1 for r in results if r), len(results)


if __name__ == "__main__":
    ok, total = selftest()
    print(f"контрольные значения relay: {ok}/{total}")
    sys.exit(0 if ok == total else config.EXIT_RED)
