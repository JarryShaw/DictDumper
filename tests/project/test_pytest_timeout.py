"""#432: a hung test ends with every thread's stack, well inside its job's cap.

Without a per-test timeout, a hung test runs until the job's ``timeout-minutes``
cancels it, and the log keeps no traceback. :file:`pyproject.toml` sets
pytest-timeout's ``timeout`` and ``timeout_method``, and the ``test`` extra
installs it.

* :class:`TestTheSetting` -- every job running pytest installs the ``test``
  extra, and each cap over a step running pytest, its job's ``timeout-minutes``
  or its own, is at least twice the timeout the step runs under, leaving the
  other half for setup and the rest of the suite. Each of the step's pytest runs
  is read on its own: it takes its own ``--timeout``, else a ``PYTEST_TIMEOUT``
  its own prefix or the innermost ``env`` sets, else its own ``-o timeout=``
  override, else :file:`pyproject.toml`'s, the order pytest-timeout reads them
  in, and a ``PYTEST_TIMEOUT``, ``--timeout`` or ``-o timeout=`` in another
  command may only raise it. A run is a command of the script running pytest,
  read past its comment lines, with continued lines joined and each line split
  at ``&&``, ``||``, ``;`` and ``|`` outside quotes and ``$( )``; an ``echo``
  runs nothing. The whole-script reading takes the script's lines but its
  comment and ``echo`` lines, in that order, as one run. A step runs pytest
  where one of those lines does too, and its timeout is the largest of that
  reading and its runs'. A reading of 0, which bounds nothing, from the whole
  script or from any run, is the step's timeout instead. The coverage job's base
  run takes the base's :file:`pyproject.toml`, and is checked against the
  head's. The method is ``thread``, which dumps every stack however the test
  hangs and needs no ``SIGALRM``. :file:`docs/source/contributing/testing.rst`
  gives the timeout. The workflow and page checks skip in the source
  distribution, which ships no :file:`.github/` and only the changelog pages of
  :file:`docs/`.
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
#: A line or a command naming pytest rather than running it: a comment, or a message.
NAMED = re.compile(r'\s*(?:#|echo\b)')
#: What separates the commands of a line outside quotes and ``$( )``: ``&&``, ``||``, ``;`` or a pipe. Its first
#: group, an escaped character, a quoted string or a ``$( )`` holding one level of parentheses at most, is matched so
#: that it stays whole.
SEPARATOR = re.compile(r"""(\\.|\$'(?:\\.|[^'\\])*'|\$\((?:[^()]|\([^()]*\))*\)"""
                       r"""|"(?:\\.|[^"\\])*"|'[^']*')|&&|\|\|?|;""")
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
    ('unit-tests.yml', 'test-ktlo', 'Run unit tests'),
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


def commands(script: str) -> list[str]:
    """Each command of ``script``, less :data:`NAMED`'s.

    The comment lines go first, so a comment ending in a backslash continues
    nothing, then each line ending in a backslash is joined to the next, then each
    line is split at :data:`SEPARATOR` outside quotes and ``$( )``.

    """
    kept = '\n'.join(line for line in script.splitlines() if not line.lstrip().startswith('#'))
    lines = kept.replace('\\\n', ' ').splitlines()
    return [command for line in lines for command in SEPARATOR.sub(lambda match: match[1] or '\n', line).split('\n')
            if not NAMED.match(command)]


def runs_pytest(command: str) -> bool:
    """Whether ``command``, from :func:`commands`, runs pytest: a :data:`TESTS` match other than :mod:`unittest`.

    That is pytest as a module, directly or under ``coverage run``, as a command, or
    under :file:`util/coverage_report.py`'s ``--base``.

    """
    return any(not match.group().endswith('unittest') for match in TESTS.finditer(command))


def pytest_steps(documents: dict[str, Any]) -> Iterator[tuple[str, str, dict[str, Any], dict[str, Any]]]:
    """``(file, job id, job, step)`` for each step of ``documents``, parsed workflows by file name, running pytest.

    A step runs pytest where one of its script's :func:`commands`, or one of its lines not matching :data:`NAMED`,
    does.

    """
    for name, document in sorted(documents.items()):
        for job_id, job in (document.get('jobs') or {}).items():
            for step in job.get('steps') or []:
                run = str(step.get('run', ''))
                lines = [line for line in run.splitlines() if not NAMED.match(line)]
                if any(runs_pytest(command) for command in commands(run) + lines):
                    yield name, job_id, job, step


def seconds(value: object) -> float:
    """``value``, a timeout as a script or an ``env`` gives it, in seconds; anything else raises :exc:`ValueError`."""
    match = SECONDS.fullmatch(str(value))
    if isinstance(value, bool) or match is None:
        raise ValueError(f'cannot read the timeout {value!r}')
    return float(match.group(2))


