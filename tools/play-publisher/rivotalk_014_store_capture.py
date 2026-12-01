#!/usr/bin/env python3
"""Capture real RivoTalk alpha14 phone screens for honest Play marketing images.

Use signed, Play-upload-compatible alpha14 APK. Native screenshots are kept
untouched as evidence. Marketing compositing (separate script) uses real UI crops
only; never paints, fabricates, or edits app UI, connection state or ad content.
"""
from __future__ import annotations
from pathlib import Path
import argparse
import hashlib
import json
import re
import subprocess
import time

import rivotalk_012_native_screens as old

PACKAGE="com.ribhlab.rivotalk"
VERSION=14
FILES={
    "radio": "native-01-radio.png",
    "settings": "native-02-settings.png",
    "audio": "native-03-audio.png",
    "help": "native-04-help.png",
    "privacy": "native-05-privacy.png",
    "diagnostics": "native-06-diagnostics.png",
}

def view(out:Path,name:str,expected:tuple[str,...],required:bool=True):
    nodes=old.dump(out,name)
    values=[(n.get("text","")+" "+n.get("content-desc","")).casefold() for n in nodes]
    found={item:any(item.casefold() in val for val in values) for item in expected}
    print("RIVOTALK14_UI_CHECK="+json.dumps({"screen":name,"found":found},sort_keys=True),flush=True)
    if required and not all(found.values()):
        raise RuntimeError("Real alpha14 screen did not contain expected UI labels: "+str(found))
    return nodes

def tap(out:Path,label:str,choices:tuple[str,...],scroll=0):
    if not old.click(out,label,choices,swipes=scroll):
        raise RuntimeError("Missing actual tappable control: "+str(choices))

def start(apk:Path,out:Path):
    out.mkdir(parents=True,exist_ok=True)
    old.adb("wait-for-device")
    old.adb("shell","wm","size","1080x1920")
    old.adb("shell","wm","density","420")
    old.adb("install","-r",str(apk),timeout=150)
    details=old.adb("shell","dumpsys","package",PACKAGE)
    if not re.search(r"\bversionCode=14\b",details) or "0.1.0-alpha14" not in details:
        raise RuntimeError("Expected actual signed alpha14 package version14")
    for permission in ("android.permission.RECORD_AUDIO","android.permission.BLUETOOTH_CONNECT",
                       "android.permission.BLUETOOTH_SCAN","android.permission.POST_NOTIFICATIONS",
                       "android.permission.NEARBY_WIFI_DEVICES"):
        subprocess.run(["adb","shell","pm","grant",PACKAGE,permission],
                       capture_output=True,timeout=15)
    # Do not render ads in editorial store captures. Offline mode reflects
    # RivoTalk's genuine intended local-communication functionality.
    old.adb("shell","svc","wifi","disable")
    old.adb("shell","svc","data","disable")
    old.adb("shell","am","force-stop",PACKAGE)
    old.adb("shell","am","start","-W","-n",PACKAGE+"/.MainActivity")
    time.sleep(8)
    view(out,"fresh14-home",("RivoTalk",))
    old.shot(out,FILES["radio"],"radio")

    tap(out,"open-help",("Help and quick start",))
    time.sleep(2)
    view(out,"fresh14-help",("Help and quick start","Prepare both phones","Create a group"))
    old.shot(out,FILES["help"],"help")
    old.adb("shell","input","keyevent","4")
    time.sleep(2)

    tap(out,"open-settings",("Settings","Radio settings","Configure"))
    time.sleep(2)
    view(out,"fresh14-settings",("Radio settings","Audio output"))
    old.shot(out,FILES["settings"],"settings")

    old.adb("shell","input","swipe","520","1440","520","500","550")
    time.sleep(2)
    view(out,"fresh14-audio",("Phone earpiece","Privacy","Diagnostics"))
    old.shot(out,FILES["audio"],"audio")

    tap(out,"open-privacy",("Privacy",),scroll=2)
    time.sleep(2)
    view(out,"fresh14-privacy",("Privacy","Open privacy policy"))
    old.shot(out,FILES["privacy"],"privacy")
    old.adb("shell","input","keyevent","4")
    time.sleep(2)

    tap(out,"open-diagnostics",("Diagnostics",),scroll=3)
    time.sleep(2)
    view(out,"fresh14-diagnostics",("Diagnostics","Payload bytes"))
    old.shot(out,FILES["diagnostics"],"diagnostics")

    hashes={name:old.verify_png(out/filename) for name,filename in FILES.items()}
    if len(set(hashes.values()))!=len(FILES):raise RuntimeError("Repeated native alpha14 screen")
    metadata={
        "package":PACKAGE,"versionCode":VERSION,"versionName":"0.1.0-alpha14",
        "apkSHA256":hashlib.sha256(apk.read_bytes()).hexdigest(),
        "nativeSources":FILES,"nativeSHA256":hashes,
        "evidence":"Real signed APK in Android Emulator 35, adb exec-out screencap",
        "integrity":"No simulated radio connection or fabricated UI states",
    }
    (out/"identity.json").write_text(json.dumps(metadata,indent=2),encoding="utf-8")
    print("RIVOTALK_ALPHA14_SIX_NATIVE_SCREENS_CAPTURED=TRUE",flush=True)

def verify(out:Path):
    metadata=json.loads((out/"identity.json").read_text(encoding="utf-8"))
    if metadata.get("versionCode")!=14 or metadata.get("package")!=PACKAGE:
        raise RuntimeError("Wrong alpha14 screenshot identity")
    for name,filename in FILES.items():
        if not (out/("fresh14-"+("home" if name=="radio" else name)+".xml")).is_file():
            raise RuntimeError("Missing original device hierarchy: "+name)
        if metadata["nativeSHA256"].get(name)!=old.verify_png(out/filename):
            raise RuntimeError("Native screenshot mismatch: "+filename)
    if len(set(metadata["nativeSHA256"].values()))!=len(FILES):
        raise RuntimeError("Duplicate genuine screens")
    print("RIVOTALK_ALPHA14_GENUINE_SCREENS_VERIFIED=6",flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--apk",type=Path)
    parser.add_argument("--out",required=True,type=Path)
    args=parser.parse_args()
    if args.apk:start(args.apk,args.out)
    verify(args.out)

if __name__=="__main__":main()
