from __future__ import annotations

import os
import random
import sys
import threading
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image


BASE_DIR = Path(__file__).resolve().parent.parent
VENDOR_DIR = BASE_DIR / "vendor" / "pytorch-handwriting-synthesis-toolkit"
MODEL_DIR = VENDOR_DIR / "checkpoints" / "Epoch_52"
MPLCONFIGDIR = BASE_DIR / "tmp" / "mplconfig"
MPLCONFIGDIR.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(MPLCONFIGDIR))

if str(VENDOR_DIR) not in sys.path:
    sys.path.insert(0, str(VENDOR_DIR))


class ModelHandwritingSynthesizer:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._loaded = False
        self._load_error: Optional[str] = None
        self._torch = None
        self._synthesizer = None
        self._utils = None

    def available(self) -> bool:
        return MODEL_DIR.exists()

    def profile_name(self, writer_seed: Optional[int]) -> str:
        if writer_seed is None:
            return "model-writer-random"
        return f"model-writer-{writer_seed % 997}"

    def render_line(self, text: str, *, writer_seed: int, bias: float, thickness: int) -> Image.Image:
        if not self.available():
            raise RuntimeError("Model checkpoints are unavailable.")
        self._ensure_loaded()
        assert self._torch is not None
        assert self._synthesizer is not None
        assert self._utils is not None

        torch = self._torch
        synthesizer = self._synthesizer
        utils = self._utils

        prompt = text if text.endswith(" ") else f"{text} "
        context = synthesizer._encode_text(prompt)
        best_image: Optional[Image.Image] = None
        best_score = -1.0

        attempts = [
            (writer_seed, False, min(2.0, bias + 0.35), thickness + 1),
            (writer_seed + 1, True, bias, thickness),
            (writer_seed + 2, True, min(2.0, bias + 0.2), thickness + 1),
        ]

        for seed_value, stochastic, attempt_bias, attempt_thickness in attempts:
            random.seed(seed_value)
            np.random.seed(seed_value % (2**32 - 1))
            torch.manual_seed(seed_value)
            synthesizer.model.bias = attempt_bias
            strokes = synthesizer.model.sample_means(context=context, steps=synthesizer.num_steps, stochastic=stochastic).cpu()
            strokes = synthesizer._undo_normalization(strokes)
            image = utils.create_strokes_png(
                strokes,
                lines=True,
                thickness=attempt_thickness,
                horizontal_padding=16,
                vertical_padding=12,
                suppress_errors=False,
            )
            if image is None:
                continue
            cropped = self._crop(image)
            score = self._score(cropped)
            if score > best_score:
                best_image = cropped
                best_score = score

        if best_image is None or best_score <= 0:
            raise RuntimeError("Model synthesis produced no usable image.")
        return self._enhance(best_image)

    def _ensure_loaded(self) -> None:
        if self._loaded:
            if self._load_error:
                raise RuntimeError(self._load_error)
            return
        with self._lock:
            if self._loaded:
                if self._load_error:
                    raise RuntimeError(self._load_error)
                return
            try:
                import torch
                from handwriting_synthesis.sampling import HandwritingSynthesizer
                from handwriting_synthesis import utils

                device = torch.device("cpu")
                synthesizer = HandwritingSynthesizer.load(str(MODEL_DIR), device, bias=0.8)

                self._torch = torch
                self._synthesizer = synthesizer
                self._utils = utils
            except Exception as exc:
                self._load_error = str(exc)
            finally:
                self._loaded = True

        if self._load_error:
            raise RuntimeError(self._load_error)

    def _crop(self, image: Image.Image) -> Image.Image:
        gray = image.convert("L")
        bbox = gray.point(lambda value: 255 - value).getbbox()
        if not bbox:
            return gray
        left, top, right, bottom = bbox
        pad = 2
        cropped = gray.crop(
            (
                max(0, left - pad),
                max(0, top - pad),
                min(gray.width, right + pad),
                min(gray.height, bottom + pad),
            )
        )
        return cropped

    def _score(self, image: Image.Image) -> float:
        gray = image.convert("L")
        bbox = gray.point(lambda value: 255 - value).getbbox()
        if not bbox:
            return 0.0
        left, top, right, bottom = bbox
        area = max(1, (right - left) * (bottom - top))
        darkness = 255 - np.array(gray).mean()
        return area * (1.0 + darkness / 255.0)

    def _enhance(self, image: Image.Image) -> Image.Image:
        gray = image.convert("L")
        array = np.array(gray, dtype=np.uint8)
        # Darken existing ink while preserving white background.
        mask = array < 252
        array = array.copy()
        array[mask] = np.clip(array[mask] * 0.5, 0, 255).astype(np.uint8)
        return Image.fromarray(array, mode="L")
