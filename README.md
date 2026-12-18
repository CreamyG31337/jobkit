# jobkit

Headless Trimble Access `.job` / `.jxl` conversion and Trimble Business Center (TBC) field/report QA tools.

## Requirements

- **`.job` → `.jxl` (`job2jxl`):**
  - Windows with 32-bit PowerShell (`C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe`).
  - Version-matched Trimble `gsconv*.dll` files (default: `C:\Program Files (x86)\Common Files\Trimble\Remote Device Manager\Converter\`, override with `--dll`).
  - Trimble geodetic database files (default: `C:\ProgramData\Trimble\GeoData\`, override with `--geodata`).
  - *Licensing note:* `gsconv*.dll` ships with Trimble Remote Device Manager / Data Transfer (and TBC / SCS Data Manager) and only imports standard Win32 DLLs—no TBC license or HASP key is required.
- **`jxl2csv`, `fieldqa`, `audit-tbc`:** pure Python (no `gsconv*.dll` or Trimble install needed; `fieldqa` uses `surfpatch` for DXF/map output).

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
