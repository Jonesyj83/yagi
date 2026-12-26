#!/bin/sh
# Build the channel lists from this machine and push them to the mirror branch.
#
# The build checks every stream, and the answer depends on where you ask from: a Perth
# connection gets the Australian lineups (and Plex is happier), a GitHub runner does not.
# So the daily build runs here, on the same connection the TV uses.
set -eu
REPO="${REPO:-/home/jonesy/freetv}"
OUT=$(mktemp -d)
trap 'rm -rf "$OUT"' EXIT
cd "$OUT"
git init -q -b mirror
git remote add origin git@github.com:Jonesyj83/yagi.git
python3 "$REPO/mirror/build_mirror.py" --out "$OUT"
git add -A
git -c user.name="yagi-mirror" -c user.email="yagi-mirror@users.noreply.github.com" commit -qm "lists $(date -u +%Y-%m-%d)"
git push -fq origin mirror
echo "published $(date -u +%H:%M:%SZ)"
