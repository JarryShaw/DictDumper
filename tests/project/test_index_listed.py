"""#230: :file:`util/index_listed.py` fails the ``pypi`` job where the index does not list a file it uploaded.

* :class:`TestTheCheck` runs :func:`main` over a stand-in index, its
  :func:`fetch` replaced and its waits skipped: a file listed, one listed only
  after the index's lag, one never listed, an index that cannot be read, a
  re-run, whose file the index holds with other bytes, and an index that
  stalls past the check's deadline (#411), which a stalled read's thread
  outlives without holding the exit. The deadline holds the waits and two
  stalled reads (#415). ``ANNOTATION_LEVEL`` sets the annotations' level, and
  any level but ``error`` and ``warning`` stops before a read (#425).
* :class:`TestFetch` reads the page through :mod:`urllib` at its timeout, and a
  failure, a reply cut short or a garbled status line among them (#415).
* :class:`TestTheSteps` holds the ``pypi`` job of
  :file:`.github/workflows/create-release.yml` to a check of each index after
  the GitHub upload (#406), each capped a minute past the deadline, inside the
  job's cap (#411), with the TestPyPI upload and the wheel's upload for the KTLO
  legs capped too, and the TestPyPI check warning (#425). It reads
  :file:`.github/`, which the source distribution does not ship, so it skips
  there.

:file:`util/index_listed.py` runs on ``latest`` alone, so the module skips on an
older Python (#586).

"""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import importlib.util
import io
import json
import os
import pathlib
import socket
import subprocess  # nosec: B404
import sys
import tempfile
import threading
import time
import unittest
from typing import TYPE_CHECKING
from unittest import mock

from tests import _workflows
from tests._util_floors import skip_unless_util_latest

if TYPE_CHECKING:
    from types import ModuleType
    from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[2]
UTIL = ROOT / 'util'
URL = 'https://pypi.org/simple/dictdumper/'
WHEEL = 'dictdumper-1.0.0a1-py3-none-any.whl'
SDIST = 'dictdumper-1.0.0a1.tar.gz'
CHECKS = ('Check PyPI lists the files', 'Check TestPyPI lists the files')
#: The last step of the ``pypi`` job, non-blocking and capped, whose wheel ``pypi-ktlo`` installs (#639).
ARTIFACT = 'Upload the wheel for the KTLO legs'
#: Each check's annotation level: the TestPyPI one is non-blocking, so it warns (#425).
LEVELS = {CHECKS[0]: 'error', CHECKS[1]: 'warning'}
#: The fewest minutes the ``pypi`` job may keep beside the capped steps', for the other steps, which take under
#: one.
REST = 5
#: The slowest TestPyPI upload of the 1.0.0a1 and 0.8.5 runs, in seconds (job 152795490666), whose cap is near
#: 10 times it (#425).
SLOWEST_UPLOAD = 6
#: Seconds :func:`fetch` gives a read, which the deadline makes room for twice (#411).
TIMEOUT = 60
#: :func:`main` of the :file:`util/index_listed.py` under ``argv[1]``, its ``DEADLINE`` one second.
CHILD = ('import importlib.util, sys; sys.path.insert(0, sys.argv[1]); '
         "spec = importlib.util.spec_from_file_location('index_listed', sys.argv[1] + '/index_listed.py'); "
         'module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module); '
         'module.DEADLINE = 1; sys.exit(module.main([]))')
#: The environment a check reads besides its index and its files, as the PyPI check's step sets it.
LEVEL = {'ANNOTATION_LEVEL': 'error'}


def load(name: str) -> ModuleType:
    """:file:`util/<name>.py`, which is a script and not a package, with :file:`util/` on :data:`sys.path`."""
    spec = importlib.util.spec_from_file_location(name, UTIL / f'{name}.py')
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(UTIL))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(UTIL))
    return module


skip_unless_util_latest('util/index_listed.py')
index_listed = load('index_listed')


