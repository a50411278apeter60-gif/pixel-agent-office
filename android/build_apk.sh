#!/usr/bin/env bash
# Pixel Agents (원본 webview UI) Android APK — Gradle 없이 SDK 도구만 사용
set -e
cd "$(dirname "$0")"

SDK="${ANDROID_SDK:-/opt/android-sdk}"
JAVA_HOME="${JAVA_HOME:-/opt/jdk}"
BT="${BT_DIR:-$SDK/build-tools/34.0.0}"
PLATFORM="${PLATFORM_JAR:-$SDK/platforms/android-33/android.jar}"
export PATH="$JAVA_HOME/bin:$PATH"
OUT="build"
APK="pixel-agents.apk"

[ -x "$JAVA_HOME/bin/javac" ] || { echo "[!] JAVA_HOME 필요"; exit 1; }
[ -f "$PLATFORM" ] || { echo "[!] android.jar 필요"; exit 1; }

python3 -c "import shutil; shutil.rmtree('build', ignore_errors=True)"
mkdir -p "$OUT/gen" "$OUT/obj" "$OUT/dex" assets

echo "[1/6] 원본 webview 빌드 산출물 동기화"
find assets -mindepth 1 -delete
cp -r ../web/. assets/
# 원본 프롬프트(그대로) + 추가 도구 설명: 앱의 기본 시스템 프롬프트
cp ../base_prompt.txt assets/base_prompt.txt 2>/dev/null || cp ../../base_prompt.txt assets/base_prompt.txt 2>/dev/null || true
find assets -maxdepth 1 -name "office-simple.html" -delete
find assets -maxdepth 1 -name "preview.png" -delete
find assets -maxdepth 1 -name "ui-original.png" -delete

echo "[1b/7] 프로토콜 스냅샷 생성 (파이썬 백엔드와 동일)"
python3 ../tools/gen_snapshot.py assets/protocol

echo "[2/6] 리소스 컴파일"
"$BT/aapt2" compile --dir res -o "$OUT/res.zip"

echo "[3/6] 리소스 링크 + assets 패키징"
"$BT/aapt2" link -o "$OUT/base.apk" -I "$PLATFORM" \
  --manifest AndroidManifest.xml -A assets --java "$OUT/gen" "$OUT/res.zip"

echo "[4/6] 자바 컴파일"
LIBCP=$(ls libs/*.jar 2>/dev/null | tr '\n' ':')
"$JAVA_HOME/bin/javac" -nowarn -source 8 -target 8 -bootclasspath "$PLATFORM" \
  -cp "$LIBCP" -d "$OUT/obj" $(find "$OUT/gen" java -name '*.java') 2>&1 | grep -v "bootstrap class path" || true

echo "[5/6] dex 변환"
# 라이브러리 jar(JGraphT)까지 함께 dex 로 만든다. 매니페스트 minSdk(21)와 같은 --min-api 21 이어야
# dex 포맷이 035 로 나와 모든 기기에서 로드된다(24 로 만들면 037 이라 앱이 시작 단계에서 죽는다)
"$BT/d8" --min-api 21 --lib "$PLATFORM" --output "$OUT/dex" \
  $(find "$OUT/obj" -name '*.class') $(ls libs/*.jar 2>/dev/null | tr '\n' ' ')

echo "[6/7] classes.dex 삽입"
python3 - "$OUT" <<'PYDEX'
import sys, zipfile, shutil, os
out = sys.argv[1]
src, dex, dst = os.path.join(out,'base.apk'), os.path.join(out,'dex','classes.dex'), os.path.join(out,'unsigned.apk')
with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst,'w',zipfile.ZIP_DEFLATED) as zout:
    for item in zin.infolist():
        if item.filename == 'classes.dex':
            continue
        zout.writestr(item, zin.read(item.filename))
    zout.write(dex, 'classes.dex')
print('  dex 삽입 완료')
PYDEX

echo "[7/7] 정렬 + 서명(v1+v2+v3)"
cd "$OUT"
"$BT/zipalign" -p -f 4 unsigned.apk aligned.apk
rm -f "../$APK"
"$BT/apksigner" sign --ks ../debug.keystore --ks-pass pass:android --key-pass pass:android \
  --ks-key-alias androiddebugkey \
  --v1-signing-enabled true --v2-signing-enabled true --v3-signing-enabled true \
  --out "../$APK" aligned.apk
cd ..
"$BT/apksigner" verify --verbose "$APK" | head -6
echo "완료: $(pwd)/$APK ($(du -h "$APK" | cut -f1))"
