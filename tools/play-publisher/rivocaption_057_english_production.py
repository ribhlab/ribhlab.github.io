#!/usr/bin/env python3
"""Publish RivoCaption 0.4.16/code30 and English store art in one verified Play edit.

Source: an original-key signed bundle and an English artwork package derived
from actual RivoCaption Android UI captures. This is not a new-app creator.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google_auth_httplib2 import AuthorizedHttp
import httplib2

from publish import get_credentials, verify_phone_gallery

PACKAGE = "com.rivocaption.editor"
CODE = "30"
SIGNED_BUNDLE = Path("candidate-057/RivoCaption-0.4.16-code30-ORIGINAL-KEY-SIGNED.aab")
GALLERY = Path("store-english-057")
FEATURE = GALLERY / "RivoCaption-Feature-English-1024x500.png"
NOTES = (
    "Responsive compact studio and controls, improved caption styling, "
    "Android 16 edge-to-edge layout and stabilized on-device translation initialization."
)


def publish():
    if os.environ.get("RIVOCAPTION_APPROVED_CODE30") != "PUBLISH":
        raise RuntimeError("Production approval gate missing")
    if not SIGNED_BUNDLE.is_file() or SIGNED_BUNDLE.stat().st_size < 1_000_000:
        raise RuntimeError("Verified original-key signed AAB is missing")
    pictures = verify_phone_gallery(GALLERY)
    from PIL import Image
    with Image.open(FEATURE) as photo:
        if photo.format != "PNG" or photo.size != (1024, 500):
            raise RuntimeError("Wrong Google Play feature graphic format/dimensions")

    # Google Play uses HTTP 308 as a resumable-upload acknowledgement.
    # Do not treat it as a conventional redirect.
    transport = httplib2.Http(timeout=300)
    transport.redirect_codes = transport.redirect_codes - {308}
    client = build(
        "androidpublisher", "v3",
        http=AuthorizedHttp(get_credentials(), http=transport),
        cache_discovery=False,
    )
    edits = client.edits()
    edit_id = edits.insert(packageName=PACKAGE, body={}).execute()["id"]
    committed = False
    try:
        common = {"packageName": PACKAGE, "editId": edit_id}
        all_tracks = edits.tracks().list(**common).execute().get("tracks", [])
        releases = [
            {"track": t["track"], "status": r.get("status"),
             "versions": [int(x) for x in r.get("versionCodes", [])]}
            for t in all_tracks for r in t.get("releases", [])
        ]
        current_production = [x for x in releases if x["track"] == "production"]
        if (
            len(current_production) != 1
            or current_production[0]["status"] != "completed"
            or current_production[0]["versions"] != [29]
        ):
            raise RuntimeError(
                "Production must be exactly one completed code29 release; refusing to overwrite"
            )
        if any(n >= 30 for r in releases for n in r["versions"]):
            raise RuntimeError("Code30 or higher already belongs to a Play release")
        bundles = edits.bundles().list(**common).execute().get("bundles", [])
        if any(int(b["versionCode"]) >= 30 for b in bundles):
            raise RuntimeError("Code30 or newer AAB already exists in Play inventory")
        available_locales = {
            item["language"]
            for item in edits.listings().list(**common).execute().get("listings", [])
        }
        if "en-US" not in available_locales:
            raise RuntimeError("An en-US store listing is required before editing its images")
        print("PREFLIGHT_PRODUCTION_CODE29_AND_CODE30_UNUSED=PASS", flush=True)

        media = MediaFileUpload(
            str(SIGNED_BUNDLE), mimetype="application/octet-stream",
            resumable=True, chunksize=8 * 1024 * 1024
        )
        request = edits.bundles().upload(**common, media_body=media)
        bundle = None
        while bundle is None:
            progress, bundle = request.next_chunk(num_retries=4)
            if progress:
                print("AAB_UPLOAD_PERCENT=" + str(round(progress.progress() * 100)), flush=True)
        if str(bundle.get("versionCode")) != CODE:
            raise RuntimeError("Google Play reported a different AAB versionCode")
        edits.tracks().update(
            **common, track="production",
            body={"track": "production", "releases": [{
                "name": "RivoCaption Studio 0.4.16 (30)",
                "status": "completed",
                "versionCodes": [CODE],
                "releaseNotes": [{"language": "en-US", "text": NOTES}],
            }]}
        ).execute(num_retries=4)

        for media_type, assets in (
            ("phoneScreenshots", pictures),
            ("featureGraphic", [FEATURE]),
        ):
            kw = {**common, "language": "en-US", "imageType": media_type}
            edits.images().deleteall(**kw).execute(num_retries=4)
            for asset in assets:
                result = edits.images().upload(
                    **kw,
                    media_body=MediaFileUpload(
                        str(asset), mimetype="image/png", resumable=False
                    ),
                ).execute(num_retries=4)
                if not result.get("image", {}).get("id"):
                    raise RuntimeError("Google Play did not accept " + asset.name)
            stored = edits.images().list(**kw).execute(num_retries=4).get("images", [])
            if len(stored) != len(assets):
                raise RuntimeError("Play image count mismatch for " + media_type)
            print("PLAY_MEDIA_VERIFIED=" + media_type + ":" + str(len(stored)), flush=True)

        edits.commit(
            **common, changesInReviewBehavior="ERROR_IF_IN_REVIEW",
            changesNotSentForReview=False
        ).execute(num_retries=2)
        committed = True
        print(
            "RIVOCAPTION_PLAY_EDIT_COMMITTED="
            + json.dumps({
                "package": PACKAGE,
                "versionCode": int(CODE),
                "track": "production",
                "status": "completed",
                "phoneScreenshots": 8,
                "featureGraphic": 1,
                "changesNotSentForReview": False,
            }), flush=True
        )
    finally:
        if not committed:
            try:
                edits.delete(packageName=PACKAGE, editId=edit_id).execute()
            except Exception:
                print("WARNING: uncommitted Play edit cleanup failed", file=sys.stderr)


if __name__ == "__main__":
    try:
        publish()
    except Exception as exc:
        status = getattr(getattr(exc, "resp", None), "status", None)
        if status in (401, 403):
            print("PLAY_PUBLISH_BLOCKED=PERMISSIONS_OR_AUTH", file=sys.stderr)
        else:
            print("PLAY_PUBLISH_BLOCKED=" + str(exc)[:350], file=sys.stderr)
        raise SystemExit(1)
