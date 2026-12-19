# -*- coding: utf-8 -*-
"""#443: a job reads the artifact the latest attempt of its run uploaded.

A re-run's upload lands beside the earlier attempt's under the same name, and
neither download picks by attempt: ``actions/download-artifact`` takes the highest
artifact id, ``gh run download --name`` the first listed, and ids do not follow
upload time. So each artifact a job of its own run reads is uploaded as
``<name>-${{ github.run_attempt }}`` and read as ``<name>-*``, and the reader takes
the highest attempt up to its run's own, as Unit Tests' ``coverage`` job reads the
coverage data (#422). Lint's and Python Versions' ``discussion`` jobs take the
attempt their producing job names instead (#451).

* :class:`TestNoBareName`: no ``actions/download-artifact`` step and no ``gh run
  download`` in :file:`.github/workflows/` reads its run's artifacts by name, or by
  a pattern other than an upload's name with ``*`` for its attempt.
* :class:`TestTheLatestAttempt`: each reader, run under ``bash`` over the layout its
  download writes, takes the highest attempt up to the run's own, past a later
  attempt and a name that is no attempt. :mod:`tests.project.test_coverage_report`
  runs Unit Tests' own, and :mod:`tests.project.test_report_attempt` the
  ``discussion`` jobs'.

The source distribution does not ship :file:`.github/`, so each skips there.

"""

from __future__ import annotations

import fnmatch
import os
import pathlib
import re
import shlex
import shutil
import subprocess  # nosec: B404
import sys
import tempfile
import unittest
from typing import TYPE_CHECKING

from tests import _workflows
from tests._bash import bash_argv

if TYPE_CHECKING:
    from typing import Any

#: The suffix naming an upload by attempt.
ATTEMPT = '-${{ github.run_attempt }}'
#: A ``gh run download`` and the rest of its command, its continued lines included.
GH = re.compile(r'\bgh run download\b(?P<args>(?:\\\n|[^\n])*)')
#: How a step names its own run's id.
OWN_RUN = ('$GITHUB_RUN_ID', '${GITHUB_RUN_ID}', '${{ github.run_id }}')
#: The ``gh run download`` options taking a value, and the kind of read each names.
GH_OPTIONS = {'--name': 'name', '-n': 'name', '--pattern': 'pattern', '-p': 'pattern',
              '--dir': None, '-D': None, '--repo': None, '-R': None}
#: The step after a ``download-artifact`` read by pattern, which takes the attempt.
PICK = "Pick the latest attempt's "
#: Each reader taking an attempt, by workflow and job: the file its artifact holds, and
#: where the latest attempt's lands, in the workspace or ``$RUNNER_TEMP``, or ``None``
#: for the directory the step outputs as ``dir``.
READERS = {
    ('conda-dry-run.yml', 'conda-test'): ('dictdumper-1.0.0-py_0.conda', '$RUNNER_TEMP/conda-channel/noarch'),
    ('create-release.yml', 'conda-test'): ('dictdumper-1.0.0-py_0.conda', '$RUNNER_TEMP/conda-channel/noarch'),
    ('create-release.yml', 'conda'): ('dictdumper-1.0.0-py_0.conda', None),
    ('cron-python-versions.yml', 'pr'): ('plan.json', '$RUNNER_TEMP/proposal'),
    ('deploy-pages.yml', 'publish-pages'): ('index.html', 'docs/build/html'),
}
#: Unit Tests' reader, which :mod:`tests.project.test_coverage_report` runs.
COVERAGE = ('unit-tests.yml', 'coverage')
#: The readers taking the attempt their producing job names, which
#: :mod:`tests.project.test_report_attempt` runs (#451).
NAMED = {('cron-python-versions.yml', 'discussion'), ('lint.yml', 'discussion')}
#: A ``gh`` answering ``run download --pattern P --dir D`` with an artifact per attempt.
FAKE_GH = '''\
import os, pathlib, sys
args = sys.argv[1:]
assert args[:2] == ['run', 'download'], args
given = dict(zip(args[3::2], args[4::2]))
pattern, target = given['--pattern'], pathlib.Path(given['--dir'])
for attempt in [*os.environ['FAKE_ATTEMPTS'].split(), 'latest']:
    part = target / (pattern[:-1] + attempt)
    part.mkdir(parents=True)
    (part / os.environ['FAKE_FILE']).write_text(attempt + '\\n', encoding='utf-8')
'''


