#!/usr/bin/env python3
"""Publish RivoScan 0.46.0 (versionCode 215) to Google Play Production via Android Publisher API v3.

Performs atomically inside one Play edit:
1. edits.bundles.upload   -> signed RivoScan-0.46.0-ALL-SUPPORTED-ANDROID-PLAY.aab (SHA-1 verified)
2. edits.tracks.update    -> production track, status=completed, 7-language release notes
3. edits.listings.update  -> ASO title/short/full descriptions across all 7 locales
4. edits.images.upload    -> 512x512 icon, localized 1024x500 feature graphics (en-US, ar, fr-FR),
                             8x 1080x1920 phone screenshots (en-US, ar, fr-FR),
                             4x 1080x1920 7-inch & 4x 1536x2560 10-inch tablet screenshots
5. edits.validate + edits.commit (changesNotSentForReview=False)
"""
import argparse
import base64
import hashlib
import json
import os
import sys
from pathlib import Path

import httplib2
from PIL import Image
from google.oauth2 import service_account
from google_auth_httplib2 import AuthorizedHttp
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

PACKAGE = "com.ribhlab.rivoscan"
EXPECTED_CODE = "215"
EXPECTED_VERSION = "0.46.0"
AAB_NAME = "RivoScan-0.46.0-ALL-SUPPORTED-ANDROID-PLAY.aab"
EXPECTED_SHA256 = os.environ.get(
    "RIVO_VERIFIED_SHA256",
    "21185a9735431ff41d9c1f1c0894517c8f58b34e94f6088c8f0a1e990189f7df",
).lower()
EXPECTED_SIZE = int(os.environ.get("RIVO_VERIFIED_SIZE", "82956848"))
CONFIRM = "PUBLISH_RIVOSCAN_0460_PRODUCTION_FULL"
ASSETS = Path(__file__).resolve().parent / "store-listings" / "rivoscan-0460"


def load_credentials():
    raw = os.environ.get("GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", "").strip()
    if not raw:
        raise ValueError("Missing GOOGLE_PLAY_SERVICE_ACCOUNT_JSON secret")
    if raw.startswith("{"):
        info = json.loads(raw)
    else:
        info = json.loads(base64.b64decode(raw).decode("utf-8"))
    if info.get("type") != "service_account" or not info.get("private_key"):
        raise ValueError("Invalid Google Play service account JSON")
    return service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/androidpublisher"]
    )


def verify_png(path: Path, expected_size: tuple[int, int]):
    if not path.is_file():
        raise FileNotFoundError(f"Missing store image: {path}")
    with Image.open(path) as im:
        if im.format != "PNG" or im.size != expected_size:
            raise ValueError(f"Invalid PNG {path.name}: got {im.format} {im.size}, expected {expected_size}")


def verify_assets(assets_dir: Path) -> dict:
    aso_path = assets_dir / "aso-listings-0460.json"
    aso = json.loads(aso_path.read_text("utf-8"))
    assert aso["packageName"] == PACKAGE
    assert str(aso["versionCode"]) == EXPECTED_CODE
    for lang, item in aso["listings"].items():
        assert 1 <= len(item["title"]) <= 30, (lang, "title")
        assert 1 <= len(item["shortDescription"]) <= 80, (lang, "shortDescription")
        assert 1 <= len(item["fullDescription"]) <= 4000, (lang, "fullDescription")
        assert 1 <= len(aso["releaseNotes"][lang]) <= 500, (lang, "releaseNotes")
    verify_png(assets_dir / "icon-512x512.png", (512, 512))
    for loc in ("en-US", "ar", "fr-FR"):
        verify_png(assets_dir / loc / "feature-graphic.png", (1024, 500))
        for i in range(1, 9):
            verify_png(assets_dir / loc / f"phone-0{i}.png", (1080, 1920))
    for i in range(1, 5):
        verify_png(assets_dir / "tablet-7inch" / f"tablet-7inch-0{i}.png", (1080, 1920))
        verify_png(assets_dir / "tablet-10inch" / f"tablet-10inch-0{i}.png", (1536, 2560))
    return aso


def verify_aab(aab: Path):
    if not aab.is_file():
        raise FileNotFoundError(f"Missing signed AAB: {aab}")
    if EXPECTED_SIZE > 0 and aab.stat().st_size != EXPECTED_SIZE:
        raise ValueError(f"AAB size mismatch: {aab.stat().st_size} != {EXPECTED_SIZE}")
    digest = hashlib.file_digest(aab.open("rb"), "sha256").hexdigest()
    if digest != EXPECTED_SHA256:
        raise ValueError(f"AAB SHA-256 mismatch: {digest} != {EXPECTED_SHA256}")
    print("RIVOSCAN_0460_AAB_VERIFIED=" + json.dumps({"name": aab.name, "size": aab.stat().st_size, "sha256": digest}), flush=True)


