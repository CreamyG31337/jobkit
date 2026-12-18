"""Convert Trimble Access / General Survey .job files to .jxl and PNEZD .csv.

Uses the 32-bit native ``gsconv*.dll`` converter installed with Trimble Remote
Device Manager / Trimble Business Center via Windows' built-in 32-bit
PowerShell host (``SysWOW64\\WindowsPowerShell\\v1.0\\powershell.exe``).
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

DEFAULT_CONVERTER_DIR = Path(
    r"C:\Program Files (x86)\Common Files\Trimble\Remote Device Manager\Converter"
)
DEFAULT_GEODATA_DIR = Path(r"C:\ProgramData\Trimble\GeoData")
DEFAULT_POWERSHELL32 = Path(
    r"C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe"
)

_CONVERTER_JOBXML_FILE = 29
_CONVERTER_PC_FORMAT = 2
_GSCONV_RE = re.compile(r"^gsconv(\d+)\.dll$", re.IGNORECASE)

_CSHARP_BRIDGE = r"""
using System;
using System.Runtime.InteropServices;
using System.Text;

public static class GsConvBridge {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct FunctionInfo {
        public short InfoSize;
        public short FileType;
        public short Version;
        public short Format;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 13)]
        public string FileMask;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 16)]
        public string MenuItem;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct FunctionInfoPlus {
        public short InfoSize;
        public short FileType;
        public short Version;
        public short Format;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 13)]
        public string FileMask;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 16)]
        public string MenuItem;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)]
        public string PathName;
    }

    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    public delegate bool CancelDelegate(IntPtr callerData);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    public delegate void ErrorDelegate(IntPtr errorMessage, IntPtr callerData);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    public delegate void ProgressDelegate(uint progress, uint total, IntPtr callerData);

    public static string LastError = "";
    private static bool OnCancel(IntPtr d) { return false; }
    private static void OnError(IntPtr msg, IntPtr d) {
        if (msg != IntPtr.Zero) LastError = Marshal.PtrToStringAnsi(msg) ?? "";
    }
    private static void OnProgress(uint p, uint t, IntPtr d) {}

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr LoadLibrary(string lpFileName);

    [DllImport("kernel32.dll", CharSet = CharSet.Ansi, SetLastError = true)]
    private static extern IntPtr GetProcAddress(IntPtr hModule, string procName);

    [UnmanagedFunctionPointer(CallingConvention.StdCall)]
    private delegate short ThisVersionFn();

    [UnmanagedFunctionPointer(CallingConvention.StdCall, CharSet = CharSet.Unicode)]
    private delegate short InspectFileWFn(
        string InFilename, ref FunctionInfo infoA, StringBuilder Display);

    [UnmanagedFunctionPointer(CallingConvention.StdCall, CharSet = CharSet.Unicode)]
    private delegate short TranslatePlusWFn(
        [MarshalAs(UnmanagedType.LPWStr)] string InFilename,
        ref FunctionInfoPlus infoIP,
        [MarshalAs(UnmanagedType.LPWStr)] string OutFilename,
        ref FunctionInfoPlus infoOP,
        IntPtr Fcancel, IntPtr Ferror, IntPtr Fprogress, IntPtr Reserved);

    private static T GetFn<T>(IntPtr mod, string name) where T : class {
        IntPtr p = GetProcAddress(mod, name);
        if (p == IntPtr.Zero) throw new Exception("Missing export " + name);
        return (T)(object)Marshal.GetDelegateForFunctionPointer(p, typeof(T));
    }

    public static string Convert(string jobPath, string jxlPath, string geodataDir, string defaultDll, string dllMapJson) {
        LastError = "";
        IntPtr inspMod = LoadLibrary(defaultDll);
        if (inspMod == IntPtr.Zero) throw new Exception("Failed to load " + defaultDll);
        var inspectFn = GetFn<InspectFileWFn>(inspMod, "converter_InspectFileW");

        var info = new FunctionInfo();
        info.InfoSize = (short)Marshal.SizeOf(typeof(FunctionInfo));
        var sb = new StringBuilder(4096);
        short irc = inspectFn(jobPath, ref info, sb);
        if (irc == 0) {
            throw new Exception("converter_InspectFileW failed for: " + jobPath);
        }

        string chosenDll = defaultDll;
        string verKey = "\"" + info.Version.ToString() + "\":\"";
        int idx = dllMapJson.IndexOf(verKey, StringComparison.Ordinal);
        if (idx >= 0) {
            int start = idx + verKey.Length;
            int end = dllMapJson.IndexOf("\"", start, StringComparison.Ordinal);
            if (end > start) {
                chosenDll = dllMapJson.Substring(start, end - start).Replace("\\\\", "\\");
            }
        }

        IntPtr convMod = (chosenDll == defaultDll) ? inspMod : LoadLibrary(chosenDll);
        if (convMod == IntPtr.Zero) throw new Exception("Failed to load " + chosenDll);
        var verFn = GetFn<ThisVersionFn>(convMod, "converter_ThisVersion");
        var transFn = GetFn<TranslatePlusWFn>(convMod, "converter_TranslatePlusW");

        short ver = verFn();
        var inInfo = new FunctionInfoPlus {
            InfoSize = (short)Marshal.SizeOf(typeof(FunctionInfoPlus)),
            FileType = info.FileType,
            Version = info.Version,
            Format = info.Format,
            FileMask = info.FileMask,
            MenuItem = info.MenuItem,
            PathName = geodataDir
        };
        var outInfo = new FunctionInfoPlus {
            InfoSize = (short)Marshal.SizeOf(typeof(FunctionInfoPlus)),
            FileType = __JXL_TYPE__,
            Version = ver,
            Format = __PC_FORMAT__,
            FileMask = "*.JXL",
            MenuItem = "JobXML file",
            PathName = geodataDir
        };

        CancelDelegate c = OnCancel;
        ErrorDelegate e = OnError;
        ProgressDelegate p = OnProgress;
        short trc = transFn(
            jobPath, ref inInfo, jxlPath, ref outInfo,
            Marshal.GetFunctionPointerForDelegate(c),
            Marshal.GetFunctionPointerForDelegate(e),
            Marshal.GetFunctionPointerForDelegate(p),
            IntPtr.Zero);
        GC.KeepAlive(c); GC.KeepAlive(e); GC.KeepAlive(p);
        if (trc == 0) {
            throw new Exception("converter_TranslatePlusW failed (" + LastError + ") for: " + jobPath);
        }
        return sb.ToString();
    }
}
"""


def find_gsconv_map(converter_dir=DEFAULT_CONVERTER_DIR) -> dict[int, Path]:
    """Return ``{version_int: path}`` for all ``gsconv*.dll`` files in ``converter_dir``."""
    cdir = Path(converter_dir)
    if not cdir.is_dir():
        raise FileNotFoundError(f"Trimble converter folder not found: {cdir}")
    out: dict[int, Path] = {}
    for entry in cdir.iterdir():
        m = _GSCONV_RE.match(entry.name)
        if m and entry.is_file():
            out[int(m.group(1))] = entry
    if not out:
        raise FileNotFoundError(f"No gsconv*.dll found in {cdir}")
    return out


def find_gsconv(dll_path=None, converter_dir=DEFAULT_CONVERTER_DIR):
    """Return ``(path_to_gsconv_dll, numeric_version)`` for the newest installed DLL."""
    if dll_path is not None:
        p = Path(dll_path)
        if not p.is_file():
            raise FileNotFoundError(f"gsconv DLL not found: {p}")
        m = _GSCONV_RE.match(p.name)
        return p, (int(m.group(1)) if m else 0)

    versions = find_gsconv_map(converter_dir=converter_dir)
    best_ver = max(versions)
    return versions[best_ver], best_ver


def _trailing_slash(path: Path) -> str:
    s = str(path)
    return s if s.endswith("\\") else s + "\\"


def _run_gsconv_batch(
    pairs, *, dll_path: Path, geodata_dir: Path, dll_map: dict[int, Path] | None = None, timeout: int = 120
):
    """Invoke 32-bit PowerShell once to convert a list of ``(job_path, jxl_path)`` pairs."""
    ps32 = DEFAULT_POWERSHELL32
    if not ps32.is_file():
        raise FileNotFoundError(f"32-bit PowerShell not found: {ps32}")

    cs_src = (
        _CSHARP_BRIDGE.replace("__JXL_TYPE__", str(_CONVERTER_JOBXML_FILE))
        .replace("__PC_FORMAT__", str(_CONVERTER_PC_FORMAT))
    )
    geo = _trailing_slash(geodata_dir)
    map_json = json.dumps({str(k): str(v) for k, v in (dll_map or {}).items()}, separators=(",", ":"))

    with tempfile.TemporaryDirectory(prefix="jobkit_job2jxl_") as tmp:
        tmp_dir = Path(tmp)
        manifest_path = tmp_dir / "jobs.json"
        map_path = tmp_dir / "dll_map.json"
        ps_path = tmp_dir / "convert.ps1"
        manifest_path.write_text(
            json.dumps([{"job": str(j), "jxl": str(x)} for j, x in pairs]),
            encoding="utf-8",
        )
        map_path.write_text(map_json, encoding="utf-8")
        ps_script = f"""$ErrorActionPreference = 'Stop'
