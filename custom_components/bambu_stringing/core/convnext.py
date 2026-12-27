"""Standalone CPU inference for the frozen Torchvision ConvNeXt-Tiny V1 pilot.

The process receives a JPEG on stdin and returns two unrounded probabilities.
Only raw float32 arrays are read from the pinned checkpoint, never its pickle.
"""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

BACKBONE_NAME = "convnext_tiny-983f1562.pth"
BACKBONE_URL = "https://download.pytorch.org/models/" + BACKBONE_NAME
BACKBONE_BYTES = 114419221
BACKBONE_SHA256 = "983f1562536e84ff750a1576fb08e54de751dbf2e17c0d8a4a13704341fdcd3d"


def verified(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size != BACKBONE_BYTES:
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == BACKBONE_SHA256


def _norm(x, weight, bias, eps=1e-6):
    centered = x - x.mean(axis=-1, keepdims=True)
    return centered / ((centered * centered).mean(axis=-1, keepdims=True) + eps)**0.5 * weight + bias


def _gelu(x):
    # Approximate erf(x / sqrt(2)) with Abramowitz & Stegun 7.1.26.
    import numpy as np

    z = x * np.float32(0.7071067811865476)
    t = 1 / (1 + 0.3275911 * np.abs(z))
    p = ((((1.061405429*t - 1.453152027)*t + 1.421413741)*t - 0.284496736)*t + 0.254829592)*t
    return 0.5 * x * (1 + np.copysign(1 - p * np.exp(-z*z), z))


def _stride(x, weight, bias):
    """ConvNeXt uses non-overlapping 4x4 and 2x2 strided convolutions."""
    h, w, c = x.shape
    k = weight.shape[-1]
    patches = x.reshape(h//k, k, w//k, k, c).transpose(0, 2, 4, 1, 3)
    return patches.reshape(h//k, w//k, -1) @ weight.reshape(len(bias), -1).T + bias


def _block(x, params):
    import numpy as np

    scale, kernel, bias, norm_w, norm_b, up, up_b, down, down_b = params
    padded = np.pad(x, ((3, 3), (3, 3), (0, 0)))
    windows = np.lib.stride_tricks.sliding_window_view(padded, (7, 7), axis=(0, 1))
    y = np.einsum("xycij,cij->xyc", windows, kernel) + bias
    y = _norm(y, norm_w, norm_b).reshape(-1, x.shape[-1])
    y = _gelu(y @ up.T + up_b) @ down.T + down_b
    return x + y.reshape(x.shape) * scale


def _load(path):
    import numpy as np

    if not verified(path):
        raise ValueError("Ungültige ConvNeXt-Modellversion.")
    # Tensor order and shapes are fixed by the exact archive above.
    with ZipFile(path) as archive:
        ids = iter(range(180))

        def read(*shape):
            data = archive.read(f"archive/data/{next(ids)}")
            return np.frombuffer(data, dtype="<f4").reshape(shape)

        stem = read(96, 3, 4, 4), read(96), read(96), read(96)
        stages = []
        for c, depth in ((96, 3), (192, 3), (384, 9), (768, 3)):
            blocks = [
                (read(c), read(c, 7, 7), read(c), read(c), read(c),
                 read(4*c, c), read(4*c), read(c, 4*c), read(c))
                for _ in range(depth)
            ]
            transition = (read(c), read(c), read(2*c, c, 2, 2), read(2*c)) if c < 768 else None
            stages.append((blocks, transition))
        final = read(768), read(768)
    with np.load(Path(__file__).with_name("convnext_head.npz"), allow_pickle=False) as data:
        head = dict(data)
    return stem, stages, final, head


def _score(image, params):
    import numpy as np
    from PIL import Image

    stem, stages, final, head = params
    x = np.asarray(image.resize((224, 224), Image.Resampling.BILINEAR), dtype=np.float32) / 255
    x -= np.array([0.485, 0.456, 0.406], dtype=np.float32)
    x /= np.array([0.229, 0.224, 0.225], dtype=np.float32)
    x = _norm(_stride(x, *stem[:2]), *stem[2:])
    for blocks, transition in stages:
        for block in blocks:
            x = _block(x, block)
        if transition:
            x = _stride(_norm(x, *transition[:2]), *transition[2:])
    x = _norm(x.mean(axis=(0, 1)), *final)
    x = _norm(x, head["0.weight"], head["0.bias"], eps=1e-5)
    x = _gelu(x @ head["1.weight"].T + head["1.bias"])
    logits = x @ head["4.weight"].T + head["4.bias"]
    p = np.exp(logits - logits.max())
    return float(p[2] / p.sum())


def infer(frame: bytes, params) -> tuple[float, float]:
    from PIL import Image

    with Image.open(io.BytesIO(frame)) as image:
        rgb = image.convert("RGB")
    if rgb.size != (1024, 768):
        rgb = rgb.resize((1024, 768), Image.Resampling.BILINEAR)
    whole = _score(rgb, params)
    tiles = (_score(rgb.crop((x, y, x + 400, y + 400)), params)
             for y in (0, 260) for x in (0, 312, 624))
    return whole, max(tiles)


if __name__ == "__main__":
    print(json.dumps(infer(sys.stdin.buffer.read(), _load(Path(sys.argv[1]))), allow_nan=False))
