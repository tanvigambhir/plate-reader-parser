"""Turn a plate reader Excel export into validated JSON plus a QC report.

Usage: python -m src.parse data/raw/plate1.xlsx
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from zipfile import BadZipFile

import pandas as pd
from pydantic import ValidationError

from src.models import Plate, Provenance, Well
from src.qc import run_qc

PARSER_VERSION = "1.0.0"
READ_LABEL = "Read wavelength (nm)"
REQUIRED_METADATA = [
    "Instrument", "Plate ID", "Read date", "Operator", "Wavelengths (nm)", "Units",
]
MAP_COLUMNS = ["Well", "Type", "Sample ID", "Conc (ug/mL)"]


class ParseError(Exception):
    """The file cannot be turned into a valid plate. The message is for humans."""


# ---------- Reading the Excel file ----------

def clean_text(cell):
    return str(cell).strip()


def read_sheets(path):
    """Return the results sheet and plate map as tables of stripped text."""
    try:
        # dtype=object and keep_default_na=False stop pandas from guessing types,
        # so an empty cell stays "" and we decide what it means.
        sheets = pd.read_excel(
            path, sheet_name=["Results", "Plate Map"],
            header=None, dtype=object, keep_default_na=False,
        )
    except FileNotFoundError:
        raise ParseError(f"File not found: {path}")
    except (ValueError, KeyError, OSError, BadZipFile) as error:
        raise ParseError(f"Could not read this as a plate reader Excel file: {error}")
    results, plate_map = sheets["Results"], sheets["Plate Map"]
    if results.shape[1] < 13 or plate_map.empty:
        raise ParseError("The Results sheet has no 96-well grid or the Plate Map is empty")
    # Every cell becomes text without extra spaces.
    return results.map(clean_text), plate_map.map(clean_text)


def read_metadata(results):
    """Read the label/value rows above the first grid into a dictionary."""
    metadata = {}
    for _, row in results.iterrows():
        if row[0] == READ_LABEL:
            break
        if row[0]:
            metadata[row[0].rstrip(":")] = row[1]

    missing = [label for label in REQUIRED_METADATA if not metadata.get(label)]
    if missing:
        raise ParseError(f"Missing metadata: {', '.join(missing)}")
    return metadata


def read_value(text):
    """Turn one grid cell into (value, flag)."""
    if text == "":
        return None, "missing"
    if text.upper() == "OVRFLW":
        return None, "overflow"
    return float(text), "ok"


def read_grids(results):
    """Convert every grid to long format: one row per well per wavelength."""
    records = []
    problems = []
    wavelength = None
    for i, row in results.iterrows():
        if row[0] == READ_LABEL:
            wavelength = row[1]
            header = list(results.iloc[i + 1, 1:13]) if i + 1 < len(results) else []
            if header != [str(n) for n in range(1, 13)]:
                raise ParseError(f"The {wavelength} nm grid does not have columns 1-12")
        elif wavelength and row[0] in list("ABCDEFGH"):
            for column in range(1, 13):
                well = f"{row[0]}{column}"
                try:
                    value, flag = read_value(row[column])
                except ValueError:
                    problems.append(
                        f"Well {well} ({wavelength} nm): '{row[column]}' is not a number"
                    )
                    continue
                records.append({
                    "well": well, "row": row[0], "column": column,
                    "wavelength_nm": wavelength, "value": value, "flag": flag,
                })
    if problems:
        raise ParseError("\n".join(problems))
    if not records:
        raise ParseError("No 96-well grid found")
    return pd.DataFrame(records)


def read_plate_map(sheet):
    """Read the plate map sheet: one row per well."""
    if list(sheet.iloc[0]) != MAP_COLUMNS:
        raise ParseError(f"Plate map columns must be: {', '.join(MAP_COLUMNS)}")
    plate_map = sheet.iloc[1:].copy()
    plate_map.columns = ["well", "well_type", "sample_id", "concentration_ug_per_ml"]
    plate_map["well_type"] = plate_map["well_type"].str.lower()

    repeated = plate_map.loc[plate_map["well"].duplicated(), "well"]
    if len(repeated):
        raise ParseError(f"Plate map lists a well twice: {', '.join(repeated)}")
    return plate_map


def join_plate_map(readings, plate_map):
    """Add well type, sample ID and concentration to every reading."""
    unmapped = readings.loc[~readings["well"].isin(plate_map["well"]), "well"].unique()
    if len(unmapped):
        raise ParseError(f"Wells missing from the plate map: {', '.join(unmapped)}")
    return readings.merge(plate_map, on="well", how="left")


# ---------- Validating against the schema ----------

def describe_errors(error, prefix=""):
    """Turn a pydantic ValidationError into short readable lines."""
    lines = []
    for item in error.errors():
        field = ".".join(str(part) for part in item["loc"])
        got = f" (got {item['input']!r})" if field else ""
        lines.append(f"{prefix}{field + ': ' if field else ''}{item['msg']}{got}")
    return lines


def build_wells(table, units):
    """Validate every reading, collecting all problems instead of stopping at one."""
    wells = []
    problems = []
    for record in table.to_dict("records"):
        # pandas stores None as NaN in number columns, so set it back.
        if record["flag"] != "ok":
            record["value"] = None
        if record["concentration_ug_per_ml"] == "":
            record["concentration_ug_per_ml"] = None
        try:
            wells.append(Well(**record, units=units))
        except ValidationError as error:
            prefix = f"Well {record['well']} ({record['wavelength_nm']} nm), "
            problems += describe_errors(error, prefix)
    if problems:
        raise ParseError("\n".join(problems))
    return wells


def parse_file(path):
    """Read one Excel export and return a validated Plate."""
    path = Path(path)
    results, map_sheet = read_sheets(path)
    metadata = read_metadata(results)
    readings = read_grids(results)
    table = join_plate_map(readings, read_plate_map(map_sheet))

    # The metadata says which reads to expect, so a lost grid cannot go unnoticed.
    expected = [w.strip() for w in metadata["Wavelengths (nm)"].split(",")]
    found = list(readings["wavelength_nm"].unique())
    if found != expected:
        raise ParseError(f"Metadata lists reads at {expected} nm but found {found} nm")

    wells = build_wells(table, metadata["Units"])
    try:
        return Plate(
            plate_id=metadata["Plate ID"],
            instrument=metadata["Instrument"],
            operator=metadata["Operator"],
            read_date=metadata["Read date"],
            wavelengths_nm=expected,
            wells=wells,
            provenance=Provenance(
                source_file=path.name,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                parser_version=PARSER_VERSION,
                parsed_at=datetime.now(timezone.utc),
            ),
        )
    except ValidationError as error:
        raise ParseError("\n".join(describe_errors(error)))


# ---------- Writing the output ----------

def process_file(path, out_dir):
    """Parse one file, run QC and write both JSON files. Returns (plate, report)."""
    plate = parse_file(path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    plate_path = out_dir / f"{plate.plate_id}.json"

    # Same plate ID from a different file means two plates share one ID.
    if plate_path.exists():
        earlier = json.loads(plate_path.read_text())["provenance"]
        if earlier["sha256"] != plate.provenance.sha256:
            raise ParseError(
                f"Duplicate plate ID '{plate.plate_id}': already used by "
                f"{earlier['source_file']}. If this file replaces it, delete {plate_path}"
            )

    report = run_qc(plate)
    plate_path.write_text(plate.model_dump_json(indent=2))
    (out_dir / f"{plate.plate_id}_qc.json").write_text(json.dumps(report, indent=2))
    return plate, report


def main():
    arguments = argparse.ArgumentParser(description="Parse a plate reader Excel export.")
    arguments.add_argument("file")
    arguments.add_argument("--out-dir", default="data/processed")
    args = arguments.parse_args()

    try:
        plate, report = process_file(args.file, args.out_dir)
    except ParseError as error:
        print(f"ERROR: {args.file} is not valid.\n{error}", file=sys.stderr)
        return 1

    print(f"Parsed {plate.plate_id}: {len(plate.wells)} readings")
    for rule in report["rules"]:
        status = "PASS" if rule["passed"] else "FAIL"
        print(f"  {status}  {rule['rule']}  {', '.join(rule['failed'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
