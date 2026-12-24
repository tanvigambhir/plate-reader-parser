"""Files that should parse, and the command line."""

import json
import subprocess
import sys

import pytest
from openpyxl import Workbook

from src.make_data import add_overflow_and_gaps, add_text_numbers, make_plate, write_excel
from src.parse import ParseError, parse_file, process_file


def save(plate, folder):
    path = folder / "plate.xlsx"
    write_excel(plate, path)
    return path


def test_clean_file_passes_every_rule(tmp_path):
    path = save(make_plate("CLEAN", seed=1), tmp_path)
    plate, report = process_file(path, tmp_path)
    assert len(plate.wells) == 192  # 96 wells x 2 wavelengths
    assert report["passed"]


def test_every_parsed_value_matches_what_was_written(tmp_path):
    original = make_plate("TRUTH", seed=2)
    plate = parse_file(save(original, tmp_path))
    for well in plate.wells:
        well_type, sample_id, concentration = original["plate_map"][well.well]
        assert well.value == original["reads"][well.wavelength_nm][well.well]
        assert well.well_type == well_type
        assert well.sample_id == sample_id
        assert well.concentration_ug_per_ml == (concentration or None)


def test_numbers_stored_as_text_are_read_as_numbers(tmp_path):
    messy = make_plate("TEXT", seed=3)
    expected = messy["reads"][562]["B5"]
    add_text_numbers(messy)
    plate = parse_file(save(messy, tmp_path))
    b5 = next(w for w in plate.wells if w.well == "B5" and w.wavelength_nm == 562)
    assert b5.value == expected
    assert plate.operator == "Synthetic User"


def test_overflow_and_empty_cells_are_flagged_not_dropped(tmp_path):
    messy = make_plate("GAPS", seed=4)
    add_overflow_and_gaps(messy)
    plate = parse_file(save(messy, tmp_path))
    flagged = {(w.well, w.wavelength_nm): w.flag for w in plate.wells if w.flag != "ok"}
    assert len(plate.wells) == 192
    assert flagged == {
        ("A1", 562): "overflow", ("A2", 562): "overflow",
        ("E9", 562): "missing", ("F12", 540): "missing",
    }


def test_same_file_can_be_parsed_twice(tmp_path):
    path = save(make_plate("AGAIN", seed=5), tmp_path)
    process_file(path, tmp_path)
    process_file(path, tmp_path)


def test_file_that_is_not_excel_gives_a_clear_error(tmp_path):
    path = tmp_path / "notes.xlsx"
    path.write_text("this is not a spreadsheet")
    with pytest.raises(ParseError, match="Could not read"):
        parse_file(path)


def run_command(*arguments):
    return subprocess.run(
        [sys.executable, "-m", "src.parse", *map(str, arguments)],
        capture_output=True, text=True,
    )


def test_command_line_writes_both_json_files(tmp_path):
    path = save(make_plate("CLI", seed=6), tmp_path)
    result = run_command(path, "--out-dir", tmp_path)
    assert result.returncode == 0
    assert json.loads((tmp_path / "CLI.json").read_text())["plate_id"] == "CLI"
    assert json.loads((tmp_path / "CLI_qc.json").read_text())["passed"]


def test_command_line_reports_errors_without_crashing(tmp_path):
    result = run_command(tmp_path / "nope.xlsx", "--out-dir", tmp_path)
    assert result.returncode == 1
    assert "File not found" in result.stderr
    assert "Traceback" not in result.stderr


def test_empty_workbook_gives_a_clear_error(tmp_path):
    book = Workbook()
    book.active.title = "Results"
    book.create_sheet("Plate Map")
    book.save(tmp_path / "empty.xlsx")
    with pytest.raises(ParseError, match="no 96-well grid"):
        parse_file(tmp_path / "empty.xlsx")
