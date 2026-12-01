#!/usr/bin/env python3
"""Capture all core RivoCaption Studio 0.4.15 interfaces from a signed Android APK.
Every image must come from adb screencap; no fake app UI or image compositing.
Publish up to eight genuine UI views to phoneScreenshots via existing Play publisher.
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

from PIL import Image, ImageStat

import rivocaption_043_real_media as android
import rivocaption_043_publish_media as play

PACKAGE = "com.rivocaption.editor"
VERSION = "0.4.15"
CODE = 29

PHONE = [
    ("phone-01-home.png", "home.xml", "Your creative studio"),
    ("phone-02-settings.png", "settings.xml", "SPOKEN LANGUAGE"),
    ("phone-03-help.png", "help.xml", "RivoCaption"),
    ("phone-04-ai.png", "editor-ai.xml", "AI MODEL & LANGUAGE"),
    ("phone-05-translate.png", "editor-translate.xml", "Translate captions"),
    ("phone-06-captions.png", "editor-captions.xml", "Captions"),
    ("phone-07-styles.png", "editor-styles.xml", "Styles"),
    ("phone-08-export.png", "editor-export.xml", "Export"),
]
EXTRA = [
    ("extra-01-spoken-language.png", "spoken-language-menu.xml"),
    ("extra-02-interface-language.png", "interface-language-menu.xml"),
]
SIGNED_APK_SHA = os.environ.get("RIVOCAPTION_SIGNED_CODE29_APK_SHA256", "")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ui_dump(out: Path, label: str):
    return android.dump_ui(out, label)


def text_of(nodes) -> str:
    return " ".join((node.get("text", "") + " " + node.get("content-desc", "")) for node in nodes)


def ensure_ui(nodes, label: str):
    visible = text_of(nodes)
    if label not in visible:
        raise RuntimeError("Expected actual Android interface missing: " + label)
    if "isn't responding" in visible or "System UI isn't responding" in visible:
        raise RuntimeError("Emulator system dialog visible; refuse bad screenshot")
    if any(x in visible for x in ("Choose an account", "Open navigation drawer", "Select a file")):
        raise RuntimeError("System picker/dialog visible instead of RivoCaption")
    return True


def demo_video(out: Path):
    """Original, safe preview MEDIA, not a simulation of RivoCaption's UI."""
    target = out / "RivoCaptionDemo.mp4"
    font = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    if not Path(font).exists():
        raise RuntimeError("Required demo media font missing")
    video_filter = (
        "drawbox=x=64:y=170:w=592:h=900:color=0x2C5F92@0.72:t=fill,"
        "drawbox=x=95:y=640:w=530:h=4:color=0x4AF0D4:t=fill,"
        f"drawtext=fontfile={font}:text='YOUR STORY':"
        "fontcolor=0xF9EDFF:fontsize=56:x=(w-text_w)/2:y=460,"
        f"drawtext=fontfile={font}:text='IN EVERY LANGUAGE':"
        "fontcolor=0xB5FFEF:fontsize=28:x=(w-text_w)/2:y=705"
    )
    subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "color=c=0x12253F:s=720x1280:r=24:d=12",
        "-vf", video_filter, "-c:v", "libx264",
        "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(target)
    ], timeout=120, check=True)
    if target.stat().st_size < 30_000:
        raise RuntimeError("Original sample video missing")
    android.adb("shell", "mkdir", "-p", "/sdcard/Movies")
    android.adb("push", str(target), "/sdcard/Movies/RivoCaptionDemo.mp4")
    android.adb("shell", "am", "broadcast",
                "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
                "-d", "file:///sdcard/Movies/RivoCaptionDemo.mp4")


def actual_screen(out: Path, file: str, label: str, expect: str):
    nodes = ui_dump(out, label)
    ensure_ui(nodes, expect)
    android.screenshot(out, file)
    return nodes


def push_open(out: Path, nodes, target: str, text_label: str, file: str, label: str):
    if not android.tap(nodes, target):
        raise RuntimeError("Genuine UI action is inaccessible: " + target)
    time.sleep(2)
    return actual_screen(out, file, label, text_label)


def close_back():
    android.adb("shell", "input", "keyevent", "KEYCODE_BACK")
    time.sleep(2)


