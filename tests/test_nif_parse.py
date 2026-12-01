import random

from facturalocal import nif as N
from facturalocal.parse import find_dates, parse_amount, parse_date


def test_known_valid_ids():
    assert N.kind("12345678Z") == "DNI"
    assert N.kind("X1234567L") == "NIE"
    assert N.kind("B-1734567-4") in ("CIF", None)  # format tolerance
    assert N.normalize("ES B17345674") == "B17345674"


def test_generated_ids_are_valid_and_corruption_detected():
    rng = random.Random(0)
    for _ in range(200):
        for v in (N.fake_dni(rng), N.fake_nie(rng), N.fake_cif(rng)):
            assert N.is_valid(v), v
            assert not N.is_valid(N.corrupt(v, rng))


def test_cif_letter_control_orgs():
    rng = random.Random(1)
    for org in "PQSNW":
        v = N.fake_cif(rng, org)
        assert v[-1].isalpha() and N.kind(v) == "CIF"


def test_find_all_with_separators_and_ocr_digit_letter():
    txt = "NIF: ES-B17345674 y DNI 12345678-Z, NIF: 480012902"
    found = [v for v, _, ok in N.find_all(txt)]
    assert "12345678Z" in found
    assert "48001290Z" in found  # Z read as 2 by OCR, repaired only after a tax-id label


def test_parse_amount_formats():
    assert parse_amount("1.234,56") == 1234.56
    assert parse_amount("1,234.56") == 1234.56
    assert parse_amount("1234.56") == 1234.56
    assert parse_amount("1 234,56 €") == 1234.56
    assert parse_amount("-12,00") == -12.0
    assert parse_amount("2.345") == 2345.0
    assert parse_amount("1.234.56") == 1234.56  # OCR comma→dot
    assert parse_amount("1O,5O") == 10.5
    assert parse_amount("abc") is None


def test_dates():
    assert parse_date("14/03/2026").isoformat() == "2026-03-14"
    assert parse_date("14-03-26").isoformat() == "2026-03-14"
    assert parse_date("2026-03-14").isoformat() == "2026-03-14"
    assert parse_date("14 de marzo de 2026").isoformat() == "2026-03-14"
    assert parse_date("3 d'abril de 2025").isoformat() == "2025-04-03"
    assert parse_date("31/02/2026") is None
    assert [d.isoformat() for d, _ in find_dates("del 01/02/2026 al 28/02/2026")] == ["2026-02-01", "2026-02-28"]


def test_ocr_equals_sign_read_for_minus():
    from facturalocal.parse import fix_ocr_in_numbers
    assert fix_ocr_in_numbers("IVA 21% =42,00") == "IVA 21% -42,00"
    assert fix_ocr_in_numbers("3 x 1,50 = 4,50") == "3 x 1,50 = 4,50"
    assert fix_ocr_in_numbers("Total =1.212,00 €") == "Total -1.212,00 €"
