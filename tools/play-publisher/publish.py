#!/usr/bin/env python3
"""Safely upload a signed Android App Bundle to an existing Google Play app.

The default is a draft in the internal testing track. Nothing is published
without an explicit --status completed, and production needs another gate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

PACKAGE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+$")
LANGUAGE = re.compile(r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")
TRACKS = ("internal", "alpha", "beta", "production")
STATUSES = ("draft", "completed")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aab", required=True, type=Path, help="Signed .aab from an existing Play Console app")
    parser.add_argument("--package", required=True, help="Existing Android applicationId")
    parser.add_argument("--track", choices=TRACKS, default="internal")
    parser.add_argument("--status", choices=STATUSES, default="draft")
    parser.add_argument("--name", default="", help="Optional release name")
    parser.add_argument("--notes", default="", help="What is new (max 500 characters)")
    parser.add_argument("--language", default="en-US", help="BCP-47 locale for notes")
    parser.add_argument("--confirm-production", default="", help="Must equal PUBLISH for a completed production release")
    parser.add_argument("--expected-version-code", type=int, default=None,
                        help="Reject a signed bundle if Google Play reads another versionCode")
    parser.add_argument("--phone-screenshots-dir", type=Path, default=None,
                        help="Optional eight verified real app screenshots; publish atomically with AAB")
    parser.add_argument("--phone-screenshots-locale", default="en-US")
    parser.add_argument("--feature-graphic", type=Path, default=None,
                        help="Optional real RivoSticker 2.0.3 English feature graphic, 1024x500 PNG")
    parser.add_argument("--dry-run", action="store_true", help="Validate only; do not call Play API")
    return parser


def validate(args: argparse.Namespace) -> Path:
    if not PACKAGE.fullmatch(args.package):
        raise ValueError("Invalid Android package name")
    if args.aab.suffix.lower() != ".aab" or not args.aab.is_file():
        raise ValueError("A signed .aab file must exist")
    if args.aab.stat().st_size == 0:
        raise ValueError("AAB file is empty")
    if not LANGUAGE.fullmatch(args.language):
        raise ValueError("Invalid release notes language")
    if len(args.notes) > 500:
        raise ValueError("Release notes must be 500 characters or fewer")
    if len(args.name) > 80:
        raise ValueError("Release name must be 80 characters or fewer")
    if args.track == "production" and args.status == "completed" and args.confirm_production != "PUBLISH":
        raise ValueError("Publishing to production requires --confirm-production PUBLISH")
    if args.expected_version_code is not None and args.expected_version_code < 1:
        raise ValueError("Invalid expected versionCode")
    if args.phone_screenshots_dir is not None:
        if (args.package, args.expected_version_code) not in REAL_PHONE_PROFILES:
            raise ValueError("Screenshots require an approved exact package/version pair")
        if not LANGUAGE.fullmatch(args.phone_screenshots_locale):
            raise ValueError("Invalid screenshot locale")
        verify_phone_gallery(args.phone_screenshots_dir, args.package, args.expected_version_code)
    if args.feature_graphic is not None:
        if (args.package, args.expected_version_code) != ("com.ribhlab.rivosticker", 12):
            raise ValueError("Feature graphic upload is restricted to verified RivoSticker code12")
        verify_feature_graphic(args.feature_graphic)
    return args.aab.resolve()


# Native screenshot source identities are pinned to avoid uploading a different
# app's imagery through a generic Google Play publishing action.
REAL_PHONE_PROFILES = {
    ("com.rivocaption.editor", 30): ("0.4.16", "rivocaption-057"),
    ("com.ribhlab.rivosticker", 12): ("2.0.3", "rivosticker-203"),
}


def verify_phone_gallery(directory: Path,
                         package: str = "com.rivocaption.editor",
                         version_code: int = 30) -> list[Path]:
    """Fail closed on missing, duplicate, forged or wrong-version Play images."""
    from PIL import Image, ImageStat

    profile = REAL_PHONE_PROFILES.get((package, version_code))
    if profile is None:
        raise ValueError("Unsupported app/version for real screenshot gallery")
    version, basename = profile
    identity = directory / "marketing-identity.json"
    if not identity.is_file():
        raise ValueError("Missing real Android screenshot provenance manifest")
    meta = json.loads(identity.read_text("utf-8"))
    if (meta.get("source") != "native Android screenshots"
            or meta.get("versionCode") != version_code
            or meta.get("version") != version
            or meta.get("package") not in (None, package)):
        raise ValueError("Wrong screenshot source, package, or release version")
    rows = meta.get("screens")
    expected = [f"{basename}-{i:02d}.png" for i in range(1, 9)]
    if not isinstance(rows, list) or [x.get("file") for x in rows] != expected:
        raise ValueError("Expected eight genuine, ordered screenshot files")
    files = []
    hashes = set()
    for item in rows:
        f = directory / item["file"]
        if not f.is_file() or not (20000 <= f.stat().st_size <= 8_000_000):
            raise ValueError("Missing or invalid store image " + item["file"])
        raw_sha = hashlib.sha256(f.read_bytes()).hexdigest()
        if raw_sha != item.get("store_sha256") or raw_sha in hashes:
            raise ValueError("Screenshot checksum mismatch or duplicate")
        if not item.get("native_sha256") or not item.get("original_frame_preserved"):
            raise ValueError("Unverified native Android source")
        with Image.open(f) as im:
            if im.format != "PNG" or im.size != (1080, 1920):
                raise ValueError("Google Play phone screenshot must be 1080x1920 PNG")
            if max(ImageStat.Stat(im.convert("RGB").resize((90, 160))).stddev) < 10:
                raise ValueError("Blank or uniform screenshot")
        hashes.add(raw_sha)
        files.append(f)
    return files


def verify_feature_graphic(path: Path) -> Path:
    """Validate RivoSticker's English promotional artwork before editing Play."""
    from PIL import Image
    if not path.is_file() or not (20000 <= path.stat().st_size <= 15_000_000):
        raise ValueError("Feature graphic missing or invalid file size")
    with Image.open(path) as im:
        if im.format != "PNG" or im.size != (1024, 500):
            raise ValueError("Feature graphic must be a 1024x500 PNG")
        im.verify()
    return path


