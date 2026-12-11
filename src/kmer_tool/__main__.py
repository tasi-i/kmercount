"""Standard contest interface. Keep this file unchanged."""
import argparse
import json
from pathlib import Path

from .counter import count_kmers


def main():
    parser = argparse.ArgumentParser(description="Count overlapping DNA k-mers")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--k", required=True, type=int)
    args = parser.parse_args()
    if args.k < 1:
        parser.error("k must be positive")
    # Plain ASCII DNA, optionally wrapped in lines. This is not FASTA/FASTQ.
    text = "".join(args.input.read_text(encoding="ascii").split())
    if set(text) - set("ACGT"):
        parser.error("input must contain uppercase A/C/G/T and whitespace only")
    counts = count_kmers(text, args.k)
    if type(counts) is not dict or any(
        type(key) is not str or len(key) != args.k or set(key) - set("ACGT")
        or type(value) is not int or value <= 0
        for key, value in counts.items()
    ):
        raise ValueError("return a dictionary of observed k-mers to positive integer counts")
    print(json.dumps(counts, separators=(",", ":")))


if __name__ == "__main__":
    main()
