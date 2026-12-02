#!/bin/sh
# Выпуск релиза: ставит тег vX.Y.Z на origin/main и пушит его.
# Дальше работает .github/workflows/release.yml: тесты -> сборка под Windows/Linux/macOS -> GitHub Release.
set -eu

VERSION="${1:-}"
case "$VERSION" in
  [0-9]*.[0-9]*.[0-9]*) ;;
  *) echo "Использование: make release VERSION=1.2.0" >&2; exit 2 ;;
esac
TAG="v$VERSION"

if [ -n "$(git status --porcelain)" ]; then
  echo "Есть незакоммиченные изменения — сначала закоммитьте или уберите их." >&2; exit 1
fi
git fetch --quiet --tags origin main
if git rev-parse -q --verify "refs/tags/$TAG" >/dev/null; then
  echo "Тег $TAG уже существует." >&2; exit 1
fi
if [ "$(git rev-parse HEAD)" != "$(git rev-parse origin/main)" ]; then
  echo "HEAD не совпадает с origin/main — релиз делается только из актуального main." >&2; exit 1
fi

git tag -a "$TAG" -m "Release $TAG"
git push origin "refs/tags/$TAG"
echo "Тег $TAG отправлен. Сборка: вкладка Actions, результат: вкладка Releases репозитория."
