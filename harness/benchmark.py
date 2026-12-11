"""Run with python -m harness.benchmark (Linux/macOS, Python 3.10+)."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import random
import signal
import subprocess
import sys
import threading
import time
import uuid

SCHEMA_VERSION = 1
SUITE_VERSION = "dna-overlapping-v1"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def cases(size, seed):
    """Small boundary cases plus reproducible performance workloads."""
    rng = random.Random(seed)
    return [
        ("empty", "", 3), ("short", "AC", 3), ("whole", "ACGT", 4),
        ("single", "ACGTACGT", 1), ("overlap", "AAAAA", 2),
        ("last-window", "ACGTT", 2),
        ("random", "".join(rng.choices("ACGT", k=size)), 9),
        ("repetitive", "A" * size, 9),
        ("periodic", ("ACGT" * ((size + 3) // 4))[:size], 9),
    ]


def reference(text, k):
    # Reference checker; never imported by the student CLI or timed.
    return dict(Counter(text[i:i + k] for i in range(len(text) - k + 1)))


def parse_output(path, k):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result
    value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    if type(value) is not dict or any(
        len(key) != k or set(key) - set("ACGT")
        or type(count) is not int or count <= 0
        for key, count in value.items()
    ):
        raise ValueError("expected JSON object of DNA k-mers to positive integer counts")
    return value


def measure(command, cwd, env, stdout, stderr, timeout, max_output_bytes):
    """OS per-child resource accounting; no sampling-based memory estimate."""
    start = time.perf_counter()
    stop = threading.Event()
    reason = []
    with stdout.open("wb") as out, stderr.open("wb") as err:
        try:
            process = subprocess.Popen(command, cwd=cwd, env=env, stdout=out,
                                       stderr=err, start_new_session=True)
        except OSError as exc:
            return {"status": "launch_error", "error": str(exc)}

        def watch():
            while not stop.wait(0.01):
                if time.perf_counter() - start > timeout:
                    reason.append("timeout")
                elif stdout.stat().st_size + stderr.stat().st_size > max_output_bytes:
                    reason.append("output_limit")
                if reason:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    return

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        try:
            _, status, usage = os.wait4(process.pid, 0)
            elapsed = time.perf_counter() - start
            process.returncode = os.waitstatus_to_exitcode(status)
        finally:
            stop.set()
            watcher.join()
            # Clean up descendants that were accidentally left behind.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    total_cpu = usage.ru_utime + usage.ru_stime
    result = {
        "wall_seconds": elapsed, "cpu_user_seconds": usage.ru_utime,
        "cpu_system_seconds": usage.ru_stime, "cpu_seconds": total_cpu,
        "cpu_percent": 100 * total_cpu / elapsed,
        "peak_rss_bytes": int(usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024)),
        "exit_code": process.returncode,
        "status": reason[0] if reason else ("ok" if process.returncode == 0 else "runtime_error"),
    }
    if stdout.stat().st_size + stderr.stat().st_size > max_output_bytes:
        result["status"] = "output_limit"
    return result


def atomic_json(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def benchmark(submission, participant, machine_id, output, size=100000,
              repeats=3, seed=258, timeout=30.0, max_output_bytes=64000000):
    if sys.platform not in ("linux", "darwin"):
        raise ValueError("Benchmark on Linux or macOS; use Linux/WSL for Windows")
    if (not participant.strip() or not machine_id.strip() or size < 1 or repeats < 1
            or not math.isfinite(timeout) or timeout <= 0 or max_output_bytes < 1):
        raise ValueError("participant/machine ID and positive size/repeats/limits are required")
    submission = Path(submission).resolve()
    if not (submission / "src/kmer_tool/counter.py").is_file():
        raise ValueError("submission must contain src/kmer_tool/counter.py")
    standard_cli = Path(__file__).resolve().parents[1] / "src/kmer_tool/__main__.py"
    student_cli = submission / "src/kmer_tool/__main__.py"
    if not student_cli.is_file() or student_cli.read_bytes() != standard_cli.read_bytes():
        raise ValueError("Keep src/kmer_tool/__main__.py unchanged; use the standard contest CLI")
    dataset = cases(size, seed)
    manifest = [{"name": name, "k": k, "length": len(text),
                 "sha256": digest(text.encode("ascii"))} for name, text, k in dataset]
    config = {"suite_version": SUITE_VERSION, "cases": manifest,
              "repeats": repeats, "seed": seed, "timeout": timeout,
              "max_output_bytes": max_output_bytes,
              "metric_version": "wait4-end-to-end-v1",
              "harness_sha256": digest(Path(__file__).read_bytes()),
              "cli_sha256": digest(standard_cli.read_bytes())}
    suite_id = digest(json.dumps(config, sort_keys=True).encode())
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:12]
    destination = Path(output).resolve() / run_id
    destination.mkdir(parents=True)
    inputs = destination / "inputs"
    inputs.mkdir()
    host = {"machine_id": machine_id, "platform": platform.platform(),
            "machine": platform.machine(), "python": sys.version,
            "cpu_count": os.cpu_count()}
    source_hashes = {str(p.relative_to(submission)): digest(p.read_bytes())
                     for p in sorted((submission / "src").rglob("*"))
                     if p.is_file() and "__pycache__" not in p.parts}
    report = {"schema_version": SCHEMA_VERSION, "run_id": run_id,
              "participant": participant, "created_utc": datetime.now(timezone.utc).isoformat(),
              "suite_id": suite_id, "config": config, "host": host,
              "source_sha256": source_hashes, "complete": False, "samples": []}
    try:
        report["git_commit"] = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=submission, stderr=subprocess.DEVNULL, text=True).strip()
        report["git_dirty"] = bool(subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=submission, text=True).strip())
    except (OSError, subprocess.CalledProcessError):
        report["git_commit"] = None
        report["git_dirty"] = None
    report_path = destination / "results.json"
    atomic_json(report_path, report)
    env = os.environ.copy()
    env.update(PYTHONPATH=str(submission / "src"), PYTHONHASHSEED="0",
               OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    for name, text, k in dataset:
        input_path = inputs / f"{name}.txt"
        input_path.write_text(text, encoding="ascii")
        expected = reference(text, k)
        for trial in range(1, repeats + 1):
            prefix = f"{name}-{trial}"
            stdout, stderr = destination / f"{prefix}.stdout.json", destination / f"{prefix}.stderr.txt"
            command = [sys.executable, "-m", "kmer_tool", "--input", str(input_path), "--k", str(k)]
            sample = {"case": name, "trial": trial, "n": len(text), "k": k,
                      "stdout": stdout.name, "stderr": stderr.name,
                      "correct": False, "command": command}
            sample.update(measure(command, submission, env, stdout, stderr, timeout, max_output_bytes))
            if sample["status"] == "ok":
                try:
                    actual = parse_output(stdout, k)
                    sample["correct"] = actual == expected
                    if not sample["correct"]:
                        sample.update(status="incorrect", error="counts differ from reference checker")
                except (ValueError, UnicodeError) as exc:
                    sample.update(status="invalid_output", error=str(exc))
            sample["stdout_sha256"] = digest(stdout.read_bytes())
            report["samples"].append(sample)
            atomic_json(report_path, report)
            print(f"{name} trial {trial}: {sample['status']}", flush=True)
    report["complete"] = True
    report["correct"] = all(s["correct"] for s in report["samples"])
    atomic_json(report_path, report)
    fields = ["case", "trial", "n", "k", "status", "correct", "wall_seconds", "cpu_seconds",
              "cpu_user_seconds", "cpu_system_seconds", "cpu_percent", "peak_rss_bytes",
              "exit_code", "stdout", "stderr", "error"]
    with (destination / "samples.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(report["samples"])
    return report_path, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submission", type=Path, default=Path("."))
    parser.add_argument("--participant", required=True)
    parser.add_argument("--machine-id", required=True, help="Instructor-assigned benchmark machine label")
    parser.add_argument("--output", type=Path, default=Path("results"))
    parser.add_argument("--size", type=int, default=100000)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--seed", type=int, default=258)
    parser.add_argument("--timeout", type=float, default=30)
    args = parser.parse_args()
    path, report = benchmark(**vars(args))
    print(f"Results: {path}")
    return 0 if report["correct"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
