"""#389: Conda Dry Run runs Create Release's conda build and install test before the tag, and publishes nothing.

Create Release builds and install-tests the conda package only on a ``v*`` tag, so
:file:`.github/workflows/conda-dry-run.yml` runs those jobs before one: on a dispatch,
and on a pull request changing what they read.

* :class:`TestTheJobsAreCreateReleases`: each job is Create Release's job of the
  same id, compared whole, less each step checking the release tags, which name no
  commit before the release, and the outputs those steps write, less its needs on
  the jobs no dry run has: the release test gate, the approval and ``tag``, and
  less the ``if:`` of Create Release's ``python-versions``, which filters a
  ``workflow_run`` alone and holds on every event the dry run runs on (#620). A
  change to any key of any step of either copy fails here until the other
  follows. Neither copy of a job or of any of its steps has another ``if:``,
  which the comparison passes when both carry it, but a checkout's second
  attempt, which runs only where the first failed (#466).
* :class:`TestItPublishesNothing`: nothing tags, pushes, uploads to an index or a
  release, posts, or refers to a secret or the job's token (by name, by index or
  whole) in a step, a job's other keys or the workflow's own, as its ``env:``; no
  job names an environment or passes on secrets, and each holds ``contents: read``
  alone; its one upload is the artifact ``conda-test`` installs. The checkouts and
  setup-python read the token through their default inputs, under
  ``contents: read``. The same scan finds each of Create Release's publishers, so
  it reads what it passes.
* :class:`TestWhenItRuns`: a dispatch, and a pull request into any branch that
  changes a file the jobs read: the recipe and the license file it names,
  :file:`pyproject.toml`, which the recipe's ``pip install .`` builds, the module
  it takes ``__version__`` from, both workflows, and each file a checkout or a
  script of the jobs reads. The filter passes over the rest of the package's code,
  :file:`README.md` and :file:`MANIFEST.in`, which the build reads but builds
  without, the docs and tests, and :file:`util/release_tags.py`, which only the tag
  checks run. A pull request's runs supersede each other, and a dispatch's never.

The source distribution ships neither :file:`.github/` nor :file:`conda/`, so each
skips there.

"""

from __future__ import annotations

import ast
import copy
import re
import tomllib
import unittest
from typing import TYPE_CHECKING

from tests import _workflows

if TYPE_CHECKING:
    from typing import Any

ROOT = _workflows.ROOT
NAME = 'conda-dry-run.yml'
RELEASE = 'create-release.yml'
#: Its jobs, in order, each Create Release's job of the same id.
SHARED = ('python-versions', 'version_check', 'conda-build', 'conda-test')
#: The jobs of Create Release those need that no dry run has: the release test
#: gate, the approval and the tag.
RELEASE_ONLY = frozenset({'unit-tests', 'github', 'tag'})
#: The step left out of a shared job: the tags it checks name no commit before the release.
TAG_CHECK = 'python3 util/release_tags.py check'
CHECK_STEP = "Check the release tags name this run's commit"
#: The one step with an ``if:``, by its name and its ``if:``: a checkout's second attempt (#466), which
#: skips only where the first attempt succeeded and fails its job where it fails too.
RETRY = ('Retry the checkout', "${{ steps.checkout.outcome == 'failure' }}")
#: The one job with an ``if:``, Create Release's ``python-versions``, by its id: it filters a ``workflow_run`` of
#: Unit Tests, which never starts the dry run, and holds on each of :data:`DRY_EVENTS` (#620).
FILTERED = 'python-versions'
#: The events the dry run runs on.
DRY_EVENTS = ('workflow_dispatch', 'pull_request')
#: What a step that tags, pushes, uploads to an index or a release, posts, or refers
#: to a secret or the job's token (by name, by index or whole) runs or uses, a
#: reference as :data:`tests._workflows.READ` finds it.
#: ``actions/upload-artifact`` is not one: its artifact stays in the run.
PUBLISHING = re.compile(r'softprops/action-gh-release@|pypa/gh-action-pypi-publish@|anaconda/actions/upload-package@|'
                        r'webfactory/ssh-agent@|actions/create-github-app-token@|util/release_upload\.py|'
                        r'util/release_tags\.py conda|util/discussion_report\.py|\bgit\s+(?:push|tag)\b|\bgh\s|'
                        + _workflows.READ.pattern)
