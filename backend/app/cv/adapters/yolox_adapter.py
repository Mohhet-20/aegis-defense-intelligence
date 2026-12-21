"""YOLOXTinyCocoAdapter: a modern anchor-free pretrained object detector.

YOLOX-Tiny (Megvii, 2021, Apache-2.0) trained on COCO, run on CPU through
OpenCV's DNN module from the official ONNX export -- no PyTorch or
onnxruntime. Weights are fetched by scripts/fetch_models.py and verified
against a pinned SHA-256 (app/cv/model_assets.py) before they are loaded.

On the platform's 200-photo COCO val2017 sample it reaches mAP@0.5 0.671,
against 0.461 for SSD-MobileNet v1, at roughly 8x the CPU time
(docs/ml/MODEL_EVALUATION.md).

Pre- and post-processing follow the reference YOLOX demo: the image is
letterboxed into a square input (top-left aligned, padded with grey 114,
BGR, 0-255, no normalization); the raw head output (cx, cy, w, h offsets,
objectness, 80 class scores per grid cell at strides 8/16/32) is decoded
here. Score = objectness x class probability, as in YOLOX.

Output is limited to the platform's class allow-list, exactly as for SSD:
COCO person -> person, COCO vehicle classes -> vehicle, everything else is
dropped. No identity, face or biometric output. Detections are advisory and
pass through the shared post-processing (NMS, thresholds) and human review.
"""
from __future__ import annotations

import threading

import cv2
import numpy as np

from app.cv.adapters.base import RawDetection
from app.cv.model_assets import YOLOX_TINY_COCO, ModelAssets, verified_paths

# Contiguous 80-class COCO indices (as YOLOX outputs them, 0-based).
COCO80_PERSON = 0
COCO80_VEHICLES = {1: "bicycle", 2: "car", 3: "motorcycle", 4: "airplane", 5: "bus", 6: "train", 7: "truck", 8: "boat"}
STRIDES = (8, 16, 32)
PAD_VALUE = 114
# Keep low-confidence candidates; postprocessing applies the job's threshold and NMS.
MIN_CANDIDATE_CONFIDENCE = 0.05


def platform_label(coco80_index: int) -> str | None:
    if coco80_index == COCO80_PERSON:
        return "person"
    if coco80_index in COCO80_VEHICLES:
        return "vehicle"
    return None


def _grids(input_size: int) -> tuple[np.ndarray, np.ndarray]:
    """Per-cell (x, y) grid offsets and strides, in the order the YOLOX head emits them."""
    grids, strides = [], []
    for s in STRIDES:
        n = input_size // s
        xv, yv = np.meshgrid(np.arange(n), np.arange(n))
        grids.append(np.stack((xv, yv), 2).reshape(-1, 2))
        strides.append(np.full((n * n, 1), s))
    return np.concatenate(grids).astype(np.float32), np.concatenate(strides).astype(np.float32)


def letterbox(image_bgr: np.ndarray, input_size: int) -> tuple[np.ndarray, float]:
    """Resize preserving aspect ratio into a square canvas (top-left aligned). Returns (NCHW blob, scale)."""
    h, w = image_bgr.shape[:2]
    scale = min(input_size / h, input_size / w)
    nh, nw = max(1, int(round(h * scale))), max(1, int(round(w * scale)))
    canvas = np.full((input_size, input_size, 3), PAD_VALUE, np.uint8)
    canvas[:nh, :nw] = cv2.resize(image_bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
    return canvas.transpose(2, 0, 1)[None].astype(np.float32), scale


def decode(raw: np.ndarray, grids: np.ndarray, strides: np.ndarray, scale: float, width: int, height: int,
           min_confidence: float = MIN_CANDIDATE_CONFIDENCE) -> list[RawDetection]:
    """Turn one image's raw head output (N x 85) into allow-listed pixel-space detections."""
    if raw.ndim != 2 or raw.shape[0] != grids.shape[0] or raw.shape[1] < 6:
        return []
    scores = raw[:, 4:5] * raw[:, 5:]
    best = scores.argmax(1)
    conf = scores[np.arange(len(best)), best]
    keep = np.isfinite(conf) & (conf >= min_confidence)
    if not keep.any():
        return []
    xy = (raw[keep, :2] + grids[keep]) * strides[keep]
    wh = np.exp(np.clip(raw[keep, 2:4], -20.0, 20.0)) * strides[keep]
    x0 = np.clip((xy[:, 0] - wh[:, 0] / 2) / scale, 0, width)
    y0 = np.clip((xy[:, 1] - wh[:, 1] / 2) / scale, 0, height)
    x1 = np.clip((xy[:, 0] + wh[:, 0] / 2) / scale, 0, width)
    y1 = np.clip((xy[:, 1] + wh[:, 1] / 2) / scale, 0, height)
    out: list[RawDetection] = []
    for i, (cls, c) in enumerate(zip(best[keep], conf[keep])):
        label = platform_label(int(cls))
        if label is None or x1[i] <= x0[i] or y1[i] <= y0[i]:
            continue
        out.append(RawDetection(class_label=label, confidence=float(min(c, 1.0)),
                                x_min=float(x0[i]), y_min=float(y0[i]), x_max=float(x1[i]), y_max=float(y1[i])))
    return out


class _YoloxOnnxAdapter:
    """Shared YOLOX runner; a subclass names its pinned assets and input size."""

    task_type = "object_detection"
    is_real_model = True
    adapter_key: str
    assets: ModelAssets
    onnx_file: str
    input_size: int

    _net = None
    _lock = threading.Lock()

    @classmethod
    def _get_net(cls):
        with cls._lock:
            if cls._net is None:
                paths = verified_paths(cls.assets)
                cls._net = cv2.dnn.readNetFromONNX(str(paths[cls.onnx_file]))
            return cls._net

    def __init__(self) -> None:
        # Fail fast (with instructions) if the weights are missing or tampered with.
        self._get_net()
        self._grids, self._strides = _grids(self.input_size)

    def predict(self, image_bgr: np.ndarray) -> list[RawDetection]:
        if image_bgr is None or image_bgr.ndim != 3 or image_bgr.shape[2] != 3 or image_bgr.size == 0:
            return []
        height, width = image_bgr.shape[:2]
        blob, scale = letterbox(image_bgr, self.input_size)
        net = self._get_net()
        with self._lock:  # cv2.dnn.Net is not safe for concurrent forward() calls
            net.setInput(blob)
            raw = net.forward()
        return decode(raw[0], self._grids, self._strides, scale, width, height)


class YOLOXTinyCocoAdapter(_YoloxOnnxAdapter):
    adapter_key = "yolox_tiny_coco"
    assets = YOLOX_TINY_COCO
    onnx_file = "yolox_tiny.onnx"
    input_size = 416
    _net = None
    _lock = threading.Lock()
