"""Generate SYNTHETIC plate reader exports (a made-up BCA protein assay).

Usage: python -m src.make_data

Each plate is first built as a plain dictionary, then optionally damaged by a
small "break" function, then written to Excel.
"""

import random
from pathlib import Path

from openpyxl import Workbook

ROWS = "ABCDEFGH"
STANDARDS = [2000, 1500, 1000, 750, 500, 250, 125, 25]  # ug/mL, rows A-H


def make_plate(plate_id, seed):
    """Columns 1-2: standards. Column 3: blanks. Columns 4-12: triplicate samples."""
    rng = random.Random(seed)
    plate_map = {}
    reads = {562: {}, 540: {}}
    for r, row in enumerate(ROWS):
        for column in range(1, 13):
            if column <= 2:
                info = ["standard", f"STD{r + 1}", STANDARDS[r]]
                true_conc = STANDARDS[r]
            elif column == 3:
                info = ["blank", "BLANK", ""]
                true_conc = 0
            else:
                block = (column - 4) // 3
                if (column - 4) % 3 == 0:  # first of three replicates
                    sample_conc = rng.uniform(100, 1800)
                info = ["sample", f"S{block * 8 + r + 1:02d}", ""]
                true_conc = sample_conc
            well = f"{row}{column}"
            plate_map[well] = info
            for wavelength, strength in [(562, 1.0), (540, 0.85)]:
                signal = 0.09 + strength * 0.0011 * true_conc
                reads[wavelength][well] = round(signal * rng.gauss(1, 0.02), 3)
    return {
        "metadata": {
            "Instrument": "SyntheticReader 1000",
            "Plate ID": plate_id,
            "Read date": "2026-12-01 14:30",
            "Operator": "Synthetic User",
            "Wavelengths (nm)": "562, 540",
            "Units": "OD",
        },
        "grid_rows": list(ROWS),
        "reads": reads,
        "plate_map": plate_map,
    }


def write_excel(plate, path):
    book = Workbook()
    results = book.active
    results.title = "Results"
    for name, value in plate["metadata"].items():
        results.append([f"{name}:", value])
    for wavelength, values in plate["reads"].items():
        results.append([])
        results.append(["Read wavelength (nm)", wavelength])
        results.append([None] + list(range(1, 13)))
        for row in plate["grid_rows"]:
            results.append([row] + [values[f"{row}{c}"] for c in range(1, 13)])

    map_sheet = book.create_sheet("Plate Map")
    map_sheet.append(["Well", "Type", "Sample ID", "Conc (ug/mL)"])
    for well, info in plate["plate_map"].items():
        map_sheet.append([well] + info)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    book.save(path)


# ---------- Realistic mess that the parser should handle ----------

def add_text_numbers(plate):
    for well in ["B5", "D8", "G11"]:
        plate["reads"][562][well] = f"  {plate['reads'][562][well]} "
    plate["plate_map"]["C4"][0] = " Sample "
    plate["metadata"]["Operator"] = "  Synthetic User "


def add_overflow_and_gaps(plate):
    plate["reads"][562]["A1"] = "OVRFLW"
    plate["reads"][562]["A2"] = " OVRFLW"
    plate["reads"][562]["E9"] = None
    plate["reads"][540]["F12"] = None


# ---------- Broken files: the parser must reject these ----------

def missing_well(plate):
    del plate["plate_map"]["C7"]

def duplicate_plate_id(plate):
    plate["metadata"]["Plate ID"] = "PLATE-002"  # belongs to plate2.xlsx

def negative_value(plate):
    plate["reads"][562]["D6"] = -0.42

def unknown_well_type(plate):
    plate["plate_map"]["B4"][0] = "mystery"

def missing_metadata(plate):
    del plate["metadata"]["Plate ID"]

def unreadable_value(plate):
    plate["reads"][540]["F3"] = "ERR#7"

def missing_second_read(plate):
    del plate["reads"][540]

def standard_without_concentration(plate):
    plate["plate_map"]["E1"][2] = ""

# Each break function, with words its error message must contain.
BROKEN = {
    missing_well: "missing from the plate map: C7",
    duplicate_plate_id: "Duplicate plate ID 'PLATE-002'",
    negative_value: "Well D6 (562 nm), value",
    unknown_well_type: "Well B4 (562 nm), well_type",
    missing_metadata: "Missing metadata: Plate ID",
    unreadable_value: "Well F3 (540 nm): 'ERR#7' is not a number",
    missing_second_read: "Metadata lists reads at",
    standard_without_concentration: "a standard must have a concentration",
}


# ---------- Poor-quality files: they parse, but one QC rule must fail ----------

def lost_row(plate):
    plate["grid_rows"].remove("H")

def repeated_row(plate):
    plate["grid_rows"].insert(3, "C")

def overflow_well(plate):
    plate["reads"][562]["A4"] = "OVRFLW"

def contaminated_blank(plate):
    plate["reads"][562]["D3"] = 0.6

def bad_replicate(plate):
    plate["reads"][540]["B8"] *= 3

def swapped_standards(plate):
    reads = plate["reads"][562]
    for column in [1, 2]:
        reads[f"C{column}"], reads[f"E{column}"] = reads[f"E{column}"], reads[f"C{column}"]

# Each break function, with the QC rule that must fail and a well it must name.
POOR_QUALITY = {
    lost_row: ("has_96_unique_wells", "H1 (562 nm)"),
    repeated_row: ("no_duplicate_wells", "C1 (562 nm)"),
    overflow_well: ("no_overflow_or_missing", "A4 (562 nm) overflow"),
    contaminated_blank: ("blanks_are_low", "D3 (562 nm)"),
    bad_replicate: ("replicates_agree", "B8 (540 nm)"),
    swapped_standards: ("standards_increase", "C1 (562 nm)"),
}


def main():
    raw = Path("data/raw")

    plate1 = make_plate("PLATE-001", seed=1)  # messy, with unreadable wells
    add_text_numbers(plate1)
    add_overflow_and_gaps(plate1)
    write_excel(plate1, raw / "plate1.xlsx")

    write_excel(make_plate("PLATE-002", seed=2), raw / "plate2.xlsx")  # clean

    plate3 = make_plate("PLATE-003", seed=3)  # messy text, but every well readable
    add_text_numbers(plate3)
    write_excel(plate3, raw / "plate3.xlsx")

    for number, damage in enumerate([*BROKEN, *POOR_QUALITY], start=1):
        plate = make_plate(f"BROKEN-{number:03d}", seed=100 + number)
        damage(plate)
        write_excel(plate, raw / "broken" / f"{damage.__name__}.xlsx")


if __name__ == "__main__":
    main()
