from __future__ import annotations

from pathlib import Path
from typing import Any, Union

import fitz


def extract_form_fields(pdf_path: Union[str, Path]) -> list[dict[str, Any]]:
    document = fitz.open(pdf_path)
    fields: list[dict[str, Any]] = []
    try:
        for page_index, page in enumerate(document):
            widgets = list(page.widgets() or [])
            if not widgets:
                continue
            name_counts: dict[str, int] = {}
            for widget in widgets:
                if not widget.field_name:
                    continue
                rect = widget.rect
                field_name = widget.field_name
                occurrence = name_counts.get(field_name, 0)
                name_counts[field_name] = occurrence + 1
                fields.append(
                    {
                        "name": field_name,
                        "qualified_name": f"{field_name}@p{page_index}#{occurrence}",
                        "occurrence": occurrence,
                        "page": page_index,
                        "rect": [rect.x0, rect.y0, rect.x1, rect.y1],
                        "label": widget.field_label or "",
                        "max_length": widget.text_maxlen or 0,
                        "field_type": widget.field_type_string,
                        "border_color": list(widget.border_color or [0.0]),
                    }
                )
    finally:
        document.close()
    return fields


def has_form_fields(pdf_path: Union[str, Path]) -> bool:
    document = fitz.open(pdf_path)
    try:
        for page in document:
            widgets = list(page.widgets() or [])
            if widgets:
                return True
        return False
    finally:
        document.close()
