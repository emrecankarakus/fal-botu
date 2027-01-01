"""Offline regression tests for the hybrid coffee-image preprocessing lab.

These tests use only the deterministic synthetic fixtures in ``vision_lab``.
They do not call AWS, Telegram, OpenAI, or read user photographs.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest


try:
    import cv2 as cv
    import numpy as np
except ImportError:  # pragma: no cover - the suite is still discoverable
    cv = None
    np = None


ROOT = Path(__file__).resolve().parents[1]
LAB_PATH = ROOT / "experiments" / "vision_lab.py"


def load_lab():
    spec = importlib.util.spec_from_file_location("falhane_vision_lab", LAB_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"Vision lab yüklenemedi: {LAB_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipIf(cv is None or np is None, "OpenCV ve NumPy kurulu değil")
class VisionLabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lab = load_lab()

    def test_synthetic_cups_find_rim_and_keep_all_variants(self):
        for kind in ("normal", "dim", "tilted"):
            with self.subTest(kind=kind):
                source = self.lab.example(kind)
                variants, rim_found = self.lab.variants(source)
                self.assertTrue(rim_found, f"{kind} fincan kenarı bulunamadı")
                self.assertEqual(set(variants), {"original", "crop", "gray", "binary"})
                self.assertEqual(variants["original"].ndim, 3)
                self.assertEqual(variants["gray"].ndim, 2)
                self.assertEqual(variants["binary"].ndim, 2)
                self.assertEqual(variants["gray"].dtype, np.uint8)
                self.assertEqual(variants["binary"].dtype, np.uint8)
                self.assertEqual(set(np.unique(variants["binary"])), {0, 255})

    def test_blank_and_plain_disc_are_not_promoted_to_cup_rims(self):
        for kind in ("blank", "plain_disc"):
            with self.subTest(kind=kind):
                _, rim_found = self.lab.variants(self.lab.example(kind))
                self.assertFalse(rim_found, f"{kind} geçerli fincan gibi işaretlendi")

    def test_clahe_variant_does_not_reduce_dim_image_contrast(self):
        variants, _ = self.lab.variants(self.lab.example("dim"))
        raw = cv.cvtColor(variants["crop"], cv.COLOR_BGR2GRAY)
        raw_spread = np.ptp(np.percentile(raw, [5, 95]))
        enhanced_spread = np.ptp(np.percentile(variants["gray"], [5, 95]))
        self.assertGreaterEqual(enhanced_spread, raw_spread)

    def test_variants_do_not_mutate_input(self):
        source = self.lab.example("normal")
        before = source.copy()
        self.lab.variants(source)
        np.testing.assert_array_equal(source, before)

    def test_small_or_missing_images_are_rejected(self):
        with self.assertRaises(ValueError):
            self.lab.variants(None)
        with self.assertRaises(ValueError):
            self.lab.variants(np.zeros((63, 63, 3), dtype=np.uint8))

    def test_wrong_image_shape_is_rejected_without_network(self):
        with self.assertRaises((ValueError, cv.error, TypeError)):
            self.lab.variants(np.zeros((100, 100), dtype=np.uint8))


if __name__ == "__main__":
    unittest.main(verbosity=2)
