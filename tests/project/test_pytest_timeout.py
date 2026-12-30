"""#432: a hung test ends with every thread's stack, well inside its job's cap.

Without a per-test timeout, a hung test runs until the job's ``timeout-minutes``
cancels it, and the log keeps no traceback. :file:`pyproject.toml` sets
pytest-timeout's ``timeout`` and ``timeout_method``, and the ``test`` extra
installs it.

* :class:`TestTheSetting` -- every job running pytest installs the ``test``
  extra, and each cap over a step running pytest, its job's ``timeout-minutes``
  or its own, is at least twice the timeout the step runs under, leaving the
  other half for setup and the rest of the suite. That timeout is the largest
  ``--timeout`` the step's script passes, else a ``PYTEST_TIMEOUT`` it sets,
  else an ``-o timeout=`` override, else :file:`pyproject.toml`'s, the order
  pytest-timeout reads them in. The coverage job's base run takes the base's
  :file:`pyproject.toml`, and is checked against the head's. The method is
  ``thread``, which dumps every stack however the test hangs and needs no
  ``SIGALRM``. :file:`docs/source/contributing/testing.rst` gives the timeout.
  The workflow and page checks skip in the source distribution, which ships no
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
from typing import TYPE_CHECKING

from tests import _dependency_gates, _workflows
from tests._workflows import HAS_YAML, NO_YAML
from tests.project.test_file_size_caps import TESTS
from tests.project.test_pipfile_dev_packages import ROOT, the_test_extra
from tests.project.test_python_versions import checkout

if TYPE_CHECKING:
    from collections.abc import Iterator
    from typing import Any

#: The page saying what a timeout looks like.
TESTING = ROOT / 'docs' / 'source' / 'contributing' / 'testing.rst'
#: A line naming pytest rather than running it: a comment, or a message.
NAMED = re.compile(r'\s*(?:#|echo\b)')
#: A ``--timeout`` passed to pytest, and its value.
CLI = re.compile(r'(?<![\w-])--timeout(?:=|\s+)([^\s;&|)]+)')
#: A ``PYTEST_TIMEOUT`` a script sets, and its value.
ENV = re.compile(r'(?<![\w$])PYTEST_TIMEOUT=([^\s;&|)]+)')
#: An ``-o timeout=`` or ``--override-ini timeout=``, which overrides :file:`pyproject.toml`'s, and its value.
INI = re.compile(r'''(?:(?<![\w-])-o|(?<![\w-])--override-ini)(?:=|\s*)['"]?timeout=([^\s;&|)'"]+)''')
#: A timeout as a script or an ``env`` writes it, a number of seconds, quoted or not.
SECONDS = re.compile(r'''(['"]?)(\d+(?:\.\d+)?)\1''')
#: The steps running pytest, as ``(file, job, step name)``, so a reader that stops finding one, or a step that
#: starts running pytest, fails here rather than passing on what it was not shown.
KNOWN = {
    ('unit-tests.yml', 'test', 'Run unit tests'),
    ('unit-tests.yml', 'coverage', 'Compare with the base'),
    ('unit-tests.yml', 'platforms', 'Run unit tests'),
    ('unit-tests.yml', 'project-tests', 'Run the project pins'),
    ('unit-tests.yml', 'gate', 'Run full test suite'),
    ('unit-tests.yml', 'sdist-tests', 'Run the tests from the sdist'),
}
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


def workflows() -> dict[str, Any]:
    """Each workflow under :file:`.github/workflows`, parsed, by file name."""
    return {path.name: _workflows.load(path) for path in sorted(_workflows.WORKFLOWS.glob('*.yml'))}


def runs_pytest(line: str) -> bool:
    """Whether ``line`` runs pytest: a :data:`TESTS` match other than :mod:`unittest`, outside :data:`NAMED`.

    That is pytest as a module, directly or under ``coverage run``, as a command, or
    under :file:`util/coverage_report.py`'s ``--base``.

    """
    return not NAMED.match(line) and any(not match.group().endswith('unittest') for match in TESTS.finditer(line))


def pytest_steps(documents: dict[str, Any]) -> Iterator[tuple[str, str, dict[str, Any], dict[str, Any]]]:
    """``(file, job id, job, step)`` for each step of ``documents``, parsed workflows by file name, running pytest."""
    for name, document in sorted(documents.items()):
        for job_id, job in (document.get('jobs') or {}).items():
            for step in job.get('steps') or []:
                if any(runs_pytest(line) for line in str(step.get('run', '')).splitlines()):
                    yield name, job_id, job, step


def seconds(value: object) -> float:
    """``value``, a timeout as a script or an ``env`` gives it, in seconds; anything else raises :exc:`ValueError`."""
    match = SECONDS.fullmatch(str(value))
    if isinstance(value, bool) or match is None:
        raise ValueError(f'cannot read the timeout {value!r}')
    return float(match.group(2))


def step_timeout(document: dict[str, Any], job: dict[str, Any], step: dict[str, Any], default: float) -> float:
    """The timeout ``step``, of ``job`` in ``document``, runs pytest under, in seconds.

    A ``--timeout`` comes first, then ``PYTEST_TIMEOUT``, from the script or the
    innermost ``env`` setting it, then an ``-o timeout=``, then ``default``,
    :file:`pyproject.toml`'s, as pytest-timeout reads them. Where the script gives
    one more than once, on another line or branch, the largest counts. A value it
    cannot read raises :exc:`ValueError`.

    """
    script = '\n'.join(line for line in str(step.get('run', '')).splitlines() if not NAMED.match(line))
    env = [owner['env']['PYTEST_TIMEOUT'] for owner in (step, job, document)
           if isinstance(owner.get('env'), dict) and 'PYTEST_TIMEOUT' in owner['env']][:1]
    for found in (CLI.findall(script), ENV.findall(script) + env, INI.findall(script)):
        if found:
            return max(seconds(value) for value in found)
    return default


def short_caps(documents: dict[str, Any], default: float) -> list[str]:
    """Each cap over a pytest step of ``documents`` that is under twice its timeout, as ``file job 'step': why``.

    A cap is the job's ``timeout-minutes``, which it must set, and the step's own,
    if any: each a whole number of minutes, and each binding.

    """
    found = []
    for name, job_id, job, step in pytest_steps(documents):
        where = f'{name} {job_id} {step.get("name")!r}'
        try:
            timeout = step_timeout(documents[name], job, step, default)
        except ValueError as error:
            found.append(f'{where}: {error}')
            continue
        if timeout <= 0:
            found.append(f'{where}: a timeout of {timeout:g}s bounds nothing')
        if 'timeout-minutes' not in job:
            found.append(f'{where}: the job sets no timeout-minutes, so its cap is six hours')
        for owner, spec in (('job', job), ('step', step)):
            if 'timeout-minutes' not in spec:
                continue
            minutes = spec['timeout-minutes']
            if isinstance(minutes, bool) or not isinstance(minutes, int):
                found.append(f'{where}: the {owner} cap {minutes!r} is not a whole number of minutes')
            elif 60 * minutes < 2 * timeout:
                found.append(f'{where}: the {owner} cap of {minutes} minutes is under twice the {timeout:g}s timeout')
    return found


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
    def test_every_cap_over_a_pytest_step_is_twice_its_timeout(self) -> None:
        checkout()
        timeout = ini().get('timeout')
        self.assertIn(type(timeout), (int, float), 'pytest-timeout takes the timeout in seconds')
        self.assertGreater(timeout, 0, 'a timeout of 0 or less bounds nothing')
        self.assertEqual(short_caps(workflows(), timeout), [], 'a hang leaves too little of a cap')

    @unittest.skipUnless(HAS_YAML, NO_YAML)
    def test_the_reader_finds_every_step_running_pytest(self) -> None:
        checkout()
        found = {(name, job_id, step.get('name')) for name, job_id, _, step in pytest_steps(workflows())}
        self.assertEqual(found, KNOWN, 'a step running pytest is new or gone, or the reader stops finding one')

    def test_a_short_cap_or_a_long_timeout_is_refused(self) -> None:
        def documents(run: str, job: dict[str, Any] | None = None, step: dict[str, Any] | None = None,
                      top: dict[str, Any] | None = None) -> dict[str, Any]:
            spec = {'timeout-minutes': 10, **(job or {}), 'steps': [{'name': 'Run', 'run': run, **(step or {})}]}
            return {'w.yml': {**(top or {}), 'jobs': {'job': spec}}}

        base = 'BASE_SHA="$base" python util/cap_file_size.py python util/coverage_report.py --base "$RUNNER_TEMP/base"'
        env = {'env': {'PYTEST_TIMEOUT': 301}}
        rows = (
            ('a short step cap under a long job cap',
             documents('python -m pytest', {'timeout-minutes': 30}, {'timeout-minutes': 5}), True),
            ('a short job cap', documents('python -m pytest', {'timeout-minutes': 5}), True),
            ('the base run under a short job cap', documents(base, {'timeout-minutes': 9}), True),
            ('a bare pytest', documents('pytest tests', {'timeout-minutes': 5}), True),
            ('pytest under coverage run', documents('python -m coverage run -m pytest', {'timeout-minutes': 5}), True),
            ('--timeout 900 under 20 minutes',
             documents('python -m pytest --timeout 900', {'timeout-minutes': 20}), True),
            ('--timeout=301 on its own set -- line',
             documents('set -- tests --timeout=301\npython -m pytest "$@"'), True),
            ('-o timeout=301', documents('python -m pytest -o timeout=301'), True),
            ('PYTEST_TIMEOUT=301 in the script', documents('PYTEST_TIMEOUT=301 python -m pytest'), True),
            ('PYTEST_TIMEOUT 301 in the workflow env', documents('python -m pytest', top=env), True),
            ('PYTEST_TIMEOUT 301 in the job env', documents('python -m pytest', env), True),
            ('PYTEST_TIMEOUT 301 in the step env', documents('python -m pytest', step=env), True),
            ('no cap', {'w.yml': {'jobs': {'job': {'steps': [{'name': 'Run', 'run': 'python -m pytest'}]}}}}, True),
            ('an expression cap', documents('python -m pytest', {'timeout-minutes': '${{ inputs.cap }}'}), True),
            ('a --timeout of 0', documents('python -m pytest --timeout 0'), True),
            ('a --timeout of a variable', documents('python -m pytest --timeout "$T"'), True),
            ('a fitting --timeout',
             documents('python -m pytest --timeout 150', {'timeout-minutes': 30}, {'timeout-minutes': 5}), False),
            ('caps at exactly twice the timeout', documents('python -m pytest', step={'timeout-minutes': 10}), False),
            ('a comment or an echo naming pytest',
             documents('# python -m pytest\necho "python -m pytest"', {'timeout-minutes': 1}), False),
            ('python -m unittest', documents('python -m unittest discover', {'timeout-minutes': 1}), False),
            ('a --timeout over a longer PYTEST_TIMEOUT',
             documents('python -m pytest --timeout 300', step={'env': {'PYTEST_TIMEOUT': 900}}), False),
            ('a PYTEST_TIMEOUT over a longer -o timeout=',
             documents('python -m pytest -o timeout=900', step={'env': {'PYTEST_TIMEOUT': 300}}), False),
            ('the longer of two --timeout runs',
             documents('python -m pytest --timeout 150 || python -m pytest --timeout 301'), True),
            ('a step PYTEST_TIMEOUT over a shorter job one',
             documents('python -m pytest', {'env': {'PYTEST_TIMEOUT': 300}}, {'env': {'PYTEST_TIMEOUT': 301}}), True),
            ('a --timeout read whole, not its leading digits', documents('python -m pytest --timeout 9e2'), True),
            ('a --timeout in a comment or an echo',
             documents('# --timeout 900\necho "--timeout 900"\npython -m pytest'), False),
            ('another variable ending in PYTEST_TIMEOUT', documents('MY_PYTEST_TIMEOUT=900 python -m pytest'), False),
            ('a fractional --timeout', documents('python -m pytest --timeout 1.5'), False),
        )
        for label, document, refused in rows:
            with self.subTest(label):
                found = short_caps(document, 300)
                self.assertEqual(bool(found), refused, found)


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
