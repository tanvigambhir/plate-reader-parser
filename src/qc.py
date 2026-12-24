"""Data-quality rules. Each rule takes a Plate and returns a list of what failed.

An empty list means the rule passed. Rules 4-6 use only wells flagged "ok",
because rule 3 already reports the others.
"""

from collections import defaultdict
from statistics import mean, stdev

MAX_BLANK_OD = 0.15
MAX_CV = 0.20


def label(well):
    return f"{well.well} ({well.wavelength_nm} nm)"


def readable(plate, wavelength, well_types):
    """Wells of these types, at this wavelength, that have a value."""
    return [
        w for w in plate.wells
        if w.wavelength_nm == wavelength and w.well_type in well_types and w.flag == "ok"
    ]


def has_96_unique_wells(plate):
    expected = [f"{row}{column}" for row in "ABCDEFGH" for column in range(1, 13)]
    failed = []
    for wavelength in plate.wavelengths_nm:
        found = {w.well for w in plate.wells if w.wavelength_nm == wavelength}
        failed += [f"{well} ({wavelength} nm)" for well in expected if well not in found]
    return failed


def no_duplicate_wells(plate):
    seen = set()
    failed = []
    for well in plate.wells:
        if label(well) in seen:
            failed.append(label(well))
        seen.add(label(well))
    return failed


def no_overflow_or_missing(plate):
    return [f"{label(w)} {w.flag}" for w in plate.wells if w.flag != "ok"]


def blanks_are_low(plate):
    failed = []
    for wavelength in plate.wavelengths_nm:
        blanks = readable(plate, wavelength, ["blank"])
        if not blanks:
            failed.append(f"no readable blanks ({wavelength} nm)")
        failed += [label(w) for w in blanks if w.value >= MAX_BLANK_OD]
    return failed


def replicates_agree(plate):
    """Coefficient of variation = standard deviation / mean."""
    failed = []
    for wavelength in plate.wavelengths_nm:
        groups = defaultdict(list)
        for well in readable(plate, wavelength, ["sample", "standard"]):
            groups[well.sample_id].append(well)
        for wells in groups.values():
            values = [w.value for w in wells]
            if len(values) < 2 or mean(values) == 0:
                continue  # CV is undefined
            if stdev(values) / mean(values) >= MAX_CV:
                failed += [label(w) for w in wells]
    return failed


def standards_increase(plate):
    """Mean OD must rise with every step up in concentration."""
    failed = []
    for wavelength in plate.wavelengths_nm:
        levels = defaultdict(list)
        for well in readable(plate, wavelength, ["standard"]):
            levels[well.concentration_ug_per_ml].append(well)
        if len(levels) < 2:
            failed.append(f"fewer than 2 readable standards ({wavelength} nm)")
        ordered = [levels[concentration] for concentration in sorted(levels)]
        for lower, higher in zip(ordered, ordered[1:]):
            if mean(w.value for w in higher) <= mean(w.value for w in lower):
                failed += [label(w) for w in higher]
    return failed


RULES = [
    has_96_unique_wells,
    no_duplicate_wells,
    no_overflow_or_missing,
    blanks_are_low,
    replicates_agree,
    standards_increase,
]


def run_qc(plate):
    """Run every rule and return a report that can be saved as JSON."""
    results = []
    for rule in RULES:
        failed = rule(plate)
        results.append({"rule": rule.__name__, "passed": not failed, "failed": failed})
    return {
        "plate_id": plate.plate_id,
        "source_sha256": plate.provenance.sha256,
        "passed": all(result["passed"] for result in results),
        "rules": results,
    }
