#!/usr/bin/env python3
"""Use the original RivoCaption native capture and Play image publisher for code28.
Replace phone screenshots only, preserving all other listing fields and images.
"""
from pathlib import Path
import argparse
import hashlib
import json
import re
import time

import rivocaption_043_real_media as capture
import rivocaption_043_publish_media as media

PACKAGE = "com.rivocaption.editor"
CODE = 28
FILES = [
    "phone-01-home.png", "phone-02-ai.png", "phone-03-styles.png",
    "phone-04-captions.png", "phone-05-export.png", "phone-06-settings.png",
]

def verify(out):
    for name in ("home.xml", "after-import.xml", "settings.xml", "identity.json"):
        if not (out / name).is_file():
            raise RuntimeError("Missing native evidence: " + name)
    identity = json.loads((out / "identity.json").read_text())
    if identity.get("package") != PACKAGE or identity.get("versionCode") != CODE:
        raise RuntimeError("Wrong installed application/version")
    settings = (out / "settings.xml").read_text(encoding="utf-8")
    if not all(x in settings for x in ("Studio settings", "SPOKEN LANGUAGE", "English")):
        raise RuntimeError("New settings UI not visible")
    if "Your creative studio" not in (out/"home.xml").read_text(encoding="utf-8"):
        raise RuntimeError("Not actual RivoCaption home")
    digests = [capture.verify_image(out / f) for f in FILES]
    if len(set(digests)) != len(FILES):
        raise RuntimeError("Duplicate screenshots")
    if identity.get("sha256") != dict(zip(FILES, digests)):
        raise RuntimeError("Native screenshot checksums differ from capture evidence")
    return {"phoneScreenshots": FILES}

def take(apk, out):
    capture.capture(apk, out)
    package_info = capture.adb("shell", "dumpsys", "package", PACKAGE)
    if not re.search(r"\bversionCode=28\b", package_info) or not re.search(r"\bversionName=0\.4\.14\b", package_info):
        raise RuntimeError("Emulator installed wrong version")
    nodes = capture.dump_ui(out, "before-settings")
    if not capture.tap(nodes, "Studio settings"):
        raise RuntimeError("Actual settings button unavailable")
    time.sleep(3)
    capture.dump_ui(out, "settings")
    capture.screenshot(out, FILES[-1])
    result = {"package": PACKAGE, "versionCode": CODE, "versionName": "0.4.14",
              "apkSHA256": hashlib.sha256(apk.read_bytes()).hexdigest(),
              "sha256": {f: capture.verify_image(out / f) for f in FILES}}
    (out / "identity.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("RIVOCAPTION_054_NATIVE_MEDIA=" + json.dumps(result), flush=True)
    verify(out)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--apk", type=Path)
    p.add_argument("--apply", action="store_true")
    p.add_argument("--confirm", default="")
    a = p.parse_args()
    if a.apk:
        if a.apply:
            raise RuntimeError("Capture and upload must be separate validation steps")
        take(a.apk, a.source)
        return
    groups = verify(a.source)
    if a.apply:
        if a.confirm != "REPLACE_RIVOCAPTION_054_NATIVE_PHONE_SCREENSHOTS":
            raise RuntimeError("Explicit approval required")
        media.VERSION_CODE = CODE
        result = media.replace_images(a.source, groups)
        print("RIVOCAPTION_CODE28_PHONE_SCREENSHOTS_COMMITTED=" + json.dumps(result), flush=True)
    else:
        print("RIVOCAPTION_CODE28_NATIVE_SCREENSHOTS_VALIDATED=" + str(len(FILES)))

if __name__ == "__main__":
    main()
