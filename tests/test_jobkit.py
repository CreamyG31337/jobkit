"""Synthetic unit tests for jobkit."""

from __future__ import annotations

from pathlib import Path
from unittest import mock

import pytest

from jobkit import gsconv
from jobkit.cli import main as cli_main


def test_find_gsconv_picks_highest_version(tmp_path):
    (tmp_path / "gsconv2400.dll").write_bytes(b"")
    (tmp_path / "gsconv2610.dll").write_bytes(b"")
    (tmp_path / "gsconv2520.dll").write_bytes(b"")
    (tmp_path / "other.dll").write_bytes(b"")

    dll, ver = gsconv.find_gsconv(converter_dir=tmp_path)
    assert dll.name == "gsconv2610.dll"
    assert ver == 2610


def test_find_gsconv_missing_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        gsconv.find_gsconv(converter_dir=tmp_path)


def test_collect_job_files_non_recursive_and_recursive(tmp_path):
    sub = tmp_path / "sub"
    sub.mkdir()
    j1 = tmp_path / "a.job"
    j2 = sub / "b.job"
    j1.write_bytes(b"dummy")
    j2.write_bytes(b"dummy")

    assert gsconv.collect_job_files([tmp_path], recursive=False) == [j1]
    assert gsconv.collect_job_files([tmp_path], recursive=True) == [j1, j2]


def test_batch_job_to_jxl_skips_existing_and_exports_csv(tmp_path):
    job = tmp_path / "site_test.job"
    job.write_bytes(b"dummy")
    jxl = tmp_path / "site_test.jxl"
    jxl.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<JOBFile>
  <FieldBook>
    <PointRecord TimeStamp="2026-01-01T08:00:00">
      <Name>PT-101</Name>
      <Code>CTRL</Code>
      <Method>RTK</Method>
      <ComputedGrid><North>1000.000</North><East>2000.000</East><Elevation>100.000</Elevation></ComputedGrid>
    </PointRecord>
    <PointRecord TimeStamp="2026-01-01T08:05:00">
      <Name>PT-102</Name>
      <Code>BAD</Code>
      <Deleted>true</Deleted>
      <ComputedGrid><North>1005.000</North><East>2005.000</East><Elevation>101.000</Elevation></ComputedGrid>
    </PointRecord>
  </FieldBook>
</JOBFile>""",
        encoding="utf-8",
    )

    with mock.patch.object(gsconv, "_run_gsconv_batch") as mock_run:
        res = gsconv.batch_job_to_jxl([job], csv=True, overwrite=False)
        mock_run.assert_not_called()

    assert len(res) == 1
    assert res[0]["skipped"] is True
    assert res[0]["points"] == 1
    csv_text = Path(res[0]["csv"]).read_text(encoding="utf-8")
    assert csv_text == "PT-101,1000.0000,2000.0000,100.0000,CTRL\n"


def test_batch_job_to_jxl_invokes_runner_on_overwrite(tmp_path):
    job = tmp_path / "run_test.job"
    job.write_bytes(b"dummy")
    dll = tmp_path / "gsconv2610.dll"
    dll.write_bytes(b"")

    def fake_run(pairs, *, dll_path, geodata_dir, dll_map=None, timeout=120):
        out = {}
        for j, x in pairs:
            x.write_text("<JOBFile><FieldBook/></JOBFile>", encoding="utf-8")
            out[str(j)] = "Synthetic Job"
        return out

    with mock.patch.object(gsconv, "_run_gsconv_batch", side_effect=fake_run):
        res = gsconv.batch_job_to_jxl([job], dll_path=dll, overwrite=True)

    assert len(res) == 1
    assert res[0]["skipped"] is False
    assert res[0]["title"] == "Synthetic Job"
    assert Path(res[0]["jxl"]).is_file()


def test_cli_job2jxl_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli_main(["job2jxl", "--help"])
    assert exc.value.code == 0
    assert "gsconv" in capsys.readouterr().out
