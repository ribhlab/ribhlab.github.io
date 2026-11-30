#!/usr/bin/env python3
"""Publish only genuinely clean code28 Android screenshots; never publish black video previews.

Screenshots are UNMODIFIED adb screencaps from original-key signed RivoCaption
code 28. Existing Play media publisher is reused; no app binary changes.
"""
import argparse
import hashlib
import json
from pathlib import Path

import rivocaption_043_real_media as capture
import rivocaption_043_publish_media as original_publisher

PACKAGE = "com.rivocaption.editor"
CODE = 28
EXPECTED_APK_SHA256 = "100dc9bcd8d040d7ef913979e492cf950c7a3ff1e98da8ee1a482dc9ad906875"
FILES = ["phone-01-home.png", "phone-06-settings.png"]

def verify(source: Path):
    identity_path = source / "identity.json"
    if not identity_path.is_file():
        raise RuntimeError("Missing independent Android APK/screenshot capture evidence")
    identity = json.loads(identity_path.read_text(encoding="utf-8"))
    if (identity.get("package") != PACKAGE or identity.get("versionCode") != CODE or
        identity.get("versionName") != "0.4.14" or
        identity.get("apkSHA256") != EXPECTED_APK_SHA256 or
        identity.get("density") != 360 or identity.get("resolution") != "1080x1920"):
        raise RuntimeError("Wrong signed release/app/screenshot display evidence")
    home = (source / "home.xml").read_text(encoding="utf-8")
    settings = (source / "settings.xml").read_text(encoding="utf-8")
    for text in ("Your creative studio", "Choose video", "Studio settings"):
        if text not in home:
            raise RuntimeError("Real RivoCaption home is missing " + text)
    for text in ("Studio settings", "SPOKEN LANGUAGE", "English", "WHISPER MODEL", "Done"):
        if text not in settings:
            raise RuntimeError("Real RivoCaption settings are missing " + text)
    hashes = [capture.verify_image(source / f) for f in FILES]
    if hashes[0] == hashes[1]:
        raise RuntimeError("Duplicated Android screenshots")
    for f, digest in zip(FILES, hashes):
        if identity.get("sha256", {}).get(f) != digest:
            raise RuntimeError("Screenshot differs from genuine Android screencap: " + f)
    return {"sourceVersion": CODE, "files": FILES, "hashes": hashes}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm", default="")
    args = parser.parse_args()
    evidence = verify(args.source)
    print("REAL_NONBLACK_UI_SCREENSHOTS_VERIFIED=" + json.dumps(evidence), flush=True)
    if args.apply:
        if args.confirm != "PUBLISH_VERIFIED_RIVOCAPTION_CLEAN_SCREENSHOTS":
            raise RuntimeError("Specific owner approval missing")
        original_publisher.VERSION_CODE = CODE
        result = original_publisher.replace_images(args.source, {"phoneScreenshots": FILES})
        if result.get("totalImages") != 2*len(result.get("locales", [])):
            raise RuntimeError("Google Play image count mismatch")
        print("RIVOCAPTION_GENUINE_CLEAN_SCREENSHOTS_PUBLISHED=" + json.dumps(result), flush=True)

if __name__ == "__main__":
    main()
