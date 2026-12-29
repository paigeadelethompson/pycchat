#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
OUT_DIR="${REPO_ROOT}/dist"
PYTHON_BIN="${PYTHON:-python3}"

usage() {
  cat <<EOF
Usage: $(basename "$0") [--out-dir DIR] [--python PYTHON]

Build a portable pure-Python wheel (py3-none-any) for pycchat.
Works on Python 3.10+ across Linux, macOS, and Windows (no native extensions).

Options:
  --out-dir DIR     Output directory for the wheel (default: dist/)
  --python PYTHON   Python interpreter to use when not using uv (default: python3)
  -h, --help        Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --out-dir)
      OUT_DIR="$2"
      shift 2
      ;;
    --python)
      PYTHON_BIN="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

mkdir -p "${OUT_DIR}"
OUT_DIR="$(cd "${OUT_DIR}" && pwd)"
rm -f "${OUT_DIR}"/pycchat-*.whl
rm -rf "${REPO_ROOT}/build" "${REPO_ROOT}/src/"*.egg-info

echo "Building portable pycchat wheel into ${OUT_DIR}..."

if command -v uv >/dev/null 2>&1; then
  (cd "${REPO_ROOT}" && uv build --wheel --out-dir "${OUT_DIR}")
elif "${PYTHON_BIN}" -c "import build" >/dev/null 2>&1; then
  (cd "${REPO_ROOT}" && "${PYTHON_BIN}" -m build --wheel --outdir "${OUT_DIR}")
elif "${PYTHON_BIN}" -m pip --version >/dev/null 2>&1; then
  (cd "${REPO_ROOT}" && "${PYTHON_BIN}" -m pip wheel --no-deps --wheel-dir "${OUT_DIR}" .)
else
  echo "Error: need 'uv', 'python3 -m build', or 'pip' to build a wheel." >&2
  exit 1
fi

rm -rf "${REPO_ROOT}/build" "${REPO_ROOT}/src/"*.egg-info

WHEEL_PATH="$(ls -1 "${OUT_DIR}"/pycchat-*-py3-none-any.whl 2>/dev/null | head -n 1 || true)"
if [[ -z "${WHEEL_PATH}" ]]; then
  echo "Error: expected py3-none-any wheel not found in ${OUT_DIR}" >&2
  exit 1
fi

"${PYTHON_BIN}" - "${WHEEL_PATH}" <<'PY'
import sys, zipfile
whl = sys.argv[1]
with zipfile.ZipFile(whl) as zf:
    names = zf.namelist()
avbs = [n for n in names if n.endswith(".avb")]
bgbs = [n for n in names if n.endswith(".bgb")]
ttfs = [n for n in names if n.endswith(".ttf")]
if not avbs or not bgbs or not ttfs:
    sys.exit(f"Wheel missing bundled assets: avb={len(avbs)}, bgb={len(bgbs)}, ttf={len(ttfs)}")
print(f"Verified wheel contents: {len(names)} files ({len(avbs)} avatars, {len(bgbs)} backgrounds, {len(ttfs)} fonts)")
PY

ls -lh "${WHEEL_PATH}"
if command -v sha256sum >/dev/null 2>&1; then
  sha256sum "${WHEEL_PATH}"
fi
