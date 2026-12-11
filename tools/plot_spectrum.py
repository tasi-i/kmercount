"""Plot a frequency spectrum from a counter's JSON output (not from a genome)."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path


def load_counts(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate k-mer: {key}")
            result[key] = value
        return result
    counts = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)
    if type(counts) is not dict or any(
        not word or set(word) - set("ACGT") or type(count) is not int or count < 1
        for word, count in counts.items()
    ):
        raise ValueError("Expected a JSON object of DNA k-mers to positive integer counts")
    if len({len(word) for word in counts}) > 1:
        raise ValueError("All k-mers must have the same length")
    return counts


def spectrum(counts):
    """Map each occurrence count to the number of distinct k-mers with that count."""
    return dict(sorted(Counter(counts.values()).items()))


def plot(counts, output, log_x=False, log_y=False):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.ticker import MaxNLocator

    frequencies = spectrum(counts)
    fig, ax = plt.subplots(figsize=(8, 5), layout="constrained")
    if frequencies:
        ax.scatter(list(frequencies), list(frequencies.values()), s=24, color="#176c8c")
        k = len(next(iter(counts)))
        ax.set_title(f"K-mer frequency spectrum (k={k})")
    else:
        ax.set_title("K-mer frequency spectrum")
        ax.text(.5, .5, "No observed k-mers", ha="center", va="center", transform=ax.transAxes)
    ax.set_xlabel("Occurrences per k-mer")
    ax.set_ylabel("Number of distinct k-mers")
    if log_x:
        ax.set_xscale("log")
    else:
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    if log_y:
        ax.set_yscale("log")
    else:
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.grid(alpha=.2)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=200)
    plt.close(fig)
    csv_path = output.with_suffix(".csv")
    with csv_path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["occurrences", "distinct_kmers"])
        writer.writerows(frequencies.items())
    return csv_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("counts", type=Path, help="JSON output from python -m kmer_tool")
    parser.add_argument("--output", type=Path, default=Path("spectrum.png"))
    parser.add_argument("--log-x", action="store_true")
    parser.add_argument("--log-y", action="store_true")
    args = parser.parse_args()
    if args.output.suffix.lower() not in {".png", ".svg", ".pdf"}:
        parser.error("--output must end in .png, .svg, or .pdf")
    if args.counts.resolve() in {args.output.resolve(), args.output.with_suffix('.csv').resolve()}:
        parser.error("output must not overwrite the input counts")
    try:
        counts = load_counts(args.counts)
        csv_path = plot(counts, args.output, args.log_x, args.log_y)
    except ImportError:
        parser.error('Plotting requires matplotlib: python -m pip install -e ".[plot]"')
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Plot: {args.output}\nSpectrum data: {csv_path}")


if __name__ == "__main__":
    main()
