#!/usr/bin/env python3
"""Native offline RivoTalk alpha21 R8 release smoke test.
Only checks actual signed release activity and visible in-app Help on Android.
Never simulates Bluetooth peers, audio traffic, or Wi-Fi Direct connectivity.
"""
from pathlib import Path
import argparse
import re
import subprocess
import time
import xml.etree.ElementTree as ET
def adb(*args,timeout=80):
    p=subprocess.run(["adb",*args],capture_output=True,text=True,timeout=timeout)
    if p.returncode: raise RuntimeError("adb "+" ".join(args)+": "+p.stderr[-800:])
    return p.stdout
def ui(output:Path,name):
    adb("shell","uiautomator","dump","/sdcard/rivo21.xml")
    content=adb("exec-out","cat","/sdcard/rivo21.xml")
    (output/(name+".xml")).write_text(content)
    nodes=[n.attrib for n in ET.fromstring(content).iter("node")]
    text=[n.get("text","") or n.get("content-desc","") for n in nodes]
    print("RIVO21_"+name.upper()+"="+str(text)[:2500],flush=True)
    return nodes
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--apk",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    package="com.ribhlab.rivotalk"
    adb("wait-for-device")
    adb("shell","wm","size","1080x1920")
    adb("shell","wm","density","420")
    adb("install","-r",str(a.apk),timeout=120)
    info=adb("shell","dumpsys","package",package)
    assert re.search(r"\bversionCode=21\b",info), "Wrong installed versionCode"
    for perm in ("android.permission.RECORD_AUDIO","android.permission.BLUETOOTH_CONNECT",
                 "android.permission.BLUETOOTH_SCAN","android.permission.POST_NOTIFICATIONS",
                 "android.permission.NEARBY_WIFI_DEVICES"):
        subprocess.run(["adb","shell","pm","grant",package,perm],capture_output=True,timeout=15)
    adb("logcat","-c")
    nodes=[]
    launch_outputs=[]
    for attempt in range(1,4):
        adb("shell","am","force-stop",package)
        result=adb("shell","am","start","-W","-n",package+"/.MainActivity")
        launch_outputs.append(result)
        print("RIVO21_LAUNCH_"+str(attempt)+"="+result[:700],flush=True)
        time.sleep(7)
        nodes=ui(a.output,"home")
        if any("RIVOTALK" in n.get("text","") for n in nodes) or any("Step 1 of 3" in n.get("text","") for n in nodes):
            break
        time.sleep(2)
    else:
        buffers={}
        for buffer in ("crash","main","system"):
            try: buffers[buffer]=adb("logcat","-b",buffer,"-d","-v","time",timeout=35)
            except Exception as exc: buffers[buffer]="LOG_BUFFER_ERROR: "+str(exc)
            (a.output/("android-"+buffer+".log")).write_text(buffers[buffer])
        lines=(buffers["crash"]+"\n"+buffers["main"]).splitlines()
        hits=[i for i,line in enumerate(lines) if any(x in line for x in (
            "FATAL EXCEPTION", "Process: "+package, "Unable to start activity",
            "NoClassDefFoundError","ClassNotFoundException","NoSuchMethodError",
            "NullPointerException","VerifyError","InflateException","AndroidRuntime"))]
        blocks=[]
        for i in hits[-15:]:
            blocks.extend(lines[max(0,i-2):min(len(lines),i+26)])
        print("RIVO21_APP_LAUNCH_DIAGNOSTIC="+
              "\\n".join(blocks)[-25000:],flush=True)
        raise RuntimeError("RivoTalk alpha21 did not show radio UI. Android crash/main/system logs archived.")
    # Alpha21 introduces a one-time, 3-step guide on first installation.
    # Finish it before testing the radio Help button and do not bypass native UI.
    if any("Step 1 of 3" in n.get("text","") for n in nodes):
        for number, target in enumerate(("Next", "Next", "Start using RivoTalk"), 1):
            elements=ui(a.output,"intro-step-"+str(number))
            chosen=[n for n in elements if n.get("text","") == target]
            if not chosen:
                raise AssertionError("Onboarding step control missing: "+target)
            rect=[int(q) for q in re.findall(r"\d+",chosen[0].get("bounds",""))]
            if len(rect)!=4:
                raise AssertionError("Onboarding button is not touchable: "+target)
            adb("shell","input","tap",str((rect[0]+rect[2])//2),
                str((rect[1]+rect[3])//2))
            time.sleep(2)
        nodes=ui(a.output,"home-after-first-run")
        if any("Step 1 of 3" in n.get("text","") for n in nodes):
            raise AssertionError("First-run guide did not dismiss after completion")
    help_keys=[n for n in nodes if "Help and quick start".casefold() in (
        n.get("text","")+" "+n.get("content-desc","")).casefold()]
    assert help_keys, "Hardware Help button not accessible"
    for n in help_keys:
        coords=list(map(int,re.findall(r"\d+",n.get("bounds",""))))
        if len(coords)==4 and coords[2]>coords[0] and coords[3]>coords[1]:
            adb("shell","input","tap",str((coords[0]+coords[2])//2),str((coords[1]+coords[3])//2))
            break
    else:raise RuntimeError("Help button has no valid touch bounds")
    time.sleep(2)
    nodes=ui(a.output,"help")
    shown=[n.get("text","") for n in nodes]
    for expected in ("Help and quick start","1. Prepare both phones","2. Create a group"):
        assert any(expected in x for x in shown),(expected,shown)
    screen=subprocess.run(["adb","exec-out","screencap","-p"],capture_output=True,timeout=20,check=True).stdout
    assert screen[:8]==b"\x89PNG\r\n\x1a\n"
    (a.output/"rivotalk21-help-actual.png").write_bytes(screen)
    print("RIVOTALK_ALPHA21_R8_NATIVE_SMOKE_PASS=TRUE",flush=True)
if __name__=="__main__":main()
