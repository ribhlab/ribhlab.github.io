#!/usr/bin/env python3
"""RivoCaption code30: replace Play graphics with AI campaign art around authentic app screens.

Media-only Google Play edit: never upload AAB, change release track, or alter application data.
"""
from __future__ import annotations
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import zipfile

import httplib2
import requests
from google_auth_httplib2 import AuthorizedHttp
from google.auth.transport.requests import AuthorizedSession
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from publish import get_credentials

PKG = "com.rivocaption.editor"
LOCALE = "en-US"
ROOT = Path("tools/play-publisher/assets")
POSTER_ZIP = ROOT / "rivocaption-ai-posters-20261202.zip"
FEATURE = ROOT / "rivocaption-ai-feature-20261202.jpg"
OUT = Path("rivocaption-ai-refreshed")
APPROVAL_ENV = "RIVOCAPTION_AI_PHOTOS_APPROVED"
APPROVAL = "PUBLISH_MEDIA_ONLY_CODE30"

def validate_assets():
    if not POSTER_ZIP.is_file() or POSTER_ZIP.stat().st_size < 500_000:
        raise RuntimeError("AI artwork archive is missing")
    if not FEATURE.is_file():
        raise RuntimeError("New feature graphic is missing")
    with Image.open(FEATURE) as img:
        if img.format != "JPEG" or img.size != (1024, 500):
            raise RuntimeError("Feature graphic must be JPG 1024x500")
    names = [f"RivoCaption_AI_{i:02d}.jpg" for i in range(1, 9)]
    with zipfile.ZipFile(POSTER_ZIP) as z:
        if sorted(z.namelist()) != sorted(names):
            raise RuntimeError("Expected exactly eight AI artworks")
        for name in names:
            with Image.open(io.BytesIO(z.read(name))) as im:
                if im.format != "JPEG" or im.size != (941, 1672):
                    raise RuntimeError("Invalid poster " + name)
    return names

def get_real_screens(edits, common, creds):
    """Use CI-proven actual Android frames, never small Play CDN thumbnails."""
    from publish import verify_phone_gallery
    src = Path("native-057")
    files = verify_phone_gallery(src)
    meta = json.loads((src / "marketing-identity.json").read_text("utf-8"))
    capture = json.loads((src / "capture-identity.json").read_text("utf-8"))
    if capture.get("package") != "com.rivocaption.editor.storecapture":
        raise RuntimeError("The original screenshots are not from the RivoCaption Android test package")
    if capture.get("capture") != "adb exec-out screencap -p":
        raise RuntimeError("The screenshot capture method is not native Android ADB")
    source_hashes = set(capture.get("sha256", {}).values())
    if not all(row["native_sha256"] in source_hashes for row in meta.get("screens", [])):
        raise RuntimeError("Native Android screenshot hashes differ from captured raw frames")
    response = edits.images().list(
        **common, language=LOCALE, imageType="phoneScreenshots"
    ).execute(num_retries=4)
    if len(response.get("images", [])) != 8:
        raise RuntimeError("The Play listing no longer has the expected eight screenshots")
    screens = []
    hashes = set()
    for i, f in enumerate(files):
        raw = f.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest in hashes:
            raise RuntimeError("Duplicate genuine native Android screenshot")
        hashes.add(digest)
        with Image.open(io.BytesIO(raw)) as original:
            im = original.convert("RGB")
        if im.size != (1080, 1920):
            raise RuntimeError("CI-captured Android frame is not native 1080x1920")
        screens.append((im, digest))
        print(f"CI_VERIFIED_NATIVE_ANDROID_SHOT_{i+1}=PASS", flush=True)
    return screens

def compose(art: Image.Image, screen: Image.Image) -> Image.Image:
    """Keep the AI's headline/background, replace its *invented* UI by a real app view."""
    art = art.convert("RGBA")
    # Native RivoCaption screenshots replace the entire hypothetical phone mockup.
    shadow = Image.new("RGBA", art.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(shadow)
    d.rounded_rectangle((171, 409, 766, 1550), radius=79, fill=(9, 2, 22, 235))
    shadow = shadow.filter(ImageFilter.GaussianBlur(13))
    art = Image.alpha_composite(art, shadow)
    d = ImageDraw.Draw(art)
    d.rounded_rectangle((174, 402, 767, 1546), radius=79,
                        fill=(12, 9, 27, 255), outline=(224, 192, 255, 255), width=5)
    d.rounded_rectangle((181, 411, 760, 1537), radius=74,
                        fill=(24, 16, 41, 255), outline=(135, 103, 185, 255), width=3)
    # Size 550x978 preserves the original Android 9:16 screen without clipping labels.
    viewport_w = 542
    scaled_h = int(round(viewport_w * screen.height / screen.width))
    if scaled_h > 1010:
        # Very tall device sources are fitted (never cropped).
        scaled_h = 1010
        viewport_w = int(round(scaled_h * screen.width / screen.height))
    image = screen.resize((viewport_w, scaled_h), Image.Resampling.LANCZOS).convert("RGBA")
    center_x, center_y = 470, 975
    x = center_x - viewport_w // 2
    y = center_y - scaled_h // 2
    mask = Image.new("L", (viewport_w, scaled_h))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, viewport_w-1, scaled_h-1),
                                          radius=22, fill=255)
    art.paste(image, (x, y), mask)
    d = ImageDraw.Draw(art)
    d.rounded_rectangle((x-2, y-2, x+viewport_w+2, y+scaled_h+2),
                        radius=24, outline=(205, 174, 246, 255), width=3)
    # Android photo remains genuinely native; only surrounding marketing art is generative.
    out = art.convert("RGB").resize((1080, 1920), Image.Resampling.LANCZOS)
    return out