def page(*names: str) -> dict[str, Any]:
    """The project's page as the simple API's JSON form gives it, listing ``names``."""
    return {'meta': {'api-version': '1.4'}, 'name': 'dictdumper',
            'files': [{'filename': name, 'hashes': {'sha256': '0f3a3b4cb34e034e'}} for name in names]}


class TestTheCheck(unittest.TestCase):
    """:func:`main` as the step runs it, over the replies ``fetch`` is given."""

    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory(prefix='dictdumper-230-')
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(scratch.name)
        (self.root / 'dist').mkdir()
        for name in (WHEEL, SDIST):
            (self.root / 'dist' / name).write_bytes(name.encode())
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)

    def check(self, *replies: tuple[int, Any], files: str = 'dist/*', level: str = 'error',
              index: str = 'https://pypi.org/simple/') -> tuple[int, str, list[str], int]:
        """The exit status, the output, the URLs read and the waits, with ``fetch`` answering ``replies``."""
        printed = io.StringIO()
        env = {'DICTDUMPER_INDEX_URL': index, 'DICTDUMPER_FILES': files, 'ANNOTATION_LEVEL': level}
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(printed):
            with mock.patch.object(index_listed, 'fetch', side_effect=replies) as fetch:
                with mock.patch.object(index_listed.time, 'sleep') as sleep:
                    status = index_listed.main([])
        for call in sleep.call_args_list:
            self.assertEqual(call, mock.call(index_listed.DELAY))
        return status, printed.getvalue(), [call.args[0] for call in fetch.call_args_list], sleep.call_count

    def test_files_listed_pass_at_the_first_read(self) -> None:
        status, printed, urls, waits = self.check((200, page(SDIST, WHEEL)))
        self.assertEqual((status, urls, waits), (0, [URL], 0))
        self.assertEqual(printed.splitlines(), [f'{WHEEL} is on pypi.org', f'{SDIST} is on pypi.org'])

    def test_a_file_never_listed_fails_after_every_read(self) -> None:
        # #230: an upload PyPI refused passes skip-existing, and the page never lists the file.
        listing = (200, page('dictdumper-1.0.0a1-cp315-none-any.whl', SDIST))
        status, printed, urls, waits = self.check(*[listing] * index_listed.ATTEMPTS)
        self.assertEqual((status, urls, waits), (1, [URL] * index_listed.ATTEMPTS, index_listed.ATTEMPTS - 1))
        self.assertIn(f'::error title={WHEEL} is not on pypi.org::{URL} does not list it after '
                      f'{index_listed.ATTEMPTS} reads', printed)
        self.assertIn(f'{SDIST} is on pypi.org', printed)
        self.assertEqual(printed.count('::error'), 1)

    def test_the_testpypi_check_warns_instead(self) -> None:
        # #425: the TestPyPI check is non-blocking, so its annotations must not show red on a green run.
        listing = (200, page(SDIST))
        status, printed, _, _ = self.check(*[listing] * index_listed.ATTEMPTS, level='warning',
                                           index='https://test.pypi.org/simple/')
        self.assertEqual(status, 1)
        self.assertIn(f'::warning title={WHEEL} is not on test.pypi.org::', printed)
        self.assertNotIn('::error', printed)
        for files, message in (('nowhere/*', "'nowhere/*' matches no file"), ('', 'DICTDUMPER_FILES names no file')):
            with self.subTest(files=files):
                status, printed, _, _ = self.check(files=files, level='warning')
                self.assertEqual(status, 1)
                self.assertIn(f'::warning title=Nothing to check::{message}', printed)
                self.assertNotIn('::error', printed)

    def test_an_unknown_level_stops_before_any_read(self) -> None:
        for level in ('notice', 'Error', ''):
            with self.subTest(level=level):
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr):
                    status, printed, urls, _ = self.check(level=level)
                self.assertEqual((status, printed, urls), (2, '', []))
                self.assertEqual(stderr.getvalue(), f'ANNOTATION_LEVEL is {level!r}, not one of error, warning.\n')

    def test_a_lagging_index_passes_once_it_lists_the_files(self) -> None:
        # A reply other than a 200 lists nothing, though its page parses.
        replies = ((200, page()), (503, None), (203, page(WHEEL, SDIST)), (200, page(WHEEL)), (200, page(WHEEL, SDIST)))
        status, printed, urls, waits = self.check(*replies)
        self.assertEqual((status, urls, waits), (0, [URL] * 5, 4))
        self.assertIn(f'{URL}: HTTP 503, 2 of 2 files not listed (read 2 of {index_listed.ATTEMPTS})', printed)
        self.assertIn(f'{URL}: HTTP 203, 2 of 2 files not listed (read 3 of {index_listed.ATTEMPTS})', printed)
        self.assertIn(f'{URL}: HTTP 200, 1 of 2 files not listed (read 4 of {index_listed.ATTEMPTS})', printed)
        self.assertNotIn('::error', printed)

    def test_an_unreadable_index_leaves_the_files_unchecked(self) -> None:
        status, printed, urls, _ = self.check(*[(0, None)] * index_listed.ATTEMPTS, files='dist/*.whl',
                                              index='https://test.pypi.org/simple')
        self.assertEqual((status, urls), (1, ['https://test.pypi.org/simple/dictdumper/'] * index_listed.ATTEMPTS))
        self.assertIn(f'::error title={WHEEL} unchecked on test.pypi.org::https://test.pypi.org/simple/dictdumper/ '
                      f'answered HTTP nothing to the last of {index_listed.ATTEMPTS} reads', printed)
        self.assertIn('https://test.pypi.org/simple/dictdumper/: HTTP unread, 1 of 1 files not listed '
                      f'(read 1 of {index_listed.ATTEMPTS})', printed)
        # A status read, if not a 200, is the one named.
        status, printed, _, _ = self.check(*[(503, None)] * index_listed.ATTEMPTS, files='dist/*.whl')
        self.assertEqual(status, 1)
        self.assertIn(f'::error title={WHEEL} unchecked on pypi.org::{URL} answered HTTP 503 to the last of '
                      f'{index_listed.ATTEMPTS} reads', printed)

    def test_a_re_run_passes_on_the_files_already_there(self) -> None:
        # The rebuild's bytes are not the earlier upload's, which skip-existing kept.
        listing = page(WHEEL, SDIST)
        rebuilt = hashlib.sha256((self.root / 'dist' / WHEEL).read_bytes()).hexdigest()
        self.assertNotEqual(rebuilt, listing['files'][0]['hashes']['sha256'])
        self.assertEqual(self.check((200, listing))[0], 0)

    def test_a_read_past_the_deadline_ends_the_check(self) -> None:
        # #411: a read's timeout holds per address, so a stalled index held each of the reads that long.
        clock = [0.0]

        def stalled(url: str) -> tuple[int, Any]:  # pylint: disable=unused-argument
            clock[0] += 3600
            return 0, None

        def wait(seconds: float) -> None:
            clock[0] += seconds

        printed = io.StringIO()
        env = {'DICTDUMPER_INDEX_URL': 'https://pypi.org/simple/', 'DICTDUMPER_FILES': 'dist/*.whl', **LEVEL}
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(printed):
            with mock.patch.object(index_listed, 'fetch', side_effect=stalled) as fetch:
                with mock.patch.object(index_listed.time, 'monotonic', side_effect=lambda: clock[0]):
                    with mock.patch.object(index_listed.time, 'sleep', side_effect=wait) as sleep:
                        status = index_listed.main([])
        self.assertEqual((status, [call.args[0] for call in fetch.call_args_list], sleep.call_count), (1, [URL], 0))
        self.assertIn(f"::error title={WHEEL} unchecked on pypi.org::{URL}: the check's {index_listed.DEADLINE} s "
                      f'ran out after 1 of {index_listed.ATTEMPTS} reads, so whether the index will list the file is '
                      'unknown.',
                      printed.getvalue())

    def test_the_reads_and_the_waits_stop_at_the_deadline(self) -> None:
        # Each read takes the index's lag; the deadline falls inside the second wait, which is cut short.
        deadline, delay = index_listed.DEADLINE, index_listed.DELAY
        cost = (deadline - 1.5 * delay) / 2
        clock = [0.0]

        def lagging(url: str) -> tuple[int, Any]:  # pylint: disable=unused-argument
            clock[0] += cost
            return 200, page()

        def wait(seconds: float) -> None:
            clock[0] += seconds

        printed = io.StringIO()
        env = {'DICTDUMPER_INDEX_URL': 'https://pypi.org/simple/', 'DICTDUMPER_FILES': 'dist/*.whl', **LEVEL}
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(printed):
            with mock.patch.object(index_listed, 'fetch', side_effect=lagging):
                with mock.patch.object(index_listed, 'read', wraps=index_listed.read) as read:
                    with mock.patch.object(index_listed.time, 'monotonic', side_effect=lambda: clock[0]):
                        with mock.patch.object(index_listed.time, 'sleep', side_effect=wait) as sleep:
                            status = index_listed.main([])
        self.assertEqual([call.args[1] for call in read.call_args_list], [deadline, deadline - cost - delay])
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [delay, deadline - 2 * cost - delay])
        self.assertEqual((status, clock[0]), (1, deadline))
        self.assertIn(f"::error title={WHEEL} unchecked on pypi.org::{URL}: the check's {deadline} s ran out after "
                      f'2 of {index_listed.ATTEMPTS} reads, so whether the index will list the file is unknown.',
                      printed.getvalue())

    def test_the_deadline_holds_the_waits_and_two_stalled_reads(self) -> None:
        # The waits, and two reads that each lose their timeout to an address that drops packets (#411, #415).
        self.assertGreaterEqual(index_listed.DEADLINE, (index_listed.ATTEMPTS - 1) * index_listed.DELAY + 2 * TIMEOUT)

    def test_a_stalled_read_does_not_hold_the_exit(self) -> None:
        # The read's thread is a daemon: any other would keep the script alive for the read's 60 s timeout.
        server = socket.create_server(('127.0.0.1', 0))  # listens, and never answers
        self.addCleanup(server.close)
        root = f'http://127.0.0.1:{server.getsockname()[1]}/simple/'
        env = dict(os.environ, DICTDUMPER_INDEX_URL=root, DICTDUMPER_FILES='dist/*.whl', **LEVEL)
        start = time.monotonic()
        result = subprocess.run([sys.executable, '-B', '-c', CHILD, str(UTIL)], cwd=self.root, env=env,  # nosec: B603
                                capture_output=True, text=True, check=False, timeout=20)
        elapsed = time.monotonic() - start
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertLess(elapsed, 10)
        self.assertIn(f"::{root}dictdumper/: the check's 1 s ran out after 1 of {index_listed.ATTEMPTS} reads",
                      result.stdout)

    def test_a_read_waits_for_its_answer_and_gives_none_past_its_seconds(self) -> None:
        """:func:`read` waits up to its seconds for :func:`fetch`'s answer, and gives ``(0, None)`` past them."""
        release = threading.Event()
        self.addCleanup(release.set)

        def slow(url: str) -> tuple[int, Any]:  # pylint: disable=unused-argument
            time.sleep(0.2)
            return 200, page(WHEEL)

        def stalled(url: str) -> tuple[int, Any]:  # pylint: disable=unused-argument
            release.wait(60)
            return 200, page(WHEEL)

        with mock.patch.object(index_listed, 'fetch', side_effect=slow):
            self.assertEqual(index_listed.read(URL, 10), (200, page(WHEEL)))
        with mock.patch.object(index_listed, 'fetch', side_effect=stalled):
            self.assertEqual(index_listed.read(URL, 0.05), (0, None))

    def test_a_stalled_read_is_given_up_at_the_deadline(self) -> None:
        # The read would list both files, had the check waited for it.
        release = threading.Event()
        self.addCleanup(release.set)

        def stalled(url: str) -> tuple[int, Any]:  # pylint: disable=unused-argument
            release.wait(60)
            return 200, page(WHEEL, SDIST)

        printed = io.StringIO()
        env = {'DICTDUMPER_INDEX_URL': 'https://pypi.org/simple/', 'DICTDUMPER_FILES': 'dist/*', **LEVEL}
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(printed):
            with mock.patch.object(index_listed, 'fetch', side_effect=stalled) as fetch:
                with mock.patch.object(index_listed, 'DEADLINE', 0.5):
                    start = time.monotonic()
                    status = index_listed.main([])
                    elapsed = time.monotonic() - start
        self.assertEqual((status, fetch.call_count), (1, 1))
        self.assertLess(elapsed, 10)
        self.assertEqual(printed.getvalue().count(f"::{URL}: the check's 0.5 s ran out after 1 of "
                                                  f'{index_listed.ATTEMPTS} reads'), 2)

    def test_nothing_to_check_fails_before_any_read(self) -> None:
        for files, message in (('nowhere/*', "'nowhere/*' matches no file"), ('', 'DICTDUMPER_FILES names no file')):
            with self.subTest(files=files):
                status, printed, urls, _ = self.check(files=files)
                self.assertEqual((status, urls), (1, []))
                self.assertIn(f'::error title=Nothing to check::{message}', printed)

    def test_only_file_names_are_read_from_the_page(self) -> None:
        for reply in (None, [], {'files': None}, {'files': [None, {}, {'filename': 3}]}):
            with self.subTest(reply=reply):
                self.assertEqual(index_listed.listed(reply), set())
        self.assertEqual(index_listed.listed(page(WHEEL)), {WHEEL})

    def test_the_script_runs_as_the_step_runs_it(self) -> None:
        result = subprocess.run([sys.executable, '-B', str(UTIL / 'index_listed.py'), '--help'],  # nosec: B603
                                capture_output=True, text=True, check=False, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('usage: index_listed.py', result.stdout)


class TestFetch(unittest.TestCase):
    """:func:`fetch` through :mod:`urllib`."""

    def test_it_asks_for_the_json_form_afresh(self) -> None:
        reply = mock.MagicMock(status=200)
        reply.__enter__.return_value = reply
        reply.read.return_value = json.dumps(page(WHEEL)).encode()
        with mock.patch.object(index_listed.urllib.request, 'urlopen', return_value=reply) as urlopen:
            self.assertEqual(index_listed.fetch(URL), (200, page(WHEEL)))
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, URL)
        self.assertEqual(request.get_header('Accept'), 'application/vnd.pypi.simple.v1+json')
        self.assertEqual(request.get_header('Cache-control'), 'max-age=0')
        self.assertEqual(urlopen.call_args.kwargs, {'timeout': TIMEOUT})

    def test_a_failure_reads_as_its_status_or_nothing(self) -> None:
        refused = index_listed.urllib.error.HTTPError(URL, 404, 'Not Found', {}, None)
        for error, expected in ((refused, (404, None)), (index_listed.urllib.error.URLError('down'), (0, None)),
                                (TimeoutError(), (0, None)), (http.client.BadStatusLine('garbage'), (0, None))):
            with self.subTest(error=type(error).__name__):
                with mock.patch.object(index_listed.urllib.request, 'urlopen', side_effect=error):
                    self.assertEqual(index_listed.fetch(URL), expected)
        # #415: a reply cut short fails as its body is read, with an HTTPException, which is no OSError.
        cut = mock.MagicMock(status=200)
        cut.__enter__.return_value = cut
        cut.read.side_effect = http.client.IncompleteRead(b'{"files": [', 89)
        with self.subTest(error='IncompleteRead'):
            with mock.patch.object(index_listed.urllib.request, 'urlopen', return_value=cut):
                self.assertEqual(index_listed.fetch(URL), (0, None))
        with tempfile.TemporaryDirectory(prefix='dictdumper-230-') as tmp:
            garbled = pathlib.Path(tmp) / 'page'
            garbled.write_text('<html>', encoding='utf-8')
            self.assertEqual(index_listed.fetch(garbled.as_uri())[1], None)