def get_credentials():
    from google.oauth2 import service_account

    secret = os.environ.get("GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", "").strip()
    if not secret:
        raise ValueError("Missing GOOGLE_PLAY_SERVICE_ACCOUNT_JSON Actions secret")
    try:
        credentials_info = json.loads(secret)
    except json.JSONDecodeError as exc:
        raise ValueError("GOOGLE_PLAY_SERVICE_ACCOUNT_JSON must be valid JSON") from exc
    if credentials_info.get("type") != "service_account":
        raise ValueError("GOOGLE_PLAY_SERVICE_ACCOUNT_JSON must contain service account credentials")
    return service_account.Credentials.from_service_account_info(
        credentials_info,
        scopes=["https://www.googleapis.com/auth/androidpublisher"],
    )


def get_target_track(edits, package: str, edit_id: str, requested: str) -> tuple[str, list[dict]]:
    """Resolve the internal/qa alias against actual Play tracks."""
    result = edits.tracks().list(packageName=package, editId=edit_id).execute()
    known = {
        item["track"]: item.get("releases", [])
        for item in result.get("tracks", [])
        if item.get("track")
    }
    if requested == "internal":
        # Google's current public docs call the internal track "qa".
        # Some existing API integrations use the legacy "internal" name.
        track = next((name for name in ("qa", "internal") if name in known), "qa")
    else:
        track = requested
    return track, known.get(track, [])


def build_releases(args: argparse.Namespace, code: str, existing: list[dict]) -> list[dict]:
    """Keep existing serving releases intact when preparing a new draft."""
    release = {"status": args.status, "versionCodes": [str(code)]}
    if args.name:
        release["name"] = args.name
    if args.notes:
        release["releaseNotes"] = [{"language": args.language, "text": args.notes}]

    if args.status == "draft":
        if any(item.get("status") == "draft" for item in existing):
            raise ValueError("An existing draft already occupies this track; resolve it in Play Console first")
        return [*existing, release]

    # A completed release replaces the serving version. Never silently override
    # a staged, halted, or drafted release, or a multi-APK compatibility setup.
    if any(item.get("status") != "completed" for item in existing):
        raise ValueError("Track contains a draft, staged, or halted release; review in Play Console first")
    if any(len(item.get("versionCodes", [])) > 1 for item in existing):
        raise ValueError("Existing multi-APK release requires manual review in Play Console")
    return [release]