def documents() -> 'dict[str, Any]':
    """Every workflow, parsed, or the caller skipped where :file:`.github/` is not shipped."""
    if not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')
    return {path.name: _workflows.load(path.name) for path in sorted(_workflows.WORKFLOWS.glob('*.y*ml'))}


def gh_reads(script: 'str') -> 'list[tuple[str, str]]':
    """Each ``gh run download`` of its own run's artifacts in ``script``: what it reads by, and the value."""
    found = []
    for match in GH.finditer(script):
        run_id, kind, value = None, 'every artifact', ''
        args = iter(shlex.split(match['args'].replace('\\\n', ' ')))
        for arg in args:
            option, equals, given = arg.partition('=')
            if option in GH_OPTIONS:
                given = given if equals else next(args, '')
                kind, value = (GH_OPTIONS[option], given) if GH_OPTIONS[option] else (kind, value)
            elif not arg.startswith('-') and run_id is None:
                run_id = arg
        if run_id in OWN_RUN:
            found.append((kind, value))
    return found


def reads(document: 'dict[str, Any]') -> 'list[tuple[str, int, str, str]]':
    """Each read of its run's own artifacts in ``document``: its job, step index, what it reads by, and the value."""
    found = []
    for job_id, job in (document.get('jobs') or {}).items():
        for index, step in enumerate(job.get('steps') or []):
            if str(step.get('uses', '')).startswith('actions/download-artifact@'):
                given = step.get('with') or {}
                if 'run-id' not in given:
                    kind = next((key for key in ('name', 'pattern', 'artifact-ids') if key in given), 'every artifact')
                    found.append((job_id, index, kind, str(given.get(kind, ''))))
            found.extend((job_id, index, kind, value) for kind, value in gh_reads(str(step.get('run', ''))))
    return found


def problems(found: 'dict[str, Any]') -> 'list[str]':
    """Every read in the workflows ``found`` of its run's artifacts by a name an earlier attempt shares."""
    wrong = []
    for name, document in sorted(found.items()):
        jobs = document.get('jobs') or {}
        uploads = [str((step.get('with') or {}).get('name', 'artifact')) for job in jobs.values()
                   for step in job.get('steps') or []
                   if str(step.get('uses', '')).startswith('actions/upload-artifact@')]
        patterns = {upload[:-len(ATTEMPT)] + '-*' for upload in uploads if upload.endswith(ATTEMPT)}
        for job_id, index, kind, value in reads(document):
            step = jobs[job_id]['steps'][index]
            where = f"{name} {job_id}: {step.get('name') or step.get('uses')}"
            if kind in ('name', 'every artifact'):
                wrong.append(f'{where} reads {value or "every artifact"} by name')
            elif kind == 'pattern' and value not in patterns:
                matched = [upload for upload in uploads if fnmatch.fnmatchcase(upload, value)]
                wrong.append(f"{where} reads {value}, matching {', '.join(matched) or 'no upload'}, not an upload "
                             'named by attempt')
    return wrong


