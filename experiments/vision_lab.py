"""Offline only. Compare colour, rim crop, grayscale CLAHE and binary threshold.
Run with uv run --script experiments/vision_lab.py [photo.jpg ...]. No uploads.
"""
# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["numpy==2.2.6", "opencv-python-headless==4.12.0.88"]
# ///
import os
os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", "16000000")

from pathlib import Path
import argparse
import json
import time

import cv2 as cv
import numpy as np


def crop_rim(img):
    """Find a large, coherent ellipse. Keep the full frame if there is no candidate."""
    h, w = img.shape[:2]
    gray = cv.cvtColor(img, cv.COLOR_BGR2GRAY)
    edges = cv.Canny(cv.GaussianBlur(gray, (5, 5), 1.3), 22, 65)
    contours, _ = cv.findContours(edges, cv.RETR_LIST, cv.CHAIN_APPROX_NONE)
    best = None
    for c in contours:
        if len(c) < 50 or cv.contourArea(c) < h * w * .09:
            continue
        (x, y), (a, b), _ = cv.fitEllipse(c)
        if min(a,b) < .4 * min(h,w) or max(a,b) > 1.1 * max(h,w) or min(a,b)/max(a,b) < .48:
            continue
        fill = cv.contourArea(c) / (np.pi * a * b / 4)
        if not .88 < fill < 1.08:
            continue
        score = a*b / (1 + abs(x/w - .5) + abs(y/h - .5))
        if best is None or score > best[0]:
            best = score, cv.boundingRect(c)
    if best is None:
        return img, False
    x, y, cw, ch = best[1]
    pad = round(.08 * max(cw, ch))
    return img[max(0, y-pad):y+ch+pad, max(0, x-pad):x+cw+pad], True


def variants(img):
    if img is None or min(img.shape[:2]) < 64:
        raise ValueError("Görüntü okunamadı veya çok küçük.")
    if max(img.shape[:2]) > 960:
        ratio = 960 / max(img.shape[:2])
        img = cv.resize(img, None, fx=ratio, fy=ratio, interpolation=cv.INTER_AREA)
    crop, rim = crop_rim(img)
    gray = cv.cvtColor(crop, cv.COLOR_BGR2GRAY)
    enhanced = cv.createCLAHE(clipLimit=2.0, tileGridSize=(8,8)).apply(gray)
    binary = cv.adaptiveThreshold(cv.GaussianBlur(enhanced, (5,5), 0), 255,
                                  cv.ADAPTIVE_THRESH_GAUSSIAN_C, cv.THRESH_BINARY, 31, 7)
    return {"original": img, "crop": crop, "gray": enhanced, "binary": binary}, rim


def example(kind):
    # Synthetic geometry, not a photograph or a quality benchmark for readings.
    img = np.full((480,640,3), (100,110,130), np.uint8)
    if kind == "blank":
        return img
    if kind == "tilted":
        axes = (169,77)
    else:
        axes = (165,144)
    center = (320,240)
    cv.ellipse(img,center,axes,0,0,360,(218,224,232),-1,cv.LINE_AA)
    if kind == "plain_disc":
        return img
    cv.ellipse(img,center,axes,0,0,360,(245,247,250),7,cv.LINE_AA)
    cv.ellipse(img,(292,265),(58,32),17,0,360,(47,72,103),-1,cv.LINE_AA)
    cv.polylines(img,[np.array([[250,250],[270,190],[280,177],[294,207],[320,255],[350,244]])],
                 False,(120,145,180),5,cv.LINE_AA)
    if kind == "dim":
        img = cv.convertScaleAbs(img,alpha=.33,beta=8)
    return img


def run(paths):
    cv.setNumThreads(1)
    root = Path(".build/vision")
    root.mkdir(parents=True, exist_ok=True)
    samples = [(f"input-{i}",cv.imdecode(np.fromfile(p,dtype=np.uint8),cv.IMREAD_COLOR))
               for i,p in enumerate(paths)] if paths else [
               (k,example(k)) for k in ("normal","dim","tilted","plain_disc","blank")]
    for name,img in samples:
        t0 = time.perf_counter()
        images,found = variants(img)
        elapsed = round((time.perf_counter()-t0)*1000,2)
        for label,data in images.items():
            cv.imencode(".png",data)[1].tofile(root/f"{name}-{label}.png")
        raw = cv.cvtColor(images["crop"],cv.COLOR_BGR2GRAY)
        spreads = [int(np.ptp(np.percentile(x,[5,95]))) for x in [raw,images["gray"]]]
        levels = [len(np.unique(x)) for x in [raw,images["gray"],images["binary"]]]
        print(json.dumps({"case":name, "rim_candidate":found, "ms":elapsed,
                          "contrast_p95_p5":spreads,"gray_levels":levels}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("photos",nargs="*",type=Path)
    run(parser.parse_args().photos)
