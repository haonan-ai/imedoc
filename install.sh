#!/usr/bin/env bash
set -euo pipefail

# Zero-dependency user-local installer for imedoc (~/.local/bin/imedoc + App Menu icon)
REPO="${IMEDOC_REPO:-haonan-ai/imedoc}"
REF="${IMEDOC_REF:-main}"
MIRROR="${IMEDOC_MIRROR:-auto}"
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

build_url() {
  local base="$1"
  local m="$2"
  m="${m%/}"
  if [[ -z "${m}" || "${m}" == "direct" ]]; then
    echo "${base}"
  elif [[ "${m}" == *github* ]]; then
    echo "${m}/${base#https://github.com/}"
  else
    echo "${m}/${base}"
  fi
}

if [[ "${MIRROR}" == "auto" ]]; then
  MIRRORS=("direct" "https://gh-proxy.com" "https://ghfast.top")
else
  MIRRORS=("${MIRROR}")
fi

FETCHED=0
for m in "${MIRRORS[@]}"; do
  rm -rf "${TMP_DIR}/imedoc" "${TMP_DIR}/imedoc-"*
  if command -v git >/dev/null 2>&1; then
    CLONE_URL="$(build_url "https://github.com/${REPO}.git" "${m}")"
    echo "Fetching imedoc via: ${CLONE_URL}"
    if GIT_TERMINAL_PROMPT=0 git clone --depth 1 --branch "${REF}" "${CLONE_URL}" "${TMP_DIR}/imedoc" 2>/dev/null; then
      FETCHED=1
      break
    fi
  fi
  if command -v curl >/dev/null 2>&1; then
    TAR_URL="$(build_url "https://github.com/${REPO}/archive/refs/heads/${REF}.tar.gz" "${m}")"
    echo "Trying archive download: ${TAR_URL}"
    if curl -fsSL --connect-timeout 8 --max-time 45 "${TAR_URL}" | tar -xz -C "${TMP_DIR}" 2>/dev/null; then
      mv "${TMP_DIR}"/imedoc-* "${TMP_DIR}/imedoc"
      FETCHED=1
      break
    fi
  fi
  echo "Mirror/source unavailable (${m}), trying fallback..." >&2
done

if [[ "${FETCHED}" != "1" || ! -d "${TMP_DIR}/imedoc/src" ]]; then
  echo "Error: Failed to download imedoc. You can set IMEDOC_MIRROR=https://<your-mirror> and retry." >&2
  exit 1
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

# Install desktop menu launcher so non-CLI users can open `imedoc ui` from GNOME/KDE app menu
"${BIN_DIR}/imedoc" desktop-entry --exec "${BIN_DIR}/imedoc ui" >/dev/null 2>&1 || true

echo "Installed imedoc to ${BIN_DIR}/imedoc (and added App Menu shortcut 'imedoc 输入法医生')."
if [[ ":${PATH}:" != *":${BIN_DIR}:"* ]]; then
  echo "Note: Add ${BIN_DIR} to your PATH, e.g.:"
  echo "  export PATH=\"\${HOME}/.local/bin:\${PATH}\""
fi
echo "Run: imedoc ui   (or: imedoc doctor)"
