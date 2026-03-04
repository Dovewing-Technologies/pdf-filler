from __future__ import annotations

import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Union

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from handwriting.model_synthesis import ModelHandwritingSynthesizer


def _pick_font(candidates: list[str]) -> Optional[str]:
    for candidate in candidates:
        if Path(candidate).exists():
            return candidate
    return None


PRINTED_FONT = _pick_font(
    [
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
)

HANDWRITING_FONTS = [
    candidate
    for candidate in [
        "/System/Library/Fonts/Supplemental/Bradley Hand Bold.ttf",
        "/System/Library/Fonts/Supplemental/Noteworthy.ttc",
        "/System/Library/Fonts/Supplemental/Chalkboard.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    if Path(candidate).exists()
]
HANDWRITING_FONT = HANDWRITING_FONTS[0] if HANDWRITING_FONTS else None


@dataclass
class RenderedImage:
    image: Image.Image
    warning: Optional[str] = None


@dataclass
class HandwritingProfile:
    profile_name: str
    font_path: Optional[str]
    size_factor: float
    max_font_size: int
    baseline_jitter: float
    pressure_offset: int
    double_stroke_bias: float
    noise_strength: int
    blur_radius: float
    wobble_amplitude: float
    letter_spacing: float
    letter_overlap: float
    connector_bias: float
    char_variant_count: int
    x_scale_jitter: float
    y_scale_jitter: float
    model_bias: float
    model_thickness: int
    model_line_spacing: int


class HandwritingRenderer:
    def __init__(self) -> None:
        self.printed_font = PRINTED_FONT
        self.handwriting_font = HANDWRITING_FONT
        self._glyph_cache: dict[tuple[str, int, str, int, int], Image.Image] = {}
        self.model_synthesizer = ModelHandwritingSynthesizer()

    def render_text_box(
        self,
        text: str,
        width: int,
        height: int,
        *,
        mode: str,
        seed: Optional[int] = None,
        writer_seed: Optional[int] = None,
    ) -> RenderedImage:
        rng = random.Random(seed)
        width = max(width, 12)
        height = max(height, 12)
        warning = None
        if mode == "handwritten":
            if self._should_use_model(text, width, height):
                try:
                    image = self._render_model_handwritten(text, width, height, rng, writer_seed=writer_seed)
                except Exception:
                    image = self._render_handwritten(text, width, height, rng, writer_seed=writer_seed)
                    warning = "Model handwriting synthesis unavailable; used fallback renderer."
            else:
                image = self._render_handwritten(text, width, height, rng, writer_seed=writer_seed)
        else:
            image = self._render_printed(text, width, height)
        if image.width > width or image.height > height:
            image.thumbnail((width, height))
            warning = "Rendered content exceeded field bounds and was shrunk."
        return RenderedImage(image=image, warning=warning)

    def _should_use_model(self, text: str, width: int, height: int) -> bool:
        stripped = text.strip()
        if not stripped:
            return False
        if height <= 70:
            return False
        if len(stripped) <= 4:
            return False
        if width <= 420:
            return False
        digit_ratio = sum(1 for ch in stripped if ch.isdigit()) / max(1, len(stripped))
        if digit_ratio >= 0.35:
            return False
        return True

    def _load_font(self, font_path: Optional[str], size: int) -> Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]:
        if font_path:
            try:
                return ImageFont.truetype(font_path, size=size)
            except OSError:
                pass
        return ImageFont.load_default()

    def _fit_font(
        self,
        text: str,
        width: int,
        height: int,
        font_path: Optional[str],
        *,
        size_factor: float = 0.8,
        max_font_size: Optional[int] = None,
    ) -> ImageFont.ImageFont:
        target = max(12, int(height * size_factor))
        if max_font_size is not None:
            target = min(target, max_font_size)
        for size in range(target, 7, -1):
            font = self._load_font(font_path, size)
            lines = self._wrap_text(text, width - 4, font)
            line_height = self._line_height(font)
            if len(lines) * line_height <= height - 4:
                return font
        return self._load_font(font_path, 8)

    def _line_height(self, font: ImageFont.ImageFont) -> int:
        bbox = font.getbbox("Ag")
        return max(10, bbox[3] - bbox[1] + 2)

    def _text_width(self, text: str, font: ImageFont.ImageFont) -> int:
        bbox = font.getbbox(text or " ")
        return bbox[2] - bbox[0]

    def _wrap_text(self, text: str, width: int, font: ImageFont.ImageFont) -> list[str]:
        raw_lines = text.splitlines() or [text]
        lines: list[str] = []
        for raw_line in raw_lines:
            words = raw_line.split()
            if not words:
                lines.append("")
                continue
            current = words[0]
            for word in words[1:]:
                trial = f"{current} {word}"
                if self._text_width(trial, font) <= width:
                    current = trial
                else:
                    lines.append(current)
                    current = word
            lines.append(current)
        return lines or [text]

    def _render_printed(self, text: str, width: int, height: int) -> Image.Image:
        font = self._fit_font(text, width, height, self.printed_font)
        image = Image.new("RGBA", (width, height), (255, 255, 255, 0))
        draw = ImageDraw.Draw(image)
        lines = self._wrap_text(text, width - 4, font)
        line_height = self._line_height(font)
        y = max(1, (height - len(lines) * line_height) / 2)
        for line in lines:
            x = 2
            draw.text((x, y), line, fill=(24, 24, 24, 255), font=font)
            y += line_height
        return image

    def _render_handwritten(
        self,
        text: str,
        width: int,
        height: int,
        rng: random.Random,
        *,
        writer_seed: Optional[int],
    ) -> Image.Image:
        profile = self._profile_for_seed(seed_value=0 if writer_seed is None else writer_seed, width=width, height=height)
        paper = Image.new("L", (width, height), 255)
        multiline = ("\n" in text) or (" " in text and height > 40)
        font = self._fit_font(
            text,
            width,
            height,
            profile.font_path,
            size_factor=profile.size_factor if not multiline else max(0.7, profile.size_factor),
            max_font_size=profile.max_font_size if not multiline else max(28, profile.max_font_size),
        )
        lines = self._wrap_text(text, width - 4, font)
        line_height = self._line_height(font)
        start_y = max(2, int((height - len(lines) * line_height) / 2))
        draw = ImageDraw.Draw(paper)
        for line_index, line in enumerate(lines):
            baseline = start_y + line_index * line_height + int(line_height * 0.78)
            cursor_x = 3 + rng.uniform(-0.3, 0.3)
            prev_endpoint: Optional[tuple[float, float]] = None
            prev_char_was_space = True
            for char_index, char in enumerate(line):
                if char == " ":
                    cursor_x += self._text_width(" ", font) + profile.letter_spacing
                    prev_endpoint = None
                    prev_char_was_space = True
                    continue

                glyph = self._glyph_variant(char, font, profile, rng, char_index)
                if glyph is None:
                    cursor_x += max(4, self._text_width(char, font))
                    prev_endpoint = None
                    prev_char_was_space = False
                    continue
                if cursor_x + glyph.width > width - 2:
                    break

                offset_y = rng.uniform(-line_height * profile.baseline_jitter, line_height * profile.baseline_jitter)
                paste_x = int(cursor_x)
                paste_y = max(0, min(height - glyph.height, int(baseline - glyph.height + offset_y)))
                glyph_mask = Image.eval(glyph, lambda value: max(0, min(255, 255 - value)))
                paper.paste(glyph, (paste_x, paste_y), glyph_mask)

                if prev_endpoint and not prev_char_was_space and rng.random() < profile.connector_bias:
                    connector = ImageDraw.Draw(paper)
                    connector_y = int((prev_endpoint[1] + paste_y + glyph.height * 0.65) / 2)
                    connector.line(
                        [(prev_endpoint[0], prev_endpoint[1]), (paste_x + 1, connector_y)],
                        fill=max(8, 28 + profile.pressure_offset),
                        width=1,
                    )

                next_x = cursor_x + glyph.width - profile.letter_overlap + rng.uniform(-0.2, 0.5)
                prev_endpoint = (paste_x + glyph.width - 1, paste_y + glyph.height * 0.65)
                prev_char_was_space = False
                cursor_x = next_x + profile.letter_spacing
                if cursor_x >= width - 2:
                    break

        noise = Image.effect_noise((width, height), profile.noise_strength).filter(ImageFilter.GaussianBlur(0.2))
        paper = ImageChops.multiply(paper, noise.point(lambda value: 252 if value < 118 else 255))
        paper = paper.filter(ImageFilter.GaussianBlur(radius=max(0.01, profile.blur_radius * 0.45)))
        baseline_overlay = Image.new("L", (width, height), 255)
        overlay_draw = ImageDraw.Draw(baseline_overlay)
        for line_index, _line in enumerate(lines):
            line_baseline = start_y + line_index * line_height + int(line_height * 0.8)
            wobble_points = []
            for step in range(0, width + 8, max(6, width // 18 or 1)):
                wobble_points.append((step, line_baseline + math.sin(step / 16.0) * rng.uniform(0.04, profile.wobble_amplitude)))
            overlay_draw.line(wobble_points, fill=244, width=1)
        final = ImageChops.darker(paper, baseline_overlay)
        return final.convert("RGB")

    def _render_model_handwritten(
        self,
        text: str,
        width: int,
        height: int,
        rng: random.Random,
        *,
        writer_seed: Optional[int],
    ) -> Image.Image:
        profile = self._profile_for_seed(seed_value=0 if writer_seed is None else writer_seed, width=width, height=height)
        if not self.model_synthesizer.available():
            raise RuntimeError("Model handwriting synthesis is unavailable.")

        layout_font = self._fit_font(
            text,
            width,
            height,
            profile.font_path,
            size_factor=0.82 if height <= 40 else 0.62,
            max_font_size=26 if height <= 40 else 22,
        )
        lines = self._wrap_text(text, width - 4, layout_font)
        line_height = min(max(12, self._line_height(layout_font) + profile.model_line_spacing), max(14, height // max(1, len(lines))))
        images: list[Image.Image] = []

        for line_index, line in enumerate(lines):
            if not line.strip():
                continue
            line_seed = (0 if writer_seed is None else writer_seed) + line_index * 97 + len(line)
            line_image = self.model_synthesizer.render_line(
                line,
                writer_seed=line_seed,
                bias=profile.model_bias,
                thickness=profile.model_thickness,
            ).convert("L")
            target_height = max(10, int(line_height * 0.9))
            if line_image.height != target_height:
                scale = target_height / max(1, line_image.height)
                target = (max(8, int(line_image.width * scale)), max(8, int(line_image.height * scale)))
                line_image = line_image.resize(target, resample=Image.Resampling.BICUBIC)
            if line_image.width > width - 4:
                scale = (width - 4) / line_image.width
                target = (max(8, int(line_image.width * scale)), max(8, int(line_image.height * scale)))
                line_image = line_image.resize(target, resample=Image.Resampling.BICUBIC)
            images.append(line_image)

        if not images:
            raise RuntimeError("Model handwriting synthesis produced no lines.")

        total_height = sum(image.height for image in images) + profile.model_line_spacing * max(0, len(images) - 1)
        if total_height > height - 4:
            scale = (height - 4) / total_height
            scaled_images: list[Image.Image] = []
            for image in images:
                target = (max(8, int(image.width * scale)), max(8, int(image.height * scale)))
                scaled_images.append(image.resize(target, resample=Image.Resampling.BICUBIC))
            images = scaled_images
            total_height = sum(image.height for image in images) + profile.model_line_spacing * max(0, len(images) - 1)

        canvas = Image.new("L", (width, height), 255)
        start_y = max(2, int((height - total_height) / 2))
        current_y = start_y
        for image in images:
            x = max(2, int(rng.uniform(1.5, 4.0)))
            canvas.paste(image, (x, current_y))
            current_y += image.height + profile.model_line_spacing

        noise = Image.effect_noise((width, height), max(2, profile.noise_strength - 1)).filter(ImageFilter.GaussianBlur(0.15))
        canvas = ImageChops.multiply(canvas, noise.point(lambda value: 252 if value < 120 else 255))
        return canvas.convert("RGB")

    def _profile_for_seed(self, *, seed_value: int, width: int, height: int) -> HandwritingProfile:
        rng = random.Random(seed_value)
        font_path = HANDWRITING_FONTS[rng.randrange(len(HANDWRITING_FONTS))] if HANDWRITING_FONTS else self.handwriting_font
        compact = height <= 40
        font_label = Path(font_path).stem if font_path else "default"
        return HandwritingProfile(
            profile_name=f"{font_label}-{seed_value % 7}",
            font_path=font_path,
            size_factor=0.88 if compact else 0.74,
            max_font_size=24 if compact else 28,
            baseline_jitter=0.025 if compact else 0.02,
            pressure_offset=rng.randint(-6, 8),
            double_stroke_bias=0.18 + rng.random() * 0.22,
            noise_strength=3 + rng.randint(0, 2),
            blur_radius=0.02 + rng.random() * 0.06,
            wobble_amplitude=0.12 + rng.random() * 0.12,
            letter_spacing=0.2 + rng.random() * 0.8,
            letter_overlap=0.4 + rng.random() * 1.2,
            connector_bias=0.35 + rng.random() * 0.3,
            char_variant_count=3 + rng.randint(0, 2),
            x_scale_jitter=0.04 + rng.random() * 0.05,
            y_scale_jitter=0.04 + rng.random() * 0.05,
            model_bias=0.55 + rng.random() * 0.7,
            model_thickness=5 + rng.randint(0, 3),
            model_line_spacing=2 + rng.randint(0, 2),
        )

    def describe_profile(self, writer_seed: Optional[int], *, width: int = 120, height: int = 30) -> str:
        profile = self._profile_for_seed(seed_value=0 if writer_seed is None else writer_seed, width=width, height=height)
        if self.model_synthesizer.available():
            return self.model_synthesizer.profile_name(writer_seed)
        return profile.profile_name

    def _glyph_variant(
        self,
        char: str,
        font: ImageFont.ImageFont,
        profile: HandwritingProfile,
        rng: random.Random,
        char_index: int,
    ) -> Optional[Image.Image]:
        if not char.strip():
            return None
        variant_id = rng.randrange(max(1, profile.char_variant_count))
        cache_key = (
            profile.profile_name,
            getattr(font, "size", 0),
            char,
            variant_id,
            profile.pressure_offset,
        )
        cached = self._glyph_cache.get(cache_key)
        if cached is not None:
            return cached.copy()

        glyph_width = max(18, self._text_width(char, font) + 20)
        glyph_height = max(24, self._line_height(font) * 2)
        glyph = Image.new("L", (glyph_width, glyph_height), 255)
        draw = ImageDraw.Draw(glyph)
        ink = max(6, min(58, 18 + profile.pressure_offset + rng.randint(-6, 8)))
        draw.text((8, 4 + rng.uniform(-1, 1)), char, fill=ink, font=font)
        if rng.random() < profile.double_stroke_bias:
            draw.text((8 + rng.uniform(0.1, 0.7), 4 + rng.uniform(0.0, 0.6)), char, fill=min(72, ink + 10), font=font)

        glyph = glyph.crop(self._alpha_bbox(glyph))
        glyph = self._rescale_glyph(glyph, profile, rng)
        if rng.random() < 0.4:
            glyph = glyph.filter(ImageFilter.GaussianBlur(radius=0.12 + rng.random() * 0.18))
        self._glyph_cache[cache_key] = glyph.copy()
        return glyph

    def _alpha_bbox(self, image: Image.Image) -> tuple[int, int, int, int]:
        inverted = Image.eval(image, lambda value: 255 - value)
        bbox = inverted.getbbox()
        if bbox is None:
            return (0, 0, image.width, image.height)
        left, top, right, bottom = bbox
        return (
            max(0, left - 1),
            max(0, top - 1),
            min(image.width, right + 1),
            min(image.height, bottom + 1),
        )

    def _rescale_glyph(self, glyph: Image.Image, profile: HandwritingProfile, rng: random.Random) -> Image.Image:
        scale_x = 1.0 + rng.uniform(-profile.x_scale_jitter, profile.x_scale_jitter)
        scale_y = 1.0 + rng.uniform(-profile.y_scale_jitter, profile.y_scale_jitter)
        width = max(6, int(glyph.width * scale_x))
        height = max(8, int(glyph.height * scale_y))
        if width == glyph.width and height == glyph.height:
            return glyph
        return glyph.resize((width, height), resample=Image.Resampling.BICUBIC)