def env_timeout(document: dict[str, Any], job: dict[str, Any], step: dict[str, Any]) -> list[object]:
    """The innermost ``env``'s ``PYTEST_TIMEOUT``, of ``step``, ``job`` and ``document``, as a list of none or one."""
    return [owner['env']['PYTEST_TIMEOUT'] for owner in (step, job, document)
            if isinstance(owner.get('env'), dict) and 'PYTEST_TIMEOUT' in owner['env']][:1]


def script_timeout(document: dict[str, Any], job: dict[str, Any], step: dict[str, Any], default: float) -> float:
    """The timeout ``step``'s script gives read whole, as one run, in seconds.

    Its lines matching :data:`NAMED` left out, that is the largest ``--timeout``,
    else the largest ``PYTEST_TIMEOUT`` the script or the innermost ``env`` sets,
    else the largest ``-o timeout=``, else ``default``. A value it cannot read
    raises :exc:`ValueError`.

    """
    script = '\n'.join(line for line in str(step.get('run', '')).splitlines() if not NAMED.match(line))
    for found in (CLI.findall(script), ENV.findall(script) + env_timeout(document, job, step), INI.findall(script)):
        if found:
            return max(seconds(value) for value in found)
    return default


def step_timeout(document: dict[str, Any], job: dict[str, Any], step: dict[str, Any], default: float) -> float:
    """The timeout ``step``, of ``job`` in ``document``, runs pytest under, in seconds.

    That is the largest of :func:`script_timeout` and its runs' readings, each run
    read on its own; :func:`script_timeout` alone gives it for a step
    :func:`pytest_steps` finds by its lines, with no run among its commands. A run
    is one of the script's :func:`commands` that :func:`runs_pytest` holds. It takes
    its own ``--timeout``, else a ``PYTEST_TIMEOUT`` its own prefix sets, else the
    innermost ``env``'s, else its own ``-o timeout=``, else ``default``,
    :file:`pyproject.toml`'s, as pytest-timeout reads them, the largest where it
    gives one more than once. A ``PYTEST_TIMEOUT`` another command sets, read in
    place of the ``env``'s, and the ``--timeout`` and ``-o timeout=`` of every
    command not running pytest, which a ``set --``, ``PYTEST_ADDOPTS`` or a variable
    may pass to the run, need not reach it, so they only raise its timeout: the run
    takes the largest of its readings with and without them. A reading of 0 or less,
    which bounds nothing, from :func:`script_timeout` or from any run, is the step's
    timeout instead. A value it cannot read raises :exc:`ValueError`.

    """
    found = commands(str(step.get('run', '')))
    runs = [command for command in found if runs_pytest(command)]
    others = [command for command in found if not runs_pytest(command)]
    exported = [value for command in others for value in ENV.findall(command)]
    env = env_timeout(document, job, step)

    def reading(run: str, script_env: bool, other_options: bool) -> float:
        cli, ini = CLI.findall(run), INI.findall(run)
        if other_options:
            cli += [value for command in others for value in CLI.findall(command)]
            ini += [value for command in others for value in INI.findall(command)]
        for values in (cli, ENV.findall(run) or (exported if script_env else []) or env, ini):
            if values:
                return max(seconds(value) for value in values)
        return default

    timeouts = [script_timeout(document, job, step, default), *(
        reading(run, script_env, other_options) for run in runs
        for script_env in (False, True) for other_options in (False, True))]
    return min(timeouts) if min(timeouts) <= 0 else max(timeouts)


#: A cap by tier, a KTLO leg's then a supported one's (#638).
KTLO_CAP = re.compile(r'\$\{\{ matrix\.ktlo && (\d+) \|\| (\d+) \}\}')