class TestNoBareName(unittest.TestCase):
    """Every download of a run's own artifacts reads them by attempt."""

    def setUp(self) -> None:
        self.documents = documents()

    def test_no_download_reads_its_runs_artifact_by_name(self) -> None:
        self.assertEqual(problems(self.documents), [])

    def test_the_scan_finds_each_reader(self) -> None:
        found = {(name, job_id, kind) for name, document in self.documents.items()
                 for job_id, _, kind, _ in reads(document)}
        self.assertEqual(found, {(name, job_id, 'pattern') for name, job_id in [*READERS, *NAMED, COVERAGE]})
        # Coverage Comment reads another run's, by its id.
        self.assertEqual(reads(self.documents['coverage-comment.yml']), [])

    def test_a_read_by_name_is_caught(self) -> None:
        for name, job_id in sorted([*READERS, *NAMED]):
            with self.subTest(workflow=name, job=job_id):
                found = _workflows.load(name)
                [(_, index, _, value)] = [read for read in reads(found) if read[0] == job_id]
                step = found['jobs'][job_id]['steps'][index]
                bare = value[:-len('-*')]
                if 'run' in step:
                    step['run'] = step['run'].replace(f"--pattern '{value}'", f'--name {bare}')
                else:
                    step['with'] = {'name': bare, 'path': step['with']['path']}
                self.assertEqual(problems({name: found}), [f"{name} {job_id}: {step['name']} reads {bare} by name"])
        found = _workflows.load('lint.yml')
        del found['jobs']['discussion']['steps'][1]['with']['pattern']
        self.assertEqual(problems({'lint.yml': found}),
                         ['lint.yml discussion: Download the report reads every artifact by name'])

    def test_a_pattern_an_earlier_attempt_shares_is_caught(self) -> None:
        found = _workflows.load('create-release.yml')
        [upload] = [step for step in found['jobs']['conda-build']['steps']
                    if step.get('name') == 'Upload the conda package']
        upload['with']['name'] = 'conda-package'
        self.assertEqual(problems({'create-release.yml': found}), [
            f'create-release.yml {job_id}: Download the conda package reads conda-package-*, matching no upload, '
            'not an upload named by attempt' for job_id in ('conda-test', 'conda')])
        found = _workflows.load('lint.yml')
        found['jobs']['discussion']['steps'][1]['with']['pattern'] = 'lint-*'
        self.assertEqual(problems({'lint.yml': found}), [
            'lint.yml discussion: Download the report reads lint-*, matching lint-report-${{ github.run_attempt }}, '
            'not an upload named by attempt'])

    def test_another_runs_read_is_not_judged(self) -> None:
        self.assertEqual(gh_reads('gh run download "$RUN_ID" --name coverage-summary --dir "$dir"'), [])
        self.assertEqual(gh_reads('gh run download "$GITHUB_RUN_ID" -n x \\\n  -D y\ngh run download 1 -n z'),
                         [('name', 'x')])
        self.assertEqual(gh_reads('gh run download "$GITHUB_RUN_ID" --pattern=x-* --dir=y'), [('pattern', 'x-*')])


