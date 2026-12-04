#!/usr/bin/env python3
"""Publish ONLY the QA-gated, original-key signed RivoSticker 2.0.7/code16 AAB.

Preserves all existing store images and every other application/track.
Uses the same RibhLab Google Play Publisher service account as the approved 2.0.4 release.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import sys
from pathlib import Path

import httplib2
from google_auth_httplib2 import AuthorizedHttp
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from publish import get_credentials

PACKAGE = "com.ribhlab.rivosticker"
VERSION = "2.0.7"
CODE = "16"
PRIOR_CODE = "13"
CONFIRM = "PUBLISH_RIVOSTICKER_207_CODE16_PRODUCTION"

RELEASE = {
    "name": "RivoSticker 2.0.7 (16) — Live Studio & Professional Crop",
    "status": "completed",
    "versionCodes": [CODE],
    "inAppUpdatePriority": 5,
    "releaseNotes": [
        {"language": "en-US", "text": "Live previews while adjusting sliders, professional finger-controlled crop, improved face and hair tools, accessories, classic cartoon effects, video trimming, and sticker sharing."},
        {"language": "fr-FR", "text": "Aperçu en direct des réglages, recadrage professionnel au doigt, outils visage et cheveux, accessoires, effets cartoon classiques, découpage vidéo et partage."},
        {"language": "ar", "text": "معاينة مباشرة عند تحريك أشرطة الضبط، قص احترافي بالأصبع، تحسين أدوات الوجه والشعر والإكسسوارات والكرتون الكلاسيكي وقص الفيديو ومشاركة الملصقات."},
    ],
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(2**20), b""):
            h.update(chunk)
    return h.hexdigest()


def image_identity(edits, kw):
    fields = ("icon", "featureGraphic", "phoneScreenshots", "sevenInchScreenshots", "tenInchScreenshots")
    return {
        name: sorted(str(x.get("id")) for x in edits.images().list(
            **kw, language="en-US", imageType=name).execute().get("images", []))
        for name in fields
    }


def submit(aab: Path):
    if not aab.is_file() or aab.stat().st_size < 10_000_000:
        raise RuntimeError("Missing or too-small verified AAB; no Play changes")
    transport = httplib2.Http(timeout=300)
    transport.redirect_codes = transport.redirect_codes - {308}
    edits = build("androidpublisher", "v3",
        http=AuthorizedHttp(get_credentials(), http=transport),
        cache_discovery=False).edits()
    edit_id = edits.insert(packageName=PACKAGE, body={}).execute()["id"]
    kw = {"packageName": PACKAGE, "editId": edit_id}
    committed = False
    baseline = None
    try:
        tracks = edits.tracks().list(**kw).execute().get("tracks", [])
        bundles = edits.bundles().list(**kw).execute().get("bundles", [])
        codes = sorted(int(b["versionCode"]) for b in bundles)
        if any(code >= 16 for code in codes):
            raise RuntimeError("A versionCode >=16 already exists; do not overwrite or duplicate")
        production = next((x for x in tracks if x.get("track") == "production"), None)
        if not production or len(production.get("releases", [])) != 1:
            raise RuntimeError("Unexpected existing Production releases; fail closed")
        previous = production["releases"][0]
        old_codes = [str(x) for x in previous.get("versionCodes", [])]
        if previous.get("status") != "completed" or old_codes != [PRIOR_CODE]:
            raise RuntimeError("Production is no longer the verified completed code13 release")

        baseline = image_identity(edits, kw)
        if len(baseline["icon"]) != 1 or len(baseline["featureGraphic"]) != 1 or len(baseline["phoneScreenshots"]) != 8:
            raise RuntimeError("Previously verified Play listing images changed; refusing upload")
        listings = edits.listings().list(**kw).execute().get("listings", [])
        if "en-US" not in {x.get("language") for x in listings}:
            raise RuntimeError("Default English listing disappeared")
        others = [(x.get("track"), x.get("releases")) for x in tracks if x.get("track") != "production"]
        digest = sha256(aab)
        print("RIVOSTICKER_207_PREFLIGHT=" + json.dumps({
            "package": PACKAGE, "previousCode": PRIOR_CODE, "nextCode": CODE,
            "aabSHA256": digest, "mediaCounts": {k: len(v) for k, v in baseline.items()},
            "otherTracksWillBeUntouched": True}, sort_keys=True), flush=True)

        upload = edits.bundles().upload(**kw, media_body=MediaFileUpload(
            str(aab), mimetype="application/octet-stream",
            resumable=True, chunksize=8*1024*1024))
        result = None
        while result is None:
            progress, result = upload.next_chunk(num_retries=4)
            if progress:
                print("RIVOSTICKER_207_UPLOAD_PERCENT=" + str(round(progress.progress()*100)), flush=True)
        if str(result.get("versionCode")) != CODE:
            raise RuntimeError("Google Play acknowledged unexpected versionCode")

        # Deliberately DO NOT call listings/images mutation endpoints.
        if image_identity(edits, kw) != baseline:
            raise RuntimeError("Store image IDs unexpectedly changed during this edit")
        edits.tracks().update(**kw, track="production",
            body={"track": "production", "releases": [RELEASE]}).execute()
        updated = edits.tracks().list(**kw).execute().get("tracks", [])
        untouched = [(x.get("track"), x.get("releases")) for x in updated if x.get("track") != "production"]
        if untouched != others:
            raise RuntimeError("Another Play track changed unexpectedly; abort")
        edits.validate(**kw).execute()
        response = edits.commit(
            **kw, changesNotSentForReview=False,
            changesInReviewBehavior="ERROR_IF_IN_REVIEW").execute()
        committed = True
        print("RIVOSTICKER_207_PLAY_COMMITTED=" + json.dumps({
            "package": PACKAGE, "versionName": VERSION, "versionCode": CODE,
            "previousVersion": PRIOR_CODE, "track": "production",
            "reviewRequested": True, "googleApprovalMayStillBeRequired": True,
            "screenshotsPreserved": True, "otherTracksPreserved": True,
            "aabSHA256": digest, "editId": response.get("id")},
            sort_keys=True), flush=True)
    finally:
        if not committed:
            try:
                edits.delete(**kw).execute()
            except Exception:
                print("RIVOSTICKER_207_UNCOMMITTED_EDIT_CLEANUP_WARNING", file=sys.stderr)

    # Read again in a new edit to ensure the committed version and artwork exist.
    inspect_id = edits.insert(packageName=PACKAGE, body={}).execute()["id"]
    inspect = {"packageName": PACKAGE, "editId": inspect_id}
    try:
        after = edits.tracks().get(**inspect, track="production").execute()
        active = [str(c) for r in after.get("releases", [])
                  for c in r.get("versionCodes", [])]
        images = image_identity(edits, inspect)
        if CODE not in active or images != baseline:
            raise RuntimeError("Post-commit version or media verification failed")
        print("RIVOSTICKER_207_POST_COMMIT_VERIFIED=true", flush=True)
    finally:
        edits.delete(**inspect).execute()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--aab", required=True, type=Path)
    parser.add_argument("--confirm", required=True)
    args = parser.parse_args()
    if args.confirm != CONFIRM:
        raise SystemExit("Exact RivoSticker version and track confirmation required")
    try:
        submit(args.aab)
    except Exception as ex:
        # Report ONLY Google Play API validation fields; never log credentials,
        # request headers, bearer tokens, service-account JSON or request bodies.
        from googleapiclient.errors import HttpError
        if isinstance(ex, HttpError):
            try:
                response = json.loads(ex.content.decode("utf-8"))
                details = response.get("error", {})
                safe = {
                    "httpCode": details.get("code"),
                    "status": str(details.get("status", ""))[:100],
                    "message": str(details.get("message", ""))[:900],
                    "reasons": [
                        {"reason": str(item.get("reason", ""))[:100],
                         "message": str(item.get("message", ""))[:400]}
                        for item in details.get("errors", [])[:8]
                    ],
                }
                print("RIVOSTICKER_207_PLAY_VALIDATION_DETAIL=" +
                      json.dumps(safe, ensure_ascii=False, sort_keys=True),
                      file=sys.stderr, flush=True)
            except Exception:
                print("RIVOSTICKER_207_PLAY_HTTP_STATUS=" +
                      str(getattr(ex.resp, "status", "unknown")),
                      file=sys.stderr, flush=True)
        print("RIVOSTICKER_207_PUBLISH_ERROR=" + type(ex).__name__,
              file=sys.stderr, flush=True)
        raise SystemExit(1)
