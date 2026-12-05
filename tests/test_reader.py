import json
from io import BytesIO
from pathlib import Path
import shutil
import unittest
from unittest.mock import Mock, patch

from PIL import Image, ImageFilter
from streamlit.testing.v1 import AppTest

from review_dashboard import practice_image
from utils.ai_summary import validated_index, select_use_excerpt
from utils.drug_api import fetch_label, product_details, search_products
from utils.auto_crop import detect_label_area
from utils.ocr_utils import open_package_photo, original_box, read_package
from utils.report import create_text_report

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "samples/ibuprofen.json").read_text())


class GuardrailTests(unittest.TestCase):
    def test_crop_uses_upright_original_coordinates(self):
        image = Image.new("RGB", (1600, 800), "white")
        exif = image.getexif()
        exif[274] = 6
        out = BytesIO()
        image.save(out, "JPEG", exif=exif)
        upright = open_package_photo(out.getvalue())
        self.assertEqual(upright.size, (800, 1600))
        rect = {"left": 32, "top": 160, "width": 160, "height": 32}
        box = original_box(rect, (320, 640), upright.size)
        self.assertEqual(box, (80, 400, 480, 480))
        with patch("pytesseract.image_to_data", return_value={"text": []}) as ocr:
            read_package(out.getvalue(), box)
        self.assertEqual(ocr.call_args.args[0].size, (400, 80))

    @patch("utils.auto_crop._engine")
    def test_detected_box_follows_the_print(self, engine):
        def row(x, y, w, h, text, score=0.98):
            return ([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], text, score)

        image = Image.new("RGB", (600, 400))
        for x, y in [(30, 20), (405, 275)]:
            engine.return_value.return_value = ([
                row(x, y, 80, 16, "Example"), row(x, y + 18, 100, 16, "Tablets 10 mg"),
                row(0, 0, 200, 40, "500 mg", 0.4)], None)
            box, lines, _ = detect_label_area(image)
            self.assertEqual(lines, ("Example", "Tablets 10 mg"))
            self.assertLessEqual(box[0], x)
            self.assertLessEqual(box[1], y)
            self.assertGreaterEqual(box[2], x + 100)
            self.assertGreaterEqual(box[3], y + 34)

    @patch("utils.auto_crop._engine")
    def test_sideways_detection_maps_back_to_the_photo(self, engine):
        # In the clockwise search image, the text starts at x=50 and y=100.
        points = [[50, 100], [150, 100], [150, 120], [50, 120]]
        engine.return_value.side_effect = [(None, None), ([(points, "Example 10 mg", 0.99)], None)]
        crop, lines, _ = detect_label_area(Image.new("RGB", (400, 300)))
        self.assertEqual(crop, (98, 148, 122, 252))
        self.assertEqual(lines, ("Example 10 mg",))

    @patch("utils.auto_crop._engine")
    def test_unreadable_photo_has_no_automatic_crop(self, engine):
        engine.return_value.return_value = (None, None)
        self.assertEqual(detect_label_area(Image.new("RGB", (200, 300))), (None, (), ()))

    def test_incomplete_strength_is_ineligible(self):
        record = {"brand_name": "Example", "dosage_form": "Tablet", "product_ndc": "12345-123",
                  "active_ingredients": [{"name": "Example"}]}
        self.assertIsNone(product_details(record))

    @patch("utils.drug_api._records")
    def test_label_must_contain_selected_ndc(self, records):
        records.return_value = ([{"openfda": {"product_ndc": ["99999-111"]}}], 1)
        self.assertIsNone(fetch_label("12345-123"))

    @patch("utils.drug_api._records")
    def test_package_ndc_search_uses_whole_code(self, records):
        records.return_value = ([], 0)
        search_products("12345-123-01")
        self.assertIn('packaging.package_ndc:"12345-123-01"', records.call_args.args[1])

    def test_guard_rejects_free_text_or_bad_indices(self):
        for raw in ['You can double your dose.', '-1', '3', 'true', '"1"', '{"index": 1}']:
            with self.subTest(raw=raw):
                self.assertEqual(validated_index(raw, 3), 0)
        self.assertEqual(validated_index('2', 3), 2)

    @patch.dict("os.environ", {"GROQ_API_KEY": "mock-key"})
    @patch("groq.Groq")
    def test_model_prose_cannot_reach_reader(self, groq):
        result = Mock()
        result.message.content = "You can double your dose."
        groq.return_value.chat.completions.create.return_value.choices = [result]
        text = select_use_excerpt(["First source paragraph.", "Another source paragraph."])
        self.assertEqual(text, "First source paragraph.")

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract required")
    def test_clear_and_blurred_image(self):
        image = practice_image(SAMPLE["product"])
        self.assertEqual(read_package(image)[1], SAMPLE["product"]["code"])
        blur = Image.open(BytesIO(image)).filter(ImageFilter.GaussianBlur(14))
        out = BytesIO()
        blur.save(out, "PNG")
        _, code, hint = read_package(out.getvalue())
        self.assertEqual(code, "")
        self.assertIn("Retake", hint)

    def test_export_preserves_warning_and_source(self):
        p, label = SAMPLE["product"], SAMPLE["label"]
        text = create_text_report(p, label, True)
        for field in (p["code"], label["source"], *label["sections"]["Warnings"]):
            self.assertIn(field, text)


