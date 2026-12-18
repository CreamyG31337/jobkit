# jobkit

Headless Trimble Access `.job` / `.jxl` conversion and Trimble Business Center (TBC) field/report QA tools.

## Commands

```bash
# Convert .job -> .jxl (and optionally PNEZD .csv) using installed 32-bit gsconv*.dll
python -m jobkit job2jxl path/to/file_or_folder -r --csv

# Export .jxl -> PNEZD .csv
python -m jobkit jxl2csv path/to/file.jxl

# Total-station setup/backsight/MTA, duplicate-point, and .fxl feature-code QA
python -m jobkit fieldqa input.jxl --out out_dir

# Auto-detect and audit 10 TBC HTML/PDF report types
python -m jobkit audit-tbc report.html --out out_dir
```

## Tests

```bash
python -m pytest tests
```
