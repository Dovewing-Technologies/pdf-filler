from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Union

import fitz

from handwriting.renderer import HandwritingRenderer


@dataclass
class PdfRenderWarning:
    field_name: str
    message: str


def fill_pdf(
    *,
    source_pdf: Union[str, Path],
    destination_pdf: Union[str, Path],
    fields: list[dict[str, Any]],
    values: dict[str, str],
    mode: str,
    renderer: HandwritingRenderer,
    seed: Optional[int],
    writer_seed: Optional[int] = None,
) -> list[PdfRenderWarning]:
    source = fitz.open(source_pdf)
    warnings: list[PdfRenderWarning] = []
    try:
        page_fields: dict[int, list[dict[str, Any]]] = {}
        for field in fields:
            page_fields.setdefault(int(field["page"]), []).append(field)

        flattened = fitz.open()
        if mode == "printed":
            for page_index, page in enumerate(source):
                widgets = list(page.widgets() or [])
                widget_occurrence: dict[str, int] = {}
                for widget in widgets:
                    field_name = widget.field_name or ""
                    occurrence = widget_occurrence.get(field_name, 0)
                    widget_occurrence[field_name] = occurrence + 1
                    qualified_name = f"{field_name}@p{page_index}#{occurrence}"
                    value = values.get(qualified_name, "")

                    try:
                        if widget.field_type_string == "Text":
                            widget.field_value = value
                            widget.update()
                        elif widget.field_type_string == "CheckBox":
                            widget.field_value = widget.on_state() if value == "checked" else "Off"
                            widget.update()
                    except Exception as exc:
                        warnings.append(PdfRenderWarning(field_name, f"Unable to set printed field value: {exc}"))

            for page in source:
                pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), annots=True, alpha=False)
                new_page = flattened.new_page(width=page.rect.width, height=page.rect.height)
                new_page.insert_image(page.rect, pixmap=pixmap, keep_proportion=False)
        else:
            for page_index, page in enumerate(source):
                pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), annots=False, alpha=False)
                new_page = flattened.new_page(width=page.rect.width, height=page.rect.height)
                new_page.insert_image(page.rect, pixmap=pixmap, keep_proportion=False)
                for field in page_fields.get(page_index, []):
                    field_name = str(field["name"])
                    qualified_name = str(field.get("qualified_name", field_name))
                    field_type = str(field.get("field_type", ""))
                    rect = fitz.Rect(field["rect"])
                    if rect.width <= 0 or rect.height <= 0:
                        warnings.append(PdfRenderWarning(field_name, "Invalid field rectangle."))
                        continue

                    if field_type in {"Text", "Signature"}:
                        _draw_field_border(new_page, rect, field)
                        value = values.get(qualified_name, "")
                        if not value:
                            continue
                        rendered = renderer.render_text_box(
                            value,
                            width=max(20, int(rect.width * 3)),
                            height=max(20, int(rect.height * 3)),
                            mode=mode,
                            seed=None if seed is None else seed + page_index + len(field_name),
                            writer_seed=writer_seed,
                        )
                        if rendered.warning:
                            warnings.append(PdfRenderWarning(field_name, rendered.warning))
                        buffer = io.BytesIO()
                        rendered.image.save(buffer, format="PNG")
                        try:
                            inset = fitz.Rect(rect.x0 + 1, rect.y0 + 1, rect.x1 - 1, rect.y1 - 1)
                            new_page.insert_image(inset, stream=buffer.getvalue(), keep_proportion=False, overlay=True)
                        except Exception as exc:
                            warnings.append(PdfRenderWarning(field_name, f"Unable to place text reliably: {exc}"))
                    elif field_type == "CheckBox":
                        _draw_checkbox(new_page, rect, field, checked=values.get(qualified_name, "") == "checked")

        flattened.save(destination_pdf, garbage=4, deflate=True)
        flattened.close()
    finally:
        source.close()
    return warnings


def _field_color(field: dict[str, Any]) -> tuple[float, float, float]:
    border_color = field.get("border_color") or [0.0]
    if len(border_color) == 1:
        return (border_color[0], border_color[0], border_color[0])
    if len(border_color) >= 3:
        return (border_color[0], border_color[1], border_color[2])
    return (0.0, 0.0, 0.0)


def _draw_field_border(page: fitz.Page, rect: fitz.Rect, field: dict[str, Any]) -> None:
    shape = page.new_shape()
    shape.draw_rect(rect)
    color = _field_color(field)
    shape.finish(color=color, width=0.8)
    shape.commit(overlay=True)


def _draw_checkbox(page: fitz.Page, rect: fitz.Rect, field: dict[str, Any], checked: bool) -> None:
    shape = page.new_shape()
    color = _field_color(field)
    shape.draw_rect(rect)
    shape.finish(color=color, width=0.8)
    shape.commit(overlay=True)
    if not checked:
        return
    mark = page.new_shape()
    mark.draw_line(fitz.Point(rect.x0 + 1.5, rect.y0 + 1.5), fitz.Point(rect.x1 - 1.5, rect.y1 - 1.5))
    mark.draw_line(fitz.Point(rect.x0 + 1.5, rect.y1 - 1.5), fitz.Point(rect.x1 - 1.5, rect.y0 + 1.5))
    mark.finish(color=(0, 0, 0), width=1.1)
    mark.commit(overlay=True)
