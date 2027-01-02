"""#149: the Python versions are declared once, in :file:`.github/python-versions.toml`.

:file:`util/python_versions.py` reads the file, and each workflow takes its
matrices, and each single-interpreter job its ``latest``, from that script's step
outputs. Pinned here:

* **The file and the script.** :func:`python_versions.load` rejects a malformed
  file, ``latest`` is the newest supported CPython, each output has its documented
  shape, and the script runs on the runner's ``python3`` before any setup-python.
* **The matrix expansion.** :func:`legs` expands a matrix as GitHub documents its
  ``include`` and ``exclude``.
* **Every version comes from the file.** Each matrix, and each setup-python of
  the workflows the file serves, reads it; the ``Compat`` legs are the supported
  CPython versions, and so are the classifiers.

The helpers that resolve a workflow expression to the script's output are shared
with :mod:`tests.project.test_requires_python_floor`.

"""

from __future__ import annotations

import ast
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import re
import subprocess  # nosec: B404
import sys
import tempfile
import unittest
from typing import TYPE_CHECKING
from unittest import mock

from tests import _workflows

try:
    import tomllib
except ImportError:  # below 3.11, where a KTLO leg imports this module (#639)
    import tomli as tomllib

if TYPE_CHECKING:
    from types import ModuleType
    from typing import Any

ROOT = _workflows.ROOT
SCRIPT = ROOT / 'util' / 'python_versions.py'
#: How every workflow runs the script.
SCRIPT_STEP = 'python3 util/python_versions.py --github-output'
#: The workflows whose every setup-python reads the matrix or ``latest``.
SERVED = ('unit-tests.yml', 'python-compatibility.yml')
#: The runner every job running :data:`SCRIPT_STEP` is on, whose ``python3`` has :mod:`tomllib`.
RUNNER = 'ubuntu-latest'
#: A version file to build cases from, unlike the live one in every version.
FIXTURE = {
    'latest': '3.13',
    'versions': {
        'cpython': {'3.12': {'tier': 'supported'}, '3.13': {'tier': 'supported'}},
        'pypy': {'pypy3.11': {'tier': 'supported'}},
    },
}