class ReaderFlowTests(unittest.TestCase):
    def setUp(self):
        self.app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=12).run()

    def tearDown(self):
        self.assertFalse(list(self.app.exception))

    def button(self, name):
        return next(w for w in self.app.button if w.label == name)

    @patch("utils.ocr_utils.scan_photo")
    def test_upload_scans_once_and_shows_the_detected_crop(self, scan):
        scan.return_value = ("", "", "", (10, 10, 300, 100), ("Example", "Tablets 10 mg"))
        image = practice_image(SAMPLE["product"])
        self.app.file_uploader[0].upload("package.png", image, "image/png").run()
        self.assertEqual(scan.call_count, 1)
        self.assertFalse(list(self.app.checkbox))
        self.assertEqual(self.app.text[0].value, "Example\nTablets 10 mg")
        self.app.selectbox(key="ocr_line").set_value("Example").run()
        self.assertEqual(self.app.text_input(key="query").value, "Example")
        self.assertEqual(scan.call_count, 1)

    def open_product(self):
        self.app.checkbox(key="confirmed").check().run()
        self.button("Open this label").click().run()
        self.assertIn("label", self.app.session_state)

    def test_changing_sample_invalidates_confirmation(self):
        self.app.radio[0].set_value("Try a sample").run()
        self.assertNotIn("label", self.app.session_state)
        self.open_product()
        self.app.selectbox[0].set_value("Metformin").run()
        self.assertNotIn("label", self.app.session_state)
        self.assertFalse(self.app.checkbox(key="confirmed").value)

    @patch("utils.drug_api._records")
    def test_ambiguous_search_requires_explicit_selection(self, records):
        products = [
            {"brand_name": "Example", "dosage_form": "TABLET", "product_ndc": "12345-101",
             "active_ingredients": [{"name": "Example", "strength": "10 mg/1"}]},
            {"brand_name": "Example", "dosage_form": "TABLET", "product_ndc": "12345-102",
             "active_ingredients": [{"name": "Example", "strength": "20 mg/1"}]},
        ]
        label = {"openfda": {"product_ndc": ["12345-101"]}, "warnings": ["Printed warning."]}
        records.side_effect = [(products, 2), ([label], 1)]
        self.app.radio[0].set_value("Type a name").run()
        self.app.text_input(key="query").set_value("Example").run()
        self.button("Find matching packages").click().run()
        self.assertFalse(list(self.app.checkbox))
        self.assertNotIn("label", self.app.session_state)
        self.app.selectbox(key="selection").set_value("12345-101").run()
        self.open_product()
        self.app.selectbox(key="selection").set_value("12345-102").run()
        self.assertNotIn("label", self.app.session_state)
        self.assertFalse(self.app.checkbox(key="confirmed").value)
        self.app.text_input(key="query").set_value("Changed").run()
        self.assertNotIn("matches", self.app.session_state)

    def test_uncheck_hides_label_and_report(self):
        self.app.radio[0].set_value("Try a sample").run()
        self.open_product()
        self.app.checkbox(key="confirmed").uncheck().run()
        self.assertNotIn("label", self.app.session_state)
        self.assertFalse(list(self.app.get("download_button")))

    def test_schedule_survives_reader_changes(self):
        self.app.text_input[0].set_value("My printed medicine")
        self.button("Add to schedule").click().run()
        self.app.radio[0].set_value("Try a sample").run()
        self.assertEqual(self.app.session_state["reminders"][0]["Medicine"], "My printed medicine")
        self.button("Clear schedule").click().run()
        self.assertEqual(self.app.session_state["reminders"], [])

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract required")
    @patch("utils.drug_api._records")
    def test_replacing_confirmed_photo_with_blurry_photo_clears_label(self, records):
        product = SAMPLE["product"]
        row = {"brand_name": product["name"], "product_ndc": product["code"], "labeler_name": product["maker"],
               "dosage_form": product["form"], "active_ingredients": [{"name": "IBUPROFEN", "strength": "200 mg/1"}]}
        records.side_effect = [([row], 1), ([{"openfda": {"product_ndc": [product["code"]]},
                                               "warnings": ["Printed warning."]}], 1)]
        image = practice_image(product)
        self.app.file_uploader[0].upload("package.png", image, "image/png").run()
        self.assertEqual(self.app.text_input(key="query").value, product["code"])
        self.button("Find matching packages").click().run()
        self.open_product()
        blur = Image.open(BytesIO(image)).filter(ImageFilter.GaussianBlur(14))
        out = BytesIO()
        blur.save(out, "PNG")
        self.app.file_uploader[0].set_value(("package.png", out.getvalue(), "image/png")).run()
        self.assertNotIn("label", self.app.session_state)
        self.assertTrue(any("Retake" in w.value for w in self.app.warning))
        self.assertEqual(self.app.text_input(key="query").value, "")
        self.assertTrue(self.button("Find matching packages").disabled)