def replace_images(edits, eid: str, language: str, image_type: str, files: list[Path]):
    kw = {"packageName": PACKAGE, "editId": eid, "language": language, "imageType": image_type}
    edits.images().deleteall(**kw).execute(num_retries=4)
    for f in files:
        res = edits.images().upload(
            **kw, media_body=MediaFileUpload(str(f), mimetype="image/png", resumable=False)
        ).execute(num_retries=4)
        if not res.get("image", {}).get("id"):
            raise RuntimeError(f"Upload failed for {language}/{image_type}/{f.name}")
    saved = edits.images().list(**kw).execute(num_retries=4).get("images", [])
    if len(saved) != len(files):
        raise RuntimeError(f"Count mismatch for {language}/{image_type}: {len(saved)} != {len(files)}")
    print(f"UPLOADED_IMAGES {language} {image_type}: {len(saved)}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--aab", type=Path, required=True)
    parser.add_argument("--assets-dir", type=Path, default=ASSETS)
    parser.add_argument("--confirm", required=True)
    parser.add_argument("--track", default="production")
    args = parser.parse_args()
    if args.confirm != CONFIRM:
        raise ValueError("Explicit confirmation token required")

    assets_dir = args.assets_dir.resolve()
    verify_aab(args.aab)
    aso = verify_assets(assets_dir)

    transport = httplib2.Http(timeout=300)
    transport.redirect_codes = transport.redirect_codes - {308}
    service = build(
        "androidpublisher",
        "v3",
        http=AuthorizedHttp(load_credentials(), http=transport),
        cache_discovery=False,
    )
    edits = service.edits()
    eid = edits.insert(packageName=PACKAGE, body={}).execute()["id"]
    committed = False
    try:
        # 1. Upload signed AAB (or reuse identical 215 bundle)
        bundles = edits.bundles().list(packageName=PACKAGE, editId=eid).execute().get("bundles", [])
        existing = next((b for b in bundles if str(b.get("versionCode")) == EXPECTED_CODE), None)
        if existing is None:
            media = MediaFileUpload(str(args.aab), mimetype="application/octet-stream", resumable=True, chunksize=8 * 1024 * 1024)
            req = edits.bundles().upload(packageName=PACKAGE, editId=eid, media_body=media)
            resp = None
            while resp is None:
                prog, resp = req.next_chunk(num_retries=5)
                if prog:
                    print(f"AAB_UPLOAD_PROGRESS={prog.progress():.0%}", flush=True)
            if str(resp.get("versionCode")) != EXPECTED_CODE:
                raise RuntimeError(f"Unexpected versionCode {resp.get('versionCode')}")
            print("RIVOSCAN_0460_BUNDLE_UPLOADED=215", flush=True)
        else:
            print("RIVOSCAN_0460_BUNDLE_REUSED=215", flush=True)

        # 2. Update Production track with multilingual release notes
        release = {
            "name": aso["releaseName"],
            "status": "completed",
            "versionCodes": [EXPECTED_CODE],
            "releaseNotes": [{"language": lang, "text": txt} for lang, txt in aso["releaseNotes"].items()],
        }
        edits.tracks().update(
            packageName=PACKAGE,
            editId=eid,
            track=args.track,
            body={"track": args.track, "releases": [release]},
        ).execute()
        print(f"RIVOSCAN_0460_TRACK_UPDATED={args.track}", flush=True)

        # 3. Update ASO Store Listings across all 7 locales
        for lang, listing in aso["listings"].items():
            edits.listings().update(
                packageName=PACKAGE,
                editId=eid,
                language=lang,
                body={
                    "language": lang,
                    "title": listing["title"],
                    "shortDescription": listing["shortDescription"],
                    "fullDescription": listing["fullDescription"],
                },
            ).execute(num_retries=3)
            print(f"RIVOSCAN_0460_LISTING_UPDATED={lang}", flush=True)

        # 4. Upload App Icon, Feature Graphics, Phone & Tablet Screenshots
        replace_images(edits, eid, "en-US", "icon", [assets_dir / "icon-512x512.png"])
        for loc in ("en-US", "ar", "fr-FR"):
            replace_images(edits, eid, loc, "featureGraphic", [assets_dir / loc / "feature-graphic.png"])
            replace_images(edits, eid, loc, "phoneScreenshots", [assets_dir / loc / f"phone-0{i}.png" for i in range(1, 9)])
        replace_images(edits, eid, "en-US", "sevenInchScreenshots", [assets_dir / "tablet-7inch" / f"tablet-7inch-0{i}.png" for i in range(1, 5)])
        replace_images(edits, eid, "en-US", "tenInchScreenshots", [assets_dir / "tablet-10inch" / f"tablet-10inch-0{i}.png" for i in range(1, 5)])

        # 5. Validate & Commit for Google Play review
        edits.validate(packageName=PACKAGE, editId=eid).execute()
        edits.commit(
            packageName=PACKAGE,
            editId=eid,
            changesNotSentForReview=False,
        ).execute()
        committed = True
        print(
            "RIVOSCAN_0460_PRODUCTION_COMMITTED="
            + json.dumps(
                {
                    "package": PACKAGE,
                    "versionName": EXPECTED_VERSION,
                    "versionCode": int(EXPECTED_CODE),
                    "track": args.track,
                    "localesUpdated": list(aso["listings"].keys()),
                    "imagesUploaded": {
                        "icon": 1,
                        "featureGraphics": 3,
                        "phoneScreenshots": 24,
                        "sevenInchScreenshots": 4,
                        "tenInchScreenshots": 4,
                    },
                    "submittedForReview": True,
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
    finally:
        if not committed:
            try:
                edits.delete(packageName=PACKAGE, editId=eid).execute()
            except Exception:
                pass


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(
            "RIVOSCAN_0460_PRODUCTION_FAILED="
            + json.dumps({"error": type(exc).__name__, "details": str(exc)[:500]}),
            file=sys.stderr,
            flush=True,
        )
        sys.exit(1)
