"""CLI for jobkit: headless Trimble .job -> .jxl and .jxl -> PNEZD .csv."""

from __future__ import annotations

import argparse
import sys

from .gsconv import batch_job_to_jxl, jxl_to_csv


def _utf8():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")


def cmd_job2jxl(a):
    _utf8()
    res = batch_job_to_jxl(
        a.inputs,
        out=a.out,
        recursive=a.recursive,
        csv=a.csv,
        overwrite=a.overwrite,
        dll_path=a.dll,
        geodata_dir=a.geodata,
    )
    if not res:
        print("no .job files found")
        return 0
    for r in res:
        status = "skipped (exists)" if r["skipped"] else "converted"
        msg = f"{status}: {r['job']} -> {r['jxl']}"
        if r.get("csv"):
            npts = f" ({r['points']} pts)" if r.get("points") is not None else ""
            msg += f" + {r['csv']}{npts}"
        print(msg)
    return 0


def cmd_jxl2csv(a):
    _utf8()
    out, npts = jxl_to_csv(a.jxl, a.out)
    print(f"exported {npts} points -> {out}")
    return 0


def cmd_fieldqa(a):
    from . import fieldqa
    _utf8()
    sm, paths = fieldqa.run_fieldqa(
        a.inputs,
        out_dir=a.out,
        control_path=a.control,
        fxl_path=a.fxl,
        bs_tol_mm=a.bs_tol_mm,
        mta_tol_mm=a.mta_tol_mm,
        dup_tol=a.dup_tol,
        build_dxf=a.build_dxf,
        name=a.name,
        title=a.title,
    )
    print(
        f"fieldqa ({sm['n_shots']} shots): BS fails {sm['bs_fails']}, MTA fails {sm['mta_fails']}, "
        f"HT flags {sm['target_height_flags']}, dup IDs {sm['dup_id_count']}, "
        f"unknown codes {sm['unknown_code_count']} -> {sm['status']}"
    )
    for k in ("pdf", "xlsx", "dxf", "json"):
        if paths.get(k):
            print(f"wrote {paths[k]}")
    if sm["status"] != "PASS" and not a.no_fail_exit:
        return 2
    return 0


def cmd_audit_tbc(a):
    from . import audit_tbc
    _utf8()
    sm, paths = audit_tbc.run_audit_tbc(
        a.reports,
        out_dir=a.out,
        ctrl_tol_mm=a.ctrl_tol_mm,
        rms_tol_m=a.rms_tol_m,
        min_ratio=a.min_ratio,
        cal_tol_mm=a.cal_tol_mm,
        name=a.name,
        title=a.title,
    )
    print(
        f"audit-tbc ({sm['n_reports']} reports): FAILs {sm['total_fails']}, WARNs {sm['total_warnings']} -> {sm['status']}"
    )
    for k in ("pdf", "xlsx", "json"):
        print(f"wrote {paths[k]}")
    if sm["status"] == "FAIL" and not a.no_fail_exit:
        return 2
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="jobkit",
        description="Headless Trimble Access .job -> .jxl and .jxl -> PNEZD .csv tools",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser(
        "job2jxl",
        help="convert Trimble Access .job files to .jxl via gsconv*.dll (and optionally PNEZD .csv)",
    )
    sp.set_defaults(fn=cmd_job2jxl)
    sp.add_argument("inputs", nargs="+", help=".job file(s) or folder(s)")
    sp.add_argument("--out", help="output .jxl file (single input) or output folder")
    sp.add_argument("--csv", action="store_true", help="also export PNEZD .csv from each .jxl")
    sp.add_argument("-r", "--recursive", action="store_true", help="scan folders recursively for .job files")
    sp.add_argument("--overwrite", action="store_true", help="overwrite existing .jxl / .csv files")
    sp.add_argument("--dll", help="optional path to gsconv*.dll")
    sp.add_argument("--geodata", help="optional path to Trimble GeoData folder")

    sp = sub.add_parser("jxl2csv", help="export Trimble Access .jxl points to PNEZD CSV")
    sp.set_defaults(fn=cmd_jxl2csv)
    sp.add_argument("jxl", help="Trimble Access .jxl file")
    sp.add_argument("--out", help="output CSV path (default: <jxl>.csv)")

    sp = sub.add_parser("fieldqa", help="TS setup/backsight/MTA residual, duplicate-point & .fxl feature-code QA -> 11x17 PDF, XLSX, JSON, optional DXF")
    sp.set_defaults(fn=cmd_fieldqa)
    sp.add_argument("inputs", nargs="+", help="1+ Trimble .jxl or survey CSV files")
    sp.add_argument("--control", help="optional control point CSV (P,N,E,Z[,D])")
    sp.add_argument("--fxl", help="optional Trimble .fxl feature library (or code,name,type,layer CSV)")
    sp.add_argument("--bs-tol-mm", type=float, default=5.0, help="backsight residual tolerance, mm (default 5.0)")
    sp.add_argument("--mta-tol-mm", type=float, default=5.0, help="mean-angle repeat spread tolerance, mm (default 5.0)")
    sp.add_argument("--dup-tol", type=float, default=0.02, help="2D near-duplicate search radius, m (default 0.02)")
    sp.add_argument("--build-dxf", action="store_true", help="also generate layered 3D linework DXF from coded shots")
    sp.add_argument("--no-fail-exit", action="store_true", help="exit 0 even when QA flags are found")
    sp.add_argument("--title")
    sp.add_argument("--out", required=True, help="output folder")
    sp.add_argument("--name", help="output file stem")

    sp = sub.add_parser("audit-tbc", help="auto-detect & audit TBC HTML/PDF reports (Network Adj, Baselines, Loops, Earthwork, etc.) -> 11x17 QC PDF, XLSX, JSON")
    sp.set_defaults(fn=cmd_audit_tbc)
    sp.add_argument("reports", nargs="+", help="1+ TBC HTML or PDF reports")
    sp.add_argument("--ctrl-tol-mm", type=float, default=10.0, help="control coordinate delta warning threshold, mm (default 10)")
    sp.add_argument("--rms-tol-m", type=float, default=0.025, help="baseline RMS warning threshold, m (default 0.025)")
    sp.add_argument("--min-ratio", type=float, default=3.0, help="baseline minimum ratio threshold (default 3.0)")
    sp.add_argument("--cal-tol-mm", type=float, default=20.0, help="site calibration max residual tolerance, mm (default 20)")
    sp.add_argument("--no-fail-exit", action="store_true", help="exit 0 even when FAIL findings exist")
    sp.add_argument("--title")
    sp.add_argument("--out", required=True, help="output folder")
    sp.add_argument("--name", help="output file stem")

    args = ap.parse_args(argv)
    return args.fn(args)
