"""手寫數字後端測試：checkpoint、前處理、模型與 Flask API。

執行（專案根目錄）：
    python -m unittest discover -s 手寫數字/tests -p "test_*.py" -v
"""
from __future__ import annotations

import base64
import gzip
import os
import struct
import sys
import unittest

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from 手寫數字.model import DigitModel  # noqa: E402
from 手寫數字.preprocess import preprocess_image  # noqa: E402
from 手寫數字.service import digit_service  # noqa: E402

MODEL_PATH = os.path.join(HERE, "models", "base_mnist.ckpt")
FIXTURES = os.path.join(HERE, "tests", "fixtures")
DATA_DIR = os.path.join(HERE, "data", "mnist")


def data_url(path: str, mime: str = "image/jpeg") -> str:
    with open(path, "rb") as fp:
        return "data:%s;base64,%s" % (mime, base64.b64encode(fp.read()).decode("ascii"))


class DigitModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = DigitModel(MODEL_PATH)

    def test_checkpoint_is_fully_matched(self):
        verification = self.model.verification
        self.assertTrue(verification["ok"])
        self.assertEqual(verification["tensor_count"], 14)
        self.assertEqual(verification["missing"], [])
        self.assertEqual(verification["shape_mismatch"], [])
        self.assertEqual(verification["non_finite"], [])
        self.assertTrue(verification["sha256"])

    def test_mnist_accuracy_smoke(self):
        image_path = os.path.join(DATA_DIR, "t10k-images-idx3-ubyte.gz")
        label_path = os.path.join(DATA_DIR, "t10k-labels-idx1-ubyte.gz")
        if not os.path.isfile(image_path):
            self.skipTest("MNIST t10k data is not present")
        with gzip.open(image_path, "rb") as fp:
            magic, count, rows, cols = struct.unpack(">IIII", fp.read(16))
            images = np.frombuffer(fp.read(), np.uint8).reshape(count, rows, cols)
        with gzip.open(label_path, "rb") as fp:
            magic, count = struct.unpack(">II", fp.read(8))
            labels = np.frombuffer(fp.read(), np.uint8)
        sample = 500
        probabilities = self.model.predict_proba(
            images[:sample].astype(np.float32)[:, None, :, :] / 255.0
        )
        accuracy = float((probabilities.argmax(1) == labels[:sample]).mean())
        self.assertGreater(accuracy, 0.97)

    def test_white_paper_fixtures(self):
        cases = {
            "white_paper_7_0.jpg": 7,
            "white_paper_3_30.jpg": 3,
            "white_paper_8_61.jpg": 8,
        }
        missing = [name for name in cases if not os.path.isfile(os.path.join(FIXTURES, name))]
        if missing:
            self.skipTest("本機 fixtures 不在 Git；缺少：%s" % ", ".join(missing))
        for filename, expected in cases.items():
            with self.subTest(filename=filename):
                image = Image.open(os.path.join(FIXTURES, filename)).convert("L")
                prepared = preprocess_image(image)
                result = self.model.predict(prepared["array"])
                self.assertEqual(result["prediction"], expected)
                self.assertGreater(result["confidence"], 0.5)

    def test_uneven_lighting_fixture(self):
        path = os.path.join(FIXTURES, "photo_like_1_2.jpg")
        if not os.path.isfile(path):
            self.skipTest("本機 fixture 不在 Git")
        image = Image.open(path).convert("L")
        prepared = preprocess_image(image)
        result = self.model.predict(prepared["array"])
        self.assertEqual(result["prediction"], 1)


class DigitApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as flask_app
        cls.client = flask_app.app.test_client()
        digit_service.warm_up()

    def test_status_reports_real_checkpoint(self):
        response = self.client.get("/api/digits/status")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()["data"]
        self.assertTrue(data["available"])
        self.assertEqual(data["selection"]["file"], "base_mnist.ckpt")
        self.assertEqual(data["model"]["verification"]["tensor_count"], 14)
        self.assertEqual(data["metrics"]["count"], 10000)

    def test_predict_matches_local_inference(self):
        path = os.path.join(FIXTURES, "white_paper_7_0.jpg")
        if not os.path.isfile(path):
            self.skipTest("本機 fixture 不在 Git")
        url = data_url(path)
        response = self.client.post("/api/digits/predict", json={"image": url})
        self.assertEqual(response.status_code, 200)
        data = response.get_json()["data"]
        local = digit_service.predict(url)
        self.assertEqual(data["prediction"], 7)
        self.assertEqual(data["prediction"], local["prediction"])
        self.assertEqual(data["model"], "base_mnist.ckpt")
        self.assertTrue(data["preview"].startswith("data:image/png;base64,"))

    def test_empty_image_is_rejected(self):
        response = self.client.post("/api/digits/predict", json={})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["code"], "empty_image")


if __name__ == "__main__":
    unittest.main()
