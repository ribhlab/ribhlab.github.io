#!/usr/bin/env python3
"""Compose six attractive HONEST Play phone screenshots from genuine alpha14 UI.
The app UI is cropped and scaled, never retouched or fabricated; the marketing
headline and decorative background are intentionally outside the captured UI.
The in-app AdMob slot is excluded from the editorial crop, but the app remains
ad-supported. Never describe it as "ad-free" in store art.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageStat

import rivotalk_014_store_capture as capture

W,H=1080,1920
COPY=[
 ("radio","01-TALK-OFFLINE.png","TALK OFFLINE","Stay in touch without mobile data.","INSTANT COMMUNICATION","BLUETOOTH  /  LOCAL VOICE"),
 ("settings","02-CONNECT-NEARBY.png","CONNECT NEARBY","Pair with trusted Android phones.","QUICK SETUP","PAIR YOUR PHONES"),
 ("audio","03-AUDIO-CONTROL.png","SOUND YOUR WAY","Speaker, earpiece or Bluetooth.","AUDIO CONTROL","CHOOSE YOUR AUDIO OUTPUT"),
 ("help","04-HELP-3-LANGUAGES.png","HELP BUILT IN","Easy guidance in three languages.","QUICK START GUIDE","ENGLISH  /  FRENCH  /  ARABIC"),
 ("privacy","05-LOCAL-PRIVACY.png","LOCAL BY DESIGN","Encrypted local links. No account.","YOUR PRIVACY MATTERS","LOCAL CONNECTIONS"),
 ("diagnostics","06-LINK-DIAGNOSTICS.png","KNOW YOUR LINK","See useful connection diagnostics.","CLEAR INFORMATION","UNDERSTAND YOUR CONNECTION"),
]

def font(size,bold=True):
    import os
    candidates=[
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
    ]
    for p in candidates:
        try: return ImageFont.truetype(p,size)
        except OSError: continue
    raise RuntimeError("No DejaVuSans text font on runner")

def gradient():
    canvas=Image.new("RGB",(W,H))
    d=ImageDraw.Draw(canvas)
    for y in range(H):
        t=y/(H-1)
        a=(9,27,34); b=(26,72,80)
        c=tuple(int(q+(r-q)*t) for q,r in zip(a,b))
        d.line((0,y,W,y),fill=c,width=1)
    return canvas

def source_crop(path:Path):
    with Image.open(path) as im:
        if im.format!="PNG" or im.size!=(1080,1920):
            raise RuntimeError("Not genuine full resolution phone screenshot: "+str(path))
        # 1650px crop displays actual UI while excluding the fixed AdMob banner
        # at the foot of the real radio. Only CROP, no retouch/replacement.
        screen=im.convert("RGB").crop((0,0,1080,1650))
        if max(ImageStat.Stat(screen.resize((100,160))).stddev)<12:
            raise RuntimeError("Native screen is blank")
        return screen

def render(source:Path,output:Path,headline:str,subtitle:str,kicker:str,tag:str):
    canvas=gradient()
    d=ImageDraw.Draw(canvas,"RGBA")
    d.ellipse((715,-190,1470,615),fill=(65,220,176,24),outline=(139,238,210,35),width=3)
    d.ellipse((-420,1150,420,2220),fill=(53,155,193,25),outline=(113,219,221,24),width=4)
    d.rounded_rectangle((67,64,118,115),radius=16,fill=(173,249,211,255))
    d.text((80,73),"R",font=font(30,True),fill=(11,35,39,255))
    d.text((139,72),"RIVOTALK",font=font(28,True),fill=(220,255,235,255))
    d.text((67,145),kicker,font=font(26,True),fill=(139,226,201,255))
    size=70
    while d.textlength(headline,font=font(size,True))>W-130 and size>=43:size-=2
    d.text((64,202),headline,font=font(size,True),fill=(255,255,255,255))
    d.text((67,298),subtitle,font=font(28,False),fill=(207,235,233,255))

    real=source_crop(source)
    device_w=815
    real=real.resize((device_w,round(real.height*device_w/1080)),Image.Resampling.LANCZOS)
    screen_mask=Image.new("L",real.size)
    ImageDraw.Draw(screen_mask).rounded_rectangle((0,0,real.width-1,real.height-1),radius=25,fill=255)
    device=Image.new("RGBA",(device_w+28,real.height+32),(0,0,0,0))
    fd=ImageDraw.Draw(device)
    fd.rounded_rectangle((0,0,device.width-1,device.height-1),
                         radius=39,fill=(8,22,28,255),outline=(165,235,215,180),width=4)
    device.paste(real,(14,14),screen_mask)
    shadow=Image.new("RGBA",device.size,(0,0,0,0))
    ImageDraw.Draw(shadow).rounded_rectangle((1,1,device.width-2,device.height-2),
                                            radius=39,fill=(0,0,0,175))
    shadow=shadow.filter(ImageFilter.GaussianBlur(23))
    x=(W-device.width)//2; y=400
    canvas.paste(shadow,(x+8,y+18),shadow)
    canvas.paste(device,(x,y),device)
    d=ImageDraw.Draw(canvas,"RGBA")
    d.rounded_rectangle((68,1738,W-68,1839),radius=33,fill=(174,249,209,255))
    tag_size=29
    while d.textlength(tag,font=font(tag_size,True))>W-140 and tag_size>=17:tag_size-=1
    d.text((105,1764),tag,font=font(tag_size,True),fill=(7,40,40,255))
    d.text((67,1866),"LOCAL COMMUNICATION  •  ANDROID",font=font(20,False),fill=(169,222,215,255))
    output.parent.mkdir(parents=True,exist_ok=True)
    canvas.save(output,"PNG",optimize=True)
    if output.stat().st_size>8000000:raise RuntimeError("Phone screenshot >8MB Play limit")
    with Image.open(output) as im:
        if im.size!=(1080,1920) or im.format!="PNG":raise RuntimeError("Invalid Play screenshot")
    return hashlib.sha256(output.read_bytes()).hexdigest()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--native",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--verify",action="store_true")
    a=p.parse_args()
    capture.verify(a.native)
    if not a.verify:
        a.out.mkdir(parents=True,exist_ok=True)
        md={"package":"com.ribhlab.rivotalk","versionCode":14,"count":len(COPY),
            "source":"Real original-key signed alpha14 Android Emulator UI crops",
            "adDisclosure":"App remains ad-supported; no ad-free claim; footer excluded by cropping",
            "artwork":{}}
        for screen,name,title,subtitle,kicker,tag in COPY:
            path=a.out/name
            md["artwork"][name]={
                "native":capture.FILES[screen],
                "source_sha256":hashlib.sha256((a.native/capture.FILES[screen]).read_bytes()).hexdigest(),
                "sha256":render(a.native/capture.FILES[screen],path,title,subtitle,kicker,tag)
            }
        (a.out/"marketing-identity.json").write_text(json.dumps(md,indent=2),encoding="utf-8")
        print("RIVOTALK_ALPHA14_MARKETING_RENDERED="+str(len(COPY)),flush=True)
    metadata=json.loads((a.out/"marketing-identity.json").read_text())
    if metadata.get("versionCode")!=14 or metadata.get("count")!=len(COPY):
        raise RuntimeError("Wrong approved marketing identity")
    for screen,name,*_ in COPY:
        path=a.out/name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=metadata["artwork"][name]["sha256"]:
            raise RuntimeError("Marketing image not identical to approved file: "+name)
        if hashlib.sha256((a.native/capture.FILES[screen]).read_bytes()).hexdigest()!=metadata["artwork"][name]["source_sha256"]:
            raise RuntimeError("Underlying genuine Android screenshot changed: "+screen)
    print("RIVOTALK_ALPHA14_MARKETING_IMAGES_VERIFIED=6",flush=True)

if __name__=="__main__":main()