#: Create Release's jobs and steps the scan must find, as ``job`` or ``job: step``.
PUBLISHERS = ('github', 'tag', 'pypi', 'conda', "github: Mint the release App's token", 'github: Create Release',
              'tag: Load maintenance deploy key', 'tag: Create Tag', 'pypi: Publish to PyPI',
              'pypi: Publish package to TestPyPI', 'pypi: Upload package to GitHub Release',
              'conda: Upload conda packages to Anaconda', 'conda: Upload package to GitHub Release')
#: A script under :file:`util/`, as a ``run:`` names it.
SCRIPT = re.compile(r'\butil/(\w+)\.py\b')
RECIPE = 'conda/dictdumper/meta.yaml'
#: The recipe's ``license_file`` list.
LICENSE_FILES = re.compile(r'(?m)^  license_file:\n((?:    - .+\n)+)')
#: What the recipe's ``pip install .`` builds from: its dependencies, its Python
#: floor and its build backend.
BUILT_FROM = ('pyproject.toml',)
#: Files the filter passes over, one of each kind: the package's code other than
#: :func:`versioned`'s module, which Unit Tests builds and imports on every pull
#: request into ``main`` or ``develop``; :file:`README.md`, which the build reads
#: but builds without, and which Unit Tests' installs read on each of those,
#: docs-only ones included, so one the build cannot decode fails there first;
#: :file:`MANIFEST.in`, which the build reads but builds without, and which those
#: installs read too; the docs; the tests; and the script only the tag checks run.
PASSED_OVER = ('MANIFEST.in', 'README.md', 'dictdumper/dumper.py', 'docs/source/index.rst', 'tests/__init__.py',
               'util/release_tags.py')
#: A filter entry :func:`matched` reads: a path, or a directory with ``/**``.
ENTRY = re.compile(r'[\w.-]+(?:/[\w.-]+)*(?:/\*\*)?')


def workflow(name: str) -> dict[str, Any]:
    """The workflow ``name``, or the caller skipped where :file:`.github/` is not shipped."""
    if not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')
    return _workflows.load(name)


def needs(job: dict[str, Any]) -> list[str]:
    value = job.get('needs', [])
    return [value] if isinstance(value, str) else list(value)


def shared(job: dict[str, Any], job_id: str = '') -> dict[str, Any]:
    """Create Release's ``job`` as the dry run runs it: less its tag checks and the outputs they write, its needs on
    :data:`RELEASE_ONLY`, and for :data:`FILTERED` its ``if:``."""
    job = copy.deepcopy(job)
    dropped = [step.get('id') for step in job['steps'] if step.get('run') == TAG_CHECK]
    job['steps'] = [step for step in job['steps'] if step.get('run') != TAG_CHECK]
    if 'outputs' in job:
        job['outputs'] = {name: value for name, value in job['outputs'].items()
                          if not any(step and f'steps.{step}.outputs.' in str(value) for step in dropped)}
    if 'needs' in job:
        job['needs'] = [name for name in needs(job) if name not in RELEASE_ONLY]
    if job_id == FILTERED:
        job.pop('if', None)
    return job


def publishes(value: object) -> bool:
    """Whether a string of ``value``, a part of a parsed workflow, holds a :data:`PUBLISHING` match.

    Each string is searched as :func:`tests._workflows._strings` yields it, not through
    ``repr()``, which writes a line break as ``\\n`` and so leaves no word boundary
    before a command or a read opening the next line.
    """
    return any(PUBLISHING.search(text) for text in _workflows._strings(value))


