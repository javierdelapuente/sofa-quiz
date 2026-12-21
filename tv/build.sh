#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${JAVA_HOME:?Set JAVA_HOME to JDK 21}"
: "${ANDROID_PLATFORM:?Set ANDROID_PLATFORM to the directory containing android.jar}"
: "${ANDROID_BUILD_TOOLS:?Set ANDROID_BUILD_TOOLS to the Android build-tools directory}"
: "${SOFA_KEYSTORE:?Set SOFA_KEYSTORE to the development keystore outside Git}"
: "${SOFA_KEY_PASS:?Provide the signing password via environment}"
export PATH="$JAVA_HOME/bin:$PATH"
export SOFA_KEY_PASS
out="$PWD/build/tv"
mkdir -p "$out/classes" "$out/dex"
python3 - "$out/BuildTarget.java" "${SOFA_ORIGIN:-http://127.0.0.1:8765}" <<'PY'
import json, sys
from pathlib import Path
from urllib.parse import urlsplit
url=sys.argv[2].rstrip('/')
u=urlsplit(url)
assert u.scheme in ('http','https') and u.hostname and not (u.username or u.password or u.path or u.query or u.fragment)
Path(sys.argv[1]).write_text('package es.delapuente.sofaplay; final class BuildTarget { static final String ORIGIN='+json.dumps(url)+'; }\n')
PY
b="$ANDROID_BUILD_TOOLS"
jar="$ANDROID_PLATFORM/android.jar"
"$b/aapt2" compile --dir tv/res -o "$out/resources.zip"
"$b/aapt2" link -I "$jar" --manifest tv/AndroidManifest.xml --version-code "${SOFA_VERSION_CODE:-2}" --version-name "${SOFA_VERSION_NAME:-0.2.0}" -o "$out/resources.apk" "$out/resources.zip"
javac --release 8 -encoding UTF-8 -cp "$jar" -d "$out/classes" tv/MainActivity.java "$out/BuildTarget.java"
"$b/d8" --lib "$jar" --min-api 24 --output "$out/dex" "$out"/classes/es/delapuente/sofaplay/*.class
cp "$out/resources.apk" "$out/unaligned.apk"
python3 - "$out/unaligned.apk" "$out/dex/classes.dex" <<'PY'
import sys,zipfile
with zipfile.ZipFile(sys.argv[1],'a',zipfile.ZIP_DEFLATED) as z:
    z.write(sys.argv[2],'classes.dex')
PY
"$b/zipalign" -f 4 "$out/unaligned.apk" "$out/aligned.apk"
"$b/apksigner" sign --ks "$SOFA_KEYSTORE" --ks-key-alias sofa-play --ks-pass env:SOFA_KEY_PASS --out "$out/sofa-play.apk" "$out/aligned.apk"
"$b/apksigner" verify --verbose "$out/sofa-play.apk"
