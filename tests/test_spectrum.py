import csv
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.plot_spectrum import load_counts, spectrum


class SpectrumTests(unittest.TestCase):
    def test_spectrum_counts_distinct_kmers_not_total_occurrences(self):
        self.assertEqual(spectrum({"AA": 5, "AC": 5, "GG": 2}), {2: 1, 5: 2})
        self.assertEqual(spectrum({}), {})

    def test_input_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'counts.json'
            for text in ['{"AA":true}', '{"AA":0}', '{"AN":2}',
                         '{"AA":2,"AAA":3}', '{"AA":2,"AA":3}', '[]']:
                path.write_text(text)
                with self.assertRaises(ValueError):
                    load_counts(path)
            path.write_text('{"AA": 5, "AC": 5, "GG": 2}')
            self.assertEqual(load_counts(path), {"AA": 5, "AC": 5, "GG": 2})

    @unittest.skipUnless(importlib.util.find_spec('matplotlib'), 'optional plotting dependency')
    def test_cli_creates_png_and_exact_csv_including_empty_input(self):
        script = Path(__file__).resolve().parents[1] / 'tools/plot_spectrum.py'
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            source = directory / 'counts.json'
            output = directory / 'plots/spectrum.png'
            for counts, expected in [({"AA": 5, "AC": 5, "GG": 2}, [['2', '1'], ['5', '2']]), ({}, [])]:
                source.write_text(json.dumps(counts))
                result = subprocess.run([sys.executable, str(script), str(source),
                                         '--output', str(output), '--log-y'], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(output.read_bytes().startswith(b'\x89PNG'))
                with output.with_suffix('.csv').open() as handle:
                    rows = list(csv.reader(handle))
                self.assertEqual(rows, [['occurrences', 'distinct_kmers'], *expected])
                self.assertEqual(json.loads(source.read_text()), counts)
