"""Offline controls for the optional development benchmark."""
import os
import unittest
from unittest.mock import AsyncMock, patch

try:
    from experiments import compare_coffee as lab
    from experiments.vision_lab import example
except ModuleNotFoundError as exc:
    if exc.name not in ("cv2", "numpy"):
        raise
    lab = None


@unittest.skipIf(lab is None, "OpenCV ve NumPy gerekli")
class ComparisonTests(unittest.IsolatedAsyncioTestCase):
    def test_same_sources_and_at_most_one_mapped_detail(self):
        data = [lab.jpeg(example(k)) for k in ("blank", "normal", "dim", "tilted", "plain_disc")]
        originals, helper = lab.prepare(data)
        self.assertEqual(len(originals), 5)
        self.assertIsNotNone(helper)
        self.assertIn(helper[0], (2, 3, 4))
        from services import openai_service as ai
        normal, prompt, hybrid = list(lab.arms(ai, originals, helper))
        self.assertEqual(normal[3], prompt[3])
        self.assertEqual(normal[3], hybrid[3][:-1])
        self.assertEqual(normal[1], ai.COFFEE_BASELINE)
        self.assertEqual(hybrid[1], prompt[1])
        self.assertIn(ai.BOUNDARY, hybrid[1])
        self.assertIn(ai.COFFEE_SURFACE, hybrid[1])
        self.assertEqual(ai.COFFEE, prompt[1])
        self.assertIn(f"{helper[0]}. fotoğraf", hybrid[2])
        self.assertEqual(hybrid[3][-1], helper[1])

    async def test_validation_only_sees_colours_and_rejection_stops_reading(self):
        from services import openai_service as ai
        colours = [bytes([i]) for i in range(5)]
        with patch.dict(os.environ, {}, clear=True), \
                patch.object(ai.config, "OPENAI_API_KEY", "fake"), \
                patch.object(lab, "prepare", return_value=(colours, (2, b"gray"))), \
                patch.object(ai, "validate_all_images", new=AsyncMock(return_value=False)) as check, \
                patch.object(ai, "_request", new=AsyncMock()) as request:
            result = await lab.compare(colours, "fake")
        self.assertEqual(result, {"validation": "rejected"})
        check.assert_awaited_once_with(colours, None)
        request.assert_not_awaited()

    async def test_comparison_reuses_model_and_retains_provider_metrics(self):
        from services import openai_service as ai
        def reply(*args, **kwargs):
            ai.logger.info('{"event":"coffee.reading","outcome":"ok","input_tokens":300}')
            return "Örnek metin"
        before = ai.logger.handlers.copy()
        with patch.dict(os.environ, {}, clear=True), \
                patch.object(ai.config, "OPENAI_API_KEY", "fake"), \
                patch.object(lab, "prepare", return_value=([b"colour"], (1, b"gray"))), \
                patch.object(ai, "_request", new=AsyncMock(side_effect=reply)) as request:
            result = await lab.compare([b"colour"], "fake", offset=2)
        self.assertEqual(list(result), ["hybrid", "normal", "prompt"])
        self.assertEqual([c.args[0] for c in request.await_args_list], ["fake"] * 3)
        self.assertEqual(result["normal"]["input_tokens"], 300)
        self.assertEqual(result["prompt"]["words"], 2)
        self.assertEqual(ai.logger.handlers, before)

    def test_no_candidate_means_no_extra_image_or_hybrid_request(self):
        colours, detail = lab.prepare([lab.jpeg(example("blank"))])
        self.assertIsNone(detail)
        from services import openai_service as ai
        self.assertEqual([m[0] for m in lab.arms(ai, colours, detail)], ["normal", "prompt"])

    def test_rejects_corrupt_and_oversize_data_and_wrong_counts(self):
        for photos in ([], [b"invalid"], [b""], [b"x" * 4000001], [b"a", b"b"]):
            with self.subTest(count=len(photos)), self.assertRaises(ValueError):
                lab.prepare(photos)

    async def test_never_send_from_aws_or_offline_runner(self):
        for flag in ("AWS_LAMBDA_FUNCTION_NAME", "BOT_TESTING"):
            with patch.dict(os.environ, {flag: "1"}, clear=True), patch.object(lab, "prepare") as prepare:
                with self.assertRaises(RuntimeError):
                    await lab.compare([], "fake")
                prepare.assert_not_called()
