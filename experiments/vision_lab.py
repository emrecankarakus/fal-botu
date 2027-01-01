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
    """Rank elliptical boundaries with interior contrast. This is not a coffee classifier."""
    h, w = img.shape[:2]
    # Bound contour search time independently of the source resolution.
    scale = min(1., 480 / max(h, w))
    small = cv.resize(img, None, fx=scale, fy=scale, interpolation=cv.INTER_AREA)
    gray = cv.GaussianBlur(cv.cvtColor(small, cv.COLOR_BGR2GRAY), (5, 5), 1.)
    height, width = gray.shape
    edges = cv.Canny(gray, 20, 60)
    distance = cv.distanceTransform(255 - edges, cv.DIST_L2, 3)
    masks = [edges, cv.morphologyEx(edges, cv.MORPH_CLOSE, np.ones((3, 3), np.uint8))]
    # A broken rim can still stand out as a light region or a dark interior.
    for level in (55, 105, 150, 195):
        masks.append(cv.threshold(gray, level, 255, cv.THRESH_BINARY)[1])
    angles = np.arange(96) * (2 * np.pi / 96)
    circle = np.array([np.cos(angles), np.sin(angles)])
    best = None
    short = min(gray.shape)
    for mask in masks:
        contours, _ = cv.findContours(mask, cv.RETR_LIST, cv.CHAIN_APPROX_NONE)
        for contour in contours:
            if len(contour) < max(45, .48 * short):
                continue
            center, axes, angle = cv.fitEllipse(contour)
            x, y = center
            a, b = axes
            if not (.19 * short < a <= b < short * 1.24 and a / b > .36):
                continue
            if not (.08 * width < x < .92 * width and .08 * height < y < .92 * height):
                continue
            # Check how much of the contour actually fits the proposed rim.
            rot = cv.getRotationMatrix2D((0, 0), angle, 1.)[:, :2]
            radii = np.array(axes) / 2
            points = (contour[:, 0] - center) @ rot.T / radii
            residual = abs(np.linalg.norm(points, axis=1) - 1.)
            if np.mean(residual < .08) < .58:
                continue
            offsets = rot.T @ (circle * radii[:, None])
            rx, ry = np.max(abs(offsets), axis=1)
            if rx > min(x, width - x) * 1.25 or ry > min(y, height - y) * 1.25:
                continue
            ix, iy = np.rint(offsets + np.array(center)[:, None]).astype(int)
            support = distance[iy.clip(0, height - 1), ix.clip(0, width - 1)] < max(2., .02*b)
            coverage = support.mean()
            if coverage < .76 or np.any(support.reshape(4, -1).sum(axis=1) < 5):
                continue
            # Ignore a plain disk with a bright outline but no internal structure.
            inner = np.vstack([offsets.T * factor for factor in (.18, .38, .58, .76)])
            px, py = np.rint(inner + center).astype(int).T
            values = gray[py.clip(0, height-1), px.clip(0, width-1)]
            spread = np.ptp(np.percentile(values, [5, 95]))
            # A very dark oblique ellipse is often the saucer under the cup.
            if spread < 18 or np.min(values) > 165 or (a/b < .52 and (values < 100).mean() > .9):
                continue
            score = (coverage ** 2 * a * np.sqrt(a/b) * min(1., spread / 55)
                     / (1 + abs(x/width - .5) + abs(y/height - .5)))
            if best is None or score > best[0]:
                best = score, x, y, rx, ry
    if best is None:
        return img, False
    _, x, y, rx, ry = best
    pad = .19 * max(rx, ry)
    left, top = max(0, int((x-rx-pad)/scale)), max(0, int((y-ry-pad)/scale))
    right, bottom = int((x+rx+pad)/scale)+1, int((y+ry+pad)/scale)+1
    return img[top:bottom, left:right], True


def variants(img):
    if (not isinstance(img, np.ndarray) or img.dtype != np.uint8 or img.ndim != 3
            or img.shape[2] != 3 or min(img.shape[:2]) < 64 or max(img.shape[:2]) > 8*min(img.shape[:2])):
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