$env:PATH = {json.dumps(str(dll_path.parent))} + ';' + $env:PATH
Add-Type -TypeDefinition @'
{cs_src}
'@
$items = Get-Content -Raw -Encoding UTF8 {json.dumps(str(manifest_path))} | ConvertFrom-Json
$dllMap = Get-Content -Raw -Encoding UTF8 {json.dumps(str(map_path))}
$geo = {json.dumps(geo)}
$defDll = {json.dumps(str(dll_path))}
foreach ($it in $items) {{
    $parent = Split-Path -Parent $it.jxl
    if ($parent -and -not (Test-Path $parent)) {{ New-Item -ItemType Directory -Path $parent -Force | Out-Null }}
    if (Test-Path $it.jxl) {{ Remove-Item $it.jxl -Force }}
    $title = [GsConvBridge]::Convert($it.job, $it.jxl, $geo, $defDll, $dllMap)
    Write-Output ("OK`t" + $it.job + "`t" + $it.jxl + "`t" + $title)
}}
"""
        ps_path.write_text(ps_script, encoding="utf-8")
        proc = subprocess.run(
            [str(ps32), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_path)],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if proc.returncode != 0:
            msg = (proc.stderr or proc.stdout or "").strip()
            raise RuntimeError(f"gsconv conversion failed (exit {proc.returncode}): {msg}")

    titles = {}
    for line in proc.stdout.splitlines():
        if line.startswith("OK\t"):
            _, job_s, _, title = (line.split("\t", 3) + [""])[:4]
            titles[job_s] = title
    return titles


def read_jxl_points(jxl_path, *, include_deleted: bool = False) -> list[dict]:
    """Read grid points from a Trimble JobXML (``.jxl``), keeping latest non-deleted by name."""
    root = ET.parse(str(jxl_path)).getroot()
    fb = root.find("FieldBook")
    if fb is None:
        return []

    by_name: dict[str, dict] = {}
    for rec in fb.findall("PointRecord"):
        deleted = (rec.findtext("Deleted") or "").strip().lower() == "true"
        if deleted and not include_deleted:
            continue
        name = (rec.findtext("Name") or "").strip()
        if not name:
            continue
        grid = rec.find("ComputedGrid")
        if grid is None:
            grid = rec.find("Grid")
        if grid is None:
            continue
        n_txt = grid.findtext("North")
        e_txt = grid.findtext("East")
        z_txt = grid.findtext("Elevation")
        if n_txt is None or e_txt is None or z_txt is None:
            continue
        try:
            n, e, z = float(n_txt), float(e_txt), float(z_txt)
        except ValueError:
            continue
        by_name[name] = {
            "id": name,
            "n": n,
            "e": e,
            "z": z,
            "code": (rec.findtext("Code") or "").strip(),
        }
    return list(by_name.values())


def write_pnezd_csv(out_path, points: list[dict]) -> Path:
    """Write ``points`` (dicts with ``id, n, e, z, code``) to a PNEZD CSV file."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"{p['id']},{p['n']:.4f},{p['e']:.4f},{p['z']:.4f},{p.get('code', '')}"
        for p in points
    ]
    out.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return out


