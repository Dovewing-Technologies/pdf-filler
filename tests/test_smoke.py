from __future__ import annotations

import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from handwriting.renderer import HandwritingRenderer
from pdf.forms import extract_form_fields, has_form_fields
from pdf.generation import generate_record, map_field_value
from pdf.rendering import fill_pdf
from samples.create_sample_pdf import create_sample_pdf


def test_smoke_generate_two_pdfs(tmp_path: Path) -> None:
    source_pdf = create_sample_pdf(tmp_path / "sample_form.pdf")
    fields = extract_form_fields(source_pdf)
    renderer = HandwritingRenderer()
    output_root = tmp_path / "out_20260302120000"
    output_root.mkdir()
    audit_path = output_root / "audit.jsonl"

    with audit_path.open("w", encoding="utf-8") as audit_file:
        for index, mode in enumerate(["handwritten", "printed"], start=1):
            record = generate_record(seed=900 + index)
            mapping = {field["name"]: map_field_value(field["name"], record) for field in fields}
            destination = output_root / f"{index}_{mode}.pdf"
            warnings = fill_pdf(
                source_pdf=source_pdf,
                destination_pdf=destination,
                fields=fields,
                values=mapping,
                mode=mode,
                renderer=renderer,
                seed=900 + index,
            )
            assert destination.exists()
            assert destination.stat().st_size > 0
            assert not has_form_fields(destination)
            audit_file.write(
                json.dumps(
                    {
                        "index": index,
                        "mode": mode,
                        "mapping": mapping,
                        "warnings": [warning.message for warning in warnings],
                    }
                )
                + "\n"
            )

    zip_path = tmp_path / "outputs.zip"
    with ZipFile(zip_path, "w", compression=ZIP_DEFLATED) as archive:
        for item in output_root.iterdir():
            archive.write(item, arcname=f"{output_root.name}/{item.name}")

    assert zip_path.exists()
    assert zip_path.stat().st_size > 0
    with ZipFile(zip_path) as archive:
        names = archive.namelist()
        assert any(name.endswith("1_handwritten.pdf") for name in names)
        assert any(name.endswith("2_printed.pdf") for name in names)
        assert any(name.endswith("audit.jsonl") for name in names)
