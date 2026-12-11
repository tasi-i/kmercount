"""Harness integration tests use temporary fake submissions, never a starter solution."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
from unittest.mock import patch
import unittest

from harness.benchmark import benchmark, measure, parse_output
from harness.leaderboard import export


@unittest.skipUnless(sys.platform in ("linux", "darwin"), "Unix resource accounting required")
class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.submission = self.root / "student"
        self.package = self.submission / "src/kmer_tool"
        self.package.mkdir(parents=True)
        (self.package / "counter.py").write_text("# fixture, not a student implementation\n")
        (self.package / "__init__.py").write_text("")

    def run_fixture(self, body, participant="test"):
        (self.package / "__main__.py").write_text(body)
        standard = Path(__file__).resolve().parents[1] / "src/kmer_tool/__main__.py"
        # Fixture substitutes a fake executable at the process boundary.
        from harness.benchmark import measure as actual_measure
        fixture = self.package / "fixture.py"
        fixture.write_text(body)
        (self.package / "__main__.py").write_bytes(standard.read_bytes())
        def fake_measure(command, *args):
            return actual_measure([sys.executable, str(fixture), *command[3:]], *args)
        with contextlib.redirect_stdout(io.StringIO()), patch("harness.benchmark.measure", fake_measure):
            path, report = benchmark(self.submission, participant, "test-machine", self.root / "results",
                                     size=12, repeats=1, timeout=2)
        return path, report

    def test_success_metrics_outputs_and_leaderboard(self):
        # Precomputed fixture outputs keep the tests independent of the reference checker.
        from harness.benchmark import cases
        expected = {
            "empty": {}, "short": {}, "whole": {"ACGT": 1},
            "single": {"A": 2, "C": 2, "G": 2, "T": 2},
            "overlap": {"AA": 4}, "last-window": {"AC": 1, "CG": 1, "GT": 1, "TT": 1},
            "repetitive": {"AAAAAAAAA": 4},
            "periodic": {"ACGTACGTA": 1, "CGTACGTAC": 1, "GTACGTACG": 1, "TACGTACGT": 1},
        }
        # A fixed seeded 12-base random input has four distinct 9-mers.
        text = dict((name, text) for name, text, k in cases(12, 258))["random"]
        expected["random"] = {text[0:9]: 1, text[1:10]: 1, text[2:11]: 1, text[3:12]: 1}
        body = ('import json,sys\nfrom pathlib import Path\n'
                f'outputs = {expected!r}\n'
                'name = Path(sys.argv[sys.argv.index("--input") + 1]).stem\n'
                'print(json.dumps(outputs[name]))\n')
        path, report = self.run_fixture(body)
        self.assertTrue(report["complete"])
        self.assertTrue(report["correct"])
        for sample in report["samples"]:
            self.assertGreater(sample["wall_seconds"], 0)
            self.assertGreaterEqual(sample["cpu_seconds"], 0)
            self.assertGreater(sample["peak_rss_bytes"], 0)
            self.assertTrue((path.parent / sample["stdout"]).is_file())
        self.assertTrue((path.parent / "samples.csv").is_file())
        payload = export(self.root / "results", self.root / "board.json")
        self.assertEqual(payload["groups"][0]["entries"][0]["rank"], 1)

    def test_wrong_and_invalid_output_are_not_ranked(self):
        for body, status in [('print("{}")', 'incorrect'), ('print("debug message")', 'invalid_output')]:
            path, report = self.run_fixture(body)
            self.assertFalse(report["correct"])
            self.assertIn(status, {s["status"] for s in report["samples"]})
        board = export(self.root / "results", self.root / "board.json")
        self.assertIsNone(board["groups"][0]["entries"][0]["rank"])

    def test_timeout_crash_output_limit_and_fresh_measurements(self):
        for body, status, timeout, limit in [
            ('import time; time.sleep(10)', 'timeout', .05, 1000000),
            ('raise RuntimeError("broken")', 'runtime_error', 2, 1000000),
            ('print("x" * 10000)', 'output_limit', 2, 100),
            ('print("{}")', 'ok', 2, 1000000),
        ]:
            result = measure([sys.executable, '-c', body], self.root, os.environ.copy(),
                             self.root / 'out', self.root / 'err', timeout, limit)
            self.assertEqual(result['status'], status)
            self.assertGreater(result['peak_rss_bytes'], 0)

    def test_standard_cli_calls_student_stub_and_validates_input(self):
        import shutil
        canonical = Path(__file__).resolve().parents[1] / 'src/kmer_tool'
        shutil.copyfile(canonical / '__main__.py', self.package / '__main__.py')
        (self.package / 'counter.py').write_text(
            'def count_kmers(text, k):\n'
            '    raise NotImplementedError\n')
        env = os.environ.copy()
        env['PYTHONPATH'] = str(self.submission / 'src')
        dna = self.root / 'dna.txt'
        dna.write_text('AC GT\n')
        command = [sys.executable, '-m', 'kmer_tool', '--input', str(dna), '--k', '2']
        result = subprocess.run(command, cwd=self.root, env=env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('NotImplementedError', result.stderr)
        (self.package / 'counter.py').write_text(
            'def count_kmers(text, k):\n'
            '    assert text == "ACGT" and k == 2\n'
            '    return {"AC": 1, "CG": 1, "GT": 1}\n')
        result = subprocess.run(command, cwd=self.root, env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"AC": 1, "CG": 1, "GT": 1})
        dna.write_text('ACNT')
        result = subprocess.run(command, cwd=self.root, env=env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('uppercase', result.stderr)

    def test_cpu_and_peak_memory_are_measured_per_process(self):
        def run(body):
            return measure([sys.executable, '-c', body], self.root, os.environ.copy(),
                           self.root / 'out', self.root / 'err', 3, 1000000)
        large = run('data = bytearray(96 * 1024 * 1024); print(len(data))')
        small = run('print(1)')
        self.assertGreater(large['peak_rss_bytes'] - small['peak_rss_bytes'], 40 * 1024 * 1024)
        busy = run('import time; stop=time.process_time()+0.15\nwhile time.process_time()<stop: pass')
        self.assertGreater(busy['cpu_seconds'], .1)
        self.assertGreater(busy['cpu_percent'], 20)

    def test_modified_cli_rejected(self):
        (self.package / "__main__.py").write_text('print("{}")')
        with self.assertRaisesRegex(ValueError, "unchanged"):
            benchmark(self.submission, "test", "test-machine", self.root / "results")

    def test_duplicate_and_boolean_counts_rejected(self):
        path = self.root / 'output.json'
        for value in ['{"AA":1,"AA":2}', '{"AA":true}', '{"AA":0}', '{"NN":1}']:
            path.write_text(value)
            with self.assertRaises(ValueError):
                parse_output(path, 2)

    def test_machines_separated_and_incomplete_run_ineligible(self):
        from harness.leaderboard import summarize
        report = {"complete": False, "participant": "a", "run_id": "r", "created_utc": "now",
                  "config": {"cases": [{"name": "random"}], "repeats": 2}, "samples": []}
        self.assertFalse(summarize(report)['eligible'])
        path, report = self.run_fixture('print("{}")')
        other = json.loads(json.dumps(report))
        other['host']['machine_id'] = 'different-machine'
        other['run_id'] += '-other'
        directory = self.root / 'results' / 'other'
        directory.mkdir()
        (directory / 'results.json').write_text(json.dumps(other))
        self.assertEqual(len(export(self.root / 'results', self.root / 'board.json')['groups']), 2)


if __name__ == '__main__':
    unittest.main()
