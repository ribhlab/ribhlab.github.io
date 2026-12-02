#!/usr/bin/env python3
"""RivoSticker 2.0.3 (code12) exact signed Play publisher + eight true UI screenshots.
Only changes com.ribhlab.rivosticker. Refuses stale versions, unsupported prior states,
unsigned bundles, wrong artwork, or absent production eligibility.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import httplib2
from google_auth_httplib2 import AuthorizedHttp
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from PIL import Image
from publish import get_credentials

PACKAGE = "com.ribhlab.rivosticker"
CODE = "12"
FILES = [f"{i:02d}-{name}.png" for i,name in enumerate(
    ("studio","face","face-tools","animation","text","effects","export","speed"),start=1)]
ICON = "icon_512.png"
FEATURE = "feature_graphic.png"
NOTES = [
    {"language":"en-US","text":"New face editor for eyes, lips, cheeks and nose, with restore original and undo. Add animated Pulse, Pop and Surprise expressions, precise slim sliders and GIF export."},
    {"language":"fr-FR","text":"Nouveau réglage du visage : yeux, lèvres, joues et nez, avec retour à la photo originale. Animations Pulse, Pop et Surprise, curseurs précis et export GIF."},
    {"language":"ar","text":"تعديل العينين والشفاه والخدين والأنف مع استرجاع الصورة الأصلية والتراجع. تحريك تعابير الوجه وتأثيرات مفاجأة وتحكم دقيق وتصدير GIF."}
]
SHORT="Create custom stickers, reshape faces and animate GIF expressions."
FULL=("Create expressive stickers, personalized memes and animations with RivoSticker.\n\n"
      "FACE EDITING\nReshape eyes, lips, cheeks and nose on your own pictures. Choose enlarge or shrink, "
      "fine-tune the intensity and brush, or drag a finger directly over the image. "
      "Undo, redo and restore the original picture when you want a fresh start.\n\n"
      "ANIMATED EXPRESSIONS\nMake individual facial features move with Grow and Shrink, Pop and Surprise. "
      "Preview the motion, adjust the speed and export animated GIFs.\n\n"
      "STICKER STUDIO\nAdd captions and custom fonts, style your text with outlines and glow, "
      "erase backgrounds, crop photos and organize saved stickers. "
      "Create transparent stickers and share them with friends.\n\n"
      "Some features need WhatsApp. Optional advertisements may require internet access. "
      "Automatic image cutout accuracy varies with your photo.")

def sha(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src,"sha256").hexdigest()

def validate_media(folder):
    manifest=json.loads((folder/"MANIFEST.json").read_text("utf-8"))
    assert manifest.get("app")==PACKAGE and manifest.get("versionCode")==12
    expected=FILES+[FEATURE,ICON]
    entries={a["name"]:a for a in manifest["assets"]}
    assert set(entries)==set(expected),"Play media manifest has unexpected or missing images"
    for name in expected:
        p=folder/name
        assert p.is_file() and p.stat().st_size==entries[name]["bytes"]
        assert sha(p)==entries[name]["sha256"],"Image SHA-256 mismatch: "+name
        with Image.open(p) as im:
            im.verify()
        with Image.open(p) as im:
            dims=im.size
        required=(1024,500) if name==FEATURE else (512,512) if name==ICON else (1440,2880)
        assert dims==required,"Wrong image dimensions: "+name
    assert len(SHORT)<=80 and len(FULL)<=4000

def main(aab, folder):
    assert aab.is_file() and aab.stat().st_size>10_000_000,"Missing signed AAB"
    validate_media(folder)
    transport=httplib2.Http(timeout=300)
    transport.redirect_codes=transport.redirect_codes-{308}
    api=build("androidpublisher","v3",
              http=AuthorizedHttp(get_credentials(),http=transport),
              cache_discovery=False).edits()
    eid=api.insert(packageName=PACKAGE,body={}).execute()["id"]
    kw={"packageName":PACKAGE,"editId":eid}
    committed=False
    try:
        tracks=api.tracks().list(**kw).execute().get("tracks",[])
        versions=api.bundles().list(**kw).execute().get("bundles",[])
        registered={str(item["versionCode"]) for item in versions}
        if any(int(v)>12 for v in registered):
            raise RuntimeError("Play has a version newer than 12")
        for track in tracks:
            for release in track.get("releases",[]):
                if any(int(v)>12 for v in release.get("versionCodes",[])):
                    raise RuntimeError("A newer release exists on another track")
        prod=next((t for t in tracks if t.get("track")=="production"),None)
        if not prod or len(prod.get("releases",[]))!=1:
            raise RuntimeError("Unexpected production release layout")
        current=prod["releases"][0]
        if current.get("status")!="completed" or len(current.get("versionCodes",[]))!=1:
            raise RuntimeError("Production is draft/staged or has multiple codes")
        old_code=str(current["versionCodes"][0])
        if int(old_code)>12:
            raise RuntimeError("Production already newer")
        if CODE in registered and old_code!=CODE:
            raise RuntimeError("Code12 already registered but not production; refuse binary replacement")
        listings=api.listings().list(**kw).execute().get("listings",[])
        existing=next((l for l in listings if l.get("language")=="en-US"),None)
        if not existing:
            raise RuntimeError("English Play listing not configured")
        existing_screens=len(api.images().list(**kw,language="en-US",imageType="phoneScreenshots").execute().get("images",[]))
        if existing_screens<2:
            raise RuntimeError("Existing Play screenshots not configured")
        country=api.countryavailability().get(**kw,track="production").execute()
        if not country.get("countries") and not country.get("restOfWorld",False):
            raise RuntimeError("Production has no available countries")
        print("RIVOSTICKER_203_PREFLIGHT_OK="+json.dumps({
            "package":PACKAGE,"beforeCode":old_code,"newCode":12,
            "screenshotsBefore":existing_screens,"newScreenshots":8}),flush=True)
        if CODE not in registered:
            request=api.bundles().upload(**kw,media_body=MediaFileUpload(str(aab),
                      mimetype="application/octet-stream",resumable=True,chunksize=8*1024*1024))
            uploaded=None
            while uploaded is None:
                progress,uploaded=request.next_chunk(num_retries=4)
                if progress:
                    print("RIVOSTICKER_203_UPLOAD_PERCENT="+str(round(progress.progress()*100)),flush=True)
            if str(uploaded.get("versionCode"))!=CODE:
                raise RuntimeError("Uploaded AAB returned unexpected code")
            print("RIVOSTICKER_203_AAB_UPLOAD_ACCEPTED=true",flush=True)
        release={"name":"RivoSticker 2.0.3 (12)","status":"completed",
                 "versionCodes":[CODE],"releaseNotes":NOTES}
        api.tracks().update(**kw,track="production",body={
            "track":"production","releases":[release]}).execute()
        api.images().deleteall(**kw,language="en-US",imageType="phoneScreenshots").execute()
        for name in FILES:
            reply=api.images().upload(**kw,language="en-US",imageType="phoneScreenshots",
                media_body=MediaFileUpload(str(folder/name),mimetype="image/png")).execute(num_retries=3)
            if not reply.get("image",{}).get("id"):
                raise RuntimeError("Missing Play image receipt for "+name)
        for kind,name in (("featureGraphic",FEATURE),("icon",ICON)):
            api.images().deleteall(**kw,language="en-US",imageType=kind).execute()
            answer=api.images().upload(**kw,language="en-US",imageType=kind,
                media_body=MediaFileUpload(str(folder/name),mimetype="image/png")).execute(num_retries=3)
            if not answer.get("image",{}).get("id"):
                raise RuntimeError("Missing Play upload receipt: "+kind)
        for kind,n in (("phoneScreenshots",8),("featureGraphic",1),("icon",1)):
            observed=api.images().list(**kw,language="en-US",imageType=kind).execute().get("images",[])
            if len(observed)!=n:
                raise RuntimeError("Play did not retain all "+kind+" images")
        body={"language":"en-US","title":existing["title"],
              "shortDescription":SHORT,"fullDescription":FULL}
        if existing.get("video"): body["video"]=existing["video"]
        api.listings().update(**kw,language="en-US",body=body).execute()
        api.validate(**kw).execute()
        result=api.commit(**kw,changesNotSentForReview=False,
            changesInReviewBehavior="CANCEL_IN_REVIEW_AND_SUBMIT").execute()
        committed=True
        print("RIVOSTICKER_203_PLAY_SUBMISSION_COMMITTED="+json.dumps({
            "package":PACKAGE,"versionCode":12,"versionName":"2.0.3",
            "track":"production","status":"completed","screenshots":8,
            "icon":True,"featureGraphic":True,"editId":result.get("id"),
            "reviewSubmitted":True,"googleApprovalStillRequired":True}),flush=True)
    finally:
        if not committed:
            try: api.delete(**kw).execute()
            except Exception: print("WARNING: uncommitted Play edit cleanup failed",file=sys.stderr)
    verify=api.insert(packageName=PACKAGE,body={}).execute()["id"]
    check={"packageName":PACKAGE,"editId":verify}
    try:
        current=api.tracks().get(**check,track="production").execute()
        versions=[str(v) for r in current.get("releases",[]) if r.get("status")=="completed"
                  for v in r.get("versionCodes",[])]
        screenshots=api.images().list(**check,language="en-US",imageType="phoneScreenshots").execute().get("images",[])
        print("RIVOSTICKER_203_POST_COMMIT_API="+json.dumps({
            "productionCodes":versions,"screenshots":len(screenshots),
            "productionCode12":CODE in versions}),flush=True)
    finally:
        api.delete(**check).execute()

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--aab",type=Path,required=True)
    parser.add_argument("--media",type=Path,required=True)
    parser.add_argument("--confirm",required=True)
    opts=parser.parse_args()
    if opts.confirm!="PUBLISH_RIVOSTICKER_203_CODE12_PRODUCTION":
        raise SystemExit("Exact user-authorized package/version/track confirmation required")
    try:main(opts.aab,opts.media)
    except Exception as exc:
        print("RIVOSTICKER_203_PUBLISH_ERROR="+type(exc).__name__+": "+str(exc)[:500],file=sys.stderr,flush=True)
        raise
