"""Проверяет локальные ссылки, импорты интерфейса и стиль комментариев Python"""

import ast
import io
from pathlib import Path
import re
import sys
import tokenize
from urllib.parse import unquote, urlsplit

ROOT_DIR = Path(__file__).resolve().parents[1]
FORBIDDEN_CHARACTERS = "\u0451\u0401\u2013\u2014"
SOURCE_DIRS = ("studio", "lunacy", "packaging", "tests", "tools")


def owned_files(directory, suffixes):
    """Исключает готовые ресурсы, сторонний код и служебный кэш"""
    for path in (ROOT_DIR / directory).rglob("*"):
        if path.suffix not in suffixes:
            continue
        if any(part in path.parts for part in ("vendor", "assets", "fonts", "__pycache__")):
            continue
        yield path


def check_comment(text, location, errors):
    """Проверяет орфографические ограничения без изменения технических директив"""
    if re.match(r"#\s*(noqa|type:|pragma|!|coding[:=])", text):
        return
    if any(char in text for char in FORBIDDEN_CHARACTERS):
        errors.append(f"{location}: запрещенный символ в комментарии")
    for line in text.splitlines():
        if line.rstrip().endswith("."):
            errors.append(f"{location}: точка в конце комментария")
    if re.search(r"[a-zA-Z]", text) and not re.search(r"[а-яА-Я]", text):
        errors.append(f"{location}: нужен русский текст комментария")


def check_python(path, errors):
    """Проверяет синтаксис, комментарии и строки документации без импорта модуля"""
    source = path.read_text(encoding="utf-8-sig")
    relative = path.relative_to(ROOT_DIR)
    try:
        tree = ast.parse(source, filename=str(relative))
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.COMMENT:
                check_comment(token.string, f"{relative}:{token.start[0]}", errors)
        for node in ast.walk(tree):
            if not isinstance(
                node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
            ):
                continue
            text = ast.get_docstring(node, clean=False)
            if text:
                check_comment(text, f"{relative}:{getattr(node, 'lineno', 1)}", errors)
    except (SyntaxError, tokenize.TokenError) as error:
        errors.append(f"{relative}: {error}")


def local_target(owner, reference):
    """Разрешает только локальные пути, пропуская внешние ссылки и якоря"""
    reference = reference.strip().strip("<>")
    parsed = urlsplit(reference)
    if parsed.scheme or parsed.netloc or not parsed.path:
        return None
    return (owner.parent / unquote(parsed.path)).resolve()


def check_link(owner, reference, errors):
    """Проверяет существование файла назначения"""
    target = local_target(owner, reference)
    if target is not None and not target.exists():
        errors.append(f"{owner.relative_to(ROOT_DIR)}: не найдена ссылка {reference}")


def check_document(path, errors):
    """Проверяет локальные Markdown-ссылки и изображения HTML"""
    source = path.read_text(encoding="utf-8")
    if any(char in source for char in FORBIDDEN_CHARACTERS):
        errors.append(f"{path.relative_to(ROOT_DIR)}: запрещенный символ в документации")
    source = re.sub(r"```.*?```", "", source, flags=re.DOTALL)
    for reference in re.findall(r"!?\[[^\]]*\]\(([^)]+)\)", source):
        check_link(path, reference, errors)
    for reference in re.findall(r'(?:src|href)=["\']([^"\']+)["\']', source):
        check_link(path, reference, errors)


def main():
    errors = []
    documents = sorted(ROOT_DIR.glob("*.md")) + sorted((ROOT_DIR / "docs").glob("*.md"))
    for path in documents:
        check_document(path, errors)
    python_files = [
        path for folder in SOURCE_DIRS for path in owned_files(folder, {".py", ".spec"})
    ]
    for path in python_files:
        check_python(path, errors)
    for path in owned_files("studio/ui/js", {".js"}):
        source = path.read_text(encoding="utf-8")
        for reference in re.findall(r'(?:from\s+|import\s*)["\'](\.[^"\']+)["\']', source):
            check_link(path, reference, errors)
    index = ROOT_DIR / "studio/ui/index.html"
    for reference in re.findall(r'(?:src|href)=["\']([^"\']+)["\']', index.read_text()):
        check_link(index, reference, errors)
    if errors:
        print("\n".join(errors))
        return 1
    print(
        f"Проверено: {len(documents)} документов, {len(python_files)} Python-файлов, ссылки и импорты интерфейса"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
