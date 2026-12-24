# -*- coding: utf-8 -*-
"""#432: a hung test ends with every thread's stack, well inside its job's cap.

Without a per-test timeout, a hung test runs until the job's ``timeout-minutes``
cancels it, and the log keeps no traceback. :file:`pyproject.toml` sets
pytest-timeout's ``timeout`` and ``timeout_method``, and the ``test`` extra
installs it.

* :class:`TestTheSetting` -- every job running pytest installs the ``test``
  extra, and the timeout is at most half the smallest such job's cap, leaving
  the other half for its setup and the rest of the suite. ``thread``, which dumps
  every stack however the test hangs and needs no ``SIGALRM``.
  :file:`docs/source/contributing/testing.rst` gives the timeout. The workflow
  and page checks skip in the source distribution, which ships no
  :file:`.github/` and only the changelog pages of :file:`docs/`.
* :class:`TestItFires` -- a stalled test under that configuration, its timeout
  cut to seconds, ends with its stack before the stall would.

"""

from __future__ import annotations

import os
import re
import subprocess  # nosec: B404 - runs this interpreter's pytest on a generated test
import sys
import tempfile
import time
import tomllib
import unittest

from tests import _dependency_gates, _workflows
from tests._workflows import HAS_YAML, NO_YAML
from tests.project.test_pipfile_dev_packages import ROOT, the_test_extra
from tests.project.test_python_versions import checkout

#: The page saying what a timeout looks like.
TESTING = ROOT / 'docs' / 'source' / 'contributing' / 'testing.rst'
#: A step running pytest, directly or under ``coverage run``.
PYTEST = re.compile(r'-m pytest\b')
#: The timeout a stalled child runs with, in seconds, in place of the configured one.
BOUND = 2
#: How long the stalled test blocks, far past :data:`BOUND`.
STALL = 30
STALLED = f'''
import threading, time

def test_stalls():
    threading.Thread(target=threading.Event().wait, daemon=True).start()
    time.sleep({STALL})
'''


def ini() -> dict[str, object]:
    """:file:`pyproject.toml`'s ``[tool.pytest.ini_options]``."""
    return tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['tool']['pytest']['ini_options']


def pytest_caps() -> dict[str, int]:
    """Each workflow job with a step running pytest, as ``file:job``, and its ``timeout-minutes``."""
    caps = {}
    for path in sorted(_workflows.WORKFLOWS.glob('*.yml')):
        for name, job in _workflows.load(path)['jobs'].items():
            if any(PYTEST.search(step.get('run', '')) for step in job.get('steps', [])):
                caps[f'{path.name}:{name}'] = job.get('timeout-minutes')
    return caps


class TestTheSetting(unittest.TestCase):

    def test_the_test_extra_installs_it_everywhere(self) -> None:
        test = the_test_extra()
        self.assertIn('pytest-timeout', test, 'without pytest-timeout the timeout is an unknown option')
        self.assertIsNone(test['pytest-timeout'], 'a marker leaves the suite unguarded wherever it is false')

    def test_the_method_is_thread(self) -> None:
        self.assertEqual(ini().get('timeout_method'), 'thread',
                         '``signal`` dumps no stack while a C call blocks, and errors every test where there is no '
                         'SIGALRM, as on Windows')

    def test_the_testing_page_gives_the_timeout(self) -> None:
        if not TESTING.is_file():
            self.skipTest(f'{TESTING.relative_to(ROOT).as_posix()} is not shipped in the source distribution')
        timeout = ini().get('timeout')
        self.assertRegex(TESTING.read_text(encoding='utf-8'), rf'\b{timeout}-second\s+timeout\b',
                         'the testing page gives a timeout pyproject.toml does not set')

    @unittest.skipUnless(HAS_YAML, NO_YAML)
    def test_every_job_running_pytest_installs_the_test_extra(self) -> None:
        checkout()
        jobs = _dependency_gates.pytest_jobs()
        self.assertTrue(jobs, 'no job runs pytest')
        for job in jobs:
            with self.subTest(job=job.name):
                self.assertIn('test', job.extras, 'it would run with the timeout an unknown option')

    @unittest.skipUnless(HAS_YAML, NO_YAML)
    def test_it_leaves_half_of_every_cap_for_the_rest_of_the_job(self) -> None:
        checkout()
        timeout = ini().get('timeout')
        self.assertIn(type(timeout), (int, float), 'pytest-timeout takes the timeout in seconds')
        self.assertGreater(timeout, 0, 'a timeout of 0 or less bounds nothing')
        caps = pytest_caps()
        self.assertTrue(caps, 'no workflow job runs pytest')
        for job, minutes in caps.items():
            with self.subTest(job=job):
                self.assertIsInstance(minutes, int, 'with no timeout-minutes, the cap is six hours')
                self.assertLessEqual(2 * timeout, 60 * minutes, 'a hang leaves too little of the cap')


class TestItFires(unittest.TestCase):

    def test_a_stalled_test_ends_with_its_stack(self) -> None:
        with tempfile.TemporaryDirectory(prefix='dictdumper-432-') as tmp:
            with open(os.path.join(tmp, 'test_stalled.py'), 'w', encoding='utf-8') as file:
                file.write(STALLED)
            start = time.monotonic()
            # The checkout's own configuration, with the timeout alone cut short.
            done = subprocess.run([sys.executable, '-m', 'pytest', '-c', str(ROOT / 'pyproject.toml'),  # nosec: B603
                                   '--rootdir', tmp, '-p', 'no:cacheprovider', '-o', f'timeout={BOUND}',
                                   'test_stalled.py'],
                                  cwd=tmp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  timeout=2 * STALL, check=False)
            seconds = time.monotonic() - start
        output = done.stdout.decode('utf-8', 'replace')
        self.assertEqual(done.returncode, 1, output)
        self.assertLess(seconds, STALL, output)
        self.assertIn('Timeout', output)
        self.assertIn('in test_stalls', output, 'the stack does not name the stalled test')
        self.assertGreaterEqual(output.count('Stack of '), 2, 'not every thread was dumped')


if __name__ == '__main__':
    unittest.main()
