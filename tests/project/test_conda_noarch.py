"""#384: one ``noarch: python`` conda package, installed on every platform before it is published.

* :class:`NoarchRecipeTests`: :file:`conda/dictdumper/meta.yaml` builds ``noarch:
  python`` on the host Python ``DICTDUMPER_PYTHON_VERSION`` names, which
  ``conda-build`` sets to ``latest``.
* :class:`NoarchJobsTests`: in :file:`.github/workflows/create-release.yml`,
  ``conda-build`` runs once, on the runner :file:`util/release_conda.py`'s
  ``PLATFORMS`` maps to ``noarch``, and hands its package on as the artifact,
  named by attempt (#443), that ``conda-test`` installs and ``conda`` publishes,
  each the latest attempt's; every install leg holds the
  upload back, installs conda-forge's Python, and on Intel macOS Miniforge.

The source distribution ships neither :file:`conda/` nor :file:`.github/`, so
each skips there.

"""

from __future__ import annotations

import pathlib
import re
import unittest
from typing import TYPE_CHECKING

from tests import _workflows
from tests.project.test_conda_run_constrained import requirements
from tests.project.test_release_scripts import release_conda

if TYPE_CHECKING:
    from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[2]
RECIPE = ROOT / 'conda' / 'dictdumper' / 'meta.yaml'
WORKFLOW = 'create-release.yml'
#: The artifact ``conda-build`` uploads, by attempt, and ``conda-test`` and ``conda`` download.
ARTIFACT = 'conda-package'
PICK = "Pick the latest attempt's package"


def recipe() -> str:
    if not RECIPE.is_file():
        raise unittest.SkipTest(f'{RECIPE.relative_to(ROOT).as_posix()} is not shipped in the source distribution')
    return RECIPE.read_text(encoding='utf-8')


def jobs() -> dict[str, Any]:
    if not _workflows.WORKFLOWS.is_dir():
        raise unittest.SkipTest('.github/ is not shipped in the source distribution')
    return _workflows.load(WORKFLOW)['jobs']


def step(job: dict[str, Any], name: str) -> dict[str, Any]:
    return next(entry for entry in job['steps'] if entry.get('name') == name)


def uses(job: dict[str, Any], action: str) -> list[dict[str, Any]]:
    return [entry for entry in job.get('steps', []) if str(entry.get('uses', '')).startswith(action + '@')]


class NoarchRecipeTests(unittest.TestCase):
    """:file:`conda/dictdumper/meta.yaml`."""

    def test_the_recipe_is_noarch_python(self) -> None:
        self.assertRegex(recipe(), r'(?m)^build:\n(?:  .*\n)*?  noarch: python$')

    def test_the_host_python_is_the_one_conda_build_names(self) -> None:
        """A noarch build otherwise resolves any Python, so its host is ``latest``."""
        self.assertIn("{% set python = environ['DICTDUMPER_PYTHON_VERSION'] %}\n", recipe())
        self.assertEqual([entry for entry in requirements('host') if entry.split()[0] == 'python'],
                         ['python {{ python }}.*'])
        env = step(jobs()['conda-build'], 'Build the conda package')['env']
        self.assertEqual(env['DICTDUMPER_PYTHON_VERSION'], '${{ needs.python-versions.outputs.latest }}')


