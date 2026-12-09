"""Выпуск новой версии: python packaging/release.py 1.1.0

Проверяет, что в CHANGELOG.md есть раздел «## [1.1.0]», ставит VERSION в studio/version.py, делает коммит
и тег v1.1.0 и отправляет их на GitHub. Дальше установщик собирает и публикует GitHub Actions
(.github/workflows/release.yml), а установленные копии предложат обновиться
"""

import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def run(*cmd):
    print("$", " ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)


def capture(*cmd):
    return subprocess.run(
        cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8"
    ).stdout.strip()


def main():
    if len(sys.argv) != 2 or not re.fullmatch(r"\d+\.\d+\.\d+", sys.argv[1]):
        sys.exit("использование: python packaging/release.py 1.2.3")
    ver = sys.argv[1]
    if f"## [{ver}]" not in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"):
        sys.exit(
            f"в CHANGELOG.md нет раздела «## [{ver}] — дата»: опишите, что изменилось, — это увидят пользователи"
        )
    if capture("git", "rev-parse", "-q", "--verify", f"refs/tags/v{ver}"):
        sys.exit(f"тег v{ver} уже есть: возьмите следующую версию")
    # в публичный репозиторий уходит только то, что выпуск меняет сам; остальное - отдельным коммитом, осознанно
    dirty = [ln[3:].strip('"') for ln in capture("git", "status", "--porcelain").splitlines()]
    extra = [f for f in dirty if f not in ("CHANGELOG.md", "studio/version.py")]
    if extra:
        sys.exit("есть незакоммиченные файлы, сначала закоммитьте их:\n  " + "\n  ".join(extra))
    vf = ROOT / "studio" / "version.py"
    text = re.sub(
        r'^VERSION = ".*"$', f'VERSION = "{ver}"', vf.read_text(encoding="utf-8"), flags=re.M
    )
    vf.write_text(text, encoding="utf-8", newline="\n")
    run("git", "add", "CHANGELOG.md", "studio/version.py")
    if capture("git", "diff", "--cached", "--name-only"):  # после обрыва на push коммит уже есть
        run("git", "commit", "-m", f"Выпуск {ver}")
    run("git", "tag", "-a", f"v{ver}", "-m", f"Lunacy Studio {ver}")
    run("git", "push", "origin", "HEAD")
    run("git", "push", "origin", f"v{ver}")
    print(f"готово: сборка идёт в GitHub Actions, выпуск v{ver} появится через 5–10 минут")


if __name__ == "__main__":
    main()
