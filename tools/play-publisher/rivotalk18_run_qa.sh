#!/usr/bin/env bash
# Run as one shell process: Android emulator runner invokes each line separately.
set -euo pipefail
API="$1"
test -n "$API"
APK="/tmp/rivotalk18-signed/RivoTalk-0.1.0-alpha18-RivoScan-SIGNED.apk"
OUT="/tmp/rivotalk18-qa-api$API"
mkdir -p "$OUT"
python3 tools/play-publisher/rivotalk18_online_offline_qa.py \
  --apk "$APK" --output "$OUT/network"
sed 's/versionCode=15/versionCode=18/' \
  tools/play-publisher/rivotalk015_deep_qa.py > /tmp/rivotalk18-deep-qa.py
python3 /tmp/rivotalk18-deep-qa.py --apk "$APK" --output "$OUT/screens"
echo "RIVOTALK_ALPHA18_REAL_EMULATOR_FULL_QA_PASS=TRUE API=$API"