def exposed(spec: dict[str, Any]) -> list[str]:
    """Each job of ``spec`` naming an environment, passing on secrets or holding more than ``contents: read``, and
    each publishing step.

    What publishes outside the steps counts too: ``workflow`` for the workflow's own
    keys, as an ``env:`` reading a secret, and the job for its other keys.
    """
    found = ['workflow'] if publishes({k: v for k, v in spec.items() if k != 'jobs'}) else []
    for job_id, job in spec['jobs'].items():
        if ('environment' in job or 'secrets' in job or job.get('permissions') != {'contents': 'read'}
                or publishes({k: v for k, v in job.items() if k != 'steps'})):
            found.append(job_id)
        found += [f'{job_id}: {step.get("name") or step.get("uses")}' for step in job.get('steps') or []
                  if publishes(step)]
    return found


def imported(path: str) -> set[str]:
    """``path``, a script under :file:`util/`, and each module of :file:`util/` it imports, transitively."""
    found: set[str] = set()
    todo: list[str] = [path]
    while todo:
        path = todo.pop()
        if path in found:
            continue
        found.add(path)
        tree = ast.parse((ROOT / path).read_text(encoding='utf-8'))
        names = [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names]
        names += [alias.name if node.module == 'util' else str(node.module) for node in ast.walk(tree)
                  if isinstance(node, ast.ImportFrom) and not node.level for alias in node.names]
        todo += [f'util/{name}.py' for name in names if (ROOT / 'util' / f'{name}.py').is_file()]
    return found


def versioned() -> str:
    """The module :file:`pyproject.toml`'s dynamic version reads ``__version__`` from, as ``--print-version`` does."""
    project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
    module = project['tool']['setuptools']['dynamic']['version']['attr'].rpartition('.')[0].replace('.', '/')
    return f'{module}/__init__.py' if (ROOT / module).is_dir() else f'{module}.py'


def read(spec: dict[str, Any]) -> set[str]:
    """Each file of the repository a job of ``spec``, the dry run, reads.

    Of the package's code, only :func:`versioned`'s module.
    """
    found = {f'.github/workflows/{NAME}', f'.github/workflows/{RELEASE}', *BUILT_FROM, versioned()}
    for job in spec['jobs'].values():
        for step in job.get('steps') or []:
            found.update(str((step.get('with') or {}).get('sparse-checkout', '')).split())
            for script in SCRIPT.findall(str(step.get('run', ''))):
                found |= imported(f'util/{script}.py')
    found.update(path.relative_to(ROOT).as_posix() for path in (ROOT / 'conda').rglob('*') if path.is_file())
    for block in LICENSE_FILES.findall((ROOT / RECIPE).read_text(encoding='utf-8')):
        found.update(line.strip().removeprefix('- ').strip() for line in block.splitlines())
    return found


def matched(path: str, entries: list[str]) -> bool:
    """Whether ``path`` is one of ``entries``, or under one ending in ``/**``."""
    return any(path == entry or (entry.endswith('/**') and path.startswith(entry[:-2])) for entry in entries)


def unfiltered(spec: dict[str, Any], entries: list[str]) -> list[str]:
    """Each file :func:`read` finds that no entry of ``entries`` matches, sorted."""
    return [path for path in sorted(read(spec)) if not matched(path, entries)]