def refresh():
    if os.environ.get(APPROVAL_ENV) != APPROVAL:
        raise RuntimeError("Explicit media-only publishing gate is missing")
    names = validate_assets()
    creds = get_credentials()
    transport = httplib2.Http(timeout=300)
    transport.redirect_codes = transport.redirect_codes - {308}
    service = build("androidpublisher", "v3",
                    http=AuthorizedHttp(creds, http=transport),
                    cache_discovery=False)
    edits = service.edits()
    edit_id = edits.insert(packageName=PKG, body={}).execute()["id"]
    common = {"packageName": PKG, "editId": edit_id}
    committed = False
    try:
        track = edits.tracks().get(**common, track="production").execute()
        releases = track.get("releases", [])
        if not any(
            r.get("status") == "completed" and "30" in [
                str(c) for c in r.get("versionCodes", [])
            ] for r in releases
        ):
            raise RuntimeError("Cannot refresh images: code30 is not completed on Production")
        current = edits.listings().list(**common).execute().get("listings", [])
        if LOCALE not in {l.get("language") for l in current}:
            raise RuntimeError("en-US Play listing is missing")
        originals = get_real_screens(edits, common, creds)
        OUT.mkdir(exist_ok=True)
        new_files = []
        proofs = []
        with zipfile.ZipFile(POSTER_ZIP) as z:
            for i, name in enumerate(names):
                with Image.open(io.BytesIO(z.read(name))) as poster:
                    im = compose(poster, originals[i][0])
                dest = OUT / f"RivoCaption-AI-English-Real-UI-{i+1:02d}.png"
                im.save(dest, "PNG", optimize=True)
                if not 40_000 <= dest.stat().st_size <= 8_000_000:
                    raise RuntimeError("Generated Play image rejected for size " + name)
                proofs.append({
                    "file": dest.name,
                    "native_google_play_source_sha256": originals[i][1],
                    "ai_poster_sha256": hashlib.sha256(z.read(name)).hexdigest(),
                    "new_store_sha256": hashlib.sha256(dest.read_bytes()).hexdigest()
                })
                new_files.append(dest)
        (OUT / "native-and-ai-provenance.json").write_text(
            json.dumps(proofs, indent=2), encoding="utf-8"
        )
        if len({p["new_store_sha256"] for p in proofs}) != 8:
            raise RuntimeError("Duplicate generated art output")
        print("AI_CAMPAIGN_WITH_EIGHT_AUTHENTIC_ANDROID_UI_FRAMES=PASS", flush=True)
        # All uploads occur in the same Play edit. Commit is atomic; failure discards edits.
        for typ, media_files, mimetype in (
            ("phoneScreenshots", new_files, "image/png"),
            ("featureGraphic", [FEATURE], "image/jpeg")
        ):
            kwargs = {**common, "language": LOCALE, "imageType": typ}
            edits.images().deleteall(**kwargs).execute(num_retries=4)
            for f in media_files:
                response = edits.images().upload(
                    **kwargs,
                    media_body=MediaFileUpload(str(f), mimetype=mimetype, resumable=False)
                ).execute(num_retries=4)
                if not response.get("image", {}).get("id"):
                    raise RuntimeError("Play refused image " + f.name)
            saved = edits.images().list(**kwargs).execute(num_retries=4).get("images", [])
            if len(saved) != len(media_files):
                raise RuntimeError("Play image count mismatch: " + typ)
            print(f"AI_PLAY_IMAGES_UPLOADED_{typ}={len(saved)}", flush=True)
        edits.commit(
            **common, changesInReviewBehavior="ERROR_IF_IN_REVIEW",
            changesNotSentForReview=False
        ).execute(num_retries=2)
        committed = True
        print("RIVOCAPTION_AI_IMAGES_EDIT_COMMITTED=TRUE", flush=True)
        print("KEEP_EXISTING_AAB_VERSION_CODE=30", flush=True)
    finally:
        if not committed:
            try:
                edits.delete(**common).execute()
            except Exception:
                print("WARNING: uncommitted Google Play edit cleanup was not confirmed", file=sys.stderr)

if __name__ == "__main__":
    try:
        refresh()
    except Exception as exc:
        status = getattr(getattr(exc, "resp", None), "status", None)
        if status in (401, 403):
            print("PLAY_MEDIA_REFRESH_BLOCKED=AUTH_OR_PERMISSIONS", file=sys.stderr)
        else:
            print(f"PLAY_MEDIA_REFRESH_BLOCKED={type(exc).__name__}: {str(exc)[:280]}", file=sys.stderr)
        raise SystemExit(1)
