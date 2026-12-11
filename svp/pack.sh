#!/bin/zsh
# Rebuild the private SVP package and encrypt it for git (the counterpart of unpack.sh). It packs the site folder
# (index.html + the clip of every voice), Code.gs, the opening slides and the voice-library results, then asks for the
# passphrase twice. Use the passphrase the team already has: it is shared privately and never stored in git.
#   zsh svp/pack.sh                    # then: git add svp/SVP_package.zip.enc && git commit && git push
#   zsh svp/pack.sh --with-originals   # also the original recordings in "Voice samples 3" (about 66 MB)
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"          # works from any folder
OWN="${OWN:-$HOME/Downloads/Shield own voices}"
SITE="$OWN/site/Deepfake Voice Shield SVP"
[[ -f "$SITE/index.html" ]] || { echo "No site at $SITE: build it first (svp/README.md)"; exit 1; }
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/site" "$TMP/results"
cp -R "$SITE" "$TMP/site/"
cp "$HERE/web_app/Code.gs" "$TMP/site/Code.gs"
[[ -f "$HERE/OFFICE_MAC.md" ]] && cp "$HERE/OFFICE_MAC.md" "$TMP/"   # the office Mac guide travels in the package
for f in SVP_README.md SVP_opening_slides.pptx; do [[ -f "$OWN/$f" ]] && cp "$OWN/$f" "$TMP/"; done
[[ -d "$OWN/for_slides" ]] && cp -R "$OWN/for_slides" "$TMP/"
cp "$OWN"/voice_library_results.{csv,md} "$TMP/results/" 2>/dev/null || true
[[ "$1" == "--with-originals" ]] && cp -R "$HOME/Downloads/Voice samples 3" "$TMP/Voice samples 3"
(cd "$TMP" && zip -qrX package.zip . -x '.*' -x '*/.*')
echo "Packing $(ls "$TMP/site/Deepfake Voice Shield SVP" | grep -cE '\.(m4a|mp3)$') audio clips + index.html. Enter the team passphrase:"
/usr/bin/openssl enc -aes-256-cbc -md sha256 -pbkdf2 -iter 200000 -salt -in "$TMP/package.zip" \
  -out "$HERE/SVP_package.zip.enc"
ls -lh "$HERE/SVP_package.zip.enc"
echo "Done. Optional check: zsh svp/unpack.sh /tmp/svp_check. Then commit svp/SVP_package.zip.enc and push."