def short_caps(documents: dict[str, Any], default: float) -> list[str]:
    """Each cap over a pytest step of ``documents`` that is under twice its timeout, as ``file job 'step': why``.

    A cap is the job's ``timeout-minutes``, which it must set, and the step's own,
    if any: each a whole number of minutes, or :data:`KTLO_CAP`'s choice of two,
    and each binding.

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
            choice = KTLO_CAP.fullmatch(str(spec['timeout-minutes']))
            for minutes in map(int, choice.groups()) if choice else [spec['timeout-minutes']]:
                if isinstance(minutes, bool) or not isinstance(minutes, int):
                    found.append(f'{where}: the {owner} cap {minutes!r} is not a whole number of minutes')
                elif 60 * minutes < 2 * timeout:
                    found.append(f'{where}: the {owner} cap of {minutes} minutes is under twice the {timeout:g}s '
                                 'timeout')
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
        # Under a 5-minute cap a run at 150 s fits, and a bare run, at the default 300 s, does not.
        five = {'timeout-minutes': 5}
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
            ('two runs, one bare', documents('python -m pytest --timeout 150\npython -m pytest', five), True),
            ('two runs on one line, one bare',
             documents('python -m pytest --timeout 150 || python -m pytest', five), True),
            ('a --timeout in only one branch', documents(
                'if [ -n "$X" ]; then\n  python -m pytest --timeout 150\nelse\n  python -m pytest\nfi', five), True),
            ('a PYTEST_TIMEOUT prefix on one run only',
             documents('PYTEST_TIMEOUT=150 python -m pytest tests/a\npython -m pytest tests/b', five), True),
            ('a PYTEST_TIMEOUT prefix on another command',
             documents('PYTEST_TIMEOUT=150 python util/a.py\npython -m pytest', five), True),
            ('PYTEST_TIMEOUT=301 exported for every run',
             documents('export PYTEST_TIMEOUT=301\npython -m pytest'), True),
            ('a set -- --timeout on only one path', documents(
                'if [ -n "$X" ]; then set -- --timeout 150; else set -- -q; fi\npython -m pytest "$@"', five), True),
            ('a set -- --timeout in an if with no else',
             documents('if [ -n "$X" ]; then set -- --timeout 150; fi\npython -m pytest "$@"', five), True),
            ('a conditional set -- "$@" append', documents(
                'set -- -q\nif [ -n "$X" ]; then set -- "$@" --timeout 150; fi\npython -m pytest "$@"', five), True),
            ('an && set -- "$@" append',
             documents('set -- -q\n[ -n "$X" ] && set -- "$@" --timeout 150\npython -m pytest "$@"', five), True),
            ('a set -- in a case arm',
             documents('set -- --timeout 150\ncase "$X" in a) set -- -q ;; esac\npython -m pytest "$@"', five), True),
            ('a conditional export',
             documents('if [ -n "$X" ]; then export PYTEST_TIMEOUT=150; fi\npython -m pytest', five), True),
            ('an echo, then a run', documents('echo go; python -m pytest --timeout 301'), True),
            ('a comment ending in a backslash',
             documents('# note \\\npython -m pytest\npython -m pytest --timeout 150', five), True),
            ('a --timeout after a quoted ;', documents('python -m pytest -k "a;b" --timeout 301'), True),
            ('a --timeout after a quoted ||', documents('python -m pytest -k "a || b" --timeout 301'), True),
            ('a --timeout after a quoted |', documents("python -m pytest -k 'a | b' --timeout 301"), True),
            ('a --timeout after a || in a substitution', documents('pytest $(ls a || true) --timeout 301'), True),
            ('a set -- --timeout for a "${@}" run', documents('set -- --timeout 301\npython -m pytest "${@}"'), True),
            ('a set -- --timeout for a $* run', documents('set -- --timeout 301\npython -m pytest $*'), True),
            ('a --timeout in an array a run expands',
             documents('args=(--timeout 301)\npython -m pytest "${args[@]}"'), True),
            ('a --timeout in a variable a run expands',
             documents('ARGS="--timeout 301"\npython -m pytest $ARGS'), True),
            ('a --timeout in PYTEST_ADDOPTS',
             documents('export PYTEST_ADDOPTS="--timeout=301"\npython -m pytest'), True),
            ('an escaped quote opening no string, before a run',
             documents("true; echo it\\'s; python -m pytest --timeout 301 -k 'a'"), True),
            ('an escaped quote opening no string', documents("echo it\\'s; pytest --timeout 301 -k 'a'"), True),
            ('a --timeout from an echo in a substitution, after python -m pytest',
             documents('python -m pytest $(true; echo --timeout 301)'), True),
            ('a --timeout from an echo in a substitution', documents('pytest $(true; echo --timeout 301)'), True),
            ('a --timeout an echo after && writes for a run',
             documents('true && echo --timeout 301 >> f; python -m pytest $(cat f)'), True),
            ('a run echoed from a substitution', documents('true; echo $(python -m pytest --timeout 301)'), True),
            ('a run after an echo ending in an escaped backslash',
             documents('echo C:\\\\\npython -m pytest --timeout 301'), True),
            ('a --timeout 0 on one run of two', documents('python -m pytest --timeout 0 a\npython -m pytest b'), True),
            ('PYTEST_TIMEOUT=0 exported for a bare run', documents('export PYTEST_TIMEOUT=0\npython -m pytest'), True),
            ('a PYTEST_TIMEOUT=0 prefix on one run beside a --timeout 60 on another',
             documents('PYTEST_TIMEOUT=0 python -m pytest a\npython -m pytest --timeout 60 b'), True),
            ('an echo quoting a ; and a run', documents('echo "next; python -m pytest"', five), False),
            ('an echo quoting a pipe into pytest', documents('echo "a | pytest"', five), False),
            ('a PYTEST_TIMEOUT prefix on a run reaches no other run', documents(
                'PYTEST_TIMEOUT=301 python -m pytest --timeout 300 a\npython -m pytest -o timeout=300 b'), False),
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