def load_script() -> ModuleType:
    """:file:`util/python_versions.py`, which is a script and not a package."""
    spec = importlib.util.spec_from_file_location('python_versions', SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


python_versions = load_script()


def checkout() -> None:
    """Skip the caller where :file:`.github/` is missing, as in the source distribution."""
    if not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')


def live_outputs() -> dict[str, str]:
    """Every output the script writes for the file as it stands."""
    checkout()
    return python_versions.outputs(python_versions.load())


def workflow(name: str) -> dict[str, Any]:
    checkout()
    return _workflows.load(name)


#: ``${{ needs.J.outputs.O }}`` or ``${{ steps.S.outputs.O }}``, optionally in ``fromJSON()``.
READ = re.compile(r'\$\{\{\s*(fromJSON\(\s*)?((?:needs|steps)\.[\w-]+\.outputs\.[\w-]+)\s*\)?\s*\}\}')
REF = re.compile(r'(needs|steps)\.([\w-]+)\.outputs\.([\w-]+)')
#: A matrix a test-only pull request cuts, ``fromJSON(<test-only> && <its matrix> || <the full one>)``.
LIGHT = re.compile(r"\$\{\{ fromJSON\(needs\.changes\.outputs\.test-only == 'true' && "
                   r'(?P<cut>needs\.[\w-]+\.outputs\.[\w-]+) \|\| (?P<full>needs\.[\w-]+\.outputs\.[\w-]+)\) \}\}')


def script_output(name: str, job_id: str, ref: str) -> str:
    """The script output that reference ``ref``, read in job ``job_id``, ends at.

    A ``needs`` reference is followed through the job it names, which must be in
    ``job_id``'s ``needs``, to that job's own ``outputs``; a ``steps`` one must
    name a step of the job that runs :data:`SCRIPT_STEP`.

    """
    jobs = workflow(name)['jobs']
    found = REF.fullmatch(ref)
    assert found is not None, ref
    kind, target, output = found.groups()
    if kind == 'needs':
        needs = jobs[job_id].get('needs', [])
        assert target in ([needs] if isinstance(needs, str) else needs), f'{name} {job_id} does not need {target}'
        value = jobs[target]['outputs'][output]
        inner = READ.fullmatch(value)
        assert inner is not None and not inner.group(1), f'{name} {target}.outputs.{output} is {value!r}'
        return script_output(name, target, inner.group(2))
    step = next(step for step in jobs[job_id]['steps'] if step.get('id') == target)
    assert step['run'].strip() == SCRIPT_STEP, f'{name} {job_id} step {target} runs {step["run"]!r}'
    return output


def resolve(name: str, job_id: str, text: Any) -> Any:
    """What ``text`` reads from the script's outputs, or :data:`None` if it reads none."""
    match = READ.fullmatch(str(text).strip())
    if match is None:
        return None
    output = script_output(name, job_id, match.group(2))
    values = live_outputs()
    assert output in values, f'{name} {job_id} reads {output!r}, which the script does not write'
    return json.loads(values[output]) if match.group(1) else values[output]


def matrix(name: str, job_id: str, light: bool = False) -> dict[str, Any]:
    """Job ``job_id``'s ``strategy.matrix``, each expression read from the script.

    A :data:`LIGHT` matrix is read as a push expands it, or with ``light`` as a
    test-only pull request does.

    """
    raw = workflow(name)['jobs'][job_id]['strategy']['matrix']
    cut = LIGHT.fullmatch(raw) if isinstance(raw, str) else None
    if cut is not None:
        raw = '${{ fromJSON(%s) }}' % cut.group('cut' if light else 'full')
    elif light:
        raise AssertionError(f'{name} {job_id} has no test-only matrix')
    if isinstance(raw, str):
        found = resolve(name, job_id, raw)
        assert isinstance(found, dict), f'{name} {job_id} matrix is {raw!r}'
        return found
    return {key: resolve(name, job_id, value) if isinstance(value, str) else value for key, value in raw.items()}


def legs(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """The matrix combinations GitHub expands ``spec`` to, in its order.

    The original combinations are the base axes' product, less each one an
    ``exclude`` entry matches, in part or whole; a matrix with no axis has none.
    Then each ``include`` entry, by GitHub's documented rule, is merged into every
    original combination whose axes' values it matches, overwriting a value an
    earlier entry added, or, matching none, added as a combination of its own after
    the originals, into which no later entry merges.

    """
    spec = dict(spec)
    include, exclude = spec.pop('include', []), spec.pop('exclude', [])
    originals: list[dict[str, Any]] = [{}] if spec else []
    for key, values in spec.items():
        originals = [dict(combo, **{key: str(value)}) for combo in originals for value in values]
    originals = [combo for combo in originals
                 if not any(all(combo.get(key) == str(value) for key, value in entry.items()) for entry in exclude)]
    added: list[dict[str, Any]] = []
    for entry in include:
        entry = {key: str(value) if key in spec else value for key, value in entry.items()}
        matched = [combo for combo in originals
                   if all(combo[key] == value for key, value in entry.items() if key in spec)]
        for combo in matched:
            combo.update(entry)
        if not matched:
            added.append(dict(entry))
    return originals + added


def setups(job: dict[str, Any]) -> list[dict[str, Any]]:
    """A job's setup-python steps."""
    return [step for step in job.get('steps', []) if str(step.get('uses', '')).startswith('actions/setup-python@')]


def toml(value: Any) -> str:
    """``value`` as a TOML value, every table inline; JSON's string escapes are TOML's."""
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, dict):
        return '{%s}' % ', '.join(f'{json.dumps(key)} = {toml(item)}' for key, item in value.items())
    if isinstance(value, list):
        return '[%s]' % ', '.join(map(toml, value))
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    raise TypeError(f'no TOML for {value!r}')


class TestTheFileAndTheScript(unittest.TestCase):
    """The file is well formed, and the script reads it as a runner's ``python3`` would."""

    def setUp(self) -> None:
        self.tmp = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory(prefix='dictdumper-149-')))

    def write(self, data: dict[str, Any]) -> pathlib.Path:
        """``data`` written as a version file, one top-level key per line."""
        path = self.tmp / 'python-versions.toml'
        path.write_text(''.join(f'{json.dumps(key)} = {toml(value)}\n' for key, value in data.items()),
                        encoding='utf-8')
        return path

    def main(self, *argv: str, github_output: str | None = None) -> tuple[int, str]:
        """The script's ``main`` run in this process, with its status and stdout."""
        environ = {key: value for key, value in os.environ.items() if key != 'GITHUB_OUTPUT'}
        if github_output is not None:
            environ['GITHUB_OUTPUT'] = github_output
        stdout = io.StringIO()
        with mock.patch.dict(os.environ, environ, clear=True), contextlib.redirect_stdout(stdout):
            status = python_versions.main(list(argv))
        return status, stdout.getvalue()

    @staticmethod
    def parse_github_output(text: str) -> dict[str, str]:
        """``$GITHUB_OUTPUT`` as the runner reads it: ``name=value`` lines."""
        return dict(line.split('=', 1) for line in text.splitlines())

    def test_the_file_loads_and_latest_is_the_newest_supported_cpython(self) -> None:
        checkout()
        data = python_versions.load()
        cpython = python_versions.tier(data, 'cpython')
        self.assertEqual(data['latest'], max(cpython, key=python_versions.key))
        self.assertTrue(python_versions.tier(data, 'pypy'))
        self.assertEqual(python_versions.FILE, ROOT / '.github' / 'python-versions.toml')

    def test_the_fixture_round_trips(self) -> None:
        self.assertEqual(python_versions.load(self.write(FIXTURE)), FIXTURE)

    def test_a_malformed_file_is_refused_with_its_reason(self) -> None:
        cpython = FIXTURE['versions']['cpython']
        versions = FIXTURE['versions']
        # Each case's reason: the first problem, which load() names.
        reasons = {
            'an unknown tier': "cpython 3.14: tier 'blocking' is not one of",
            'a misspelt version': 'cpython 3.14.0: not spelt as',
            'a free-threaded build': 'cpython 3.14t: not spelt as',
            'an unknown key': 'cpython 3.13: an entry is {"tier": ...}, with an optional "runner"',
            'an entry that is no table': 'cpython 3.13: an entry is {"tier": ...}, with an optional "runner"',
            'a misspelt runner': "cpython 3.13: runner 'ubuntu-latest' is not an ubuntu-YY.04 image",
            'a supported version with a runner': 'cpython 3.13: only a KTLO version takes a runner',
            'out of order': 'cpython: list the versions oldest first',
            'latest is not supported': "latest '3.11' is not a supported CPython version",
            'latest is not the newest': "latest '3.12' is not the newest supported CPython version",
            'latest is PyPy': "latest 'pypy3.11' is not a supported CPython version",
            'an unknown top-level key': 'the top level holds "latest" and "versions", and nothing else',
            'no latest': 'the top level holds "latest" and "versions", and nothing else',
            'no PyPy': '"versions" maps each of',
            'PyPy lists nothing': 'pypy lists no versions',
            'versions is an array': '"versions" maps each of',
            'PyPy is an array': 'pypy lists no versions',
            'GraalPy': '"versions" maps each of',
        }
        cases = {
            'an unknown tier': dict(cpython, **{'3.14': {'tier': 'blocking'}}),
            'a misspelt version': dict(cpython, **{'3.14.0': {'tier': 'supported'}}),
            'a free-threaded build': dict(cpython, **{'3.14t': {'tier': 'supported'}}),
            'an unknown key': dict(cpython, **{'3.13': {'tier': 'supported', 'os': 'ubuntu-24.04'}}),
            'a misspelt runner': dict(cpython, **{'3.13': {'tier': 'ktlo', 'runner': 'ubuntu-latest'}}),
            'a supported version with a runner': dict(cpython, **{
                '3.13': {'tier': 'supported', 'runner': 'ubuntu-24.04'}}),
            'an entry that is no table': dict(cpython, **{'3.13': 1}),
            'out of order': dict(reversed(list(cpython.items()))),
        }
        for label, entries in cases.items():
            with self.subTest(case=label), self.assertRaisesRegex(ValueError, re.escape(reasons[label])):
                python_versions.load(self.write(dict(FIXTURE, versions=dict(versions, cpython=entries))))
        for label, data in (('latest is not supported', dict(FIXTURE, latest='3.11')),
                            ('latest is not the newest', dict(FIXTURE, latest='3.12')),
                            ('latest is PyPy', dict(FIXTURE, latest='pypy3.11')),
                            ('an unknown top-level key', dict(FIXTURE, exemptions={})),
                            ('no latest', {'versions': versions}),
                            ('no PyPy', dict(FIXTURE, versions={'cpython': cpython})),
                            ('PyPy lists nothing', dict(FIXTURE, versions=dict(versions, pypy={}))),
                            ('versions is an array', dict(FIXTURE, versions=['cpython', 'pypy'])),
                            ('PyPy is an array', dict(FIXTURE, versions=dict(versions, pypy=['pypy3.11']))),
                            ('GraalPy', dict(FIXTURE, versions=dict(versions, graalpy={
                                'graalpy-25.0': {'tier': 'supported'}})))):
            with self.subTest(case=label), self.assertRaisesRegex(ValueError, re.escape(reasons[label])):
                python_versions.load(self.write(data))
        invalid = self.tmp / 'invalid.toml'
        invalid.write_text('latest = 3.15\nlatest = "3.15"\n', encoding='utf-8')
        with self.subTest(case='not TOML'), self.assertRaises(ValueError):
            python_versions.load(invalid)

    def test_a_version_that_is_not_a_python_version_is_refused_a_key(self) -> None:
        """:func:`python_versions.load` checks each spelling before it orders the versions; a direct call
        with any other is refused."""
        self.assertEqual((python_versions.key('3.9'), python_versions.key('pypy3.12')), ((3, 9), (3, 12)))
        for version in ('2.7', '3.14t', 'pypy-3.12', 'graalpy3.12', '3.x'):
            with self.subTest(version=version), self.assertRaisesRegex(
                    ValueError, f'^{re.escape(f"not a Python version: {version!r}")}$'):
                python_versions.key(version)

    def test_each_output_has_its_documented_shape(self) -> None:
        supported = {
            'latest': '3.13',
            'test': '{"python-version":["3.12","3.13","pypy3.11"],'
                    '"include":[{"python-version":"3.13","coverage":true}]}',
            'test-latest': '{"python-version":["3.13"],"include":[{"python-version":"3.13","coverage":true}]}',
            'pypi': '{"python-version":["3.12","3.13","pypy3.11"],"include":[]}',
            'conda': '["3.12","3.13"]',
        }
        self.assertEqual(python_versions.outputs(python_versions.load(self.write(FIXTURE))), dict(
            supported, **{'test-ktlo': '{"python-version":[],"include":[]}',
                          'compatibility': '{"python-version":["3.12","3.13"],"include":[]}'}))
        # #638: a KTLO version is in its own matrix and Compat's, never a supported one's, with
        # its runner as `os` where it names one (#639).
        ktlo = {'tier': 'ktlo'}
        versions = {'cpython': {'3.10': dict(ktlo, runner='ubuntu-24.04'), '3.11': ktlo,
                                **FIXTURE['versions']['cpython']},
                    'pypy': {'pypy3.10': ktlo, **FIXTURE['versions']['pypy']}}
        self.assertEqual(python_versions.outputs(python_versions.load(self.write(dict(FIXTURE, versions=versions)))),
                         dict(supported, **{
                             'test-ktlo': '{"python-version":["3.10","3.11","pypy3.10"],"include":[{"python-version":'
                                          '"3.10","ktlo":true,"os":"ubuntu-24.04"},{"python-version":"3.11",'
                                          '"ktlo":true},{"python-version":"pypy3.10","ktlo":true}]}',
                             'compatibility': '{"python-version":["3.12","3.13"],"include":[{"python-version":"3.10",'
                                              '"ktlo":true,"os":"ubuntu-24.04"},{"python-version":"3.11",'
                                              '"ktlo":true}]}'}))

    def test_the_command_line_writes_each_output_as_the_runner_reads_it(self) -> None:
        checkout()
        output = self.tmp / 'github-output'
        status, printed = self.main('--github-output', github_output=str(output))
        self.assertEqual(status, 0, printed)
        self.assertEqual(self.parse_github_output(output.read_text(encoding='utf-8')), live_outputs())
        self.assertEqual(self.main('latest', 'conda'),
                         (0, f"{live_outputs()['latest']}\n{live_outputs()['conda']}\n"))
        # Without names, every output, a line each.
        self.assertEqual(self.main(), (0, ''.join(f'{name}: {value}\n' for name, value in live_outputs().items())))
        stale = self.write(dict(FIXTURE, latest='3.11'))
        for argv, env, title in ((('nope',), None, 'Cannot read the Python versions'),
                                 (('--github-output',), None, 'GITHUB_OUTPUT is not set'),
                                 (('--github-output',), '', 'GITHUB_OUTPUT is not set'),
                                 (('--file', str(stale)), None, 'Cannot read the Python versions')):
            with self.subTest(argv=argv, github_output=env):
                status, printed = self.main(*argv, github_output=env)
                self.assertEqual(status, 1)
                self.assertRegex(printed, rf'^::error title={title}::')
        # And as a workflow runs it, by path, with nothing but the runner's environment.
        output.unlink()
        result = subprocess.run([sys.executable, '-B', str(SCRIPT), '--github-output'],  # nosec: B603
                                cwd=ROOT, env={'GITHUB_OUTPUT': str(output), 'PATH': ''},
                                capture_output=True, text=True, check=False, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.parse_github_output(output.read_text(encoding='utf-8')), live_outputs())

    def test_the_script_runs_on_the_runners_own_python3(self) -> None:
        """Standard library only, but for the ``tomli`` pip vendors below 3.11 (#639), and every job runs it on
        :data:`RUNNER` before any setup-python."""
        tree = ast.parse(SCRIPT.read_text(encoding='utf-8'))
        imported = {alias.name.split('.')[0] for node in ast.walk(tree) if isinstance(node, ast.Import)
                    for alias in node.names}
        imported |= {node.module.split('.')[0] for node in ast.walk(tree)
                     if isinstance(node, ast.ImportFrom) and node.module and not node.level}
        self.assertLessEqual(imported, {'__future__', '_actions', 'argparse', 'collections', 'json', 'os', 'pathlib',
                                        'pip', 're', 'sys', 'tomllib', 'typing', 'util'})
        checkout()
        found = []
        for path in sorted(_workflows.WORKFLOWS.glob('*.yml')):
            for job_id, job in (_workflows.load(path).get('jobs') or {}).items():
                steps = job.get('steps', [])
                for index, step in enumerate(steps):
                    if str(step.get('run', '')).strip() != SCRIPT_STEP:
                        continue
                    found.append((path.name, job_id))
                    with self.subTest(workflow=path.name, job=job_id):
                        self.assertEqual(setups({'steps': steps[:index]}), [])
                        self.assertEqual(job.get('runs-on'), RUNNER)
        self.assertIn(('create-release.yml', 'python-versions'), found)
        self.assertIn(('unit-tests.yml', 'coverage'), found)


