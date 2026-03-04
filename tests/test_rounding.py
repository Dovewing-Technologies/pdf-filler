from pdf.generation import compute_handwritten_count


def test_compute_handwritten_count_standard_case() -> None:
    assert compute_handwritten_count(10, 40) == 4


def test_compute_handwritten_count_uses_python_round() -> None:
    assert compute_handwritten_count(5, 50) == 2
