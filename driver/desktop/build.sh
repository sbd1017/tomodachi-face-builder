#!/bin/zsh
# Builds dist/Face Builder.app: the web app, then the Python side with everything it needs inside.
#   build.sh              for this Mac's own kind (Apple silicon here), from driver/.venv
#   ARCH=x86_64 build.sh  for Intel Macs, from build/venv-x86_64 (an Intel Python run through Rosetta; see
#                         docs/releasing.md), into dist/intel/
set -e
HERE=${0:A:h}
REPO=${HERE:h:h}
(cd "$REPO/web" && npm run build)
cd "$HERE"
if [[ ${ARCH:-} == x86_64 ]]; then
  RUN=(arch -x86_64 "$REPO/build/venv-x86_64/bin/pyinstaller"); OUT="$REPO/dist/intel"; WORK="$REPO/build/pyinstaller-x86_64"
  DMG="$OUT/Face Builder (Intel).dmg"
else
  RUN=("$REPO/driver/.venv/bin/pyinstaller"); OUT="$REPO/dist"; WORK="$REPO/build/pyinstaller"
  DMG="$OUT/Face Builder.dmg"
fi
"${RUN[@]}" --noconfirm --clean --distpath "$OUT" --workpath "$WORK" FaceBuilder.spec
DEAD=$(find "$OUT/Face Builder.app" -type l ! -exec test -e {} \; -print)
if [[ -n $DEAD ]]; then echo "Links to nothing inside the app:\n$DEAD"; exit 1; fi
# The app's own tfb on a picture, which needs everything in it that reads and draws them.
"$OUT/Face Builder.app/Contents/MacOS/Face Builder" --tfb paint "$HERE/icon.png" --preview "$WORK/check.png"
# A disk image to hand out: the app beside a link to Applications, to drag across.
STAGE="$REPO/build/dmg"
rm -rf "$STAGE" && mkdir -p "$STAGE"
cp -R "$OUT/Face Builder.app" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
hdiutil create -quiet -volname "Face Builder" -srcfolder "$STAGE" -ov -format UDZO "$DMG"
rm -rf "$STAGE"
echo "Built: $OUT/Face Builder.app and $DMG"
