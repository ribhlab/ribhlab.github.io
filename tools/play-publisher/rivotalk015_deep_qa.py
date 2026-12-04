#!/usr/bin/env python3
"""Non-publishing native UI regression checks for the exact signed RivoTalk alpha15 APK.

Real emulators only. No simulated Bluetooth/Wi-Fi peers, audio quality claims,
real AdMob fill claims, or changes to Google Play tracks.
"""
import argparse
import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

PACKAGE = "com.ribhlab.rivotalk"

def adb(*args, timeout=90):
    proc = subprocess.run(["adb", *args], capture_output=True, text=True, timeout=timeout)
    if proc.returncode:
        raise RuntimeError("adb command failed: " + " ".join(args) + "\n" + proc.stderr[-1200:])
    return proc.stdout

def capture(out, name):
    xml = ""
    for attempt in range(3):
        try:
            adb("shell", "uiautomator", "dump", "/sdcard/rivotalk-deep-qa.xml", timeout=50)
            xml = adb("exec-out", "cat", "/sdcard/rivotalk-deep-qa.xml", timeout=30)
            root = ET.fromstring(xml)
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2)
    (out / (name + ".xml")).write_text(xml, encoding="utf-8")
    shot = subprocess.run(["adb", "exec-out", "screencap", "-p"],
                          capture_output=True, check=True, timeout=30).stdout
    if not shot.startswith(b"\x89PNG\r\n\x1a\n"):
        raise AssertionError("Invalid PNG screenshot: " + name)
    (out / (name + ".png")).write_bytes(shot)
    nodes = list(root.iter("node"))
    texts = [n.attrib.get("text", "") or n.attrib.get("content-desc", "") for n in nodes]
    bounds = []
    for n in nodes:
        if n.attrib.get("clickable") == "true":
            rect = [int(x) for x in re.findall(r"\d+", n.attrib.get("bounds", ""))]
            if len(rect) == 4:
                bounds.append(rect)
    screen_w, screen_h = 1080, 1920
    invalid = [b for b in bounds if not (0 <= b[0] < b[2] <= screen_w and
                                         0 <= b[1] < b[3] <= screen_h)]
    if invalid:
        raise AssertionError(name + " has invalid clickable bounds: " + repr(invalid))
    print("RIVOTALK_DEEP_QA_SCREEN=" + json.dumps({
        "name": name, "nodes": len(nodes), "clickable": len(bounds),
        "labels": [x for x in texts if x][:35]}, ensure_ascii=False), flush=True)
    return root

def tap_label(root, label):
    parent = {child: p for p in root.iter() for child in p}
    matches = []
    for n in root.iter("node"):
        value = (n.attrib.get("text", "") + " " + n.attrib.get("content-desc", "")).lower()
        if label.lower() in value:
            matches.append(n)
    if not matches:
        raise AssertionError("Missing accessible control label: " + label)
    for match in matches:
        n = match
        while n is not None:
            if n.attrib.get("clickable") == "true":
                b = [int(x) for x in re.findall(r"\d+", n.attrib.get("bounds", ""))]
                if len(b) == 4 and b[2] > b[0] and b[3] > b[1]:
                    adb("shell", "input", "tap", str((b[0] + b[2]) // 2),
                        str((b[1] + b[3]) // 2))
                    return
            n = parent.get(n)
    raise AssertionError("No clickable parent for label: " + label)

def launch(out, name="home"):
    for attempt in range(3):
        adb("shell", "am", "force-stop", PACKAGE)
        adb("shell", "am", "start", "-W", "-n", PACKAGE + "/.MainActivity")
        time.sleep(3)
        root = capture(out, name)
        if any("RIVOTALK" in n.attrib.get("text", "") for n in root.iter("node")):
            return root
    raise AssertionError("Main radio screen failed to launch")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--apk", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    adb("wait-for-device")
    adb("shell", "wm", "size", "1080x1920")
    adb("shell", "wm", "density", "420")
    adb("install", "-r", str(args.apk), timeout=180)
    package_info = adb("shell", "dumpsys", "package", PACKAGE)
    if not re.search(r"\bversionCode=15\b", package_info):
        raise AssertionError("Wrong installed RivoTalk versionCode")
    for permission in ("android.permission.RECORD_AUDIO",
                       "android.permission.BLUETOOTH_SCAN",
                       "android.permission.BLUETOOTH_CONNECT",
                       "android.permission.POST_NOTIFICATIONS",
                       "android.permission.NEARBY_WIFI_DEVICES"):
        subprocess.run(["adb", "shell", "pm", "grant", PACKAGE, permission],
                       capture_output=True, timeout=20)
    adb("logcat", "-c")
    results = {}
    try:
        home = launch(args.output)
        results["home"] = "PASS"
        for label, slug in (("Radio settings", "radio-settings"),
                            ("Profile & connections", "profile-connections"),
                            ("Help and quick start", "help-top")):
            home = launch(args.output, "home-before-" + slug)
            tap_label(home, label)
            time.sleep(2)
            root = capture(args.output, slug)
            results[slug] = "CAPTURED"
            if slug == "help-top":
                if not any("1. Prepare both phones" in n.attrib.get("text", "")
                           for n in root.iter("node")):
                    raise AssertionError("Help screen lacks step 1")
                adb("shell", "input", "swipe", "530", "1610", "530", "580", "600")
                time.sleep(1)
                capture(args.output, "help-scrolled")
                results["help-scrolled"] = "CAPTURED"
        results["all-navigation"] = "PASS"
    finally:
        for buffer in ("main", "crash"):
            try:
                (args.output / ("logcat-" + buffer + ".txt")).write_text(
                    adb("logcat", "-b", buffer, "-d", "-v", "time", timeout=60),
                    encoding="utf-8", errors="replace")
            except Exception as exc:
                (args.output / ("logcat-" + buffer + "-error.txt")).write_text(str(exc))
        (args.output / "results.json").write_text(
            json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
    crash = (args.output / "logcat-crash.txt").read_text(errors="replace")
    if ("FATAL EXCEPTION" in crash and PACKAGE in crash):
        raise AssertionError("Android crash log includes RivoTalk fatal exception")
    print("RIVOTALK_ALPHA15_DEEP_NATIVE_UI_PASS=TRUE", flush=True)

if __name__ == "__main__":
    main()
