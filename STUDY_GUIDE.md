# Study guide

Read the code in this order. Answer each question out loud before opening the answer.
This file is for you; leave it out of the public repo if you like.

## 1. `src/make_data.py`: the input
Each plate is a dictionary first and an Excel file second. Small "break" functions damage
the dictionary, so each broken file has exactly one known problem.

**Q: Why use a fixed random seed?**
<details><summary>Answer</summary>The same numbers come out every time, so a test that
passes today fails later only if the code changed.</details>

## 2. `src/parse.py`: Excel to table
- `read_sheets` turns every cell into stripped text.
- `read_metadata` builds a dictionary from the rows above the first grid.
- `read_grids` remembers the current wavelength and reads any row labelled A-H.
- `join_plate_map` adds the well type, sample ID and concentration.

**Q: Why long format (one row per reading) instead of the 8 x 12 grid?**
<details><summary>Answer</summary>Each row can carry its own wavelength, flag and sample
ID. Joining, validating and grouping replicates all become simple.</details>

**Q: Why check for unmapped wells before the left join?**
<details><summary>Answer</summary>A left join would not fail. It would quietly fill those
wells with empty values.</details>

## 3. `src/models.py`: the schema
Creating `Well(...)` makes pydantic check each field against its type and limits, and
convert where safe (the text "562" becomes the integer 562). After the fields pass, the
`model_validator` runs checks that involve two fields. If anything fails, no `Well` is
created and a `ValidationError` lists the problems.

**Q: What happens to a well with the type "mystery"?**
<details><summary>Answer</summary>`Literal` rejects it. `build_wells` catches the error,
adds the well name, checks the remaining wells, then raises one `ParseError` listing every
problem. `main` prints it and exits with code 1.</details>

**Q: Why is an overflow stored as None plus a flag, not 0 or a large number?**
<details><summary>Answer</summary>A made-up number would enter averages unnoticed. None
cannot, and the flag says why the value is absent.</details>

## 4. `src/qc.py`: the rules
Each rule takes a plate and returns the wells that failed. An empty list is a pass.

**Q: Why are these not in the schema?**
<details><summary>Answer</summary>The schema asks "is this a valid record?" QC asks "is
this good data?" A contaminated blank is a valid record of a bad result, so it should be
kept and reported.</details>

**Q: What is CV, and why not use the standard deviation alone?**
<details><summary>Answer</summary>Standard deviation divided by the mean. It makes spread
comparable between low and high readings.</details>

## 5. `process_file`: provenance
**Q: What does the SHA-256 hash prove?**
<details><summary>Answer</summary>If the hash still matches, the source file has not
changed. It does not prove the data is correct. Here it also separates parsing one file
twice (fine) from two files sharing a plate ID (an error).</details>

## 6. `tests/`
**Q: Why does the QC test check that only one rule failed?**
<details><summary>Answer</summary>A rule that always failed would "catch" everything. This
also shows that the rules do not raise false alarms.</details>

## Make it yours
1. Change `MAX_CV` to 0.01, run plate2 and explain the result.
2. Add a seventh rule yourself, such as "each sample has 3 replicates", with a break
   function and a test.
3. Delete the body of `blanks_are_low`, rewrite it from memory and run the tests.
