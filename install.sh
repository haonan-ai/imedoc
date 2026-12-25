#!/usr/bin/env bash
set -euo pipefail

# Zero-dependency user-local installer for imedoc (~/.local/bin/imedoc)
REPO="${IMEDOC_REPO:-haonan-ai/imedoc}"
REF="${IMEDOC_REF:-main}"
INSTALL_DIR="${HOME}/.local/share/imedoc"
BIN_DIR="${HOME}/.local/bin"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 (>= 3.10) is required." >&2
  exit 1
fi

python3 -c 'import sys; assert sys.version_info >= (3, 10)' 2>/dev/null || {
  echo "Error: Python 3.10 or newer is required." >&2
  exit 1
}

mkdir -p "${INSTALL_DIR}" "${BIN_DIR}"

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

if command -v git >/dev/null 2>&1; then
  git clone --depth 1 --branch "${REF}" "https://github.com/${REPO}.git" "${TMP_DIR}/imedoc"
else
  curl -fsSL "https://github.com/${REPO}/archive/refs/heads/${REF}.tar.gz" | tar -xz -C "${TMP_DIR}"
  mv "${TMP_DIR}"/imedoc-* "${TMP_DIR}/imedoc"
fi

rm -rf "${INSTALL_DIR}/src"
cp -r "${TMP_DIR}/imedoc/src" "${INSTALL_DIR}/src"

cat > "${BIN_DIR}/imedoc" <<EOF
#!/usr/bin/env python3
import sys
sys.path.insert(0, "${INSTALL_DIR}/src")
from imedoc.cli import main
raise SystemExit(main())
EOF
chmod +x "${BIN_DIR}/imedoc"

echo "Installed imedoc to ${BIN_DIR}/imedoc"
if [[ ":${PATH}:" != *":${BIN_DIR}:"* ]]; then
  echo "Note: Add ${BIN_DIR} to your PATH, e.g.:"
  echo "  export PATH=\"\${HOME}/.local/bin:\${PATH}\""
fi
echo "Run: imedoc doctor"
