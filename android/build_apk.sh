#!/usr/bin/env bash
# =============================================================================
# Pixel Agent Office -- Android APK 빌드 스크립트 (Gradle 없이 SDK 도구만 사용)
# 필요: JDK 17+, Android SDK build-tools 34.x, platforms/android-33
#   export ANDROID_SDK=/path/to/android-sdk
#   export JAVA_HOME=/path/to/jdk
# 실행: bash build_apk.sh
# 결과: pixel-agent-office.apk
# =============================================================================
set -e
cd "$(dirname "$0")"

SDK="${ANDROID_SDK:-/opt/android-sdk}"
JAVA_HOME="${JAVA_HOME:-/opt/jdk}"
BT="${BT_DIR:-$SDK/build-tools/34.0.0}"
PLATFORM="${PLATFORM_JAR:-$SDK/platforms/android-33/android.jar}"
export PATH="$JAVA_HOME/bin:$PATH"
OUT="build"
APK_NAME="pixel-agent-office.apk"

[ -x "$JAVA_HOME/bin/javac" ] || { echo "[!] JAVA_HOME 을 JDK 경로로 지정하세요"; exit 1; }
[ -f "$PLATFORM" ] || { echo "[!] $PLATFORM 이 없습니다 (Android SDK platform 33 필요)"; exit 1; }

python3 -c "import shutil; shutil.rmtree('$OUT', ignore_errors=True)"
mkdir -p "$OUT/gen" "$OUT/obj" "$OUT/dex"

echo "[1/6] HTML 자산 동기화"
mkdir -p assets/vendor
cp ../web/index.html assets/index.html
# 내장 모델 런타임(WASM)도 앱에 포함한다 (앱이 직접 로컬 모델을 띄우기 위해)
cp ../web/vendor/wllama.js assets/vendor/wllama.js
cp ../web/vendor/wllama.wasm assets/vendor/wllama.wasm

echo "[2/6] 리소스 컴파일 (aapt2)"
"$BT/aapt2" compile --dir res -o "$OUT/res.zip"

echo "[3/6] 리소스 링크 + assets 패키징 (aapt2 link)"
"$BT/aapt2" link \
  -o "$OUT/base.apk" \
  -I "$PLATFORM" \
  --manifest AndroidManifest.xml \
  -R "$OUT/res.zip" \
  --java "$OUT/gen" \
  --min-sdk-version 21 \
  --target-sdk-version 33 \
  --version-code 1 --version-name 1.0 \
  -A assets \
  --auto-add-overlay

echo "[4/6] 자바 컴파일 (javac -> d8)"
"$JAVA_HOME/bin/javac" -source 11 -target 11 -nowarn -Xlint:-options \
  -classpath "$PLATFORM" \
  -d "$OUT/obj" \
  $(find java "$OUT/gen" -name "*.java")

"$BT/d8" --lib "$PLATFORM" --min-api 21 --output "$OUT/dex" $(find "$OUT/obj" -name "*.class")

echo "[5/6] classes.dex 삽입 + zipalign"
python3 - "$OUT/base.apk" "$OUT/dex/classes.dex" <<'PY'
import shutil, sys, zipfile
apk, dex = sys.argv[1], sys.argv[2]
tmp = apk + ".tmp"
with zipfile.ZipFile(apk) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
    for item in zin.infolist():
        zout.writestr(item, zin.read(item.filename))
    zout.write(dex, "classes.dex")
shutil.move(tmp, apk)
print("   classes.dex added")
PY

"$BT/zipalign" -f -p 4 "$OUT/base.apk" "$OUT/aligned.apk"

echo "[6/6] 서명 (apksigner, 디버그 키)"
if [ ! -f debug.keystore ]; then
  "$JAVA_HOME/bin/keytool" -genkeypair -v \
    -keystore debug.keystore -storepass android -keypass android \
    -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=Android Debug,O=Android,C=US" >/dev/null 2>&1
fi
"$BT/apksigner" sign --ks debug.keystore --ks-pass pass:android --key-pass pass:android \
  --ks-key-alias androiddebugkey --min-sdk-version 21 \
  --out "$APK_NAME" "$OUT/aligned.apk"
"$BT/apksigner" verify --print-certs "$APK_NAME" | head -4

ls -lh "$APK_NAME"
echo "완료: $(pwd)/$APK_NAME"
