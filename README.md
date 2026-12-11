# K-mer counting contest

Build your own Python k-mer counter. The interface and benchmark harness are
provided; **the counting algorithm is yours to write**.

## Setup

Use **Use this template → Create a new repository** on GitHub, then clone your
repository. Use Python 3.10 or newer:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

## Implement your counter

Your initial implementation should use algorithms and data structures you've
learned in CSC 258. You may subsequently experiment with Python's built-in
functions, alternative representations, and other optimizations, but you should
be able to explain and evaluate your implementation choices.

Implement `count_kmers(text, k)` in `src/kmer_tool/counter.py`. Add any helper
modules you need under `src/`. Keep `src/kmer_tool/__main__.py` unchanged.
The starter raises `NotImplementedError` until you implement the function.

The function receives uppercase A/C/G/T text and a positive integer `k`.
Return a dictionary of observed k-mers to positive integer counts:

```python
count_kmers("AAAAA", 2)  # {"AA": 4}: count overlapping occurrences
count_kmers("ACGT", 2)  # {"AC": 1, "CG": 1, "GT": 1}
count_kmers("AC", 3)    # {}
```

Count forward strands as written; do not merge reverse complements. Do not
print from your counting function. Empty input returns `{}`. Use one process
and one computational thread. The starter uses only Python's standard library;
contest submissions must do the same. Do not use the reference checker or
precomputed answers as your implementation.

## Test on a genome

Open [test-your-counter.ipynb](test-your-counter.ipynb) in Jupyter or VS Code
with your project’s Python environment. It runs small examples, then calls your
counter on `data/Vibrio_cholerae.txt`. Change the genome filename, k-mer length,
and sequence length in the notebook to try other experiments. Additional `.txt`
genomes placed in `data/` are listed automatically.

For Jupyter, install it in your activated environment with
`python -m pip install notebook`, then run `python -m notebook`.

## Try your tool from the command line

```sh
printf 'ACGTACGT\n' > /tmp/dna.txt
python -m kmer_tool --input /tmp/dna.txt --k 3
```

The input is plain ASCII DNA with optional whitespace, **not FASTA or FASTQ**.
The fixed CLI reads the file, removes whitespace, validates it, invokes your
function, and writes one JSON object to stdout. Dictionary order does not matter.
Diagnostics and tracebacks go to stderr.

## Plot a frequency spectrum

Save your counter's output, then pass it to the included plotting script:

```sh
python -m pip install -e ".[plot]"
python -m kmer_tool --input data/Vibrio_cholerae.txt --k 9 > counts.json
python tools/plot_spectrum.py counts.json --output spectrum.png
```

The script creates `spectrum.png` and `spectrum.csv`. The x-axis is the number
of occurrences; the y-axis is how many **distinct** k-mers have that count.
Only observed multiplicities are plotted. Add `--log-y` or `--log-x` for log
scales, or use an `.svg` or `.pdf` output filename. Empty counts produce an
empty plot labeled “No observed k-mers.”

Matplotlib is optional and used only for visualization, outside the contest
measurements. Your counting implementation still uses only the standard library.

## Provide your submission

Commit and push your implementation and any helper modules under `src/` to your
repository. Provide the instructor with your repository URL and the commit you
want benchmarked. Keep the standard CLI unchanged and include all code needed to
run your counter using only Python's standard library.

You do not need to run the benchmark harness or submit timing logs. The instructor
will check correctness and measure runtime, CPU usage, and peak memory on the
same machine for everyone. Only fully correct submissions receive a leaderboard
rank.

GitHub Actions checks the shared infrastructure; a passing check does not mean
your counting algorithm is correct. Test your implementation against the examples
above and additional cases of your own.

Benchmark administration is documented separately in [INSTRUCTOR.md](INSTRUCTOR.md).
