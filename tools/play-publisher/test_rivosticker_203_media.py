"""Safety tests for RivoSticker 2.0.3 (code 12) Play Store media uploads."""
import hashlib
import importlib.util
import json
import random
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

spec = importlib.util.spec_from_file_location(
    "publisher_rivosticker_203", Path(__file__).with_name("publish.py")
)
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)


class RivoStickerMediaTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.bundle = self.base / "unsigned-test-placeholder.aab"
        self.bundle.write_bytes(b"test-validation-only")

    def tearDown(self):
        self.temp.cleanup()

    def test_wrong_version_or_app_cannot_replace_store_media(self):
        args = publisher.build_parser().parse_args([
            "--aab", str(self.bundle), "--package", "com.ribhlab.rivosticker",
            "--expected-version-code", "11", "--phone-screenshots-dir", str(self.base),
        ])
        with self.assertRaisesRegex(ValueError, "approved exact package/version"):
            publisher.validate(args)
        args = publisher.build_parser().parse_args([
            "--aab", str(self.bundle), "--package", "com.ribhlab.rivosticker",
            "--expected-version-code", "11", "--feature-graphic", str(self.base / "graphic.png"),
        ])
        with self.assertRaisesRegex(ValueError, "restricted"):
            publisher.validate(args)

    def test_english_feature_graphic_must_be_correct_1024x500_png(self):
        graphic = self.base / "feature.png"
        Image.new("RGB", (1024, 500), "#8b5cf6").save(graphic)
        # Too little information should be considered an invalid marketing image.
        with self.assertRaisesRegex(ValueError, "size"):
            publisher.verify_feature_graphic(graphic)
        image = Image.new("RGB", (1024, 500), "#8b5cf6")
        draw = ImageDraw.Draw(image)
        rng = random.Random(203)
        for i in range(2800):
            x = rng.randrange(1024)
            y = rng.randrange(500)
            c = (rng.randrange(256), rng.randrange(256), rng.randrange(256))
            draw.rectangle((x, y, min(x + 7, 1023), min(y + 7, 499)), fill=c)
        image.save(graphic)
        self.assertEqual(publisher.verify_feature_graphic(graphic), graphic)
        Image.new("RGB", (1000, 500), "#8b5cf6").save(graphic)
        with self.assertRaises(ValueError):
            publisher.verify_feature_graphic(graphic)

    def test_eight_ordered_distinct_native_screenshot_manifest(self):
        shots = self.base / "real-shots"
        shots.mkdir()
        items = []
        for index in range(1, 9):
            rng = random.Random(index + 200)
            image = Image.new("RGB", (1080, 1920), "#eee8ff")
            draw = ImageDraw.Draw(image)
            for _ in range(2000):
                x = rng.randrange(1080)
                y = rng.randrange(1920)
                color = (rng.randrange(256), rng.randrange(256), rng.randrange(256))
                draw.rectangle((x, y, min(1079, x + 9), min(1919, y + 9)), fill=color)
            name = f"rivosticker-203-{index:02d}.png"
            path = shots / name
            image.save(path)
            items.append({
                "file": name, "store_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "native_sha256": "fixture-original-frame-" + str(index),
                "original_frame_preserved": True,
            })
        manifest = {"source": "native Android screenshots", "package": "com.ribhlab.rivosticker",
                    "version": "2.0.3", "versionCode": 12, "screens": items}
        (shots / "marketing-identity.json").write_text(json.dumps(manifest), "utf-8")
        verified = publisher.verify_phone_gallery(shots, "com.ribhlab.rivosticker", 12)
        self.assertEqual(len(verified), 8)
        with self.assertRaisesRegex(ValueError, "Wrong screenshot source"):
            publisher.verify_phone_gallery(shots, "com.ribhlab.rivosticker", 11)
        items[1]["store_sha256"] = items[0]["store_sha256"]
        (shots / "marketing-identity.json").write_text(json.dumps(manifest), "utf-8")
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            publisher.verify_phone_gallery(shots, "com.ribhlab.rivosticker", 12)


if __name__ == "__main__":
    unittest.main()
