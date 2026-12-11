"""Export static website-ready leaderboard JSON from instructor result files."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics


def summarize(report):
    """Require every configured case/trial to pass before ranking."""
    config = report["config"]
    expected = {(case["name"], trial)
                for case in config["cases"] for trial in range(1, config["repeats"] + 1)}
    samples = report["samples"]
    keys = [(sample["case"], sample["trial"]) for sample in samples]
    eligible = (report["complete"] and len(keys) == len(expected) and set(keys) == expected
                and all(s["status"] == "ok" and s["correct"] for s in samples))
    row = {"participant": report["participant"], "run_id": report["run_id"],
           "created_utc": report["created_utc"], "git_commit": report.get("git_commit"),
           "eligible": eligible, "rank": None,
           "passed": sum(s["status"] == "ok" and s["correct"] for s in samples),
           "required": len(expected), "wall_score_seconds": None,
           "cpu_score_seconds": None, "peak_rss_bytes": None,
           "status": "eligible" if eligible else "incomplete_or_failed"}
    if eligible:
        # Rank on performance workloads only; correctness cases still gate eligibility.
        performance = [s for s in samples if s["case"] in {"random", "repetitive", "periodic"}]
        for metric, label in [("wall_seconds", "wall_score_seconds"),
                              ("cpu_seconds", "cpu_score_seconds")]:
            row[label] = sum(statistics.median(s[metric] for s in performance if s["case"] == case)
                             for case in {s["case"] for s in performance})
        row["peak_rss_bytes"] = max(s["peak_rss_bytes"] for s in samples)
    return row


def export(directory, output):
    groups = {}
    seen = set()
    for path in sorted(Path(directory).rglob("results.json")):
        report = json.loads(path.read_text())
        if report.get("schema_version") != 1:
            raise ValueError(f"Unsupported result schema: {path}")
        if report["run_id"] in seen:
            continue
        seen.add(report["run_id"])
        host_key = json.dumps(report["host"], sort_keys=True)
        key = hashlib.sha256((report["suite_id"] + host_key).encode()).hexdigest()
        group = groups.setdefault(key, {"comparison_id": key, "suite_id": report["suite_id"],
                                        "host": report["host"], "config": report["config"], "latest": {}})
        row = summarize(report)
        old = group["latest"].get(row["participant"])
        if old is None or (row["created_utc"], row["run_id"]) > (old["created_utc"], old["run_id"]):
            group["latest"][row["participant"]] = row
    for group in groups.values():
        rows = sorted(group.pop("latest").values(),
                      key=lambda r: (not r["eligible"], r["wall_score_seconds"] or 0, r["participant"]))
        for rank, row in enumerate((r for r in rows if r["eligible"]), 1):
            row["rank"] = rank
        group["entries"] = rows
    payload = {"schema_version": 1, "ranking": "sum of per-case median wall seconds; lower is better",
               "submission_policy": "latest run per participant within each comparison group",
               "groups": list(groups.values())}
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n")
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path, default=Path("leaderboard.json"))
    args = parser.parse_args()
    export(args.directory, args.output)
    print(f"Leaderboard: {args.output}")


if __name__ == "__main__":
    main()
