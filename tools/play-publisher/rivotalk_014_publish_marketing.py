#!/usr/bin/env python3
"""Publish RivoTalk alpha14 marketing screenshots ONLY (en-US phone gallery).

No application binary, icon, title, description, country, feature graphic, or
release track is edited. Do not cancel an in-review release. Upload is atomic
under one Google Play edit and must validate 6 images before commit.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from publish import get_credentials
from audit_releases import audit
from rivotalk_014_marketing import COPY

PKG="com.ribhlab.rivotalk"
CODE="14"

def validate_images(folder:Path):
    md=json.loads((folder/"marketing-identity.json").read_text(encoding="utf-8"))
    if md["package"]!=PKG or md["versionCode"]!=14 or md["count"]!=6:
        raise RuntimeError("Not alpha14 six-screen marketing assets")
    names=[row[1] for row in COPY]
    for name in names:
        path=folder/name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=md["artwork"][name]["sha256"]:
            raise RuntimeError("Artwork checksum mismatch: "+name)
    return names

def replace(folder:Path):
    names=validate_images(folder)
    current=audit(PKG,tracks=("production",))["tracks"]["production"]
    if current.get("result")!="OK" or not any(
        str(14) in [str(x) for x in r.get("versionCodes",[])]
        and r.get("lifecycle")=="RELEASE_LIFECYCLE_STATE_PUBLISHED"
        for r in current.get("releases",[])
    ):
        raise RuntimeError("Production alpha14 not confirmed published: "+json.dumps(current))
    if any(r.get("lifecycle")=="RELEASE_LIFECYCLE_STATE_IN_REVIEW" for r in current.get("releases",[])):
        raise RuntimeError("An app change is in review; avoid modifying it")
    edits=build("androidpublisher","v3",credentials=get_credentials(),cache_discovery=False).edits()
    eid=edits.insert(packageName=PKG,body={}).execute()["id"]
    kw={"packageName":PKG,"editId":eid}
    committed=False
    try:
        tracks=edits.tracks().list(**kw).execute().get("tracks",[])
        if any(int(v)>14 for t in tracks for r in t.get("releases",[]) for v in r.get("versionCodes",[])):
            raise RuntimeError("Newer release present, refuse to replace listing")
        prod=next((t for t in tracks if t.get("track")=="production"),{})
        if not any(r.get("status")=="completed" and "14" in [str(v) for v in r.get("versionCodes",[])]
                   for r in prod.get("releases",[])):
            raise RuntimeError("No completed alpha14 production track")
        listings=edits.listings().list(**kw).execute().get("listings",[])
        if not any(x.get("language")=="en-US" and x.get("title") for x in listings):
            raise RuntimeError("Existing English Play listing not found")
        previous=edits.images().list(**kw,language="en-US",imageType="phoneScreenshots").execute().get("images",[])
        print("RIVOTALK14_OLD_SCREEN_COUNT="+str(len(previous)),flush=True)
        if not 2<=len(previous)<=8:
            raise RuntimeError("Unexpected existing phone gallery; protect from inadvertent removal")

        edits.images().deleteall(**kw,language="en-US",imageType="phoneScreenshots").execute(num_retries=3)
        for index,name in enumerate(names,1):
            response=edits.images().upload(**kw,language="en-US",imageType="phoneScreenshots",
                media_body=MediaFileUpload(str(folder/name),mimetype="image/png",resumable=False)
            ).execute(num_retries=5)
            if not response.get("image",{}).get("id"):
                raise RuntimeError("Google Play rejected image "+name)
            print("RIVOTALK14_MARKETING_IMAGE_ACCEPTED="+json.dumps({"index":index,"file":name}),flush=True)
        saved=edits.images().list(**kw,language="en-US",imageType="phoneScreenshots").execute().get("images",[])
        if len(saved)!=6:raise RuntimeError("Google Play saved wrong image count: "+str(len(saved)))
        edits.validate(**kw).execute(num_retries=3)
        result=edits.commit(**kw,changesNotSentForReview=False,
                            changesInReviewBehavior="ERROR_IF_IN_REVIEW").execute()
        committed=True
        print("RIVOTALK14_MARKETING_STORE_IMAGES_COMMITTED="+json.dumps({
            "package":PKG,"language":"en-US","imageType":"phoneScreenshots",
            "count":len(names),"versionCode":14,"changesNotSentForReview":False,
            "reviewCancelRequested":False,"uploadedAAB":False,"changedAppIcon":False,
            "editId":result.get("id")},sort_keys=True),flush=True)
    finally:
        if not committed:
            try:edits.delete(**kw).execute()
            except Exception:print("RIVOTALK14_PLAY_EDIT_CLEANUP_WARNING",flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--publish",action="store_true")
    a=p.parse_args()
    names=validate_images(a.source)
    if a.publish:replace(a.source)
    else:print("RIVOTALK14_MARKETING_IMAGES_READY="+str(len(names)),flush=True)

if __name__=="__main__":main()
