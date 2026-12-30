"""#230: :file:`util/wheel_rename.py` retags a wheel's ``WHEEL`` and ``RECORD`` with its name.

Each case writes a stub ``dictdumper`` wheel as setuptools builds one,
``py3-none-any``, and runs the script on it as Create Release's "Build Package"
step does, under a stand-in ``sys.implementation.name`` and ``sys.version_info``,
so one interpreter gives both tag kinds. A fixed ``SOURCE_DATE_EPOCH`` leaves the
tag the only thing two runs may differ by.

* :class:`TestTheTag` needs ``wheel``, from the ``test`` extra, which the script
  runs as ``python -m wheel tags``, and skips without it.
* :class:`TestLeftAlone`: a name or an interpreter the script does not know warns
  or raises, and keeps its file.
* :class:`TestTheStep` reads :file:`.github/`, which the source distribution does
  not ship, so it skips there.

"""

from __future__ import annotations

import base64
import csv
import email.parser
import hashlib
import importlib.util
import io
import os
import pathlib
import shutil
import subprocess  # nosec: B404
import sys
import tempfile
import unittest
import zipfile
from typing import TYPE_CHECKING

from tests import _workflows

if TYPE_CHECKING:
    from typing import ClassVar

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'util' / 'wheel_rename.py'

#: The stub's version, its wheel's name, and its ``.dist-info/WHEEL`` and ``RECORD``.
VERSION = '1.0.0'
NAME = f'dictdumper-{VERSION}-py3-none-any.whl'
WHEEL = f'dictdumper-{VERSION}.dist-info/WHEEL'
RECORD = f'dictdumper-{VERSION}.dist-info/RECORD'
#: ``wheel``, from the ``test`` extra, which the script runs as ``python -m wheel tags``.
HAS_WHEEL = importlib.util.find_spec('wheel') is not None

#: Runs the script ``argv[4]`` on the files after it, as ``argv[1]`` at ``argv[2]``.``argv[3]``.
#: What runpy and the script import is imported before the stand-ins replace the real values.
DRIVER = '''\
import os, runpy, subprocess, sys, types, warnings
name, major, minor, script, *files = sys.argv[1:]
real = {key: getattr(sys.implementation, key) for key in dir(sys.implementation) if not key.startswith('__')}
sys.implementation = types.SimpleNamespace(**dict(real, name=name))
sys.version_info = (int(major), int(minor), 0, 'final', 0)
sys.argv = [script, *files]
runpy.run_path(script, run_name='__main__')
'''


def hashed(data: bytes) -> tuple[str, str]:
    """``data``'s ``RECORD`` hash and size: urlsafe base64 sha256, unpadded."""
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode('ascii')
    return f'sha256={digest}', str(len(data))


def build(path: pathlib.Path) -> pathlib.Path:
    """The stub wheel at ``path``, its members and ``RECORD`` as setuptools writes them."""
    files = {'dictdumper/__init__.py': f"__version__ = '{VERSION}'\n".encode(),
             f'dictdumper-{VERSION}.dist-info/METADATA':
                 f'Metadata-Version: 2.4\nName: dictdumper\nVersion: {VERSION}\n'.encode(),
             WHEEL: b'Wheel-Version: 1.0\nGenerator: setuptools (80.9.0)\nRoot-Is-Purelib: true\n'
                    b'Tag: py3-none-any\n\n'}
    rows = ''.join(f'{name},{",".join(hashed(data))}\n' for name, data in files.items())
    files[RECORD] = f'{rows}{RECORD},,\n'.encode()
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(zipfile.ZipInfo(name, (2026, 12, 11, 17, 44, 54)), data)
    return path


def members(path: pathlib.Path) -> dict[str, bytes]:
    """Every file in the wheel at ``path``, by name."""
    with zipfile.ZipFile(path) as archive:
        return {info.filename: archive.read(info) for info in archive.infolist() if not info.is_dir()}