def jxl_to_csv(jxl_path, out_csv=None) -> tuple[Path, int]:
    """Export points from ``jxl_path`` to a PNEZD CSV file."""
    jxl = Path(jxl_path)
    out = Path(out_csv) if out_csv else jxl.with_suffix(".csv")
    pts = read_jxl_points(jxl)
    write_pnezd_csv(out, pts)
    return out, len(pts)


def job_to_jxl(
    job_path,
    out_jxl=None,
    *,
    dll_path=None,
    geodata_dir=None,
    overwrite: bool = True,
    timeout: int = 60,
):
    """Convert a single Trimble ``.job`` file to ``.jxl`` (JobXML)."""
    job = Path(job_path)
    if not job.is_file():
        raise FileNotFoundError(f"Job file not found: {job}")
    jxl = Path(out_jxl) if out_jxl else job.with_suffix(".jxl")
    if jxl.exists() and not overwrite:
        return {"job": str(job), "jxl": str(jxl), "title": "", "skipped": True}

    dll, _ = find_gsconv(dll_path=dll_path)
    dll_map = None if dll_path is not None else find_gsconv_map(dll.parent)
    geo = Path(geodata_dir) if geodata_dir else DEFAULT_GEODATA_DIR
    titles = _run_gsconv_batch(
        [(job, jxl)], dll_path=dll, geodata_dir=geo, dll_map=dll_map, timeout=timeout
    )
    if not jxl.is_file():
        raise RuntimeError(f"Expected output JXL was not created: {jxl}")
    return {"job": str(job), "jxl": str(jxl), "title": titles.get(str(job), ""), "skipped": False}


