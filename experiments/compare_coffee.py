"""Explicit dev-only comparison. No Telegram, cloud archive or automatic .env loading."""
import argparse
import asyncio
import json
import logging
import os
from pathlib import Path

from experiments.vision_lab import cv, np, variants


def prepare(photos):
    """Keep the same colour JPEGs in every arm. Add at most one sharp detail view."""
    if len(photos) not in (1, 5):
        raise ValueError("Tek test karesi veya aynı fala ait beş kare gerekli.")
    best = None
    originals = []
    for index, data in enumerate(photos, 1):
        if not 0 < len(data) <= 4_000_000:
            raise ValueError("Fotoğraf boyutu uygun değil.")
        frame = cv.imdecode(np.frombuffer(data, np.uint8), cv.IMREAD_COLOR)
        images, found = variants(frame)
        colour = images["original"]
        originals.append(jpeg(colour))
        if not found:
            continue
        gray = images["gray"]
        if min(gray.shape) < 112:
            continue
        detail = cv.resize(gray, (160, 160), interpolation=cv.INTER_AREA)
        focus = cv.Laplacian(cv.GaussianBlur(detail, (3, 3), 0), cv.CV_32F).var()
        clipped = np.mean((gray < 4) | (gray > 251))
        if focus < 12 or clipped > .48:
            continue
        gain = np.sqrt(colour.shape[0] * colour.shape[1] / gray.size)
        score = min(gain, 3.) * min(focus, 150.) * (1 - clipped)
        if best is None or score > best[0]:
            best = score, index, gray
    return originals, (best[1], jpeg(best[2])) if best else None


def jpeg(img):
    ok, data = cv.imencode(".jpg", img, [cv.IMWRITE_JPEG_QUALITY, 92])
    if not ok:
        raise ValueError("JPEG üretilemedi.")
    return data.tobytes()


def arms(ai, originals, helper, *, surface=True):
    prompt = "Fincandaki telve izlerini yorumla."
    if len(originals) == 1:
        prompt += " Bu denemede yalnızca tek renkli kaynak fotoğraf var."
    yield "normal", ai.COFFEE_BASELINE, prompt, originals
    instructions = ai.COFFEE if surface else ai.COFFEE_DETAIL
    yield "prompt", instructions, prompt, originals
    if helper:
        index, detail = helper
        yield "hybrid", instructions, (
            prompt + f" Sondaki gri görüntü {index}. fotoğrafın yardımcı görünümü."
        ), [*originals, detail]


class Metrics(logging.Handler):
    def emit(self, record):
        if record.msg.startswith("{"):
            event = json.loads(record.msg)
            if event.get("event") == "coffee.reading":
                self.last = event


async def compare(photos, model, offset=0, *, surface=True, use_detail=True):
    """Return data in memory only. Provider calls require an explicit dev key."""
    if os.getenv("AWS_LAMBDA_FUNCTION_NAME") or os.getenv("BOT_TESTING"):
        raise RuntimeError("Yalnız ayrı dev deneyi için DEV_OPENAI_API_KEY gerekli.")
    originals, helper = prepare(photos)
    if len(originals) == 5 and len(set(originals)) != 5:
        raise ValueError("Beş farklı kare gerekli.")
    from services import openai_service as ai
    if not ai.config.OPENAI_API_KEY:
        raise RuntimeError("DEV_OPENAI_API_KEY gerekli.")
    metrics = Metrics()
    ai.logger.addHandler(metrics)
    try:
        if len(originals) == 5 and not await ai.validate_all_images(originals, None):
            return {"validation": "rejected"}
        modes = list(arms(ai, originals, helper if use_detail else None, surface=surface))
        start = offset % len(modes)
        result = {}
        for name, instructions, prompt, frames in modes[start:] + modes[:start]:
            metrics.last = {}
            try:
                text = await ai._request(model, prompt, frames, instructions=instructions,
                                         task="coffee.reading")
            except ai.UnclearGrounds:
                text = "BELIRSIZ"
            except ai.FortuneServiceError:
                text = ""
            result[name] = {**metrics.last, "words": len(text.split()), "text": text}
        return result
    finally:
        ai.logger.removeHandler(metrics)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("photos", type=Path, nargs="+")
    parser.add_argument("--send", action="store_true", help="Send the selected photos to OpenAI")
    parser.add_argument("--show-text", action="store_true", help="Print readings for manual review")
    parser.add_argument("--model", default="gpt-4.1-mini")
    parser.add_argument("--first-prompt", action="store_true", help="Reproduce the initial comparison")
    parser.add_argument("--no-detail", action="store_true", help="Compare prompts without any extra view")
    opts = parser.parse_args()
    if len(opts.photos) not in (1, 5) or any(p.stat().st_size > 4_000_000 for p in opts.photos):
        parser.error("1 veya 5 fotoğraf, her biri en fazla 4 MB olmalı.")
    data = [p.read_bytes() for p in opts.photos]
    if not opts.send:
        colours, helper = prepare(data)
        print(json.dumps({"originals": len(colours), "detail_source": helper[0] if helper else None}))
    else:
        results = asyncio.run(compare(data, opts.model, surface=not opts.first_prompt,
                                      use_detail=not opts.no_detail))
        if not opts.show_text:
            for item in results.values():
                if isinstance(item, dict):
                    item.pop("text", None)
        print(json.dumps(results, ensure_ascii=False, indent=2))