class TestTheMatrixExpansion(unittest.TestCase):
    """:func:`legs` expands a matrix as GitHub's *Running variations of jobs in a workflow* documents it."""

    def test_include_merges_into_the_original_combinations_only(self) -> None:
        """GitHub's example: ``pink`` overwrites the ``green`` an earlier entry added on both ``cat`` combinations,
        and each ``banana`` entry, matching no original combination, is one of its own."""
        self.assertEqual(legs({'fruit': ['apple', 'pear'], 'animal': ['cat', 'dog'], 'include': [
            {'color': 'green'}, {'color': 'pink', 'animal': 'cat'}, {'fruit': 'apple', 'shape': 'circle'},
            {'fruit': 'banana'}, {'fruit': 'banana', 'animal': 'cat'},
        ]}), [
            {'fruit': 'apple', 'animal': 'cat', 'color': 'pink', 'shape': 'circle'},
            {'fruit': 'apple', 'animal': 'dog', 'color': 'green', 'shape': 'circle'},
            {'fruit': 'pear', 'animal': 'cat', 'color': 'pink'},
            {'fruit': 'pear', 'animal': 'dog', 'color': 'green'},
            {'fruit': 'banana'},
            {'fruit': 'banana', 'animal': 'cat'},
        ])

    def test_include_never_merges_into_an_added_combination(self) -> None:
        """An entry matching only a combination an earlier entry added is one of its own, though the added one
        lacks its key."""
        found = legs({'fruit': ['apple'], 'include': [{'fruit': 'banana'}, {'fruit': 'banana', 'animal': 'cat'}]})
        self.assertEqual(found, [{'fruit': 'apple'}, {'fruit': 'banana'}, {'fruit': 'banana', 'animal': 'cat'}])

    def test_exclude_drops_each_combination_it_matches_in_part(self) -> None:
        """GitHub's example: twelve combinations, less the one matching the whole first entry and the two matching
        the second in part, run nine jobs."""
        found = legs({'os': ['macos-latest', 'windows-latest'], 'version': [12, 14, 16],
                      'environment': ['staging', 'production'], 'exclude': [
                          {'os': 'macos-latest', 'version': 12, 'environment': 'production'},
                          {'os': 'windows-latest', 'version': 16}]})
        self.assertEqual(len(found), 9)
        for gone in ({'os': 'macos-latest', 'version': '12', 'environment': 'production'},
                     *({'os': 'windows-latest', 'version': '16', 'environment': where}
                       for where in ('staging', 'production'))):
            self.assertNotIn(gone, found)

    def test_an_include_value_matches_an_axis_value_of_another_type(self) -> None:
        """GitHub's example: ``node: 16`` in an entry matches the ``16`` axis value, and the combination reads it
        as the string the axis holds."""
        self.assertEqual(legs({'os': ['windows-latest', 'ubuntu-latest'], 'node': [14, 16], 'include': [
            {'os': 'windows-latest', 'node': 16, 'npm': 6}]}), [
            {'os': 'windows-latest', 'node': '14'}, {'os': 'windows-latest', 'node': '16', 'npm': 6},
            {'os': 'ubuntu-latest', 'node': '14'}, {'os': 'ubuntu-latest', 'node': '16'}])

    def test_a_matrix_of_include_alone_runs_each_entry(self) -> None:
        """With no axis there is no original combination, so no entry merges into another."""
        self.assertEqual(legs({'include': [{'site': 'production'}, {'datacenter': 'site-b'}]}),
                         [{'site': 'production'}, {'datacenter': 'site-b'}])