def collect_job_files(inputs, *, recursive: bool = False) -> list[Path]:
    """Expand file/directory inputs into a deduplicated, sorted list of ``.job`` files."""
    found: list[Path] = []
    seen: set[Path] = set()
    for raw in inputs:
        p = Path(raw)
        if p.is_file():
            if p not in seen:
                seen.add(p)
                found.append(p)
        elif p.is_dir():
            it = p.rglob("*.job") if recursive else p.glob("*.job")
            for f in sorted(it):
                if f.is_file() and f not in seen:
                    seen.add(f)
                    found.append(f)
        else:
            raise FileNotFoundError(f"Input not found: {p}")
    return found


def batch_job_to_jxl(
    inputs,
    out=None,
    *,
    recursive: bool = False,
    csv: bool = False,
    overwrite: bool = False,
    dll_path=None,
    geodata_dir=None,
    timeout: int = 120,
) -> list[dict]:
    """Convert one or more ``.job`` files (or folders) to ``.jxl`` and optionally ``.csv``."""
    jobs = collect_job_files(inputs, recursive=recursive)
    if not jobs:
        return []

    single_file_out = (
        out is not None and len(jobs) == 1 and str(out).lower().endswith(".jxl")
    )
    pairs: list[tuple[Path, Path]] = []
    results: list[dict] = []
    to_convert: list[tuple[int, Path, Path]] = []

    for job in jobs:
        if single_file_out:
            jxl = Path(out)
        elif out is not None:
            jxl = Path(out) / job.with_suffix(".jxl").name
        else:
            jxl = job.with_suffix(".jxl")
        skipped = jxl.exists() and not overwrite
        idx = len(results)
        results.append({"job": str(job), "jxl": str(jxl), "title": "", "skipped": skipped})
        if not skipped:
            to_convert.append((idx, job, jxl))
            pairs.append((job, jxl))

    if pairs:
        dll, _ = find_gsconv(dll_path=dll_path)
        dll_map = None if dll_path is not None else find_gsconv_map(dll.parent)
        geo = Path(geodata_dir) if geodata_dir else DEFAULT_GEODATA_DIR
        titles = _run_gsconv_batch(
            pairs, dll_path=dll, geodata_dir=geo, dll_map=dll_map, timeout=timeout
        )
        for idx, job, jxl in to_convert:
            if not jxl.is_file():
                raise RuntimeError(f"Expected output JXL was not created: {jxl}")
            results[idx]["title"] = titles.get(str(job), "")

    if csv:
        for item in results:
            jxl = Path(item["jxl"])
            csv_path = jxl.with_suffix(".csv")
            if csv_path.exists() and not overwrite:
                item["csv"] = str(csv_path)
                item["points"] = None
                continue
            _, npts = jxl_to_csv(jxl, csv_path)
            item["csv"] = str(csv_path)
            item["points"] = npts

    return results