def upload(args: argparse.Namespace, aab: Path) -> dict:
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    if args.phone_screenshots_dir is not None or args.feature_graphic is not None:
        # Proven Production transport from RivoSticker 2.0.0. HTTP 308 is a
        # resumable-upload acknowledgement, not an ordinary redirect.
        import httplib2
        from google_auth_httplib2 import AuthorizedHttp
        transport = httplib2.Http(timeout=300)
        transport.redirect_codes = transport.redirect_codes - {308}
        client = build("androidpublisher", "v3",
                       http=AuthorizedHttp(get_credentials(), http=transport),
                       cache_discovery=False)
    else:
        client = build("androidpublisher", "v3",
                       credentials=get_credentials(), cache_discovery=False)
    edits = client.edits()
    edit_id = edits.insert(packageName=args.package, body={}).execute()["id"]
    committed = False
    try:
        target_track, existing = get_target_track(edits, args.package, edit_id, args.track)
        # Check for conflicts before we upload the signed AAB.
        if args.status == "draft" and any(r.get("status") == "draft" for r in existing):
            raise ValueError("Track already has a draft release; resolve it in Play Console")
        if args.status == "completed":
            if any(r.get("status") != "completed" for r in existing):
                raise ValueError("Track contains staged, halted or draft releases; resolve them in Play Console")
            if any(len(r.get("versionCodes", [])) > 1 for r in existing):
                raise ValueError("Existing multi-APK configuration requires manual review")

        media = MediaFileUpload(str(aab), mimetype="application/octet-stream",
                                resumable=True, chunksize=8 * 1024 * 1024)
        req = edits.bundles().upload(
            packageName=args.package, editId=edit_id, media_body=media,
        )
        bundle = None
        while bundle is None:
            progress, bundle = req.next_chunk(num_retries=4)
            if progress is not None:
                print("SIGNED_AAB_UPLOAD_PERCENT=" +
                      str(round(progress.progress() * 100)), flush=True)
        code = str(bundle["versionCode"])
        if args.expected_version_code is not None and code != str(args.expected_version_code):
            raise ValueError("Uploaded AAB versionCode differs from the approved release")
        releases = build_releases(args, code, existing)
        edits.tracks().update(
            packageName=args.package, editId=edit_id,
            track=target_track, body={"track": target_track, "releases": releases},
        ).execute()
        if args.phone_screenshots_dir is not None:
            locale = args.phone_screenshots_locale
            files = verify_phone_gallery(args.phone_screenshots_dir, args.package, args.expected_version_code)
            kw = {"packageName": args.package, "editId": edit_id,
                  "language": locale, "imageType": "phoneScreenshots"}
            langs = {x["language"] for x in edits.listings().list(
                packageName=args.package, editId=edit_id,
            ).execute().get("listings", [])}
            if locale not in langs:
                raise ValueError("Google Play locale not available: " + locale)
            edits.images().deleteall(**kw).execute(num_retries=4)
            for f in files:
                result = edits.images().upload(
                    **kw,
                    media_body=MediaFileUpload(str(f), mimetype="image/png", resumable=False)
                ).execute(num_retries=4)
                if not result.get("image", {}).get("id"):
                    raise RuntimeError("Google Play did not accept screenshot: " + f.name)
            saved = edits.images().list(**kw).execute(num_retries=4).get("images", [])
            if len(saved) != len(files):
                raise RuntimeError("Google Play screenshot count mismatch")
            print("EIGHT_GENUINE_PLAY_SCREENSHOTS_READY_IN_SAME_EDIT=TRUE",
                  flush=True)
        if args.feature_graphic is not None:
            graphic = verify_feature_graphic(args.feature_graphic)
            kw_graphic = {"packageName": args.package, "editId": edit_id,
                          "language": args.phone_screenshots_locale,
                          "imageType": "featureGraphic"}
            edits.images().deleteall(**kw_graphic).execute(num_retries=4)
            result = edits.images().upload(
                **kw_graphic,
                media_body=MediaFileUpload(str(graphic), mimetype="image/png", resumable=False)
            ).execute(num_retries=4)
            if not result.get("image", {}).get("id"):
                raise RuntimeError("Google Play did not accept the feature graphic")
            if len(edits.images().list(**kw_graphic).execute(num_retries=4).get("images", [])) != 1:
                raise RuntimeError("Google Play feature graphic confirmation failed")
            print("RIVOSTICKER_203_EN_FEATURE_GRAPHIC_READY_IN_SAME_EDIT=TRUE", flush=True)
        # Google's default cancels any ongoing review. NEVER use that default:
        # the current review must finish before this edit can be committed.
        commit_kwargs = dict(
            packageName=args.package, editId=edit_id,
            changesInReviewBehavior="ERROR_IF_IN_REVIEW",
        )
        # Production code30 must be submitted for review, not parked as
        # 'Changes not yet sent for review'; retain safety if review is underway.
        if (args.package, args.expected_version_code) in REAL_PHONE_PROFILES:
            commit_kwargs["changesNotSentForReview"] = False
        edits.commit(**commit_kwargs).execute()
        committed = True
        return {"package": args.package, "track": target_track,
                "status": args.status, "versionCode": code,
                "screenshotCount": 8 if args.phone_screenshots_dir is not None else 0,
                "featureGraphicUpdated": args.feature_graphic is not None}
    finally:
        if not committed:
            try:
                edits.delete(packageName=args.package, editId=edit_id).execute()
            except Exception:
                print("CLEANUP_WARNING: an uncommitted Play edit could not be deleted",
                      file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        aab = validate(args)
        if args.dry_run:
            print(f"PREVIEW ONLY | {args.package} | {args.track} | {args.status} | {aab.name}")
            return 0
        result = upload(args, aab)
        print("Committed Play API edit:", json.dumps(result, ensure_ascii=False))
        print("Google may still require Play Console review/approval; check Console status.")
        return 0
    except Exception as exc:
        print(f"Publisher failed: {type(exc).__name__}: {str(exc)[:350]}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