def record(files: dict[str, bytes]) -> dict[str, tuple[str, str]]:
    """The wheel's ``RECORD`` rows, as ``(hash, size)`` by name."""
    rows = csv.reader(io.StringIO(files[RECORD].decode('utf-8')))
    return {path: (digest, size) for path, digest, size in rows}


def tags(files: dict[str, bytes]) -> list[str]:
    """The ``Tag`` lines of the wheel's ``WHEEL``."""
    return email.parser.BytesParser().parsebytes(files[WHEEL]).get_all('Tag', [])


class Scratch(unittest.TestCase):
    """A scratch directory, and the script run in it as an interpreter."""

    temp: ClassVar[str] = None

    @classmethod
    def setUpClass(cls) -> None:
        # Its cleanup runs even when a subclass's setUpClass raises after this, as tearDownClass would not.
        cls.temp = cls.enterClassContext(tempfile.TemporaryDirectory(prefix='dictdumper-230-'))

    def dist(self) -> pathlib.Path:
        """A fresh ``dist`` directory."""
        path = pathlib.Path(tempfile.mkdtemp(dir=self.temp)) / 'dist'
        path.mkdir()
        return path

    def run_script(self, name: str, major: int, minor: int,
                   *files: pathlib.Path) -> subprocess.CompletedProcess[str]:
        """``python util/wheel_rename.py files`` as implementation ``name`` at ``major.minor``."""
        argv = [sys.executable, '-B', '-c', DRIVER, name, str(major), str(minor), str(SCRIPT), *map(str, files)]
        return subprocess.run(argv, capture_output=True, text=True, check=False, timeout=120,  # nosec
                              env=dict(os.environ, SOURCE_DATE_EPOCH='1700000000'))


@unittest.skipUnless(HAS_WHEEL, 'wheel, from the test extra, is not installed')
class TestTheTag(Scratch):
    """The script's wheel carries its filename's tag inside, and verifies."""

    built: ClassVar[pathlib.Path] = None

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.built = build(pathlib.Path(cls.temp) / NAME)

    def retag(self, name: str, major: int, minor: int) -> pathlib.Path:
        """The built wheel's copy after the script runs as implementation ``name`` at ``major.minor``."""
        dist = self.dist()
        shutil.copy2(self.built, dist)
        result = self.run_script(name, major, minor, dist / NAME)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        wheels = sorted(dist.iterdir())
        self.assertEqual(len(wheels), 1, wheels)
        return wheels[0]

    def test_the_name_and_the_wheel_tag_agree(self) -> None:
        built = email.parser.BytesParser().parsebytes(members(self.built)[WHEEL])
        for name, major, minor, tag in (('cpython', 3, 14, 'cp314'), ('pypy', 3, 12, 'pp312')):
            with self.subTest(tag=tag):
                wheel = self.retag(name, major, minor)
                self.assertEqual(wheel.name, f'dictdumper-{VERSION}-{tag}-none-any.whl')
                files = members(wheel)
                self.assertEqual(tags(files), [f'{tag}-none-any'])
                retagged = email.parser.BytesParser().parsebytes(files[WHEEL])
                self.assertEqual({key: value for key, value in retagged.items() if key != 'Tag'},
                                 {key: value for key, value in built.items() if key != 'Tag'})

    def test_record_hashes_the_rewritten_wheel_file(self) -> None:
        built = members(self.built)
        files = members(self.retag('cpython', 3, 14))
        rows = record(files)
        self.assertEqual(rows[WHEEL], hashed(files[WHEEL]))
        self.assertNotEqual(rows[WHEEL], record(built)[WHEEL])
        # Installers fail on any file not in RECORD or hashed wrong ("The .dist-info directory").
        self.assertEqual(rows.pop(RECORD), ('', ''))
        self.assertEqual(rows, {path: hashed(data) for path, data in files.items() if path != RECORD})

    def test_two_tags_give_different_bytes(self) -> None:
        first, second = self.retag('cpython', 3, 14), self.retag('cpython', 3, 15)
        # Digests rather than the archives, for a readable failure.
        self.assertNotEqual(hashlib.sha256(first.read_bytes()).hexdigest(),
                            hashlib.sha256(second.read_bytes()).hexdigest())
        one, other = members(first), members(second)
        self.assertEqual(sorted(one), sorted(other))
        self.assertEqual([path for path in one if one[path] != other[path]], [WHEEL, RECORD])

    def test_a_wheel_it_cannot_retag_fails_the_step(self) -> None:
        path = self.dist() / NAME
        path.write_bytes(b'not a zip archive')
        result = self.run_script('cpython', 3, 15, path)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('CalledProcessError', result.stderr)

    def test_a_file_it_skips_does_not_stop_the_wheels_after_it(self) -> None:
        for name in ('dictdumper.whl', f'other-{VERSION}-py3-none-any.whl', f'dictdumper-{VERSION}.tar.gz'):
            with self.subTest(name=name):
                dist = self.dist()
                result = self.run_script('cpython', 3, 15, build(dist / name), build(dist / NAME))
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(sorted(path.name for path in dist.iterdir()),
                                 sorted([name, f'dictdumper-{VERSION}-cp315-none-any.whl']))


