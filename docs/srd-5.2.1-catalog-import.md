# SRD 5.2.1: complete spell and monster catalog import

Source: <https://media.dndbeyond.com/compendium-images/srd/5.2/SRD_CC_v5.2.1.pdf> (364 PDF pages).

The canonical SRD spell descriptions span printed pp. 107–175; the monster stat
blocks and Animals entries span pp. 258–end. The source PDF uses **two columns**.
A simple `pdftotext` line stream is unsafe because it interleaves adjacent
columns, including adjacent monster stat blocks. This importer uses PyMuPDF to
read each column in order, identifies the SRD's colored headings, and stages
one validated JSON file per detected record.

## Included catalog (validated from the attached PDF)

The repository now includes **339 SRD 5.2.1 spell records and 330 SRD 5.2.1
monster stat blocks**, extracted and installed from the complete 364-page PDF.
These include the separate *Animals* stat blocks (pp. 344–364). The import
preserves existing curated data where possible and stores original source page
references for auditing. Every spell and monster passes the repository's
canonical loading and validation checks.

**Important:** JSON validity and entry counts do not guarantee complete automatic
mechanical resolution. Spell effects and complex monster traits not explicitly
implemented in Python remain `manual` and require DM adjudication. PDF extraction
can contain artifacts in prose; inspect sensitive entries against the source.

## Reproduce the import

1. Download the exact linked SRD PDF to your computer.
2. Install the text extraction dependency with `python -m pip install pymupdf`.
3. From the repository root:

```bash
python import_srd_521.py ~/Downloads/SRD_CC_v5.2.1.pdf --staging /tmp/srd521-stage
cat /tmp/srd521-stage/report.json
```

The initial run does not change the current catalog. It rejects incomplete
entries, duplicate identifiers, and unexpectedly low coverage. When **all**
errors have been addressed, run the same command with `--install`. Verify:

```bash
python import_srd_521.py ~/Downloads/SRD_CC_v5.2.1.pdf --staging /tmp/srd521-stage --install
python validate_rules.py
python -m unittest discover -s tests -v
```

**Do not lower the coverage thresholds to bypass incomplete extraction.** The
minimums are the 339/330 coverage found in this PDF and are safety checks. Review the staged
`spells/` and `monsters/` entries for text layout and stat accuracy before
installing or publishing. The importer rejects missing stat blocks and incomplete core fields; it is not a proof of complete semantic rules coverage.

## Mechanics policy

- Existing spells retain their curated executable effect graphs, attacks,
  targeting and mechanics, flagged `requires_rules_review` against the new 2024
  text. New spells import with `resolution: manual` and no executable effects.
- Monster stat blocks preserve all extracted text in `stat_block_text`, and
  import structured scores, saves, defenses, attacks and named traits where
  recognized. Compound attacks with additional damage are not projected into
  misleading single-damage executable attacks. Descriptions that cannot be reliably translated to effects
  remain non-executable prose; check complex multiattack and legendary actions.
- New entries belong in `rules/srd_5_2_1/`. Do not blend 2014 or homebrew rules.
- Catalog validation is performed before overwriting any live JSON file.

## Attribution

This work includes material from the System Reference Document 5.2.1 (“SRD 5.2.1”) by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.
