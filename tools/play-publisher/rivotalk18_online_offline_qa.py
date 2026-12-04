#!/usr/bin/env python3
"""RivoTalk signed alpha18 emulator QA for mandatory-online-update safety.

Uses an actual Android emulator. It does NOT fabricate Play availability:
the real Google Play immediate-update purchase/eligibility path must be
verified with a Play-installed version once v19 becomes available.
"""
import argparse
import json
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

PKG = "com.ribhlab.rivotalk"
ACTIVITY = PKG + "/.MainActivity"

def adb(*args, timeout=75, check=True):
    p = subprocess.run(["adb", *args], capture_output=True,
                       text=True, timeout=timeout)
    if check and p.returncode:
        raise RuntimeError("ADB " + " ".join(args) + ": " + p.stderr[-500:])
    return p.stdout

def screen(out, name):
    shot = subprocess.run(["adb", "exec-out", "screencap", "-p"],
                          capture_output=True, check=True, timeout=35).stdout
    if not shot.startswith(b"\x89PNG\r\n\x1a\n"):
        raise AssertionError("Screenshot PNG invalid: " + name)
    (out / (name + ".png")).write_bytes(shot)
    xml = ""
    for attempt in range(3):
        try:
            adb("shell", "uiautomator", "dump", "/sdcard/rivotalk18-qa.xml")
            xml = adb("exec-out", "cat", "/sdcard/rivotalk18-qa.xml")
            root = ET.fromstring(xml)
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2)
    (out / (name + ".xml")).write_text(xml, encoding="utf-8")
    labels = [
        n.attrib.get("text", "") + " " + n.attrib.get("content-desc", "")
        for n in root.iter("node")
    ]
    label_text = " ".join(labels)
    if "RIVOTALK" not in label_text.upper():
        raise AssertionError(
            "Main radio UI not visible in " + name + ": " + repr(label_text[:550])
        )
    if "Update required" in label_text or "Mise à jour obligatoire" in label_text:
        raise AssertionError("False positive mandatory update gate: " + name)
    print("RIVOTALK_ALPHA18_EMULATOR_SCREEN=" +
          json.dumps({"name": name, "nodes": len(list(root.iter("node"))),
                      "labels": [l.strip() for l in labels if l.strip()][:30]},
                     ensure_ascii=False), flush=True)

def launch(out, label):
    last_error = None
    for i in range(3):
        try:
            adb("shell", "am", "force-stop", PKG)
            adb("shell", "am", "start", "-W", "-n", ACTIVITY)
            time.sleep(4)
            screen(out, label)
            return
        except Exception as exc:
            last_error = exc
            if i < 2:
                adb("shell", "input", "keyevent", "4", check=False)
                time.sleep(3)
    raise AssertionError("RivoTalk failed to start on " + label) from last_error

def set_airplane(enabled):
    mode = "enable" if enabled else "disable"
    # cmd connectivity controls actual Android network state on modern releases.
    response = subprocess.run(
        ["adb", "shell", "cmd", "connectivity", "airplane-mode", mode],
        capture_output=True, text=True, timeout=30)
    if response.returncode:
        adb("shell", "settings", "put", "global", "airplane_mode_on",
            "1" if enabled else "0")
        adb("shell", "am", "broadcast", "-a",
            "android.intent.action.AIRPLANE_MODE",
            "--ez", "state", "true" if enabled else "false", check=False)
    adb("shell", "svc", "wifi", "disable" if enabled else "enable", check=False)
    adb("shell", "svc", "data", "disable" if enabled else "enable", check=False)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    adb("wait-for-device")
    adb("shell", "wm", "size", "1080x1920")
    adb("shell", "wm", "density", "420")
    adb("install", "-r", str(args.apk), timeout=190)
    version = adb("shell", "dumpsys", "package", PKG)
    assert re.search(r"\bversionCode=18\b", version), "Signed version 18 not installed"
    for permission in (
        "android.permission.RECORD_AUDIO",
        "android.permission.BLUETOOTH_SCAN",
        "android.permission.BLUETOOTH_CONNECT",
        "android.permission.POST_NOTIFICATIONS",
        "android.permission.NEARBY_WIFI_DEVICES",
    ):
        adb("shell", "pm", "grant", PKG, permission, check=False)
    adb("logcat", "-c")
    results = {"installed_version": 18, "real_play_update_offer": "NOT_TESTABLE_WITHOUT_PLAY_ELIGIBLE_NEWER_VERSION"}
    try:
        set_airplane(False)
        time.sleep(6)
        launch(args.output, "online-home")
        results["online_radio_launch"] = "PASS"
        set_airplane(True)
        assert adb("shell", "settings", "get", "global", "airplane_mode_on").strip() == "1"
        time.sleep(6)
        launch(args.output, "offline-home")
        time.sleep(4)
        logs = adb("logcat", "-d", "-v", "brief", "-s", "RivoTalkUpdate:I", "AndroidRuntime:E")
        (args.output / "rivotalk-update-logcat.txt").write_text(logs, encoding="utf-8")
        if "OFFLINE_RADIO_ALLOWED" not in logs:
            raise AssertionError(
                "Offline state was not confirmed by RivoTalkUpdate logs; "
                "verify emulated network actually went offline"
            )
        results["offline_radio_launch"] = "PASS"
        results["offline_update_bypass"] = "PASS"
        set_airplane(False)
        time.sleep(8)
        launch(args.output, "online-restored-home")
        results["return_online_radio_launch"] = "PASS"
    finally:
        set_airplane(False)
        for buf in ("main", "crash"):
            try:
                (args.output / ("logcat-" + buf + ".txt")).write_text(
                    adb("logcat", "-b", buf, "-d", "-v", "brief"),
                    encoding="utf-8", errors="replace")
            except Exception as exc:
                (args.output / ("logcat-" + buf + "-error.txt")).write_text(str(exc))
        (args.output / "results.json").write_text(
            json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    crash = (args.output / "logcat-crash.txt").read_text(encoding="utf-8", errors="replace")
    if "FATAL EXCEPTION" in crash and PKG in crash:
        raise AssertionError("RivoTalk crashed while toggling connectivity")
    print("RIVOTALK_ALPHA18_ONLINE_OFFLINE_RESTORED_NO_CRASH_PASS", flush=True)

if __name__ == "__main__":
    main()