class TestLeftAlone(Scratch):
    """What the script leaves as it found it, before it would run ``wheel tags``."""

    def test_an_unknown_name_warns_and_keeps_its_file(self) -> None:
        for name, warning in ((f'dictdumper-{VERSION}-1-py3-none-any.whl',
                               f'Unknown filename: dictdumper-{VERSION}-1-py3-none-any.whl'),
                              ('dictdumper.whl', 'Unknown filename: dictdumper.whl'),
                              (f'other-{VERSION}-py3-none-any.whl', 'Unknown distribution: other')):
            with self.subTest(name=name):
                path = build(self.dist() / name)
                data = path.read_bytes()
                result = self.run_script('cpython', 3, 15, path)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(f'UserWarning: {warning}', result.stderr)
                self.assertEqual(list(path.parent.iterdir()), [path])
                self.assertEqual(path.read_bytes(), data)

    def test_any_file_but_a_wheel_is_skipped(self) -> None:
        sdist = self.dist() / f'dictdumper-{VERSION}.tar.gz'
        sdist.write_bytes(b'sdist')
        result = self.run_script('cpython', 3, 15, sdist)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((result.stdout, result.stderr), ('', ''))
        self.assertEqual(list(sdist.parent.iterdir()), [sdist])

    def test_an_unknown_implementation_raises(self) -> None:
        path = build(self.dist() / NAME)
        data = path.read_bytes()
        result = self.run_script('ironpython', 3, 4, path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('ValueError: Unknown Python implementation: ironpython', result.stderr)
        self.assertEqual(list(path.parent.iterdir()), [path])
        self.assertEqual(path.read_bytes(), data)


class TestTheStep(unittest.TestCase):
    """The ``pypi`` job of :file:`.github/workflows/create-release.yml` installs ``wheel`` and retags its wheels."""

    def test_the_job_installs_wheel_and_retags_the_build(self) -> None:
        if not _workflows.WORKFLOWS.is_dir():
            raise unittest.SkipTest('.github/ is not shipped in the source distribution')
        steps = {step.get('name'): step for step in _workflows.load('create-release.yml')['jobs']['pypi']['steps']}
        self.assertIn('wheel', steps['Install and Setup']['run'].split())
        self.assertEqual(steps['Build Package']['run'].split('\n'),
                         ['python -m build', 'python util/wheel_rename.py dist/*.whl', ''])

    def test_the_latest_leg_alone_keeps_the_source_distribution(self) -> None:
        if not _workflows.WORKFLOWS.is_dir():
            raise unittest.SkipTest('.github/ is not shipped in the source distribution')
        (step,) = [step for step in _workflows.steps('create-release.yml', 'pypi')
                   if step.get('run') == 'rm dist/*.tar.gz']
        self.assertEqual(step['if'], '${{ matrix.python-version != needs.python-versions.outputs.latest }}')


if __name__ == '__main__':
    unittest.main()
