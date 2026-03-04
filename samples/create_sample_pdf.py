from __future__ import annotations

from pathlib import Path
from typing import Union

from reportlab.lib.colors import black
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas


def create_sample_pdf(output_path: Union[str, Path]) -> Path:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(output), pagesize=letter)
    form = pdf.acroForm
    width, height = letter

    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(72, height - 72, "Sample Intake Form")
    pdf.setFont("Helvetica", 10)

    fields = [
        ("full_name", "Full Name", 72, height - 130, 220, 24),
        ("address", "Address", 72, height - 180, 260, 24),
        ("city", "City", 72, height - 230, 140, 24),
        ("state", "State", 232, height - 230, 60, 24),
        ("zip", "ZIP", 312, height - 230, 90, 24),
        ("phone", "Phone", 72, height - 280, 150, 24),
        ("email", "Email", 242, height - 280, 220, 24),
        ("dob", "DOB", 72, height - 330, 120, 24),
        ("claim_id", "Claim ID", 212, height - 330, 150, 24),
        ("signature_date", "Signature Date", 382, height - 330, 130, 24),
    ]

    for name, label, x, y, field_width, field_height in fields:
        pdf.drawString(x, y + 30, label)
        form.textfield(
            name=name,
            tooltip=label,
            x=x,
            y=y,
            width=field_width,
            height=field_height,
            borderStyle="inset",
            borderColor=black,
            forceBorder=True,
        )

    pdf.save()
    return output


if __name__ == "__main__":
    create_sample_pdf(Path(__file__).resolve().parent / "sample_form.pdf")