@unittest.skipIf(shutil.which('bash') is None or os.name == 'nt', 'needs bash and a POSIX shell')
class TestTheLatestAttempt(unittest.TestCase):
    """Each reader of its run's artifact takes the highest attempt up to the run's own.

    download-artifact writes a lone match into ``path`` itself and each of several
    into ``path/<name>``; ``gh run download --pattern`` always the latter.

    """

    def setUp(self) -> None:
        self.documents = documents()
        tmp = tempfile.TemporaryDirectory(prefix='dictdumper-443-')  # pylint: disable=consider-using-with
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        self.bin = self.tmp / 'bin'
        self.bin.mkdir()
        gh = self.bin / 'gh'
        gh.write_text(f'#!{sys.executable}\n{FAKE_GH}', encoding='utf-8')
        gh.chmod(0o755)

    def reader(self, name: 'str', job_id: 'str') -> 'tuple[dict[str, Any], dict[str, Any]]':
        """Job ``job_id``'s read of its run's artifact, and the step taking the attempt."""
        steps = self.documents[name]['jobs'][job_id]['steps']
        [(_, index, _, _)] = [read for read in reads(self.documents[name]) if read[0] == job_id]
        if 'run' in steps[index]:
            return steps[index], steps[index]
        self.assertTrue(steps[index + 1]['name'].startswith(PICK), steps[index + 1]['name'])
        return steps[index], steps[index + 1]

    def run_reader(self, name: 'str', job_id: 'str', attempts: 'tuple[int, ...]', run_attempt: 'int',
                   work: 'pathlib.Path') -> 'subprocess.CompletedProcess[str]':
        """The reader's script, run in ``work`` over ``attempts``' artifacts, with the run at ``run_attempt``."""
        read, pick = self.reader(name, job_id)
        file, _ = READERS[(name, job_id)]
        workspace, temp = work / 'workspace', work / 'temp'
        workspace.mkdir(parents=True)
        temp.mkdir()
        if 'with' in read:
            path = read['with']['path'].replace('${{ runner.temp }}', str(temp))
            root, prefix = workspace / path, read['with']['pattern'][:-1]
            for attempt in [*map(str, attempts), *(['latest'] if len(attempts) > 1 else [])]:
                part = root / f'{prefix}{attempt}' if len(attempts) > 1 else root
                part.mkdir(parents=True, exist_ok=True)
                (part / file).write_text(f'{attempt}\n', encoding='utf-8')
        script = work / 'step.sh'
        script.write_text(pick['run'], encoding='utf-8')
        env = {'PATH': f"{self.bin}{os.pathsep}{os.environ.get('PATH', '')}", 'LC_ALL': 'C', 'RUNNER_TEMP': str(temp),
               'GITHUB_RUN_ID': '1', 'GITHUB_RUN_ATTEMPT': str(run_attempt), 'GITHUB_REPOSITORY': 'owner/repository',
               'GITHUB_OUTPUT': str(work / 'output'), 'FAKE_ATTEMPTS': ' '.join(map(str, attempts)), 'FAKE_FILE': file}
        return subprocess.run(bash_argv('-eo', 'pipefail', str(script)),  # nosec: B603 B607
                              cwd=workspace, env=env, capture_output=True, text=True, check=False, timeout=30)

    def test_each_reader_is_tested(self) -> None:
        found = {(name, job_id) for name, document in self.documents.items() for job_id, *_ in reads(document)}
        self.assertEqual(found - {COVERAGE} - NAMED, set(READERS))

    def test_each_reader_takes_the_latest_attempt_up_to_its_runs(self) -> None:
        for (name, job_id), (file, landing) in sorted(READERS.items()):
            for attempts, run_attempt, latest in (((1,), 1, 1), ((1, 2), 2, 2), ((2,), 2, 2), ((1,), 2, 1),
                                                  ((1, 2, 3), 2, 2), ((9, 10), 10, 10)):
                with self.subTest(workflow=name, job=job_id, attempts=attempts, run_attempt=run_attempt):
                    work = self.tmp / f"{name}-{job_id}-{'-'.join(map(str, attempts))}-{run_attempt}"
                    result = self.run_reader(name, job_id, attempts, run_attempt, work)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    if landing is None:
                        (line,) = (work / 'output').read_text(encoding='utf-8').splitlines()
                        self.assertTrue(line.startswith('dir='), line)
                        landed = pathlib.Path(line[len('dir='):])
                    else:
                        landed = pathlib.Path(landing.replace('$RUNNER_TEMP', str(work / 'temp')))
                        landed = work / 'workspace' / landed
                    self.assertEqual((landed / file).read_text(encoding='utf-8'), f'{latest}\n')

    def test_a_gh_reader_with_no_attempt_up_to_its_runs_fails(self) -> None:
        for name, job_id in sorted(key for key in READERS if 'run' in self.reader(*key)[0]):
            with self.subTest(workflow=name, job=job_id):
                result = self.run_reader(name, job_id, (3,), 2, self.tmp / f'{name}-{job_id}-none')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn('artifact from attempt 2 or earlier.', result.stdout)


if __name__ == '__main__':
    unittest.main()