def capture(apk: Path, out: Path):
    if not apk.exists():
        raise RuntimeError("Original-key signed APK unavailable")
    if not re.fullmatch(r"[0-9a-f]{64}", SIGNED_APK_SHA) or digest(apk) != SIGNED_APK_SHA:
        raise RuntimeError("APK SHA256 differs from original-key signed code29 release")
    out.mkdir(parents=True, exist_ok=True)
    android.adb("shell", "wm", "size", "1080x1920")
    android.adb("shell", "wm", "density", "360")
    android.adb("shell", "settings", "put", "system", "font_scale", "1.0")
    android.adb("install", "-r", str(apk), timeout=200)
    android.adb("shell", "svc", "wifi", "disable")
    android.adb("shell", "svc", "data", "disable")
    android.adb("shell", "am", "force-stop", PACKAGE)
    android.adb("shell", "am", "start", "-W", "-n",
                PACKAGE + "/com.rivocaption.editor.MainActivity")
    time.sleep(12)

    home_nodes = None
    for attempt in range(4):
        nodes = ui_dump(out, "home")
        if "Your creative studio" in text_of(nodes):
            home_nodes = nodes
            break
        if "isn't responding" in text_of(nodes) or "not responding" in text_of(nodes):
            android.tap(nodes, "Wait")
        android.adb("shell", "am", "force-stop", PACKAGE)
        android.adb("shell", "am", "start", "-W", "-n",
                    PACKAGE + "/com.rivocaption.editor.MainActivity")
        time.sleep(10)
    if home_nodes is None:
        raise RuntimeError("Cannot recover genuine RivoCaption code29 home from emulator launcher")
    android.screenshot(out, "phone-01-home.png")
    if not android.tap(home_nodes, "Studio settings"):
        raise RuntimeError("Settings button not reachable")
    time.sleep(2)
    settings_nodes = actual_screen(out, "phone-02-settings.png", "settings", "SPOKEN LANGUAGE")

    if android.tap(settings_nodes, "Language:", partial=True):
        time.sleep(2)
        actual_screen(out, "extra-01-spoken-language.png",
                      "spoken-language-menu", "English")
        close_back()
        settings_nodes = ui_dump(out, "after-spoken-language")
    if not android.tap(settings_nodes, "Done"):
        raise RuntimeError("Cannot close real Studio settings")
    time.sleep(2)

    home_nodes = ui_dump(out, "home-after-settings")
    if not android.tap(home_nodes, "Help: guide to all settings"):
        raise RuntimeError("Help button not reachable")
    time.sleep(2)
    help_nodes = actual_screen(out, "phone-03-help.png", "help", "RivoCaption")
    if not android.tap(help_nodes, "Close"):
        raise RuntimeError("Cannot close actual RivoCaption Help")
    time.sleep(2)

    home_nodes = ui_dump(out, "before-interface-language")
    if android.tap(home_nodes, "EN"):
        time.sleep(2)
        actual_screen(out, "extra-02-interface-language.png",
                      "interface-language-menu", "English")
        close_back()

    demo_video(out)
    android.open_video_in_picker(out)
    time.sleep(7)
    ai_nodes = ui_dump(out, "editor-ai")
    if any(n.get("text") == "Got it" for n in ai_nodes):
        android.tap(ai_nodes, "Got it")
        ai_nodes = ui_dump(out, "editor-ai")
    ensure_ui(ai_nodes, "AI MODEL & LANGUAGE")
    # Play the REAL sample video in the installed app and pause at a real frame.
    if not android.tap(ai_nodes, "Play"):
        raise RuntimeError("Actual signed code29 video Play control unavailable")
    time.sleep(2)
    playing_nodes = ui_dump(out, "editor-playing")
    if not android.tap(playing_nodes, "Pause"):
        raise RuntimeError("Cannot pause actual video at a nonblank frame")
    time.sleep(1)
    android.screenshot(out, "phone-04-ai.png")

    if not android.tap(ai_nodes, "Show ▼"):
        raise RuntimeError("Cannot expand Translate captions controls")
    time.sleep(2)
    translation_nodes = actual_screen(out, "phone-05-translate.png",
                                      "editor-translate", "Translate captions")
    if not android.tap(translation_nodes, "Styles"):
        raise RuntimeError("Styles tab unavailable")
    time.sleep(2)
    style_nodes = actual_screen(out, "phone-07-styles.png",
                                "editor-styles", "Styles")
    if not android.tap(style_nodes, "Captions"):
        raise RuntimeError("Captions tab unavailable")
    time.sleep(2)
    captions_nodes = actual_screen(out, "phone-06-captions.png",
                                   "editor-captions", "Captions")
    if not android.tap(captions_nodes, "Export"):
        raise RuntimeError("Export tab unavailable")
    time.sleep(2)
    actual_screen(out, "phone-08-export.png", "editor-export", "Export")

    info = android.adb("shell", "dumpsys", "package", PACKAGE)
    if not re.search(rf"\bversionCode={CODE}\b", info) or not re.search(rf"\bversionName={re.escape(VERSION)}\b", info):
        raise RuntimeError("Installed actual RivoCaption package/version changed")

    hashes = {name: android.verify_image(out / name) for name, _, _ in PHONE}
    for name, _ in EXTRA:
        if (out / name).is_file():
            hashes[name] = android.verify_image(out / name)
    # Catch a black decoder/surface capture before any Play edit is attempted.
    with Image.open(out / "phone-04-ai.png") as im:
        swatch=im.convert("RGB").crop((450, 410, 630, 620)).resize((60, 60))
        values=list(swatch.getdata())
        black=sum(max(rgb)<12 for rgb in values)/len(values)
        if black>0.75:
            raise RuntimeError("RivoCaption code29 video is black in Android screencap")

    identity = {
        "package": PACKAGE, "versionName": VERSION, "versionCode": CODE,
        "apkSHA256": digest(apk), "resolution": "1080x1920", "density": 360,
        "sha256": hashes, "captureMethod": "adb exec-out screencap -p",
        "storeScreenshots": [name for name, _, _ in PHONE],
        "archivedExtraScreens": [name for name, _ in EXTRA if (out / name).exists()]
    }
    (out / "identity.json").write_text(json.dumps(identity, indent=2), encoding="utf-8")
    verify(out)


