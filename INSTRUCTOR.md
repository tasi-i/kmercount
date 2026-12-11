# Instructor benchmark guide

Use a separate, trusted checkout of this template as the harness. Run commands
from that checkout, pointing `--submission` at each student's checkout. The
harness uses its own CLI copy to verify the student's CLI has not changed.
Student modifications to their copy of `harness/` are not used for grading.

```sh
python -m harness.benchmark --submission /path/to/student-repo \
  --participant team-alias --machine-id contest-linux-01 \
  --size 1000000 --repeats 5 --seed 258 --timeout 30 \
  --output results

python -m harness.leaderboard results --output leaderboard.json
```

The interpreter running the harness also runs the submission. Installation of
the student's package is unnecessary: its `src/` is added to `PYTHONPATH`.
Use the same Python version, hardware, suite settings, and dependency policy
for every entry. Execute participants sequentially on an otherwise idle machine;
rotate their order between sessions if you run multiple sessions. Choose a size
large enough that counting work exceeds interpreter startup overhead.

Each trial runs in a fresh process. The suite includes empty and short strings,
k=1, k equal to the input length, overlap and final-window cases, plus seeded
random, repetitive, and periodic performance inputs (k=9). A separate instructor
reference checker compares the entire returned dictionary, outside the timed process.
Input generation and correctness checking are excluded from measurements.

| Measurement | Definition |
| --- | --- |
| `wall_seconds` | End-to-end process time, including Python startup, input, counting, JSON output, and exit |
| `cpu_user_seconds`, `cpu_system_seconds` | OS-reported per-trial user and kernel CPU time |
| `cpu_seconds` | Sum of user and system CPU seconds |
| `cpu_percent` | `100 × cpu_seconds / wall_seconds`; one fully occupied CPU is approximately 100% |
| `peak_rss_bytes` | OS-reported peak resident memory, including the interpreter and result; not Python object size |

The runner uses `os.wait4` for per-child accounting on Linux/macOS. Memory units
are normalized to bytes. Run Windows submissions under WSL/Linux. Multiprocessing
is outside the contest contract: these are single-process memory measurements,
not summed process-tree memory. CPU percentage measures utilization, not CPU
speed or algorithm quality. Timing includes interpreter/I/O overhead deliberately.

The default timeout is 30 seconds per trial. Combined stdout/stderr is checked
every 10 ms against a 64 MB output limit; these watchdog limits can overshoot
slightly between checks. Crashes, timeouts, invalid output, and wrong counts are
recorded without stopping the rest of the suite. There is no hard memory cap.
Run submissions in a disposable, unprivileged environment without credentials;
the harness measures and terminates processes but is not an isolation sandbox.

## Results and leaderboard

Each uniquely named run directory contains:

- `results.json`: versioned metadata, input hashes, settings, source hashes,
  Git commit/dirty state, machine/Python information, and per-trial measurements.
  This is updated after every sample; interrupted runs remain `complete: false`.
- `samples.csv`: flat per-trial metrics for spreadsheets, written when the run finishes.
- `*.stdout.json` and `*.stderr.txt`: actual program output and diagnostics per trial.
- `inputs/`: exact inputs used in the run.

Keep the instructor-generated results as the authoritative records. The exporter
reads nested `results.json` files, ignores duplicate run IDs, and produces a
static `leaderboard.json` that a website can fetch. It contains `groups`, each
with its configuration, host, and `entries` of participant names, correctness,
rank, runtime score, CPU score, peak memory, and submission commit.

Runs with different suite settings, harness/CLI hashes, or recorded machine/Python
metadata go into separate comparison groups. Assign a unique, stable `machine-id`
to each physical benchmark machine; the harness cannot detect hardware changes
behind a reused label. The latest run per participant in each group is shown.
An entry earns a rank only when every configured case and repetition passes.
Failures remain visible with `rank: null`.

The ranking score is the **sum of median wall times** for the three performance
workloads; lower is better. CPU score uses the same aggregation. Memory is the
maximum peak RSS across all trials. There is no combined speed/memory score;
a future website can show both as separate columns. Failed or incomplete runs
cannot get a favorable score by omitting slow cases.

Publish only `leaderboard.json` for a public leaderboard if you want to keep
inputs, source fingerprints, and detailed output private. Treat participant names
as text in the website. The exporter accepts trusted instructor result files,
not independently self-reported student measurements.

## Repository checks

```sh
python -m unittest discover -s tests -v
```

GitHub Actions runs these harness/interface checks on pushes and PRs. They test
the infrastructure using temporary fixtures; passing them does **not** mean a
student has implemented a correct counter. Official benchmarks stay on the
instructor's fixed machine, rather than mixing GitHub-hosted runner measurements.