class TestTheJobsAreCreateReleases(unittest.TestCase):

    def test_it_runs_the_shared_jobs_alone(self) -> None:
        self.assertEqual(list(workflow(NAME)['jobs']), list(SHARED))

    def test_each_job_is_create_releases(self) -> None:
        dry, release = workflow(NAME)['jobs'], workflow(RELEASE)['jobs']
        for job_id in SHARED:
            with self.subTest(job=job_id):
                self.assertEqual(dry[job_id], shared(release[job_id], job_id))

    def test_only_the_tag_checks_and_the_release_jobs_are_left_out(self) -> None:
        """What :func:`shared` takes away is every tag check and every need of a job no dry run has, and no more."""
        release = workflow(RELEASE)['jobs']
        self.assertEqual({name for job_id in SHARED for name in needs(release[job_id])} - set(SHARED), RELEASE_ONLY)
        checks = {job_id: [step.get('name') for step in release[job_id]['steps'] if step.get('run') == TAG_CHECK]
                  for job_id in SHARED}
        self.assertEqual(checks, {'python-versions': [], 'version_check': [CHECK_STEP], 'conda-build': [CHECK_STEP],
                                  'conda-test': []})

    def test_no_job_or_step_has_an_if(self) -> None:
        """:func:`shared` copies an ``if:`` whole, so the same one in both passes the comparison.

        In the dry run, on every dispatch and pull request, one on a job could skip it and each job needing it, and
        one on a step could skip a step the release runs, while the run shows green. :data:`RETRY` skips
        nothing a green run needs.
        """
        for name in (RELEASE, NAME):
            jobs = workflow(name)['jobs']
            with self.subTest(workflow=name):
                found = [job_id for job_id in SHARED if 'if' in jobs[job_id] and (name, job_id) != (RELEASE, FILTERED)]
                found += [f'{job_id}: {step.get("name") or step.get("uses")}' for job_id in SHARED
                          for step in jobs[job_id].get('steps') or []
                          if 'if' in step and (step.get('name'), step['if']) != RETRY]
                self.assertEqual(found, [])

    def test_the_one_job_if_left_out_holds_on_the_dry_runs_events(self) -> None:
        """#620: Create Release's ``python-versions`` skips a ``workflow_run`` that releases nothing, and holds on
        each event the dry run runs on, so leaving it out drops nothing the dry run would skip."""
        condition = workflow(RELEASE)['jobs'][FILTERED]['if']
        self.assertIn('workflow_run', condition)
        self.assertEqual(set(workflow(NAME)['on']), set(DRY_EVENTS))
        for event in DRY_EVENTS:
            with self.subTest(event=event):
                self.assertTrue(_workflows.evaluate_condition(condition, {'github': {
                    'event_name': event, 'sha': 'f' * 40, 'event': {}}}))

    def test_only_the_tag_checks_outputs_are_left_out(self) -> None:
        """#620: ``version_check``'s ``DICTDUMPER_TAG_EXISTS`` comes from its tag check, which the dry run drops."""
        release = workflow(RELEASE)['jobs']['version_check']
        self.assertEqual(set(release['outputs']) - set(shared(release, 'version_check')['outputs']),
                         {'DICTDUMPER_TAG_EXISTS'})


