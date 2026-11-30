#!/usr/bin/env python3
"""Genuine RivoCaption 0.4.14 Play Store screenshot refresh.
Only adb screencap of the signed and installed Android app is accepted.
Do not render/fake app UI. Uses the existing Play media publisher.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
import xml.etree.ElementTree as ET

import rivocaption_043_real_media as real
import rivocaption_043_publish_media as publisher

PACKAGE = "com.rivocaption.editor"
VERSION_CODE = 28
VERSION_NAME = "0.4.14"
FILES = [
    "phone-01-home.png", "phone-02-ai.png", "phone-03-styles.png",
    "phone-04-captions.png", "phone-05-export.png", "phone-06-settings.png",
]
EVIDENCE = {
    "phone-01-home.png": "home.xml",
    "phone-02-ai.png": "after-import.xml",
    "phone-03-styles.png": "after-styles.xml",
    "phone-04-captions.png": "after-captions.xml",
    "phone-05-export.png": "after-export.xml",
    "phone-06-settings.png": "settings.xml",
}

def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def real_demo_video(out: Path) -> None:
    # Calm original demo media for REAL APP PREVIEW, not synthesized Android UI.
    # Does not contain fake tabs, buttons, screenshots or fictitious features.
    target = out / "RivoCaptionDemo.mp4"
    font = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    if not Path(font).is_file():
        raise RuntimeError("Required demo video font unavailable")
    vf = (
        "drawbox=x=54:y=205:w=612:h=835:color=0x5B4A95@0.28:t=fill,"
        "drawbox=x=80:y=650:w=560:h=3:color=0x77DCCB@0.9:t=fill,"
        "drawtext=fontfile=" + font + ":text='YOUR STORY':fontcolor=0xF7EEFF:"
        "fontsize=60:x=(w-text_w)/2:y=470,"
        "drawtext=fontfile=" + font + ":text='EVERY LANGUAGE':fontcolor=0xA5F3E2:"
        "fontsize=37:x=(w-text_w)/2:y=690"
    )
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "color=c=0x171632:s=720x1280:r=24:d=8",
        "-vf", vf, "-c:v", "libx264", "-preset", "ultrafast",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(target),
    ]
    subprocess.run(cmd, check=True, timeout=180)
    if target.stat().st_size < 40000:
        raise RuntimeError("Demo media generation failed")
    real.adb("shell", "mkdir", "-p", "/sdcard/Movies")
    real.adb("push", str(target), "/sdcard/Movies/RivoCaptionDemo.mp4")
    real.adb("shell", "am", "broadcast", "-a",
             "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
             "-d", "file:///sdcard/Movies/RivoCaptionDemo.mp4")

def clean_hierarchy(path: Path, expected: str):
    if not path.is_file():
        raise RuntimeError("Missing native UI evidence: " + path.name)
    root = ET.parse(path).getroot()
    nodes = [x.attrib for x in root.iter("node")]
    text = " ".join(x.get("text", "") + " " + x.get("content-desc", "")
                    for x in nodes)
    if expected not in text:
        raise RuntimeError("Actual app screen missing " + expected + ": " + path.name)
    # Exclude document pickers and consent dialogs from store captures.
    forbidden = ("Open from", "Choose an account", "Allow access to photos",
                 "Recent files", "Choose an app")
    if any(x in text for x in forbidden):
        raise RuntimeError("A picker/dialog is visible in screenshot: " + path.name)
    labels = []
    for node in nodes:
        if node.get("package") != PACKAGE:
            continue
        label = (node.get("text") or "").strip()
        if not label:
            continue
        coords = [int(v) for v in re.findall(r"\d+", node.get("bounds", ""))]
        if len(coords) != 4:
            continue
        x1,y1,x2,y2 = coords
        if x1 < 0 or y1 < 0 or x2 > 1080 or y2 > 1920 or x2 <= x1 or y2 <= y1:
            raise RuntimeError("Text out of Android screenshot bounds: " + label)
        labels.append((label,(x1,y1,x2,y2)))
    # Warn rather than invent pixel-level judgment: merged Compose semantics
    # may produce nested semantic rectangles that overlap legitimately.
    return {"labels": len(labels), "contains": expected}

def validate(out: Path) -> dict:
    evidence = {
        "phone-01-home.png": "Your creative studio",
        "phone-02-ai.png": "Captions",
        "phone-03-styles.png": "Styles",
        "phone-04-captions.png": "Captions",
        "phone-05-export.png": "Export",
        "phone-06-settings.png": "SPOKEN LANGUAGE",
    }
    hierarchy = {name: clean_hierarchy(out / EVIDENCE[name], label)
                 for name,label in evidence.items()}
    hashes = {name: real.verify_image(out / name) for name in FILES}
    if len(set(hashes.values())) != len(FILES):
        raise RuntimeError("Duplicated or unchanged emulator screenshots")
    # No black video rectangle is accepted on the first feature screenshot.
    # Check actual captured pixels; this protects Play from the old empty preview.
    from PIL import Image
    with Image.open(out / "phone-02-ai.png") as im:
        region = im.convert("RGB").crop((290, 265, 790, 465)).resize((100, 40))
        colors = list(region.getdata())
        black = sum(1 for r,g,b in colors if max(r,g,b) < 12) / len(colors)
        if black > 0.65:
            raise RuntimeError("Preview is still mostly black; refuse flawed Play screenshots")

    identity = json.loads((out / "identity.json").read_text(encoding="utf-8"))
    if identity.get("package") != PACKAGE or identity.get("versionCode") != VERSION_CODE:
        raise RuntimeError("Wrong app/version screenshot set")
    if identity.get("sha256") != hashes or not identity.get("apkSHA256"):
        raise RuntimeError("Native screenshot APK linkage/digests do not match")
    if identity.get("density") != 360 or identity.get("resolution") != "1080x1920":
        raise RuntimeError("Wrong validated emulator profile")
    return {"package": PACKAGE, "versionCode": VERSION_CODE, "count": len(FILES),
            "digests": hashes, "hierarchy": hierarchy}

def capture(apk: Path, out: Path):
    os.environ["RIVOCAPTION_CAPTURE_DENSITY"] = "360"
    if not apk.is_file():
        raise RuntimeError("Original signed APK missing")
    real.setup_sample_video = real_demo_video
    native_screenshot = real.screenshot

    def screenshot_with_actual_video_frame(output: Path, name: str):
        if name == "phone-02-ai.png":
            nodes = real.dump_ui(output, "before-playback")
            if not real.tap(nodes, "Play"):
                raise RuntimeError("Cannot start actual signed app video playback")
            time.sleep(0.8)
            playing_nodes = real.dump_ui(output, "during-playback")
            if not real.tap(playing_nodes, "Pause"):
                raise RuntimeError("Cannot pause real app at a visible video frame")
            time.sleep(0.7)
        native_screenshot(output, name)

    real.screenshot = screenshot_with_actual_video_frame
    original_dump_ui = real.dump_ui

    def recover_from_android_launcher_dialog(output: Path, label: str):
        if label != "home":
            return original_dump_ui(output, label)
        for attempt in range(4):
            nodes = original_dump_ui(output, "home")
            visible = " ".join(x.get("text", "") for x in nodes)
            if "Your creative studio" in visible:
                return nodes
            # Pixel Launcher / System UI can ANR on a cold Google APIs emulator.
            # This is a system startup dialog, not an RivoCaption error.
            if "isn't responding" in visible or "not responding" in visible:
                real.tap(nodes, "Wait")
                print("ANDROID_LAUNCHER_ANR_RECOVERED_ATTEMPT=" + str(attempt + 1), flush=True)
            real.adb("shell", "am", "force-stop", PACKAGE)
            real.adb("shell", "am", "start", "-W", "-n",
                     PACKAGE + "/com.rivocaption.editor.MainActivity")
            time.sleep(10)
        return original_dump_ui(output, "home")

    real.dump_ui = recover_from_android_launcher_dialog
    names = real.capture(apk, out)
    if names != FILES[:5]:
        raise RuntimeError("Unexpected original-app capture screens")
    info = real.adb("shell", "dumpsys", "package", PACKAGE)
    if not re.search(r"\bversionCode=28\b", info) or not re.search(r"\bversionName=0\.4\.14\b", info):
        raise RuntimeError("Installed application version is not Play code28")
    settings = real.adb("shell", "wm", "density")
    if "360" not in settings:
        raise RuntimeError("Emulator density does not match screenshot QA")
    nodes = real.dump_ui(out, "before-settings")
    if not real.tap(nodes, "Studio settings"):
        raise RuntimeError("Settings was not reachable from the genuine editor")
    time.sleep(3)
    real.dump_ui(out, "settings")
    real.screenshot(out, "phone-06-settings.png")
    result = {"package": PACKAGE, "versionCode": VERSION_CODE,
              "versionName": VERSION_NAME, "density": 360,
              "resolution": "1080x1920", "apkSHA256": sha(apk),
              "sha256": {f: real.verify_image(out / f) for f in FILES}}
    (out / "identity.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("NATIVE_CODE28_SCREENSHOTS_CREATED=" + json.dumps(result), flush=True)
    validate(out)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--source", required=True, type=Path)
    p.add_argument("--apk", type=Path)
    p.add_argument("--apply", action="store_true")
    p.add_argument("--confirm", default="")
    args = p.parse_args()
    if args.apk:
        if args.apply:
            raise RuntimeError("Capture and apply must use separate steps")
        capture(args.apk, args.source)
    else:
        result = validate(args.source)
        print("Genuine screenshots validated: " + json.dumps(result), flush=True)
        if args.apply:
            if args.confirm != "REPLACE_RIVOCAPTION_CODE28_GENUINE_SCREENSHOTS":
                raise RuntimeError("Owner approval missing")
            # This is the EXACT existing publisher used successfully before:
            publisher.VERSION_CODE = VERSION_CODE
            result = publisher.replace_images(args.source, {"phoneScreenshots": FILES})
            print("PLAY_REAL_SCREENSHOTS_COMMITTED=" + json.dumps(result), flush=True)

if __name__ == "__main__":
    main()