class TestTheSteps(unittest.TestCase):
    """The checks in the ``pypi`` job: after the GitHub upload, the TestPyPI one non-blocking as its upload is."""

    def setUp(self) -> None:
        if not _workflows.WORKFLOWS.is_dir():
            raise unittest.SkipTest('.github/ is not shipped in the source distribution')
        self.job = _workflows.load('create-release.yml')['jobs']['pypi']
        self.steps = self.job['steps']
        self.names = [step.get('name') for step in self.steps]

    def step(self, name: str) -> dict[str, Any]:
        return self.steps[self.names.index(name)]

    def test_each_check_follows_the_github_upload(self) -> None:
        # #406: an index the job cannot read must not hold back the GitHub upload.
        upload = self.step('Upload package to GitHub Release')
        for publish, check, index in (('Publish to PyPI', CHECKS[0], 'https://pypi.org/simple/'),
                                      ('Publish package to TestPyPI', CHECKS[1], 'https://test.pypi.org/simple/')):
            with self.subTest(index=index):
                self.assertLess(self.names.index(publish), self.names.index(upload['name']))
                self.assertGreater(self.names.index(check), self.names.index(upload['name']))
                self.assertIs(self.step(publish)['with']['skip-existing'], True)
                step = self.step(check)
                self.assertEqual(step['run'], 'python3 util/index_listed.py')
                self.assertEqual(step['env'], {'DICTDUMPER_INDEX_URL': index,
                                               'DICTDUMPER_FILES': upload['env']['DICTDUMPER_ASSETS'],
                                               'ANNOTATION_LEVEL': LEVELS[check]})

    def test_each_check_ends_inside_its_cap_and_the_jobs(self) -> None:
        # #411: the script's deadline a minute inside each check's cap, which fails the step and not the job.
        caps = [self.step(name)['timeout-minutes'] for name in CHECKS]
        for name, cap in zip(CHECKS, caps):
            with self.subTest(step=name):
                self.assertEqual(cap * 60 - index_listed.DEADLINE, 60)
        uploads = [self.step(name)['timeout-minutes'] for name in ('Publish package to TestPyPI', ARTIFACT)]
        self.assertGreaterEqual(self.job['timeout-minutes'] - sum(caps) - sum(uploads), REST)

    def test_a_stalled_testpypi_upload_fails_before_the_github_upload(self) -> None:
        # #425: a job past its cap is cancelled, which continue-on-error does not contain; a step past its own fails.
        step = self.step('Publish package to TestPyPI')
        cap = step['timeout-minutes']
        self.assertIsInstance(cap, int)
        self.assertGreaterEqual(cap * 60, 10 * SLOWEST_UPLOAD)
        self.assertIs(step['continue-on-error'], True)
        self.assertLess(self.names.index(step['name']), self.names.index('Upload package to GitHub Release'))
        others = [entry for entry in self.steps if entry is not step and entry.get('name') not in CHECKS]
        self.assertEqual([entry.get('name') for entry in others if 'timeout-minutes' in entry], [ARTIFACT])
        # The wheel's upload, after every publish, fails at its own cap and leaves the job green.
        self.assertEqual(self.names[-1], ARTIFACT)
        self.assertIs(self.step(ARTIFACT)['continue-on-error'], True)

    def test_only_the_pypi_check_fails_the_job(self) -> None:
        self.assertEqual(set(self.step(CHECKS[0])) - {'name', 'env', 'run', 'timeout-minutes'}, set())
        for name, level in LEVELS.items():
            with self.subTest(step=name):
                self.assertEqual(self.step(name)['env']['ANNOTATION_LEVEL'], level)
        testpypi = self.step('Publish package to TestPyPI')
        check = self.step(CHECKS[1])
        self.assertIs(testpypi['continue-on-error'], True)
        self.assertIs(check['continue-on-error'], True)
        self.assertEqual(check['if'], f"${{{{ steps.{testpypi['id']}.outcome == 'success' }}}}")


if __name__ == '__main__':
    unittest.main()