class TestItPublishesNothing(unittest.TestCase):

    def setUp(self) -> None:
        workflow(NAME)  # skips the test, not each subtest, without .github/

    def test_no_job_or_step_publishes(self) -> None:
        spec = workflow(NAME)
        self.assertEqual(spec['permissions'], {})
        self.assertEqual(exposed(spec), [])

    def test_the_scan_finds_each_of_create_releases_publishers(self) -> None:
        found = exposed(workflow(RELEASE))
        for publisher in PUBLISHERS:
            with self.subTest(publisher=publisher):
                self.assertIn(publisher, found)

    def test_a_command_opening_a_later_line_of_a_run_is_caught(self) -> None:
        step = 'Build the conda package'
        for command in ('gh release upload v1 dictdumper.conda', 'git push origin v1', 'git tag v1'):
            with self.subTest(command=command):
                spec = workflow(NAME)
                target = next(found for found in spec['jobs']['conda-build']['steps'] if found.get('name') == step)
                target['run'] += '\n' + command
                self.assertEqual(exposed(spec), [f'conda-build: {step}'])

    def test_each_read_opening_a_later_line_is_caught(self) -> None:
        """Each form of :data:`tests._workflows.READ`, on the line after its expression's ``${{``."""
        step = 'Build the conda package'
        flagged = {'workflow': 'workflow', 'job': 'conda-build', 'step': f'conda-build: {step}'}
        for where, value, _ in _workflows.FORMS:
            with self.subTest(where=where, value=value):
                self.assertTrue(value.startswith('${{ '), value)
                spec = workflow(NAME)
                job = spec['jobs']['conda-build']
                target = {'workflow': spec, 'job': job,
                          'step': next(found for found in job['steps'] if found.get('name') == step)}[where]
                target.setdefault('env', {})['LEAKED'] = '${{\n' + value.removeprefix('${{ ')
                self.assertEqual(exposed(spec), [flagged[where]])

    def test_a_read_outside_a_step_or_not_by_name_is_caught(self) -> None:
        """Create Release reads each secret by name in a step, so these have no publisher there to find."""
        step = 'Build the conda package'
        for where, env, flagged in (
                ('workflow', {'TOKEN': '${{ secrets.ANACONDA_TOKEN }}'}, 'workflow'),
                ('job', {'TOKEN': '${{ secrets.ANACONDA_TOKEN }}'}, 'conda-build'),
                ('job', {'CONTEXT': '${{ github }}'}, 'conda-build'),
                ('step', {'TOKEN': "${{ secrets['ANACONDA_TOKEN'] }}"}, f'conda-build: {step}'),
                ('step', {'TOKEN': "${{ github['token'] }}"}, f'conda-build: {step}'),
                ('step', {'CONTEXT': '${{ toJSON(github) }}'}, f'conda-build: {step}'),
                ('step', {'CONTEXT': '${{ toJSON(secrets) }}'}, f'conda-build: {step}'),
        ):
            with self.subTest(where=where, env=env):
                spec = workflow(NAME)
                job = spec['jobs']['conda-build']
                target = {'workflow': spec, 'job': job,
                          'step': next(found for found in job['steps'] if found.get('name') == step)}[where]
                target.setdefault('env', {}).update(env)
                self.assertEqual(exposed(spec), [flagged])
        spec = workflow(NAME)
        spec['jobs']['conda-build']['secrets'] = 'inherit'
        self.assertEqual(exposed(spec), ['conda-build'])

    def test_a_read_in_a_bare_if_is_caught(self) -> None:
        """An ``if:`` without ``${{ }}`` is an expression too, so a bare ``github`` there reads the context whole."""
        step = 'Build the conda package'
        for where, key, value, flagged in (
                ('job', 'if', 'github || false', ['conda-build']),
                ('step', 'if', "github && github.event_name == 'workflow_dispatch'", [f'conda-build: {step}']),
                ('step', 'if', "github.event_name == 'workflow_dispatch'", []),
                ('step', 'name', 'github || false', []),
        ):
            with self.subTest(where=where, key=key, value=value):
                spec = workflow(NAME)
                job = spec['jobs']['conda-build']
                target = {'job': job, 'step': next(found for found in job['steps'] if found.get('name') == step)}[where]
                target[key] = value
                self.assertEqual(exposed(spec), flagged)
                self.assertEqual(_workflows.job_reads(spec, 'conda-build'), {'github'} if flagged else set())

    def test_github_in_a_string_or_in_another_name_is_no_read(self) -> None:
        """Negative controls for :data:`tests._workflows.READ` (#488): ``github`` in a string, as another context's key,
        or within a longer name refers to no context. Each value is excluded by a guard of the bare form: ``'github'``
        by its passing over a string, ``github.event_name`` by the ``.`` it may not precede, ``steps.github.outputs.x``
        by either ``.`` guard, ``inputs.github`` by the ``.`` it may not follow, ``inputs.my-github`` and
        ``inputs.my_github`` by the hyphen and the word character it may not follow, and ``github-x`` by the hyphen and
        ``githubx`` and ``github_x`` by the word character it may not precede; ``github`` after ``}}`` by the end of the
        expression, past which the bare form does not look, and ``github .sha`` and ``github ['sha']`` by the ``.`` and
        the ``[`` it may not precede across spaces."""
        step = 'Build the conda package'
        for value in ("${{ github.event_name == 'github' }}", '${{ steps.github.outputs.x }}', '${{ inputs.github }}',
                      '${{ inputs.my-github }}', '${{ inputs.my_github }}', '${{ github-x }}', '${{ githubx }}',
                      '${{ github_x }}', '${{ inputs.x }} github', '${{ github .sha }}', "${{ github ['sha'] }}"):
            with self.subTest(value=value):
                spec = workflow(NAME)
                job = spec['jobs']['conda-build']
                target = next(found for found in job['steps'] if found.get('name') == step)
                target.setdefault('env', {})['NOT_A_READ'] = value
                self.assertEqual(exposed(spec), [])
                self.assertEqual(_workflows.job_reads(spec, 'conda-build'), set())

    def test_its_one_upload_is_the_artifact_conda_test_installs(self) -> None:
        spec = workflow(NAME)
        uploads = [(job_id, step) for job_id, job in spec['jobs'].items() for step in job['steps']
                   if re.search('upload', repr(step), re.IGNORECASE)]
        self.assertEqual([(job_id, step['name']) for job_id, step in uploads],
                         [('conda-build', 'Upload the conda package')])
        self.assertTrue(_workflows.pinned(uploads[0][1]['uses'], 'actions/upload-artifact'))