class TestEveryVersionComesFromTheFile(unittest.TestCase):
    """Each matrix and each setup-python of the served workflows reads the file."""

    def setUp(self) -> None:
        checkout()
        self.data = python_versions.load()
        self.cpython = python_versions.tier(self.data, 'cpython')
        self.pypy = python_versions.tier(self.data, 'pypy')
        self.ktlo = python_versions.tier(self.data, 'cpython', 'ktlo')
        self.latest = self.data['latest']

    def test_unit_tests_runs_cpython_then_pypy_with_coverage_on_latest(self) -> None:
        found = legs(matrix('unit-tests.yml', 'test'))
        self.assertEqual([leg['python-version'] for leg in found], self.cpython + self.pypy)
        self.assertEqual([leg['python-version'] for leg in found if leg.get('coverage')], [self.latest])

    def test_a_test_only_pull_request_runs_the_latest_leg_alone(self) -> None:
        self.assertEqual(legs(matrix('unit-tests.yml', 'test', light=True)),
                         [{'python-version': self.latest, 'coverage': True}])

    def test_the_compat_legs_are_cpythons_versions(self) -> None:
        job = workflow('python-compatibility.yml')['jobs']['compatibility']
        found = legs(matrix('python-compatibility.yml', 'compatibility'))
        self.assertEqual([(leg['python-version'], leg.get('ktlo', False)) for leg in found],
                         [(version, False) for version in self.cpython] + [(version, True) for version in self.ktlo])
        self.assertEqual(job['name'], "Compat Python ${{ matrix.python-version }}${{ matrix.ktlo && ' (KTLO)' || '' }}")

    def test_create_release_builds_what_the_file_lists(self) -> None:
        self.assertEqual([leg['python-version'] for leg in legs(matrix('create-release.yml', 'pypi'))],
                         self.cpython + self.pypy)
        # #384: the one noarch package, installed on linux-64, linux-aarch64, osx-64,
        # osx-arm64 and win-64 for each CPython, read off its legs, as an exclude leaves the axes.
        conda = matrix('create-release.yml', 'conda-test')
        self.assertEqual(conda['python-version'], self.cpython)
        self.assertEqual(conda['os'], ['ubuntu-latest', 'ubuntu-24.04-arm', 'macos-26-intel', 'macos-latest',
                                       'windows-latest'])
        self.assertEqual(sorted((leg['os'], leg['python-version']) for leg in legs(conda)),
                         sorted((runner, version) for runner in conda['os'] for version in self.cpython))

    def test_every_setup_python_reads_the_matrix_or_latest(self) -> None:
        for name in SERVED:
            for job_id, job in workflow(name)['jobs'].items():
                for step in setups(job):
                    text = str(step.get('with', {}).get('python-version', ''))
                    with self.subTest(workflow=name, job=job_id):
                        if text == '${{ matrix.python-version }}':
                            self.assertIn('matrix', job['strategy'])
                        else:
                            self.assertEqual(resolve(name, job_id, text), self.latest)

    def test_the_classifiers_name_cpythons_versions(self) -> None:
        project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']
        found = [text.rpartition(' :: ')[2] for text in project['classifiers']
                 if re.fullmatch(r'Programming Language :: Python :: \d+\.\d+', text)]
        self.assertEqual(found, self.cpython)