def verify(out: Path):
    info = json.loads((out / "identity.json").read_text(encoding="utf-8"))
    if not re.fullmatch(r"[0-9a-f]{64}", SIGNED_APK_SHA):
        raise RuntimeError("Missing original-key APK SHA256 verifier")
    if (info.get("package") != PACKAGE or info.get("versionName") != VERSION or
        info.get("versionCode") != CODE or info.get("apkSHA256") != SIGNED_APK_SHA or
        info.get("resolution") != "1080x1920" or info.get("density") != 360):
        raise RuntimeError("Wrong screenshot package, APK hash, or viewport")
    all_files = PHONE + [(x, y, None) for x, y in EXTRA if (out / x).exists()]
    hashes = []
    for image, xml, expected in all_files:
        if not (out / image).is_file() or not (out / xml).is_file():
            raise RuntimeError("Screenshot or genuine Android hierarchy missing: " + image)
        with Image.open(out / image) as im:
            if im.size != (1080, 1920) or im.format != "PNG":
                raise RuntimeError("Invalid Google Play screenshot dimensions")
            if (out / image).stat().st_size > 8_000_000:
                raise RuntimeError("Screenshot too large for Play")
            if max(ImageStat.Stat(im.convert("RGB").resize((120, 180))).stddev) < 10:
                raise RuntimeError("Blank or uniform screen: " + image)
        xml_root = ET.parse(out / xml).getroot()
        nodes = [n.attrib for n in xml_root.iter("node")]
        if expected is not None:
            ensure_ui(nodes, expected)
        proof = android.verify_image(out / image)
        if info.get("sha256", {}).get(image) != proof:
            raise RuntimeError("PNG checksum does not match Android capture identity")
        hashes.append(proof)
    if len(set(hashes)) != len(hashes):
        raise RuntimeError("Duplicate app screenshots, aborting Play update")
    if [name for name, _, _ in PHONE] != info.get("storeScreenshots"):
        raise RuntimeError("Store order differs from verified captures")
    print("EIGHT_GENUINE_CODE29_INTERFACES_VALIDATED=" + json.dumps(
        {"count": len(PHONE), "extras": len(all_files) - len(PHONE),
         "package": PACKAGE, "versionCode": CODE,
         "files": info["storeScreenshots"]}), flush=True)
    return [name for name, _, _ in PHONE]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--apk", type=Path)
    p.add_argument("--apply", action="store_true")
    p.add_argument("--confirm", default="")
    args = p.parse_args()
    if args.apk:
        if args.apply:
            raise RuntimeError("Capture and Google Play edits must be separate")
        capture(args.apk, args.source)
        return
    names = verify(args.source)
    if args.apply:
        if args.confirm != "PUBLISH_EIGHT_REAL_RIVOCAPTION_CODE29_INTERFACES":
            raise RuntimeError("Missing owner-approved publish intent")
        play.VERSION_CODE = CODE
        result = play.replace_images(args.source, {"phoneScreenshots": names})
        if result.get("totalImages") != 8 * len(result.get("locales", [])):
            raise RuntimeError("Google Play media count mismatches expected screens")
        print("EIGHT_GENUINE_PLAY_SCREENSHOTS_COMMITTED=" + json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
