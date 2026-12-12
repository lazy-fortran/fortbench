# Corpus

The active corpus contains 20 tasks drawn from 12 Fortran repositories
(`tasks/corpus-20-v1/`). Tasks include pre-copilot PRs (merged before
2022-06-21) and recent issues from actively maintained projects:

| Task | Repository | Source | Difficulty |
|---|---|---|---|
| `bspline-41-extrapolation-fix` | jacobwilliams/bspline-fortran | PR #41 | medium |
| `csv-fortran-21-real32-support` | jacobwilliams/csv-fortran | PR #21 | medium |
| `datetime-fortran-74-seconds-since-epoch` | wavebitscientific/datetime-fortran | PR #74 | small |
| `dop853-10-dense-output-step-size` | jacobwilliams/dop853 | PR #10 | medium |
| `json-fortran-454-get-path-array` | jacobwilliams/json-fortran | PR #454 | medium |
| `json-fortran-479-remove-pointer-fix` | jacobwilliams/json-fortran | PR #479 | medium |
| `json-fortran-504-exported-target` | jacobwilliams/json-fortran | PR #504 | medium |
| `json-fortran-570-trailing-comma` | jacobwilliams/json-fortran | PR #570 | small |
| `minpack-29-c-api-export` | fortran-lang/minpack | PR #29 | medium |
| `minpack-42-meson-build` | fortran-lang/minpack | PR #42 | small |
| `quadpack-22-dqnc79-intent-fix` | jacobwilliams/quadpack | PR #22 | small |
| `rklib-19-rkssp43-rkls54` | jacobwilliams/rklib | PR #19 | hard |
| `roots-fortran-26-itp-method-fix` | jacobwilliams/roots-fortran | PR #26 | medium |
| `roots-fortran-27-rbp-method` | jacobwilliams/roots-fortran | PR #27 | hard |
| `stdlib-543-string-concat` | fortran-lang/stdlib | PR #543 | small |
| `stdlib-600-iomsg-save-npy` | fortran-lang/stdlib | PR #600 | medium |
| `test-drive-18-fetch-no-ctest-leak` | fortran-lang/test-drive | PR #18 | small |
| `test-drive-42-junit-xml` | fortran-lang/test-drive | PR #42 | medium |
| `toml-f-104-key-path-api` | toml-f/toml-f | PR #104 | hard |
| `toml-f-55-escape-set-value` | toml-f/toml-f | PR #55 | medium |

All tasks require macOS-runnable builds and have deterministic validators.
Base commits are frozen; PR sources predate Copilot exposure on the
respective repositories so the corpus is not contaminated by training
data leakage from the answer set.

`roots-fortran-26-itp-method-fix` is retained in the frozen `corpus-20-v1`
inventory for provenance, but is excluded from scored comparisons because its
acceptance command passes on both the pinned base and fixed commits. The
published suites therefore score the remaining 19 tasks.

## corpus-20-v2

`tasks/corpus-20-v2/` keeps the tasks and fixtures of v1 and changes three
things, so that every scored task is fair and the corpus does not saturate:

- `roots-fortran-26-itp-method-fix` is dropped, so all 20 tasks are scored.
- `stdlib-1263-str2num-long-mantissa` (fortran-lang/stdlib PR #1263, hard) is
  added: `to_num` loses the exponent of numbers with a long integer part, in
  fypp-generated parsers for four real kinds. The fix is a few lines; finding
  it is not. The PR is from 2026.
- Validators that take a library or module file from `build/` use the most
  recently built one instead of the first in sort order. fpm and CMake keep a
  build folder per flag set, so after an agent rebuilt with other flags the
  v1 validators of eight tasks could test a stale build.
- Two v1 tasks could not be solved by anyone, because their fixed commit
  failed its own oracle (found by `fortbench check-task` on all tasks):
  `toml-f-104-key-path-api` required a type `toml_path_t` that the merged
  fix does not have (it uses `toml_path` for both), and
  `quadpack-22-dqnc79-intent-fix` patched `fpm.toml` with macOS `sed -i ''`,
  which fails elsewhere. The v2 validator tests the merged API, and the setup
  uses `perl -pi -e`.

`fypp` is now a declared dependency, since the stdlib tasks call it from the
FortBench environment. The `corpus20-v2-*` suites and `suites/harnesses/` use
v2; the v1 suites stay for comparison with published results.

The legacy 10-task pilot remains frozen under `tasks/pilot/` for
historical reference.