class TestWhenItRuns(unittest.TestCase):

    def test_a_dispatch_or_a_pull_request_into_any_branch(self) -> None:
        """No input, as a dispatch only builds, and no branch filter, so a stacked pull request runs it too."""
        on = workflow(NAME)['on']
        self.assertEqual(set(on), {'pull_request', 'workflow_dispatch'})
        self.assertIsNone(on['workflow_dispatch'])
        self.assertEqual(list(on['pull_request']), ['paths'])

    def test_the_filter_names_every_file_the_jobs_read(self) -> None:
        spec = workflow(NAME)
        self.assertEqual(unfiltered(spec, spec['on']['pull_request']['paths']), [])

    def test_the_scan_finds_the_files_the_jobs_read(self) -> None:
        self.assertLessEqual({'.github/python-versions.toml', 'LICENSE', RECIPE, 'dictdumper/__init__.py',
                              'util/_actions.py', 'util/bump_version.py', 'util/python_versions.py',
                              'util/release_conda.py'},
                             read(workflow(NAME)))

    def test_a_file_left_out_of_the_filter_is_caught(self) -> None:
        spec = workflow(NAME)
        entries = spec['on']['pull_request']['paths']
        for entry, missing in (('util/_actions.py', ['util/_actions.py']), ('conda/**', [RECIPE]),
                               ('LICENSE', ['LICENSE']), ('pyproject.toml', ['pyproject.toml']),
                               ('dictdumper/__init__.py', ['dictdumper/__init__.py'])):
            with self.subTest(dropped=entry):
                self.assertEqual(unfiltered(spec, [kept for kept in entries if kept != entry]), missing)

    def test_each_entry_names_what_exists_and_passes_over_the_rest(self) -> None:
        entries = workflow(NAME)['on']['pull_request']['paths']
        self.assertEqual(entries, sorted(entries))
        for entry in entries:
            with self.subTest(entry=entry):
                self.assertRegex(entry, f'^{ENTRY.pattern}$')
                target = ROOT / entry.removesuffix('/**')
                self.assertTrue(target.is_dir() if entry.endswith('/**') else target.is_file(), entry)
        for path in PASSED_OVER:
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).is_file(), path)
                self.assertFalse(matched(path, entries))

    def test_a_pull_requests_runs_supersede_each_other_and_a_dispatchs_never(self) -> None:
        """GitHub drops a pending run when a newer one joins its group, so a dispatch keys on its run."""
        self.assertEqual(workflow(NAME)['concurrency'], {
            'group': "conda-dry-run-${{ github.event_name == 'pull_request' && github.ref || github.run_id }}",
            'cancel-in-progress': "${{ github.event_name == 'pull_request' }}",
        })


if __name__ == '__main__':
    unittest.main()