class NoarchJobsTests(unittest.TestCase):
    """``conda-build``, ``conda-test`` and ``conda`` in :file:`.github/workflows/create-release.yml`."""

    def test_one_job_builds_the_package_every_platform_installs(self) -> None:
        spec = jobs()
        self.assertNotIn('strategy', spec['conda-build'])
        self.assertEqual(release_conda.PLATFORMS, {spec['conda-build']['runs-on']: 'noarch'})
        found = set()
        for job_id in ('conda-build', 'conda'):
            for entry in spec[job_id]['steps']:
                command = re.fullmatch(r'python3? util/release_conda\.py (leg|build)', str(entry.get('run', '')))
                if command:
                    found.add((job_id, command[1]))
                    with self.subTest(job=job_id, step=entry['name']):
                        self.assertEqual(entry['env']['DICTDUMPER_CONDA_OS'], spec[job_id]['runs-on'])
        self.assertEqual(found, {('conda-build', 'build'), ('conda', 'leg')})

    def test_the_package_is_handed_on_as_one_artifact(self) -> None:
        spec = jobs()
        (upload,) = uses(spec['conda-build'], 'actions/upload-artifact')
        self.assertEqual(upload['with'], {'name': ARTIFACT + '-${{ github.run_attempt }}',
                                          'path': '${{ steps.conda_build.outputs.packages }}',
                                          'if-no-files-found': 'error'})
        # The package's readers, not pypi-ktlo's download of the wheel (#639).
        downloads = {job_id: found for job_id, job in spec.items()
                     if (found := [entry['with'] for entry in uses(job, 'actions/download-artifact')
                                   if str(entry['with'].get('pattern', '')).startswith(ARTIFACT)])}
        self.assertEqual(downloads, {
            'conda-test': [{'pattern': ARTIFACT + '-*', 'path': 'conda-download'}],
            'conda': [{'pattern': ARTIFACT + '-*', 'path': '${{ runner.temp }}/conda-package'}],
        })
        # conda-test copies the latest attempt's package into a local channel, indexes it, and installs from it.
        names = [entry.get('name') for entry in spec['conda-test']['steps']]
        self.assertEqual(names[names.index('Download the conda package') + 1], PICK)
        self.assertIn('cp "$dir"/* "$RUNNER_TEMP/conda-channel/noarch/"', step(spec['conda-test'], PICK)['run'])
        for name in ('Index the local channel', 'Install the conda package'):
            with self.subTest(step=name):
                self.assertIn('"$RUNNER_TEMP/conda-channel"', step(spec['conda-test'], name)['run'])
        names = [entry.get('name') for entry in spec['conda']['steps']]
        self.assertEqual(names[names.index('Download the conda package') + 1:][:2], [PICK, 'Find the conda package'])
        self.assertEqual(step(spec['conda'], PICK)['id'], 'package_dir')
        found = step(spec['conda'], 'Find the conda package')
        self.assertEqual(found['env'], {'DICTDUMPER_PACKAGE_DIR': '${{ steps.package_dir.outputs.dir }}'})
        for name in ('Upload conda packages to Anaconda', 'Upload package to GitHub Release'):
            with self.subTest(step=name):
                self.assertIn('${{ steps.conda_package.outputs.packages }}', str(step(spec['conda'], name)))

    def test_every_install_leg_holds_the_upload_back(self) -> None:
        """``conda`` needs ``conda-test``, whose legs all run, and none of which may fail and pass."""
        spec = jobs()
        test = spec['conda-test']
        self.assertIn('conda-test', spec['conda']['needs'])
        self.assertIs(test['strategy']['fail-fast'], False)
        self.assertNotIn('continue-on-error', test)
        self.assertEqual([entry['name'] for entry in test['steps'] if 'continue-on-error' in entry], [])

    def test_each_leg_tests_conda_forges_python_and_the_installed_package(self) -> None:
        """No setup-python, so util/update_python_versions.py waits on no build of one for these runners, and no
        checkout, whose tree would shadow the installed package in ``Test the conda package``."""
        test = jobs()['conda-test']
        self.assertEqual(uses(test, 'actions/setup-python') + uses(test, 'actions/checkout'), [])
        install = step(test, 'Install the conda package')
        self.assertEqual(install['env'], {'DICTDUMPER_PYTHON_VERSION': '${{ matrix.python-version }}'})
        self.assertIn('"python=$DICTDUMPER_PYTHON_VERSION" dictdumper\n', install['run'])

    def test_the_intel_macos_leg_installs_miniforge(self) -> None:
        """PyPCAPKit#2044: the Intel runner's Miniconda is too old for conda-forge's conda-content-trust."""
        test = jobs()['conda-test']
        self.assertIn('macos-26-intel', test['strategy']['matrix']['os'])
        (setup,) = uses(test, 'conda-incubator/setup-miniconda')
        self.assertEqual(setup['with']['miniforge-version'], "${{ matrix.os == 'macos-26-intel' && 'latest' || '' }}")


if __name__ == '__main__':
    unittest.main()
