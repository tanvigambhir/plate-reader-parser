"""Inject one known problem at a time and check that it is caught.

Run `pytest tests/test_injected_errors.py`: passed / total = errors caught / injected.
"""

import pytest

from src.make_data import BROKEN, POOR_QUALITY, make_plate, write_excel
from src.parse import ParseError, process_file


@pytest.mark.parametrize("damage", BROKEN, ids=lambda d: d.__name__)
def test_broken_file_is_rejected(damage, tmp_path):
    # A good plate goes first, so duplicate_plate_id has something to clash with.
    write_excel(make_plate("PLATE-002", seed=2), tmp_path / "plate2.xlsx")
    process_file(tmp_path / "plate2.xlsx", tmp_path)

    plate = make_plate("BROKEN", seed=10)
    damage(plate)
    write_excel(plate, tmp_path / "broken.xlsx")
    with pytest.raises(ParseError) as caught:
        process_file(tmp_path / "broken.xlsx", tmp_path)
    assert BROKEN[damage] in str(caught.value)
    assert not (tmp_path / "BROKEN.json").exists()


@pytest.mark.parametrize("damage", POOR_QUALITY, ids=lambda d: d.__name__)
def test_qc_rule_catches_its_problem(damage, tmp_path):
    expected_rule, expected_well = POOR_QUALITY[damage]
    plate = make_plate("POOR", seed=11)
    damage(plate)
    write_excel(plate, tmp_path / "poor.xlsx")
    _, report = process_file(tmp_path / "poor.xlsx", tmp_path)

    failed = {r["rule"]: r["failed"] for r in report["rules"] if not r["passed"]}
    assert list(failed) == [expected_rule]  # this rule fails, and no other
    assert expected_well in failed[expected_rule]
