#!/bin/bash
set -euo pipefail

fail() {
  printf '%s\n' "$*" >&2
  exit 1
}

[[ "$(uname -s)" == Darwin && "$(uname -m)" == arm64 ]] ||
  fail "This build needs macOS running natively on an Apple Silicon Mac."
[[ $# -le 1 ]] || fail "Usage: bash build_one_piece_mac.sh [build-folder]"

here="$(cd "$(dirname "$0")" && pwd)"
root="${1:-$HOME/PortGame-Mac}"
inputs="${PORTGAME_INPUT_DIR:-$here}"
archive="$inputs/OnePiecePW4-1.8.7-build-inputs.zip"
control="$inputs/control.nacp"
[[ -f "$archive" && -f "$control" ]] ||
  fail "Place the build-input ZIP and control.nacp beside this script or set PORTGAME_INPUT_DIR."

if [[ -z "${DEVELOPER_DIR:-}" && -d /Applications/Xcode_27.2.app/Contents/Developer ]]; then
  export DEVELOPER_DIR=/Applications/Xcode_27.2.app/Contents/Developer
fi
xcode="$(xcodebuild -version)" || fail "Install and open Xcode 27.2 first."
[[ "${xcode%%$'\n'*}" == "Xcode 27.2" ]] ||
  fail "Select Xcode 27.2 with DEVELOPER_DIR before running this build."
printf '%s\n' "$xcode"
if ! xcrun --sdk iphoneos --show-sdk-version >/dev/null 2>&1; then
  xcodebuild -downloadPlatform iOS
fi
if ! xcrun --sdk iphoneos metal --version >/dev/null 2>&1 ||
   ! xcrun --sdk macosx metal --version >/dev/null 2>&1; then
  xcodebuild -downloadComponent MetalToolchain
fi
xcrun --sdk iphoneos --show-sdk-version
xcrun --sdk iphoneos metal --version

export PATH="/opt/homebrew/bin:$PATH"
command -v brew >/dev/null || fail "Install Apple Silicon Homebrew from https://brew.sh/."
export HOMEBREW_NO_AUTO_UPDATE=1
brew install python@3.14 xcodegen zstd glslang
python="$(brew --prefix python@3.14)/bin/python3.14"
"$python" -c 'import platform; assert platform.machine() == "arm64"'

mkdir -p "$root/attempts" "$root/metal-cache"
root="$(cd "$root" && pwd)"
df -h "$root"
if [[ ! -x "$root/.venv/bin/python" ]]; then
  "$python" -m venv "$root/.venv"
fi
python="$root/.venv/bin/python"
if ! "$python" -c 'import lz4.block, capstone, fontTools, zbic' >/dev/null 2>&1; then
  "$python" -m pip install lz4 'capstone>=5,<6' fonttools zbic
fi

source_db="$root/nxnative.git"
revision=2f959ede5f1e08f10fe214e2e61933a051bdd515
if [[ ! -d "$source_db" ]]; then
  git init --bare "$source_db"
fi
if ! git --git-dir="$source_db" cat-file -e "$revision^{commit}" 2>/dev/null; then
  git --git-dir="$source_db" fetch --depth=1 https://github.com/seedds/nxnative.git "$revision"
fi

run="$(mktemp -d "$root/attempts/pw4-XXXXXXXX")"
git --git-dir="$source_db" worktree add --detach "$run/nxnative" "$revision"
cores="$(sysctl -n hw.physicalcpu)"
memory="$(sysctl -n hw.memsize)"
workers=$((memory / (3 * 1024 * 1024 * 1024)))
if (( workers > cores )); then workers="$cores"; fi
if (( workers > 8 )); then workers=8; fi
if (( workers < 1 )); then workers=1; fi
export J="${J:-$workers}"
export DMSH_CAS="$root/metal-cache"
printf 'Metal build jobs: %s\nBuild log: %s\n' "$J" "$run/build.log"

stage="$run/OnePiecePW4-1.8.7-unsigned.ipa"
"$python" -u "$here/build_thin_ipa.py" "$run/nxnative" \
  "$archive" "$control" "$run/thin-build" "$stage" --one-piece 2>&1 | tee "$run/build.log"
verified="$run/verified"
mkdir -p "$verified"
mv "$stage" "$verified/"
printf 'Verified IPA: %s/OnePiecePW4-1.8.7-unsigned.ipa\n' "$verified"
