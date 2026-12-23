"""site_rules — правила для HTML, CSS и JS сайта «Магма» (стандартная библиотека).

Каждая проверка получает текст ассета и возвращает список нарушений простым
русским текстом. Подключается из site_check.py через check_asset().
Лимиты: Python-код — 250 строк / 100 символов; ассеты сайта (.html, .css, .js)
— 500 строк / 140 символов (запас под разметку UI-набора DaisyUI).
"""
import re

FUNC_MAX_LINES = 40
LIMITS = {".py": (250, 100), ".html": (500, 140), ".css": (500, 140), ".js": (500, 140)}
LIMITS_DEFAULT = (500, 140)
CDN_ALLOW = (
    "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2",
    "https://cdn.jsdelivr.net/npm/daisyui@4",
    "https://cdn.jsdelivr.net/npm/quill@2",
    "https://cdn.tailwindcss.com",
)
CONFIG_NAME = "config.js"
CONFIG_KEYS = ("SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY")
CONFIG_STUBS = ("заполните", "your-project", "ваш-проект", "changeme")
HTML_REQUIRED = (
    ("<!doctype html>", "нет объявления <!doctype html>"),
    ('lang="ru"', "нет lang=\"ru\" у тега html"),
    ('charset="utf-8"', "нет meta charset utf-8"),
    ('name="viewport"', "нет meta viewport (мобильная вёрстка)"),
    ("@supabase/supabase-js@2", "нет подключения @supabase/supabase-js v2"),
)
JS_FORBIDDEN = (
    ("eval(", "eval() запрещён"),
    ("document.write", "document.write запрещён"),
    ("service_role", "ключ service_role в браузере запрещён"),
)
SKIP_NAMES = ("config.local.js",)
THEME_FORBIDDEN = (
    ("#16161d", "тёмный фон"),
    ("#d7263d", "красный акцент"),
    ("#7c3aed", "фиолетовый оттенок"),
    ("#8b5cf6", "фиолетовый оттенок"),
    ("#a855f7", "фиолетовый оттенок"),
)
JWT_LIKE = re.compile(r"eyJ[A-Za-z0-9_-]{10,}")
EXTERNAL_REF = re.compile(r'(?:src|href)\s*=\s*"(https?://[^"]+)"', re.I)
DARK_MARKER = 'data-theme="dark"'
INLINE_HANDLER = re.compile(r"\son(click|input|change|submit|load)\s*=", re.I)
ID_ATTR = re.compile(r'\bid="([^"]+)"')
FUNC_START = re.compile(r"^(?:export\s+)?(?:async\s+)?function\s+\w+\s*\(")
FUNC_END = re.compile(r"^\}")
MEDIA_QUERY = "@media"


def limits_for(rel):
    """Лимиты (строки, ширина) по расширению: .py строже, ассеты сайта — запас."""
    suffix = "." + rel.rsplit(".", 1)[-1].lower() if "." in rel else ""
    return LIMITS.get(suffix, LIMITS_DEFAULT)


def check_external(text):
    """Внешние адреса: только разрешённый список CDN (UI-набор и Supabase)."""
    issues = []
    for url in EXTERNAL_REF.findall(text):
        if not url.startswith(CDN_ALLOW):
            issues.append(f"внешний адрес вне списка CDN: {url}")
    return issues


def check_dark(text):
    """Только светлая тема: переключатель на тёмную запрещён."""
    if DARK_MARKER in text.lower():
        return ['тема: тёмный переключатель data-theme="dark" запрещён']
    return []


def check_html(text):
    """Обязательные маркеры, CDN, светлая тема, инлайн-обработчики, id."""
    issues = []
    low = text.lower()
    for marker, msg in HTML_REQUIRED:
        if marker not in low:
            issues.append(msg)
    issues.extend(check_external(text))
    issues.extend(check_dark(text))
    for match in INLINE_HANDLER.finditer(text):
        issues.append(f"инлайн-обработчик {match.group(0).strip()} запрещён")
    seen, dupes = set(), set()
    for ident in ID_ATTR.findall(text):
        if ident in seen:
            dupes.add(ident)
        seen.add(ident)
    for ident in sorted(dupes):
        issues.append(f"повтор id={ident}")
    return issues


def js_function_lengths(text):
    """Длины функций JS: старт с колонки 0, конец — «}» в колонке 0."""
    issues, start = [], None
    for num, line in enumerate(text.splitlines(), 1):
        if FUNC_START.match(line):
            start = num
        elif start is not None and FUNC_END.match(line):
            length = num - start + 1
            if length > FUNC_MAX_LINES:
                issues.append(f"функция со строки {start}: "
                              f"{length} строк > {FUNC_MAX_LINES}")
            start = None
    if start is not None:
        issues.append(f"функция со строки {start}: нет закрывающей скобки")
    return issues


def check_js(text):
    """Запрещённые вызовы и лимит длины функций."""
    issues = []
    for token, msg in JS_FORBIDDEN:
        if token in text:
            issues.append(msg)
    issues.extend(js_function_lengths(text))
    return issues


def check_config(text):
    """config.js: поля на месте, настоящих ключей нет, заглушки заметны."""
    issues = []
    low = text.lower()
    for key in CONFIG_KEYS:
        if key not in text:
            issues.append(f"config.js: нет поля {key}")
    if JWT_LIKE.search(text):
        issues.append("config.js: похоже на настоящий ключ, нужна заглушка")
    if not any(stub in low for stub in CONFIG_STUBS):
        issues.append("config.js: нет заметной заглушки для заказчика")
    return issues


def check_theme(text):
    """Строгая светлая тема: без тёмных фонов, красного и фиолетового."""
    low = text.lower()
    issues = [f"тема: {why} {token} запрещён"
              for token, why in THEME_FORBIDDEN if token in low]
    return issues + check_dark(text)


def check_css(text, name):
    """Мобильная вёрстка: первый медиазапрос по min-width, базовый файл с @media."""
    issues, first = [], None
    for num, line in enumerate(text.splitlines(), 1):
        if MEDIA_QUERY in line:
            first = (num, line)
            break
    if first and "min-width" not in first[1]:
        issues.append(f"строка {first[0]}: первый @media без min-width")
    if first is None and name.endswith("styles.css"):
        issues.append("нет ни одного @media (не мобильная вёрстка)")
    issues.extend(check_theme(text))
    return issues


def check_asset(rel, text):
    """Правила по расширению файла: html, css, js (плюс особый config.js)."""
    name = rel.rsplit("/", 1)[-1].lower()
    if name in SKIP_NAMES:
        return []
    if name.endswith(".html"):
        return check_html(text)
    if name.endswith(".css"):
        return check_css(text, name)
    if name.endswith(".js"):
        issues = check_js(text)
        if name == CONFIG_NAME:
            issues.extend(check_config(text))
        return issues
    return []
