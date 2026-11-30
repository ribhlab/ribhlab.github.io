#!/usr/bin/env python3
"""Capture native RivoTalk alpha12 Android screenshots; replace ONLY en-US phone screens.
Never fabricate a connected peer, Bluetooth signal, Wi-Fi fallover or test call.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageStat

PKG = "com.ribhlab.rivotalk"
CODE = 12
VERSION = "0.1.0-alpha12"
NAMES = [
    "phone-01-offline-radio.png",
    "phone-02-settings.png",
    "phone-03-advanced-settings.png",
    "phone-04-privacy.png",
    "phone-05-diagnostics.png",
]

def adb(*args, binary=False, timeout=90):
    result = subprocess.run(["adb", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if result.returncode:
        raise RuntimeError("ADB failed: " + " ".join(args) + "\n" + result.stderr.decode("utf-8", "replace")[-1400:])
    return result.stdout if binary else result.stdout.decode("utf-8", "replace")

def dump(out: Path, name: str):
    adb("shell", "uiautomator", "dump", "/sdcard/rivotalk-screenshot.xml", timeout=65)
    xml = adb("exec-out", "cat", "/sdcard/rivotalk-screenshot.xml")
    (out / (name + ".xml")).write_text(xml, encoding="utf-8")
    root = ET.fromstring(xml)
    nodes = [n.attrib for n in root.iter("node")]
    visible = [x.get("text") or x.get("content-desc") for x in nodes if x.get("text") or x.get("content-desc")]
    print("RIVOTALK_VISIBLE_" + name.upper().replace("-", "_") + "=" + json.dumps(visible, ensure_ascii=False)[:5500], flush=True)
    return nodes

def center(node):
    b = re.findall(r"\d+", node.get("bounds", ""))
    if len(b) != 4:
        return None
    a, y, c, d = map(int, b)
    return ((a + c) // 2, (y + d) // 2) if c > a and d > y else None

def click(out: Path, label: str, parts: tuple[str,...], swipes=0):
    for page in range(swipes+1):
        nodes = dump(out, label + "-search-" + str(page))
        for exact in (True, False):
            for node in nodes:
                title = (node.get("text") or node.get("content-desc") or "").strip().casefold()
                if title and (any(title == a.casefold() for a in parts) if exact else any(a.casefold() in title for a in parts)):
                    point = center(node)
                    if point:
                        adb("shell", "input", "tap", str(point[0]), str(point[1]))
                        time.sleep(1.8)
                        return True
        if page < swipes:
            adb("shell", "input", "swipe", "520", "1460", "520", "470", "520")
            time.sleep(1)
    return False

def verify_png(p: Path):
    with Image.open(p) as im:
        im.load()
        if im.size != (1080,1920) or im.format != "PNG":
            raise RuntimeError("Wrong screenshot dimensions or format: " + str(p))
        rgb = im.convert("RGB")
        stat = ImageStat.Stat(rgb.resize((90,160)))
        if min(stat.stddev) < 7 or sum(stat.stddev) < 35:
            raise RuntimeError("Possible blank or uniform app screenshot: " + str(p))
    if not (30000 <= p.stat().st_size <= 8000000):
        raise RuntimeError("Invalid native image byte size: " + str(p))
    return hashlib.sha256(p.read_bytes()).hexdigest()

def shot(out: Path, filename: str, state: str):
    visible = dump(out, state)
    # Ensure current window is RivoTalk, not Android permissions, a crash, or a launcher.
    focus = adb("shell", "dumpsys", "window", "windows")
    if PKG not in focus and PKG not in adb("shell", "dumpsys", "activity", "activities"):
        raise RuntimeError("Not the RivoTalk foreground activity")
    if not any("RivoTalk".casefold() in (n.get("text", "") + n.get("content-desc", "")).casefold() for n in visible):
        # Some modal sheets obscure the app header; log window evidence instead.
        print("RIVOTALK_MODAL_STATE=" + state, flush=True)
    dest=out/filename
    dest.write_bytes(adb("exec-out", "screencap", "-p", binary=True))
    digest=verify_png(dest)
    print("RIVOTALK_NATIVE_SCREEN=" + json.dumps({"name": filename, "sha256": digest, "bytes": dest.stat().st_size}), flush=True)
    return digest

def start(apk: Path, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    adb("wait-for-device")
    adb("shell", "wm", "size", "1080x1920")
    adb("shell", "wm", "density", "420")
    adb("install", "-r", str(apk), timeout=150)
    details=adb("shell", "dumpsys", "package", PKG)
    if not re.search(r"\bversionCode=12\b", details) or "0.1.0-alpha12" not in details:
        raise RuntimeError("Expected signed alpha12 (code12) not installed")
    for perm in ("android.permission.RECORD_AUDIO", "android.permission.BLUETOOTH_CONNECT",
                 "android.permission.BLUETOOTH_SCAN", "android.permission.POST_NOTIFICATIONS",
                 "android.permission.NEARBY_WIFI_DEVICES"):
        subprocess.run(["adb", "shell", "pm", "grant", PKG, perm], capture_output=True, timeout=15)
    adb("shell", "am", "force-stop", PKG)
    adb("shell", "am", "start", "-W", "-n", PKG+"/.MainActivity")
    time.sleep(10)
    first=dump(out,"launch")
    if not any("RivoTalk".lower() in (n.get("text","")+n.get("content-desc","")).lower() for n in first):
        raise RuntimeError("Launch does not display RivoTalk (potential OS permission popup)")
    shot(out,NAMES[0],"home")
    if not click(out,"open-settings",("Settings","Radio settings","Configure")):
        raise RuntimeError("Cannot open actual RivoTalk settings")
    settings=dump(out,"settings-before-capture")
    if not any("name" in (n.get("text","")+n.get("content-desc","")).lower() for n in settings):
        raise RuntimeError("Settings screen lacks editable name; refusing substitute capture")
    shot(out,NAMES[1],"settings")
    # Show a genuinely different lower settings viewport instead of tapping
    # an inert section heading (which creates an identical screenshot).
    adb("shell", "input", "swipe", "520", "1450", "520", "460", "550")
    time.sleep(2)
    advanced=dump(out,"advanced-settings-evidence")
    if not all(any(label in (n.get("text","")+n.get("content-desc","")).lower()
                   for n in advanced) for label in ("privacy", "diagnostics")):
        raise RuntimeError("Cannot verify lower settings viewport with Privacy and Diagnostics")
    shot(out,NAMES[2],"advanced-settings")
    if not click(out,"privacy-find",("Privacy",),swipes=5):
        raise RuntimeError("Privacy control not found")
    private=dump(out,"privacy-dialog")
    if not any("privacy" in (n.get("text","")+n.get("content-desc","")).lower() for n in private):
        raise RuntimeError("Privacy dialog not actually visible")
    shot(out,NAMES[3],"privacy")
    adb("shell","input","keyevent","4")
    time.sleep(1)
    if not click(out,"diagnostics-find",("Diagnostics","Statistics"),swipes=5):
        raise RuntimeError("Diagnostics control not found")
    diagnostics=dump(out,"diagnostics-modal")
    if not any("sent" in (n.get("text","")+n.get("content-desc","")).lower() for n in diagnostics):
        raise RuntimeError("Real diagnostics data not shown")
    shot(out,NAMES[4],"diagnostics")
    digests={n:verify_png(out/n) for n in NAMES}
    if len(set(digests.values())) != len(NAMES):
        raise RuntimeError("Duplicate real screenshots")
    evidence={"package":PKG,"versionCode":CODE,"versionName":VERSION,
              "apkSha256":hashlib.sha256(apk.read_bytes()).hexdigest(),"sha256":digests,
              "source":"adb exec-out screencap -p of actual original-key signed APK in Android emulator",
              "limitations":"No fabricated Bluetooth peer / connected Wi-Fi session / audio"}
    (out/"identity.json").write_text(json.dumps(evidence,indent=2),encoding="utf-8")
    print("RIVOTALK_ALPHA12_NATIVE_CAPTURE_VERIFIED="+json.dumps(evidence),flush=True)

def verify(out:Path):
    identity=json.loads((out/"identity.json").read_text(encoding="utf-8"))
    if identity.get("package") != PKG or identity.get("versionCode") != CODE:
        raise RuntimeError("Wrong source identity")
    for screen in ("home.xml", "settings.xml", "advanced-settings.xml", "privacy.xml", "diagnostics.xml"):
        if not (out/screen).exists():
            raise RuntimeError("Native UI hierarchy missing: " + screen)
    for n in NAMES:
        if verify_png(out/n) != identity["sha256"].get(n):
            raise RuntimeError("Image hash changed after native capture")
    if len(set(identity["sha256"].values())) != len(NAMES):
        raise RuntimeError("Duplicate image hashes")
    print("RIVOTALK_VERIFIED_PHONE_SCREENSHOTS="+str(len(NAMES)),flush=True)

def publish(out:Path):
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from publish import get_credentials
    verify(out)
    edits=build("androidpublisher","v3",credentials=get_credentials(),cache_discovery=False).edits()
    eid=edits.insert(packageName=PKG,body={}).execute()["id"]
    kw={"packageName":PKG,"editId":eid}
    committed=False
    try:
        bundles={int(b["versionCode"]) for b in edits.bundles().list(**kw).execute().get("bundles",[])}
        if CODE not in bundles:raise RuntimeError("Alpha12 code12 absent from Play bundle library")
        listings=edits.listings().list(**kw).execute().get("listings",[])
        if not any(v.get("language")=="en-US" and v.get("title") for v in listings):
            raise RuntimeError("Existing en-US Play listing unavailable")
        tracks=edits.tracks().list(**kw).execute().get("tracks",[])
        if any(int(v)>CODE for t in tracks for r in t.get("releases",[]) for v in r.get("versionCodes",[])):
            raise RuntimeError("Newer release exists. Never overwrite its screenshots.")
        # Restrict change to en-US phone screenshots ONLY. No tracks, icon or tablet changes.
        edits.images().deleteall(**kw,language="en-US",imageType="phoneScreenshots").execute()
        for n in NAMES:
            result=edits.images().upload(**kw,language="en-US",imageType="phoneScreenshots",
                media_body=MediaFileUpload(str(out/n),mimetype="image/png",resumable=False)).execute(num_retries=3)
            if not result.get("image",{}).get("id"):
                raise RuntimeError("Google Play did not accept "+n)
        images=edits.images().list(**kw,language="en-US",imageType="phoneScreenshots").execute().get("images",[])
        if len(images)!=len(NAMES):
            raise RuntimeError("Different Play image count than uploaded")
        edits.validate(**kw).execute()
        # Do not cancel an existing review or affect the in-review AAB.
        # An in-review edit may be rejected; fail safely if so.
        result=edits.commit(**kw,changesNotSentForReview=False,
                            changesInReviewBehavior="ERROR_IF_IN_REVIEW").execute()
        committed=True
        print("RIVOTALK_ALPHA12_STORE_SCREENSHOTS_COMMITTED="+json.dumps(
            {"package":PKG,"versionCode":CODE,"imageCount":len(NAMES),"language":"en-US",
             "imageType":"phoneScreenshots","editId":result.get("id"),"bundleUploaded":False,
             "iconChanged":False,"existingReviewProtected":True}),flush=True)
    finally:
        if not committed:
            try: edits.delete(**kw).execute()
            except Exception:print("RIVOTALK_PLAY_EDIT_CLEANUP_WARNING",flush=True)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--apk",type=Path)
    ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--publish",action="store_true")
    a=ap.parse_args()
    if a.apk:start(a.apk,a.output)
    verify(a.output)
    if a.publish:publish(a.output)
if __name__=="__main__":
    main()