class TestTheVersionsJobs(unittest.TestCase):
    """Each ``python-versions`` job reads the file alone, and writes nothing."""

    WORKFLOWS = ('unit-tests.yml', 'python-compatibility.yml', 'create-release.yml')

    def test_each_reads_the_three_files_it_needs(self) -> None:
        """Each runs on every path but Create Release's, whose ``if:`` skips a ``workflow_run`` of Unit Tests that
        releases nothing, and every job with it (#620)."""
        for name in self.WORKFLOWS:
            spec = workflow(name)
            job = spec['jobs']['python-versions']
            with self.subTest(workflow=name):
                self.assertEqual(job['name'], 'Read the Python versions')
                if name == 'create-release.yml':
                    self.assertTrue(job['if'].startswith("${{ github.event_name != 'workflow_run' || ("), job['if'])
                else:
                    self.assertNotIn('if', job)
                self.assertNotIn('needs', job)
                permissions = job.get('permissions', spec.get('permissions'))
                self.assertEqual(permissions, {'contents': 'read'})
                # The checkout, its second attempt (#466) and the read.
                first, _, read = job['steps']
                self.assertTrue(_workflows.pinned(first['uses'], 'actions/checkout'))
                self.assertEqual(first['with']['sparse-checkout'].split(),
                                 ['.github/python-versions.toml', 'util/_actions.py', 'util/python_versions.py'])
                self.assertIs(first['with']['sparse-checkout-cone-mode'], False)
                self.assertEqual(read['run'].strip(), SCRIPT_STEP)
                for output, text in job['outputs'].items():
                    self.assertEqual(text, '${{ steps.%s.outputs.%s }}' % (read['id'], output))


if __name__ == '__main__':
    unittest.main()
