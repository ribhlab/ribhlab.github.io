#!/usr/bin/env python3
"""Safely publish *only* RivoSticker 2.0.4 code13, without changing store art.

This uses Google Play's official edits API, preserves the existing eight genuine
screenshots, rejects newer versions and any conflicting review in progress,
and sets critical in-app update priority 5.
"""
import argparse
import json
import sys
from pathlib import Path

import httplib2
from google_auth_httplib2 import AuthorizedHttp
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from publish import get_credentials

PACKAGE = "com.ribhlab.rivosticker"
VERSION_CODE = "13"
EXPECTED_PREVIOUS = "12"

def main(aab: Path):
    if not aab.is_file() or aab.stat().st_size < 10_000_000:
        raise RuntimeError("Missing or unexpectedly small verified signed AAB")

    transport = httplib2.Http(timeout=300)
    transport.redirect_codes = transport.redirect_codes - {308}
    edits = build(
        "androidpublisher", "v3",
        http=AuthorizedHttp(get_credentials(), http=transport),
        cache_discovery=False,
    ).edits()
    edit_id = edits.insert(packageName=PACKAGE, body={}).execute()["id"]
    kw = {"packageName": PACKAGE, "editId": edit_id}
    committed = False
    try:
        tracks = edits.tracks().list(**kw).execute().get("tracks", [])
        bundles = edits.bundles().list(**kw).execute().get("bundles", [])
        existing_codes = {str(b["versionCode"]) for b in bundles}
        if any(int(v) > 13 for v in existing_codes):
            raise RuntimeError("A newer version than code13 exists; will not downgrade")
        production = next((t for t in tracks if t.get("track") == "production"), None)
        if production is None or len(production.get("releases", [])) != 1:
            raise RuntimeError("Unexpected Production track structure")
        release = production["releases"][0]
        prior_codes = [str(v) for v in release.get("versionCodes", [])]
        if release.get("status") != "completed" or len(prior_codes) != 1:
            raise RuntimeError("Production is not a single completed release")
        if prior_codes == [VERSION_CODE]:
            print("RIVOSTICKER_CODE13_ALREADY_REGISTERED=true", flush=True)
            return
        if prior_codes != [EXPECTED_PREVIOUS]:
            raise RuntimeError(f"Expected previous Production code12, got {prior_codes}")
        if VERSION_CODE in existing_codes:
            raise RuntimeError("Version code13 already uploaded on another track")
        image_counts = {
            category: len(edits.images().list(
                **kw, language="en-US", imageType=category
            ).execute().get("images", []))
            for category in ("phoneScreenshots", "icon", "featureGraphic")
        }
        if image_counts != {"phoneScreenshots": 8, "icon": 1, "featureGraphic": 1}:
            raise RuntimeError(f"Prior verified store art changed unexpectedly: {image_counts}")

        print("RIVOSTICKER_CODE13_PREFLIGHT=" + json.dumps({
            "package": PACKAGE, "previousCode": EXPECTED_PREVIOUS,
            "targetCode": VERSION_CODE, "imagesPreserved": image_counts
        }), flush=True)
        upload = edits.bundles().upload(
            **kw, media_body=MediaFileUpload(
                str(aab), mimetype="application/octet-stream", resumable=True,
                chunksize=8 * 1024 * 1024,
            )
        )
        uploaded = None
        while uploaded is None:
            progress, uploaded = upload.next_chunk(num_retries=4)
            if progress:
                print(f"RIVOSTICKER_CODE13_UPLOAD_PERCENT={round(progress.progress()*100)}", flush=True)
        if str(uploaded.get("versionCode")) != VERSION_CODE:
            raise RuntimeError("Play received an unexpected versionCode")

        edits.tracks().update(
            **kw, track="production",
            body={
                "track": "production",
                "releases": [{
                    "name": "RivoSticker 2.0.4 (13)",
                    "status": "completed",
                    "versionCodes": [VERSION_CODE],
                    "inAppUpdatePriority": 5,
                    "releaseNotes": [
                        {"language": "en-US", "text": "Official Google Play in-app updates: prompts you to update when online, with offline sticker editing still available. Stability improvements."},
                        {"language": "fr-FR", "text": "Mise à jour dans RivoSticker via Google Play lorsque vous êtes connecté. La création de stickers hors ligne reste accessible."},
                        {"language": "ar", "text": "تحديثات مباشرة عبر Google Play عند الاتصال بالإنترنت، مع استمرار تحرير الملصقات دون اتصال وتحسين الاستقرار."},
                    ],
                }],
            },
        ).execute()
        edits.validate(**kw).execute()
        # Critical: never cancel an existing Google Play review of code12.
        result = edits.commit(
            **kw,
            changesNotSentForReview=False,
            changesInReviewBehavior="ERROR_IF_IN_REVIEW",
        ).execute()
        committed = True
        print("RIVOSTICKER_CODE13_PLAY_SUBMITTED=" + json.dumps({
            "package": PACKAGE, "versionCode": 13, "versionName": "2.0.4",
            "track": "production", "updatePriority": 5,
            "reviewSubmitted": True, "googleApprovalStillRequired": True,
            "editId": result.get("id"),
        }), flush=True)
    finally:
        if not committed:
            try:
                edits.delete(**kw).execute()
            except Exception:
                print("WARNING: uncommitted Google Play edit cleanup failed", file=sys.stderr)

    verify_id = edits.insert(packageName=PACKAGE, body={}).execute()["id"]
    check = {"packageName": PACKAGE, "editId": verify_id}
    try:
        result = edits.tracks().get(**check, track="production").execute()
        codes = [
            str(code)
            for r in result.get("releases", []) if r.get("status") == "completed"
            for code in r.get("versionCodes", [])
        ]
        art = edits.images().list(
            **check, language="en-US", imageType="phoneScreenshots"
        ).execute().get("images", [])
        print("RIVOSTICKER_CODE13_POST_COMMIT_API=" + json.dumps({
            "productionCodes": codes, "screenshots": len(art),
            "productionCode13": VERSION_CODE in codes,
        }), flush=True)
        if VERSION_CODE not in codes or len(art) != 8:
            raise RuntimeError("Google Play post-commit verification failed")
    finally:
        edits.delete(**check).execute()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--aab", type=Path, required=True)
    parser.add_argument("--confirm", required=True)
    opts = parser.parse_args()
    if opts.confirm != "PUBLISH_RIVOSTICKER_204_CODE13_PRODUCTION":
        raise SystemExit("Exact package/version/track confirmation required")
    main(opts.aab)
