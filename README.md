# Plate-Reader Data Parser

Turns a messy Excel export from a 96-well plate reader into validated JSON, with a
data-quality (QC) report and a record of where the data came from.

**All data in this repository is synthetic.** It imitates a BCA protein assay read at
562 and 540 nm. No real instrument or experiment produced it.

## Run it

Needs Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m src.parse data/raw/plate1.xlsx     # parse one file
python -m pytest                             # run the tests
python -m src.make_data                      # regenerate the synthetic files
```

If you regenerate the synthetic files, empty `data/processed/` first. The new files have
new hashes, so the parser would report their plate IDs as duplicates.

## Example

**Input:** `data/raw/plate1.xlsx` has a metadata block, two 8 x 12 grids and a plate map
sheet. It includes `OVRFLW` cells, empty cells, numbers stored as text and extra spaces.

**Output on screen:**

```
Parsed PLATE-001: 192 readings
  PASS  has_96_unique_wells
  PASS  no_duplicate_wells
  FAIL  no_overflow_or_missing  A1 (562 nm) overflow, A2 (562 nm) overflow, E9 (562 nm) missing, F12 (540 nm) missing
  PASS  blanks_are_low
  PASS  replicates_agree
  PASS  standards_increase
```

**Output files:** `data/processed/PLATE-001.json` (the plate) and `PLATE-001_qc.json`
(the QC report). One reading looks like this:

```json
{
  "well": "A1", "row": "A", "column": 1, "wavelength_nm": 562,
  "value": null, "units": "OD", "flag": "overflow",
  "well_type": "standard", "sample_id": "STD1", "concentration_ug_per_ml": 2000.0
}
```

## Invalid file or failed QC?

- **Invalid file:** it cannot be trusted or understood. Nothing is written, the reason is
  printed, and the exit code is 1.
- **Failed QC:** the file is readable but the data has a problem. Both JSON files are
  written, and the report names the affected wells. The exit code is 0.

| Invalid files (8 types tested) | QC rules (6) |
|---|---|
| Well missing from the plate map | Exactly 96 unique wells per wavelength |
| Plate ID already used by another file | No duplicate wells |
| Negative value | No overflow or missing readings |
| Unknown well type | Blanks below 0.15 OD |
| Missing metadata | Replicate CV under 20% |
| Unreadable value | Standards increase with concentration |
| Missing second read | |
| Standard without a concentration | |

## Tests

23 tests. 14 of them inject one known problem each, and all 14 are caught: 8 of 8 invalid
files and 6 of 6 QC problems. For the QC problems, the test also checks that no other rule
fails.

## FAIR data principles

- **Findable:** each output is named by plate ID and carries its metadata.
- **Accessible:** output is plain JSON, readable without special software.
- **Interoperable:** well types, flags and units come from fixed lists.
- **Reusable:** each file records its source file name, SHA-256 hash, parser version and
  parse time.

This follows the ideas behind FAIR. Full FAIR compliance would also need things like a
persistent identifier, a public repository and a data licence.

## Limitations

- Input is synthetic. The parser has not been tested on a real instrument's export.
- It reads one layout: these metadata labels, grids in columns A-M and this plate map.
- The blank and CV limits are example values. A real assay needs its own.
- Negative readings are rejected. Blank-subtracted data can be negative, so it would need
  a different rule.
- A sample or standard with only one readable well has no CV to check.
- Parsing an unchanged file again overwrites its earlier output.
