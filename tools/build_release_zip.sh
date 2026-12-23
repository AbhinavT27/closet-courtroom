#!/usr/bin/env bash
# Build download/closet-courtroom.zip for the Claude app upload.
# The folder inside must be named exactly "closet-courtroom" (= the skill name).
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf dist download/closet-courtroom.zip && mkdir -p dist/stage/closet-courtroom download
cp -r SKILL.md LICENSE README.md scripts samples references dist/stage/closet-courtroom/
find dist/stage -name '__pycache__' -prune -exec rm -rf {} +
(cd dist/stage && zip -qr ../../download/closet-courtroom.zip closet-courtroom)
rm -rf dist
echo "built download/closet-courtroom.zip"
