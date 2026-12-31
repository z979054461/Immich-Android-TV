#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

usage() {
  echo "Usage: $0 X.Y.Z-private [--no-increment-code] [--no-commit]"
}

version=""
commit=true
options=()
for arg in "$@"; do
  case "$arg" in
    --no-increment-code) options+=(--keep-code) ;;
    --no-commit) commit=false ;;
    -h|--help) usage; exit 0 ;;
    -*) usage >&2; exit 2 ;;
    *) [[ -z "$version" ]] || { usage >&2; exit 2; }; version=$arg ;;
  esac
done
[[ -n "$version" ]] || { usage >&2; exit 2; }
if git show-ref --verify --quiet "refs/tags/v$version"; then
  echo "Local tag already exists" >&2
  exit 1
fi
if ! git diff --quiet HEAD -- app/build.gradle; then
  echo "Commit or set aside existing app/build.gradle edits first" >&2
  exit 1
fi

python3 scripts/app_version.py --set "$version" "${options[@]}"
if [[ "$commit" == false ]]; then
  echo "No commit or tag created. Review the version before committing."
  exit 0
fi
if ! git diff --quiet HEAD -- app/build.gradle; then
  git commit --only -m "build: prepare $version" -- app/build.gradle
fi
git tag "v$version" HEAD
echo "Created local tag v$version. Nothing pushed."
