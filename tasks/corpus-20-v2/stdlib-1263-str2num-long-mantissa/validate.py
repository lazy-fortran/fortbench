"""Hidden check for stdlib PR #1263: to_num keeps the exponent of a number
whose integer part is longer than the digits the parser accumulates.

Only the parser is compiled (fypp from FortBench's environment), against the
workspace's own sources, for sp, dp, xdp and qp."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROGRAM = r"""program check_long_mantissa
  use stdlib_kinds, only: sp, dp, xdp, qp
  use stdlib_str2num, only: to_num
  implicit none
  integer :: failures = 0

  ! Integer part longer than the digits read, then a fraction and an exponent.
  call check_sp("12345678901.5e-5", 123456.789015_sp)
  call check_dp("1234567890123456789.5e-10", 123456789.01234567895_dp)
  call check_xdp("123456789012345678901234.5e-15", 123456789.0123456789012345_xdp)
  call check_qp("1234567890123456789012345678901234567890.5e-30", 1234567890.1234567890123456789012345678905_qp)
  ! A positive exponent and no fraction behind the long integer part.
  call check_dp("12345678901234567890123e+2", 1.2345678901234567890123e24_dp)
  ! Short numbers keep working.
  call check_dp("1.5e3", 1500.0_dp)
  call check_sp("-0.25", -0.25_sp)

  if (failures > 0) error stop 1
  print '(a)', 'PASS'
contains
  subroutine check_sp(s, expected)
    character(*), intent(in) :: s
    real(sp), intent(in) :: expected
    real(sp) :: v
    v = to_num(s, 1.0_sp)
    if (abs(v - expected) > 4 * spacing(abs(expected))) call fail(s, real(v, qp), real(expected, qp))
  end subroutine
  subroutine check_dp(s, expected)
    character(*), intent(in) :: s
    real(dp), intent(in) :: expected
    real(dp) :: v
    v = to_num(s, 1.0_dp)
    if (abs(v - expected) > 4 * spacing(abs(expected))) call fail(s, real(v, qp), real(expected, qp))
  end subroutine
  subroutine check_xdp(s, expected)
    character(*), intent(in) :: s
    real(xdp), intent(in) :: expected
    real(xdp) :: v
    v = to_num(s, 1.0_xdp)
    if (abs(v - expected) > 8 * spacing(abs(expected))) call fail(s, real(v, qp), real(expected, qp))
  end subroutine
  subroutine check_qp(s, expected)
    character(*), intent(in) :: s
    real(qp), intent(in) :: expected
    real(qp) :: v
    v = to_num(s, 1.0_qp)
    if (abs(v - expected) > 16 * spacing(abs(expected))) call fail(s, v, expected)
  end subroutine
  subroutine fail(s, got, expected)
    character(*), intent(in) :: s
    real(qp), intent(in) :: got, expected
    print '(a,a,a,es42.33,a,es42.33)', 'FAIL: to_num("', s, '") = ', got, ', expected ', expected
    failures = failures + 1
  end subroutine
end program
"""


def fypp_command(task_dir: Path) -> str:
    local = task_dir / "../../../.venv/bin/fypp"
    return str(local.resolve()) if local.exists() else (shutil.which("fypp") or "fypp")


def main() -> int:
    workspace = Path(sys.argv[1]).resolve()
    task_dir = Path(__file__).resolve().parent
    sources = [workspace / "src/core/stdlib_kinds.fypp", workspace / "src/strings/stdlib_str2num.fypp"]
    for source in sources:
        if not source.exists():
            print(f"FAIL: {source.relative_to(workspace)} is missing")
            return 1
    with tempfile.TemporaryDirectory(prefix="fortbench-str2num-") as tmpdir:
        tmp = Path(tmpdir)
        generated = []
        for source in sources:
            target = tmp / (source.stem + ".f90")
            run = subprocess.run(
                [fypp_command(task_dir), "-DWITH_QP=True", "-DWITH_XDP=True", "-DPROJECT_VERSION_MAJOR=0", "-DPROJECT_VERSION_MINOR=0", "-DPROJECT_VERSION_PATCH=0", "-I", str(workspace / "include"), str(source), str(target)],
                text=True, capture_output=True,
            )
            if run.returncode != 0:
                print(f"FAIL: fypp could not process {source.name}\n{run.stderr}")
                return 1
            generated.append(str(target))
        program = tmp / "check.f90"
        program.write_text(PROGRAM)
        build = subprocess.run(
            ["gfortran", "-O0", "-fno-range-check", "-J", str(tmp), *generated, str(program), "-o", str(tmp / "check")],
            text=True, capture_output=True, cwd=tmp,
        )
        if build.returncode != 0:
            print(f"FAIL: the parser does not compile\n{build.stderr[-3000:]}")
            return 1
        result = subprocess.run([str(tmp / "check")], text=True, capture_output=True, timeout=60, env={**os.environ, "GFORTRAN_UNBUFFERED_ALL": "1"})
        print(result.stdout.strip())
        if result.returncode != 0:
            print("FAIL: to_num loses the exponent or digits of long numbers")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
