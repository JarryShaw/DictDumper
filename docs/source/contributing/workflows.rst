GitHub Actions Workflows
========================

.. important::

   The workflows under :file:`.github/workflows/` trigger each other, and no single
   ``on:`` block shows what another workflow's completion starts. This page is the
   repository-wide picture; the release pipeline, job by job, is on
   :doc:`releasing`. Each workflow's header comment, and the docstring of the
   :file:`util/` script it runs, is the authority on its details.

At a Glance
-----------

.. list-table::
   :header-rows: 1

   * - Workflow
     - File
     - ``push``
     - ``pull_request``
     - ``schedule``
     - other
   * - Unit Tests
     - :file:`unit-tests.yml`
     - ``main``, ``develop``
     - ``main``, ``develop``
     - --
     - ``workflow_call``
   * - Python Compatibility
     - :file:`python-compatibility.yml`
     - ``main``, ``develop``
     - ``main``, ``develop``
     - Sat 04:00
     - --
   * - Lint
     - :file:`lint.yml`
     - --
     - ``main``, ``develop``
     - Sat 06:00
     - ``workflow_dispatch``
   * - CodeQL
     - :file:`codeql-analysis.yml`
     - ``main``, ``develop``
     - ``main``, ``develop``
     - Sat 02:00
     - --
   * - GitHub Pages
     - :file:`deploy-pages.yml`
     - --
     - ``main``, ``develop``
     - Sat 02:00
     - ``workflow_run`` of Unit Tests, ``workflow_dispatch``
   * - Coverage Comment
     - :file:`coverage-comment.yml`
     - --
     - --
     - --
     - ``workflow_run`` of Unit Tests
   * - CI Reports
     - :file:`ci-reports.yml`
     - --
     - --
     - --
     - ``workflow_run`` of Unit Tests and Python Compatibility
   * - Unit Tests Re-run
     - :file:`unit-tests-rerun.yml`
     - --
     - --
     - --
     - ``workflow_run`` of Unit Tests
   * - Python Versions
     - :file:`cron-python-versions.yml`
     - --
     - --
     - Mon 05:41
     - ``workflow_dispatch``
   * - Issue and PR Kinds
     - :file:`cron-issue-pr-kinds.yml`
     - --
     - --
     - Mon 06:17
     - ``workflow_dispatch``
   * - Milestone
     - :file:`milestone.yml`
     - --
     - --
     - --
     - ``issues``, ``pull_request_target``, ``workflow_dispatch``
   * - Project Status
     - :file:`project-status.yml`
     - --
     - --
     - daily 00:37
     - ``issues``, ``pull_request_target``, ``workflow_dispatch``
   * - Project Status on Release
     - :file:`project-status-on-release.yml`
     - --
     - --
     - --
     - ``release``
   * - Sync Develop
     - :file:`sync-develop.yml`
     - ``main``
     - --
     - --
     - ``workflow_dispatch``
   * - Stable Branch
     - :file:`stable-branch.yml`
     - ``main``
     - --
     - --
     - ``workflow_dispatch``
   * - Create Release
     - :file:`create-release.yml`
     - tags ``v*``
     - --
     - --
     - ``workflow_run`` of Unit Tests, ``workflow_dispatch``
   * - Conda Dry Run
     - :file:`conda-dry-run.yml`
     - --
     - any branch
     - --
     - ``workflow_dispatch``

Every schedule runs on ``main``, the default branch, and the times are UTC. The test
workflows run on both branches, since ``develop`` carries the next minor or major
release (:ref:`process`).

The Graph
---------

The runs one workflow starts in another. Thick arrows are ``workflow_run`` edges, a
separate run started once the upstream run has completed. Solid ones are events a
job raises: a ``workflow_dispatch``, or an event raised through the maintenance
deploy key or the release App's token, which starts runs where one raised with
``GITHUB_TOKEN`` would start none. Through the deploy key, Sync Develop's ``merge``
pushes ``develop``, which starts the push runs of Unit Tests, Python Compatibility and
CodeQL there. Through the App's token, Create Release publishes its ``release``
(`Create Release`_), and the ``pr`` job of Sync Develop, Python Versions or Issue and
PR Kinds opens a pull request or moves its head. Its ``pull_request`` event starts its
checks, the workflows `At a Glance`_ lists under ``pull_request``, and Milestone and
Project Status through ``pull_request_target``.

.. mermaid::

   flowchart TD
       accTitle: Runs one workflow starts in another
       accDescr: Flowchart: a completed Unit Tests run starts Coverage Comment, CI Reports, GitHub Pages, Unit Tests Re-run and Create Release, and a completed Python Compatibility run starts CI Reports. Create Release's release starts Project Status on Release, which dispatches Project Status. Sync Develop's push of develop starts the push runs there, and the pull requests of Sync Develop, Python Versions and Issue and PR Kinds start the pull-request checks, Milestone and Project Status.

       UT["Unit Tests"] ==>|"workflow_run"| CC["Coverage Comment"]
       UT ==>|"workflow_run"| CR["CI Reports"]
       UT ==>|"workflow_run"| GP["GitHub Pages"]
       UT ==>|"workflow_run"| RR["Unit Tests Re-run"]
       UT ==>|"workflow_run"| REL
       PC["Python Compatibility"] ==>|"workflow_run"| CR
       CC ~~~ REL
       CR ~~~ REL
       GP ~~~ REL
       RR ~~~ REL
       REL["Create Release"] -->|"release"| PSR["Project Status on Release"]
       PSR -->|"workflow_dispatch"| PS["Project Status"]
       PS ~~~ SD
       PS ~~~ PV
       PS ~~~ IK
       SD["Sync Develop"] -->|"push"| DPR["Push runs on develop"]
       SD -->|"pull_request"| PRC["Pull-request checks,<br/>Milestone and Project Status"]
       PV["Python Versions"] -->|"pull_request"| PRC
       IK["Issue and PR Kinds"] -->|"pull_request"| PRC

``workflow_run`` fires for every completion of the named workflow, whatever started
it, and runs the default branch's copy of the downstream file. So each downstream job
filters on the run itself: Coverage Comment acts on a ``pull_request`` run, CI
Reports on a ``push`` or ``schedule`` run, which has no pull request to comment on,
GitHub Pages on a green ``push`` run of ``main`` (`Documentation Hosting`_), Create
Release on one too (`Create Release`_), and Unit Tests Re-run on a ``push`` run of
``main`` or ``develop`` that did not pass (`Windows and macOS`_). Only Unit Tests
Re-run filters in its ``on:`` block too, by ``branches:``, which a fork's branch of
the same name passes, so its job checks the event and the branch again. Coverage
Comment, CI Reports and Unit Tests Re-run check out or execute nothing from the run's
head, and GitHub Pages builds it and Create Release releases it only where it is
``main``'s tip.

Concurrency
-----------

**In the validation workflows -- Unit Tests, Python Compatibility, Lint, CodeQL and
Conda Dry Run -- only pull-request runs may be superseded.** GitHub cancels a *pending* run whenever a
newer one joins its group, whatever ``cancel-in-progress`` says, so a group shared by
a branch's pushes would leave a pushed commit untested. They key a pull request's
group on its ref and every other event's on its run id. Sync Develop, Stable Branch,
Python Versions and Issue and PR Kinds each keep one group, and GitHub Pages'
``deploy-pages`` and ``publish-pages`` jobs one per ref outside a dispatch, so a
pending run or job there gives way to the next, which reads its branch afresh.

Only a pull request's runs are cancelled in progress, and of those only CodeQL's
writes: a pull request's CodeQL upload is superseded along with its run. Lint's and
CodeQL's report jobs, ``discussion``, write only outside a pull request, as GitHub
Pages' ``publish-pages`` and ``discussion`` do. The other workflows that write never
cancel a run in progress, and Milestone and Project Status queue every run with
``queue: max``, an item's runs in a group of their own.

Light Pull Requests
-------------------

The ``changes`` job of Unit Tests and of Python Compatibility runs
:file:`util/classify_changes.py` on the workflow's own pull request run, which fails
safe: anything it cannot classify is code (:issue:`149`).

*  **A docs-only diff** -- files under :file:`docs/` or ending in ``.md``, outside the
   code directories -- skips ``test`` and ``coverage`` by their own ``if:``.
*  **A test-only diff** runs ``test``'s ``latest`` leg alone, which measures coverage
   as on any other diff.
*  **On either**, each Compat leg runs by name and passes without checking, since
   :file:`dictdumper/` and :file:`util/` are as on the base branch.

CodeQL skips a pull request whose diff is only :file:`docs/`, :file:`tests/` or
Markdown through ``paths-ignore``: no ruleset requires one of its checks, so a run
that never starts holds nothing pending.

Required Status Checks
----------------------

Rulesets ``26179617`` on ``main`` and ``29530731`` on ``develop`` carry the same
rules. Each refuses a force-push or a deletion of its branch, and requires a pull
request, which needs no approval but every review thread resolved, and these checks,
on a branch up to date with its base: ``Required checks passed``, one
``Compat Python 3.N`` per supported CPython, and ``Lint``. A deploy key, such as the
maintenance one, the admin role and the agent App (:ref:`maintenance-workflow`) bypass
both. Rulesets ``30719515`` on ``main`` and ``30719513`` on ``develop`` refuse a
force-push or a deletion of their branch too, and only a deploy key and the admin role
bypass them, so the App can push to either branch but neither force-push nor delete
it (:issue:`601`). Ruleset ``30719516`` leaves creating, moving and deleting a ``v*``
tag to the admin role and the agent App; Create Release's ``github`` creates one on a
dispatch or a ``workflow_run`` through the release App, which needs a bypass entry of
its own (:doc:`releasing`).

*  ``Required checks passed``, Unit Tests' ``required-checks`` job, aggregates
   ``changes``, ``test``, ``coverage``, ``project-tests``, ``docs``, ``sdist-tests``,
   ``installed-package`` and ``changelog``, since a ruleset matches check names
   literally and cannot name every matrix leg. It runs on ``always()``, because
   GitHub counts a skipped required check as passing, and accepts ``skipped`` from
   ``test`` and ``coverage`` only when ``changes`` succeeded and called the diff
   docs-only. It leaves out ``platforms`` and ``test-ktlo``, which are non-blocking
   (`Windows and macOS`_, `The KTLO Tier`_).
*  **The Compat legs are required one by one**, because a job cannot ``needs:`` a job
   in another workflow file, the supported tier's alone: a KTLO leg's name ends in
   ``(KTLO)``, which no context matches. A job-level ``if:`` would report a skipped
   matrix job under its unexpanded name, which matches no required context, so a light
   diff skips the legs' steps instead.
*  ``Lint`` blocks on pycodestyle and actionlint; its bandit, mypy, vermin and pylint
   steps are advisory, with ``continue-on-error``, and the workflow's header says how
   a step is promoted (:issue:`155`).

A change to :file:`.github/python-versions.toml` changes the Compat contexts, so the
rulesets are edited by hand to match; Python Versions' pull request body lists the
contexts to change.

Coverage
--------

Coverage is measured in the ``latest`` leg of Unit Tests' ``test`` job, under
``coverage run --parallel-mode``, over the suite less the project pins (`Project
Pins`_). The ``coverage`` job combines the data with
:file:`util/coverage_report.py`, which fails, posting no number, unless the data
arrived, writes the total to the job summary, partial where the tests failed, and
fails a total below the floor. On the workflow's own pull request run, its
``Compare with the base`` step measures the base, less the pins the base's own
:file:`tests/_pins.py` names, and fails a lower total (:issue:`150`,
:ref:`test-coverage`). A base whose :file:`pyproject.toml` has no
``[tool.coverage.run]`` table predates the coverage leg, as v0.8.5's does, so it has
no total to drop from, and the step passes with a notice.

**Coverage Comment** posts the total on the pull request. Not from Unit Tests itself:
that file is also a reusable workflow, a called workflow can only narrow its caller's
token, and a ``pull-requests: write`` there would break every caller. So it runs on
``workflow_run``, with a token of its own, which comments on a fork's pull request too.
It treats the run's artifact as untrusted: it takes the pull request number from the
API rather than the artifact, and renders its own Markdown from validated numbers.

Sdist Tests
-----------

Unit Tests' ``sdist-tests`` job builds the sdist, extracts it outside the checkout,
installs it with the ``test`` extra and runs :file:`tests/` from it, once, on
``latest``, on every diff (:issue:`201`). A test reading a file the sdist leaves out,
such as one under :file:`docs/` or :file:`.github/`, fails there unless it skips,
naming the file, as :file:`MANIFEST.in` says it does. So the job installs no ``docs``
extra: every test gated on it reads :file:`docs/`. A test that skips does so before
its first ``subTest``, since pytest passes a test whose ``subTest`` skips, and the
job neither counts nor lists the skip.

Installed Package
-----------------

Unit Tests' ``installed-package`` job checks the package as pip installs it
(:issue:`395`). The other jobs import a tree, the checkout or the extracted sdist's, so
`Sdist Tests`_ sees what the sdist leaves out, but only this job sees what the wheel, or
pip's install from either distribution, leaves out. It builds the sdist and a wheel
from it, as Create Release does, installs each into a venv of its own outside the
checkout, and runs :file:`util/installed_package.py` on both. Each venv's
interpreter imports from a temporary directory under ``-I``, and the job fails unless
``dictdumper`` imports from the install, every module of the tree's
:file:`dictdumper/` imports from the same path there, one no ``__init__`` imports
included, and ``py.typed`` is in it. It runs once, on ``latest``, on every diff, and
``required-checks`` needs it.

Windows and macOS
-----------------

Unit Tests' ``platforms`` job runs the unit suite, :file:`tests/` less
:file:`tests/project/`, whose modules check the repository and the Linux jobs
that run it, on ``windows-latest`` and ``macos-latest`` under ``latest``, as
``Python <latest> on Windows`` and ``Python <latest> on macOS`` (:issue:`434`).
The wheel and the noarch conda package install on both, and the dumpers' files
hold LF line endings on Windows only because they are opened with ``newline=''``
(:issue:`460`), so a release has had a test run there, as PyPCAPKit's ``windows``
leg gives its own. It runs on the diffs ``test``
runs on, and every ``run:`` is bash, Git Bash on Windows. ``Keep LF line endings``
sets ``core.autocrlf false`` and ``core.eol lf`` before the checkout, so the tests
read the tree the other legs read, not the CRLF one the image's Git writes under
:file:`.gitattributes`' ``* text=auto``.

**It is non-blocking:** ``required-checks`` does not need it, and the job continues
on error, so a failure on either system holds no pull request, no release and no
GitHub Pages publish, which waits on a green Unit Tests push run, and is fixed in a
change of its own. Its check run fails, and CI Reports names it, as PyPCAPKit's
experimental legs do; no step continues on error, which would report the failure
as a success. A job past its ``timeout-minutes`` is cancelled, which
``continue-on-error`` is not documented to contain, so setup-python, the install and
the tests each have a cap under the job's, and a hang fails that step instead.
Python Versions reads none of its labels, since a step failing there fails no run.
:file:`tests/project/test_platform_tests.py` pins the job.

**A leg that gets no runner** (:issue:`543`). GitHub cancels a job it cannot give a
runner, with no step run and the check-run annotation "The job was not acquired by
Runner of type hosted even after multiple attempts", and ``continue-on-error`` cannot
help a job that never starts: attempt 1 of run 51336728506 on ``develop`` failed with
no test failing, as the macOS leg got no runner, and such a run on ``main`` holds
GitHub Pages' publish. **Unit Tests Re-run**
(:file:`unit-tests-rerun.yml`, ported from PyPCAPKit's ``experimental-rerun.yml``)
re-runs the failed jobs of a push run to ``main`` or ``develop`` that did not pass,
while its attempt is below ``MAX_ATTEMPTS``, three, and only where every job that did
not pass ran no step and carries an annotation holding ``NO_RUNNER``, "not acquired by
Runner". It passes over a run re-run since, or one whose commit a newer push
superseded, as that push's own run tests the branch's tip. Its job holds
``actions: write`` and ``checks: read``, checks nothing out, and reads the run and its
annotations through :program:`gh`; a failed call passes the run over with a warning.
A pull request's run is its author's to re-run. Whether a re-run that ``GITHUB_TOKEN``
requests raises ``workflow_run`` again once it completes is unmeasured; where it does
not, a run gets one re-run, and the consumers of Unit Tests never see its green
completion. :file:`tests/project/test_unit_tests_rerun.py` pins the workflow and runs
its step.

.. _ktlo-tier:

The KTLO Tier
-------------

**KTLO** (keep the lights on) legs test an end-of-life Python at or above
``requires-python`` and never block (:issue:`638`, after PyPCAPKit's `issue 1633
<https://github.com/JarryShaw/PyPCAPKit/issues/1633>`__). Unit Tests' ``test-ktlo``
runs ``test``'s steps, by YAML alias, on :file:`.github/python-versions.toml`'s
``ktlo`` versions, and Python Compatibility adds each KTLO CPython to
``compatibility``. On ``test-ktlo``'s legs, Create Release's ``pypi-ktlo`` installs
and imports the one wheel ``pypi`` built, testing the install alone, and uploads
nothing (:doc:`releasing`). A leg runs on its version's ``runner`` where the file names one,
as ``ubuntu-latest`` has no build of that version (:issue:`639`), and on
``ubuntu-latest`` otherwise. Each step that can fail continues on error on a KTLO leg,
with warnings for annotations, so the leg concludes success, and ``KTLO summary``,
ahead of any copy of the job summary, runs :file:`util/leg_summary.py`, which warns of
each step that failed. Each step that reads :file:`util/`, ``KTLO summary`` included,
waits on a checkout that succeeded, so a leg without the tree -- a Compat leg on a
light diff (`Light Pull Requests`_), or a leg whose KTLO checkout failed -- runs none
of them. On a KTLO leg, setup-python, the install and the tests or checks
each take a cap under the job's. Nothing gating ``needs:`` ``test-ktlo`` or
``pypi-ktlo``, each of which continues on error as a whole, so a lost runner or the
job's cap fails no run, and an empty tier skips each, as Actions rejects a matrix with
no legs. Ahead of each install, ``Check the tree's Python floor`` runs
:file:`util/python_floor.py` on the leg's Python: below the checked-out
:file:`pyproject.toml`'s ``requires-python``, it writes a notice and the leg skips the
rest. :file:`tests/project/test_ktlo_tier.py` pins the legs, and
:file:`tests/project/test_release_ktlo.py` ``pypi-ktlo``.

**A Unit Tests or Python Compatibility KTLO leg builds nothing**, as ``[build-system]``'s setuptools has no release for the
oldest KTLO versions (:issue:`639`). Its install step runs :file:`util/ktlo_install.py`,
which installs the requirement strings of :file:`pyproject.toml`'s
``[project] dependencies``, and on ``test-ktlo`` the ``test`` extra's, as written, so
pip evaluates their markers on the leg. The tests and ``Verify package`` then import
:mod:`dictdumper` from the checkout, and a test reading the installed distribution's
metadata skips, saying why.

Changelog Drift
---------------

Unit Tests' ``changelog`` job, ``Changelog drift``, runs
``python util/changelog_md.py --check``, which fails, printing the diff, when
:file:`CHANGELOG.md` no longer matches what the newest entry under
:file:`docs/source/changelog/` renders to (:issue:`194`). It runs on every diff,
docs-only included. Under ``gate-only``, ``gate``'s full suite makes the same
comparison through :file:`tests/project/test_changelog_md.py`.

File Size Caps
--------------

A test that writes without bound fills the runner's disk, and the run then fails as
something else. So every Unit Tests step that runs the tests runs them as ``python
util/cap_file_size.py <command>`` (:issue:`435`, PyPCAPKit's script): ``test``'s
``Run unit tests``, ``coverage``'s ``Compare with the base``, which runs the base's,
``project-tests``' ``Run the project pins``, ``gate``'s ``Run full test suite``,
``sdist-tests``' ``Run the tests from the sdist``, on the sdist's own copy, and
``platforms``' ``Run unit tests`` on macOS. :file:`util/cap_file_size.py` sets
``RLIMIT_FSIZE``, soft and hard, to its ``LIMIT``, or keeps a lower hard limit, and
execs the command, so the step's exit status is the command's and every process it
starts inherits the cap. A write past it raises ``OSError: [Errno 27] File too
large`` in Python, which ignores ``SIGXFSZ``, so the test errors; any other program
is killed by the signal, whose default action the script restores before it execs.
The script, not ``prlimit --fsize``, since util-linux's :program:`prlimit` is not on
macOS. Windows has no ``RLIMIT_FSIZE``, so ``platforms``' Windows leg runs uncapped.
:file:`tests/project/test_file_size_caps.py` fails a step of Unit Tests or Python
Compatibility that runs pytest, :mod:`unittest` or ``coverage_report.py --base``
without the script, and runs the script against a lower limit.

.. _project-pins:

Project Pins
------------

The *project pins* run on ``latest`` alone (:issue:`252`, PyPCAPKit's rule): the modules
under :file:`tests/project/` whose run does not vary by interpreter, as they read the
repository's own text -- the workflows, the configuration, the documentation -- or
drive a :file:`util/` script. ``is_project_pin()`` in :file:`tests/_pins.py` decides,
by the AST of each module and of the repository code it runs: a module is a pin
unless it, a module it takes names from, or a file it runs by path imports
:mod:`dictdumper`, or compares ``sys.version_info``, ``sys.implementation`` or the like. The
``sys.version_info`` comparison in ``skip_unless_util_latest()`` does not count: it
skips only below ``latest``, where the pins run (`Workflow Scripts`_). A call that
imports or runs counts under another name too: through a name that
``from subprocess import run as r`` or ``r = subprocess.run`` binds, unless the
module binds it to anything else, and through ``getattr(subprocess, 'run')`` or
``(r := subprocess.run)``. A computed ``importlib.import_module`` or ``__import__``
argument, or a ``.py`` name computed for a loader or a child process, counts as
importing it, and so does a file that does not parse; a computed ``patch``,
``find_spec`` or ``runpy.run_module`` target does not. A test whose answer can vary
by interpreter runs on every interpreter, so the rest of :file:`tests/project/` runs
in Unit Tests' ``test`` job, with the unit tests, under coverage on ``latest``.

``project-tests`` runs the pins on ``latest``, on every diff but a docs-only one,
where ``test`` skips and it runs all of :file:`tests/project/`, and
``required-checks`` needs it. Each ``test`` leg passes each pin as an ``--ignore``.
Both ask ``project_pin_paths()`` at run time, so no workflow lists the pins, and fail
when it cannot answer, ``project-tests`` on an empty answer too, rather than run the
whole suite. :file:`tests/project/test_project_pins.py`, itself a pin, runs both steps
to check what each does with the answer, and checks that each pin, given an import of
:mod:`dictdumper` or a comparison of the interpreter, is no pin. A workflow pin parses
the file through :file:`tests/_workflows.py`, which parses each text once per process
and spells the ``on:`` key as ``'on'``, where PyYAML would read a boolean.

``sdist-tests`` runs the pins again, as it runs all of :file:`tests/` from the sdist
(`Sdist Tests`_), where each test reading a file the sdist leaves out skips.

``project-tests`` and ``gate`` install the ``docs`` extra beside ``test``, so the pins
gated on Sphinx, furo or Jinja2 run (:issue:`238`). A test skipped for a dependency
its job lacks still passes, so :file:`tests/project/test_dependency_gates.py` fails a
pytest job that reaches a ``unittest.skipUnless`` dependency gate without installing
an extra providing it. :file:`tests/_dependency_gates.py` reads each gate -- a
``HAS_*`` flag, bare or through its module, or an inline ``find_spec`` probe -- of a
``skipUnless`` decorating a class, a method or a module-level function, called as an
attribute or by a name bound only to it, and refuses one reached any other way it
sees, as through ``functools.partial``, a helper, an element of a display, such a name
off what holds it, a name an import binds to it that the module binds again, or a
module pytest does not collect, naming its line; but it reads no ``skipIf``, no
``pytest.mark.skipif``, no skip in a test's body or ``setUpClass``, and no
``skipUnless`` got by a name it cannot spell, through ``getattr`` reached any way but
called, as through ``map``, a getter it does not read as ``__getattribute__``, a
namespace or a name another module binds, so a dependency gate is such a
``skipUnless``. A gate it cannot read still gates, on nothing it can name, so the test
refuses it rather than read it as requiring nothing: one probing a module it cannot
name, alone or beside probes it can, one whose probe the module may replace or
redirect, as by a store, a ``__class__`` or ``__code__``, an ``exec``, ``eval`` or
``compile`` reached other than by a call, ``compile`` off what may be :mod:`builtins`
too, as an alias, ``print.__self__``, ``inspect.builtins`` or an owner it cannot trace
(:issue:`550`), ``exec`` or ``eval`` given the caller's namespace, code that does so
given either with a namespace of its own or given ``compile``, a string it spells or
bytes decoding to one, through an f-string, ``%``, ``str.format``, ``+`` or
``str.join`` of a display over names bound once to strings too, ``str()`` of one or a
call of a ``def``, or of a name bound once to a ``lambda``, taking nothing that only
returns one (code it cannot resolve so, as a parameter, a name bound twice, a class
attribute, ``str.replace`` or any other call, it does not follow), each builtin it
calls read as rebound wherever the namespace may bind it, as by a key naming it, a
``**`` splat, a computed key, or a name bound to one that is stored into, updated or
given to anything but a runner, so that only a display or ``dict()`` of constant keys
naming none it calls, or a name bound once to one, lets its calls read, or a use of
:mod:`sys` or the import machinery, a namespace of either or a value out of it, other
than a read (:issue:`562`), as a module compared other than by ``is`` or ``is not`` or
with constants only, since another operand's method is given it, or given to
``isinstance`` beside a class the module binds other than by an import or stores, or
in a module that may give a class an ``__instancecheck__``, ``__subclasscheck__`` or
``__subclasshook__``, by naming one anywhere, by a name it cannot spell, by ``type()``
given a namespace other than a display of string keys or by ``new_class`` given a
body, which is given it or its type, a value given to ``isinstance`` or ``issubclass``
so too, or other than first, a value whose items or keys ``count``, ``index``,
``__contains__``, ``get`` or ``__getitem__`` compares with anything but a constant, a
display of them or a name bound once to a string it spells and never stores, a value
given ``format`` other than first, a value compared so too, other than on the right of
``in`` beside a string, or a reading builtin the module may rebind, as ``len = ...``,
``exec``, ``builtins.print = ...``, a ``__builtins__`` keyword but of the builtin
runner's locals, or the string ``'__builtins__'`` (:issue:`550`), a star import or a
store through an alias of a namespace, augmented too, or into the builtins an item of
one or of a copy gives may, though a copy written at its own top level does not, nor
does a ``lambda``'s parameter its body only returns, in a ``lambda`` naming no
``exec``, ``eval``, ``compile``, ``locals``, ``vars`` or ``globals``, a probe called
through a name a star import may bind, a name an import binds to :mod:`sys`, the
import machinery or a member of either, as ``from importlib import util``, that the
module binds another way too, as a parameter or a local, a use of the namespace of
:mod:`builtins` or of an owner it cannot trace, as ``print.__self__.__dict__`` or
``__builtins__`` off anything, other than an item read or ``get`` by a key it spells,
read as ``getattr`` of that key, a ``copy`` read so, ``keys``, ``in`` or ``len``,
through a name bound to one only where the module reaches neither its own namespace
nor a frame's nor spells that name (:issue:`562`), an item or ``get`` by a key it
cannot spell, or ``values`` or ``items``, of the namespace of :mod:`builtins` or of an
owner it cannot trace, or of any namespace where the ``path``, ``meta_path``,
``path_hooks`` or ``path_importer_cache`` of what it gives is reached any way but
reading it, as a read of ``sys.path`` by an item, ``len`` or ``in`` is, since that may
be :mod:`sys`, as ``getattr`` by such a key may be, a store, ``setattr`` or patch of a
builtin the import machinery loads, as ``isinstance``, on what it traces to
:mod:`builtins` or a string naming it, one calling a ``def``, ``class`` or ``lambda``
of its module that it does not follow, every one in a module reaching :mod:`gc`, which
finds every namespace, by an import, or a call given, or an item keyed by, a string
spelling it or a name in it, as ``import_module('gc')``, in code a runner is given
too, a call giving out no object, as ``gc.collect()``, included (:issue:`550`), a flag
or module name bound more than once or by a scope around the gate, a condition passed
through ``*`` or ``**``, and, in a module that may rebind its own names, as through
``globals()``, ``setattr``, ``exec`` or a :mod:`unittest.mock` patch of the module or
of an object it cannot tell from the module, every flag and every name a gate reads (a
patch naming its attribute on the module itself, only that name). An object it cannot
tell from the module is one whose chain holds an attribute a store may set to the
module, or one an import or a string patch finds among the ``sys.modules`` entries the
module sets, by an item store, ``setdefault``, ``update`` or ``patch.dict`` (given
``'sys.modules'`` as a string too), ``sys.modules`` reached as ``getattr(sys, name)``
too; a patch or store that may replace ``sys.modules`` itself, as ``patch.dict`` of
``'sys.__dict__'`` may, by a name or off a module of this repository too, or a
``patch.object`` of ``sys`` given an attribute it cannot spell, or ``__import__``,
``import_module`` or ``resolve_name``, through which an import or a string patch finds
a module, sets every entry. A patch of the module it does not see reads as patching
nothing, and its module docstring lists those known, as one another module makes on
this one where this one does not run it, or on a third this one reaches the module
through, as ``os.path.m = ...``, one made through a patcher a class inherits, a
function of another module or a method returns, or through an import hook, or one
through an entry of ``sys.modules`` set by a module that one on the way runs other
than by an import, as through ``types.FunctionType`` over ``compile()``,
:mod:`unittest`'s ``loadTestsFromName``, ``pytest.importorskip`` or ``pydoc.locate``
of ``importlib.import_module``. :file:`tests/_dependency_gates.py` reads a test module
as written, so a reach routed through other code is outside it: another module's
attribute or a call's result other than those named here, as ``timeit.gc`` or
``functools.partial(__import__, 'sys')()``, a frame's ``f_builtins``, or a string
another module runs, as ``timeit.timeit`` does; and ``patch.multiple`` given a string
target reads as setting a member of :mod:`sys` or the import machinery only where it
is a part of a probe's chain, what ``**`` gives, ``sys.modules``, ``__import__``,
``import_module`` or ``resolve_name``, and a builtin the import machinery loads only
where the string names :mod:`builtins`, so ``patch.multiple('sys', meta_path=[])``
reads, as ``patch.dict`` given ``'os.__builtins__'`` does (:issue:`550`). A flag whose
condition is not a distribution is named in ``NON_DISTRIBUTION_FLAGS`` instead, and
``DEPENDENCY_GATE_EXCLUSIONS`` holds the gaps kept on purpose, each with its reason.

``gate-only: true``, the input a calling workflow passes, runs the ``gate`` job alone:
the full suite, the pins included, on ``latest``. GitHub Pages calls it so on a
scheduled or manual run, and Create Release as its release test gate
(`Create Release`_).

Workflow Scripts
----------------

Most steps run their logic from a :file:`util/` script, whose docstring names the
step and which a test under :file:`tests/project/` drives.
:file:`util/_actions.py` holds the plumbing they share: workflow commands,
``$GITHUB_OUTPUT`` and ``$GITHUB_STEP_SUMMARY`` writes. ``util/python_versions.py``
gives every matrix and every single-interpreter job its version, from
:file:`.github/python-versions.toml` (`Python Versions`_).

:file:`util/` has two floors, set by the Python each script runs on (:issue:`586`,
PyPCAPKit's design). A script that a matrix leg's own Python runs, or a runner image's
own ``python3`` before any setup-python, or conda's base ``python``, keeps to 3.8's
syntax, the oldest version :file:`.github/python-versions.toml` holds (:issue:`639`),
and imports only the standard library and other such scripts, with one exception:
:file:`util/update_python_versions.py` imports ``requests`` and ``yaml`` in the
functions its ``update`` command calls, which only setup-python's ``latest`` runs. The
images' Pythons differ by label, and a ``-latest`` label can name the older image
while it migrates.
:file:`util/_actions.py` is one, as they import it. Every other script runs only on
setup-python's ``latest``, or by hand, and may use that Python's standard library and
typing but no syntax 3.8 cannot parse, since :file:`tests/_pins.py` and the
dependency reader in :file:`tests/_dependency_gates.py` take a script they cannot
parse on a leg's Python for one that varies or reaches anything, without a word; a
test that loads or runs one calls ``skip_unless_util_latest()`` from
:file:`tests/_util_floors.py`, which skips it on an older Python.
``UTIL_FLOOR_SCRIPTS`` there lists the 3.8 scripts, each with its reason;
:file:`tests/project/test_requires_python_floor.py` derives the set from the
workflows, so a workflow running a script outside it on such a Python fails it, as
does a step running one on a Python the derivation cannot place (:issue:`593`); the
module also parses each script at the 3.8 floor with
``ast.parse(..., feature_version=...)``. That is best-effort on a newer interpreter,
which reads :pep:`701`'s f-strings, so the authoritative check of every script's
grammar is ``Compile the util scripts`` in ``python-compatibility.yml``'s
``compatibility`` job: on every leg, once the install succeeded, it runs
``python -m compileall -q -f util``, as ``Verify package`` compiles :mod:`dictdumper`
(:issue:`428`), so 3.8's own parser reads each script (:issue:`595`), and
:file:`tests/project/test_compat_util_floor.py` fails if the step leaves one out.
Both steps set ``PYTHONWARNINGS=error::SyntaxWarning``, so a ``SyntaxWarning`` fails
the compile (:issue:`585`): an invalid escape does from 3.12, and a ``return`` in
``finally`` from 3.14. ``-f`` compiles a module whose :file:`.pyc` is fresh too, which
would otherwise warn of nothing.

CI Reports
----------

**A run with no pull request to comment on reports to Discussions**, in the
``CI reports`` category, one thread per report, titled
``<workflow file stem>: <report name>`` (:issue:`162`).
:file:`util/discussion_report.py` posts it:

*  **CI Reports** relays Unit Tests and Python Compatibility runs on a push or the
   schedule. :file:`util/check_suite_report.py` writes the report from the run's check
   suite, so neither workflow's own jobs gain a write scope, and its ``thread()`` keys
   the thread on the relayed workflow, branch and mode: a push run posts to
   ``<workflow file stem>: <branch> push runs``, as ``unit-tests: develop push runs``,
   and a scheduled one to ``<workflow file stem>: <branch> scheduled runs``.
*  **CodeQL**'s ``discussion`` job posts the open code-scanning alerts by severity,
   from :file:`util/codeql_report.py`, on ``main``'s push and scheduled runs
   (:issue:`156`).
*  **Python Versions**' ``discussion`` job posts its ``detect`` report.
*  **Lint**'s ``discussion`` job posts the ``lint`` job's report, each linter's
   verdict, to ``lint: weekly lint report`` on every run but a pull request's, as
   ``scheduled``, and as ``warning`` where an advisory step failed (:issue:`193`).
*  **GitHub Pages**' ``discussion`` job posts the gate's, the build's and the
   publish's results to ``deploy-pages: documentation build report``: as ``push`` on
   a ``workflow_run`` whose build ran, as ``scheduled`` on the schedule, and never on
   a pull request or a dispatch (:issue:`203`). A gate that did not complete, which
   holds the build, gives the report its status (:issue:`567`).

**The report ends in each job's summary**, one ``<details>`` block a job, in the check
suite's order (:issue:`436`). GitHub serves no job summary through its API, so a step
that writes one through a :file:`util/` script sets ``JOB_SUMMARY_COPY``, and
:file:`util/_actions.py` copies what it writes to the job's ``job-summary.md``. No
step that runs the tests sets it, since a test writing a summary through the helper
would write into the copy. ``coverage``'s ``Report coverage`` is the one step of the
relayed workflows that sets it, so its summary alone is copied, and that job alone
ends in ``Name the job summary``, which writes the job's name beside the copy, and
``Upload the job summary``, which uploads both as
``job-summary-<job>-<index>-<attempt>`` (7 days), both on ``always()``. A re-run's
upload lands beside the earlier attempt's, so the script reads each job's from its
latest attempt up to the relayed run's, re-run or kept, and needs ``actions: read``.
The summaries share the room a comment leaves, smallest first, and one cut to fit
links the run. :file:`tests/project/test_check_suite_report.py` pins the copies and
the uploads.

A scheduled run posts every time. A push run posts when it is not green, and once more
when it turns green again, so later green runs stay silent. Reporting never turns a
run red: a missing category or token, or a failed API call, is one warning.

CodeQL
------

**CodeQL** scans the Python and the workflows on every push to ``main`` and
``develop``, on a pull request into either that changes more than :file:`docs/`,
:file:`tests/` and Markdown (`Light Pull Requests`_), and every Saturday, with the
configuration in :file:`.github/codeql/codeql-config.yml`, which leaves
:file:`tests/` out of the database. :file:`tests/` is not installed: the wheel leaves
it out, so an alert there is noise (:issue:`156`).

Workflow Hardening
------------------

Every workflow follows these rules, which
:file:`tests/project/test_workflow_hardening.py` checks over each file under
:file:`.github/workflows/` (:issue:`149`):

*  **No persisted token.** Each ``actions/checkout`` sets ``persist-credentials:
   false``, keeping the job's token out of :file:`.git/config`, where any later step
   could reuse it. Sync Develop's ``merge`` and Create Release's ``tag`` push through
   the maintenance deploy key over ssh, which needs none. Python Versions' and Issue
   and PR Kinds' ``pr`` push with the release App's token after ``gh auth
   setup-git``, which makes :program:`gh` git's credential helper, reading the token
   from ``GH_TOKEN`` rather than from disk. GitHub Pages' ``publish-pages`` hands
   ``GITHUB_TOKEN`` to its deploy action as an input. Stable Branch's ``mirror`` and
   Sync Develop's ``pr`` move their branch through the API and push nothing.
*  **A cap on every job.** Each job that runs steps sets ``timeout-minutes``, where
   GitHub's default is six hours. A job-level ``uses:`` cannot take one, so it calls
   a workflow here held to the same rule.
*  **Scopes per job.** A workflow grants ``permissions: {}`` at the top and each job
   the scopes it uses. Only Unit Tests, which Create Release and GitHub Pages call,
   and Python Compatibility grant ``contents: read`` at the top, and none of their
   jobs asks for a write scope: a called job may ask no more than its caller grants,
   and Python Compatibility runs a pull request's code.
*  **No expression in a script.** A ``run:`` reads a value through ``env:``, never
   through ``${{ }}`` in its text, where a branch name or a matrix value would become
   code.

Artifacts by Attempt
--------------------

A re-run's upload lands beside the earlier attempt's under the same name, and neither
``actions/download-artifact`` nor ``gh run download`` picks by attempt
(:issue:`443`), so each artifact a job reads from its own run, or from the run a
``workflow_run`` reports, is uploaded as ``<name>-${{ github.run_attempt }}`` and read
from the highest attempt up to that run's. Only an upload nothing reads keeps a bare
name, such as Unit Tests' ``coverage-html``.
:file:`tests/project/test_artifact_attempts.py` fails on an upload or a read that
strays from it (:issue:`455`), and runs each pick of the highest attempt but Unit
Tests' ``coverage`` job's and Coverage Comment's ``comment`` job's, which
:file:`tests/project/test_coverage_report.py` runs.

The ``discussion`` jobs of Lint and Python Versions read their report from the attempt
their producing job, ``lint`` or ``detect``, exports as ``report-attempt``, not from
the highest: the output is empty unless that job's upload step uploaded one, so where
a re-run of that job uploads none, the run posts no report rather than an earlier
attempt's (:issue:`451`). :file:`tests/project/test_report_attempt.py` evaluates that
output and runs each ``Pick the latest attempt's report`` step through histories of
re-runs.

Sparse Checkouts
----------------

A sparse ``actions/checkout`` fetches with ``--filter=blob:none``, so its sparse set's
blobs come from the promisor remote during ``git checkout``, which the action runs
once: only its ``git fetch`` is retried (`git-command-manager.ts
<https://github.com/actions/checkout/blob/3d3c42e5aac5ba805825da76410c181273ba90b1/src/git-command-manager.ts>`__).
A network stall there would fail the job, so every sparse checkout is a pair, as
PyPCAPKit's is (:issue:`466`):

*  **The first attempt** has the ``id`` ``checkout``, ``continue-on-error: true`` and a
   ``timeout-minutes`` of its own, small enough that its job's cap still holds the
   second attempt and the steps after it.
*  **The second**, ``Retry the checkout``, has the ``id`` ``checkout-retry`` and the
   same ``uses`` and ``with``, and runs only when the first attempt's ``outcome`` is
   ``failure``. It does not continue on error, so a checkout that fails twice still
   fails its job, and in a job behind ``Check for the release App's key`` it waits on
   that step as the job's other steps do.

The second run of the action recovers from what the first left: its
``prepareExistingDirectory`` (`git-directory-helper.ts
<https://github.com/actions/checkout/blob/3d3c42e5aac5ba805825da76410c181273ba90b1/src/git-directory-helper.ts>`__)
resets the ``.git`` it finds, or, on the unborn ``HEAD`` a failed checkout leaves,
deletes it for ``getSource`` to initialise afresh. Each job keeps its sparse set, and a
local composite action cannot hold the pair, as it needs the checkout first.
:file:`tests/project/test_sparse_checkout_retry.py` fails on a sparse checkout without
the pair, and when twice the first attempt's cap, with every other step's cap,
overruns its job's.

Action Pins and Workflow Lint
-----------------------------

**Each action is pinned to a commit**, written ``uses: owner/repo@<sha> # vX.Y.Z``,
since a tag is a reference its owner can move. :file:`tests/project/test_actions_pinned.py`
holds every workflow that runs an action to that form.

**actionlint** checks every workflow in the ``lint`` job, after the Python linters
so a finding skips none of them, running the image's shellcheck over each ``run:``
block, and blocks a merge. Its ``-ignore`` flags hide
the pinned release's false positives, each named in the step's
comment.

``pull_request_target``
-----------------------

**Milestone** and **Project Status** run on ``pull_request_target``, which runs the
default branch's copy of a workflow with a write token on an event a fork can cause,
so neither runs anything the pull request supplies (:issue:`157`). Both take only the
item number from the payload and re-read the item through the API. Whatever the pull
request's base, GitHub runs ``main``'s copy, at its tip (`Events that trigger workflows
<https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request_target>`__),
so a change to either workflow, or to a script it runs, reaches that event once it is
on ``main``.

*  **Milestone** writes with ``GITHUB_TOKEN``, scoped to ``issues: write`` and
   ``pull-requests: write``. It checks out ``github.sha``, the default branch's tip
   under that event, without persisted credentials, and reads the version from
   :file:`dictdumper/__init__.py` as text, importing nothing. Dispatched by hand, it
   backfills only with its ``dry_run`` input unticked, else reporting what it would
   change. A backfill takes the items without a milestone above ``backfill_bound`` in
   :file:`util/milestone.py`, and none where no release precedes; a pull request into
   ``main`` among them brings the issues it closes while that file's ``PATCH_PLANNED``
   is on (:ref:`process`), as a run on it does, even one at or below the bound or
   holding a milestone.
*  **Project Status** writes the board's Status field, and each open issue's own
   status, with ``PROJECT_TOKEN``, a classic token with the
   ``project`` and ``repo`` scopes, since ``GITHUB_TOKEN`` cannot write a user-owned
   project. It never checks out the repository and has no ``uses:`` step: it fetches
   :file:`util/project_status.py` and :file:`util/_actions.py` through the API at
   ``github.sha``. Without the secret it skips with a notice. A nightly run reconciles
   every open item and the recently closed ones.

Both depend on the repository's Actions policy for ``pull_request_target``
(:ref:`process`). **Project Status on Release** carries a published release there as
a dispatch of Project Status on ``main``, holding ``actions: write`` alone, so the
line the release starts moves at once rather than on the nightly run.
:file:`tests/project/test_milestone.py`, :file:`tests/project/test_project_status.py`
and :file:`tests/project/test_project_status_on_release.py` pin each of these.

Python Versions
---------------

:file:`.github/python-versions.toml` declares every Python version CI runs, by tier,
supported or KTLO (`The KTLO Tier`_), and ``latest``, the newest supported CPython,
which every single-interpreter job runs (:issue:`149`).
:file:`tests/project/test_python_versions.py` holds the classifiers and the workflows
to it.

**Python Versions** proposes the edits (:issue:`162`). Every Monday, or on dispatch,
its ``detect`` job runs :file:`util/update_python_versions.py`, which reads
python.org's release cycle, PyPy's releases, setup-python's builds and the runner
images, recomputes the versions by the rules in its docstring, and rewrites the file
and the prose that restates it; the job then runs the audit tests on the rewritten
tree. ``pr`` runs only on ``main`` with the release App configured, and only when the
rewrite changes something that no open pull request from ``bot/python-versions``
already proposes: with the App's token, it pushes that branch and opens or updates one
pull request, whose body lists each change, why, and the ruleset contexts to edit by
hand. Its checkout keeps no token, so the push goes through ``gh auth setup-git``
(`Workflow Hardening`_). It never pushes ``main`` or edits a ruleset. Its own
commit carries the ``Python-Versions-Proposal`` trailer and the release App's
committer, so a fix amended into it, or GitHub's "Update with rebase" of it, is a
commit it did not make, though its trailer still says what the pull request already
proposes (:issue:`627`). Where the rewrite changes something and
``bot/python-versions`` holds a commit Python Versions did not make and its open pull
request does not already propose the rewrite, ``detect`` fails rather than overwrite
the branch, and ``pr`` does not run until that pull request is merged or closed or the
branch is deleted. Where no pull request from the branch is open, as its last was
merged or closed, ``pr`` restarts it from ``main``. Where moving the branch would
change a workflow file ``main`` changed since, which the App's token cannot push,
``pr`` deletes the branch and pushes it afresh, which closes its open pull request and
opens a new one.

Issue and PR Kinds
------------------

**Issue and PR Kinds** keeps :file:`tests/project/issue_pr_roles_fixtures/kinds.json`
current, the snapshot of the tracker
:file:`tests/project/test_docs_issue_pr_roles_unit.py` checks each ``:issue:``,
``:pr:`` and ``:discussion:`` role against (:issue:`437`,
:doc:`conventions/documentation`). The snapshot records no Discussion, so a
``:discussion:`` role fails on a number it records. Every Monday,
or on dispatch, its ``detect`` job runs ``python3 util/issue_pr_kinds.py
--github-output`` on a checkout of ``develop``, which carries the tests, with a
read-only token and no secret. It proposes nothing when the file is unchanged, or
when the open pull request from ``bot/issue-pr-kinds`` already holds it, so an
unmerged proposal is not re-pushed every week. Otherwise ``pr``, on ``main`` with the
release App configured, mints the App's token with contents and pull requests write
and runs the script with ``--publish`` after ``gh auth setup-git``: it commits the
file on the ``develop`` commit ``detect`` read, force-pushes ``bot/issue-pr-kinds``,
and opens that branch's one pull request into ``develop`` if none is open. It never
pushes ``develop`` or ``main``, and the next proposal replaces a hand edit to the
branch, so edit ``develop`` instead. Where moving the branch would change a workflow
file ``develop`` changed since, which that token cannot push, it deletes the branch
and pushes it afresh, which closes its open pull request, if any, and opens a new one.

Sync Develop
------------

**Sync Develop** keeps ``develop`` level with ``main``, so a change merged to the
released line reaches the next minor or major release (:issue:`158`). On each push to
``main``, its ``check`` job compares the two with a read-only token. Where ``develop``
lacks commits of ``main``, ``merge`` merges ``main`` into ``develop`` with a merge
commit, ``chore: merge main into develop``, and pushes it through the maintenance
deploy key, which bypasses ``develop``'s ruleset, so no pull request opens. A push
refused because ``develop`` moved is merged afresh and retried once.

**Only a merge that conflicts opens a pull request.** ``pr`` resets ``sync/main`` to
``main``'s head, unless ``sync/main`` already holds it, so a resolution pushed there
survives until ``main`` moves, and opens or updates the one pull request from it into
``develop``, for a person to resolve. Its head is a mirror rather than ``main`` because
"Update branch" merges a pull request's base into its head, which would write
``develop`` into ``main``. It merges with a merge commit, never a squash, so
``develop`` keeps ``main``'s history. :file:`util/sync_develop.py` holds the rule.

Stable Branch
-------------

**Stable Branch** keeps the ``stable`` branch at ``main``'s head, since Read the Docs
builds its ``stable`` version from a branch of that name where one exists, rather
than from the newest release tag (:issue:`158`). On each push to ``main``, its
``mirror`` job runs :file:`util/stable_branch.py` with the release App's token: it
reads ``main``'s head afresh, so a re-run of an older push cannot move ``stable``
back, then creates ``stable`` there or force-updates it. A ruleset on ``stable``
restricts its creation, updates and deletion, with the release App as its only bypass
actor, so a change meant for ``stable`` goes to ``main``.

Create Release
--------------

**Create Release** publishes a release from a ``v*`` tag push, from Unit Tests
passing on a push to ``main``, or from a dispatch on ``main``. On a dispatch or a
``workflow_run`` its ``github`` job creates the ``v*`` tag at the run's commit once
approved (:issue:`614`), and a ``workflow_run`` releases only a version not tagged
yet, so a push whose ``v<version>`` is tagged already skips the gate and asks for no
approval (:issue:`620`); the pipeline, job by job, is on :doc:`releasing`. Its release
test gate calls Unit Tests with ``gate-only`` (`Project Pins`_), and no job publishes
before its ``github`` job is approved in the ``github-release`` environment. Every job
but ``conda-test``, which installs the package ``conda-build`` built, checks out
``github.sha``, and each publisher first checks that the tags it publishes under name
that commit. ``tag``, declaring ``conda-tag``, pushes ``conda-<version>+0`` alone
through the maintenance deploy key, and no job pushes a branch. ``pypi`` declares
``pypi``, which PyPI's trusted publisher matches, and ``conda`` declares ``anaconda``.
Spending the release App's token, ``github``'s release fires ``release``, which
Project Status on Release listens for. One run per tag, or on ``main`` for a
dispatch or a ``workflow_run`` that goes ahead, runs at a time, and none is cancelled
in progress.

Conda Dry Run
-------------

**Conda Dry Run** runs Create Release's conda build and install test before the tag,
publishing nothing (:issue:`389`). Its jobs are Create Release's ``python-versions``,
``version_check``, ``conda-build`` and ``conda-test``, less the steps checking the
release tags, which name no commit before the release, and the output they write,
less ``python-versions``' filter of a ``workflow_run``, which never starts the dry run,
and with none of the jobs they wait for in a release: the test gate, ``github``'s
approval and ``tag``. So ``conda-build`` builds the dispatched commit, or a pull
request's merge commit, as build ``0`` at its ``__version__``, a ``.devN`` version
too, which Create Release never builds, and ``conda-test`` installs that package on
every platform and CPython. :file:`tests/project/test_conda_dry_run.py` holds each job
to Create Release's, so a change to one goes in both and an ``if:`` on a job or step
in neither but that filter and the checkout's second attempt, which runs only when the
first fails (:issue:`466`), and fails anything, in a step or outside one, that tags,
pushes, uploads to an index or a release, posts or refers to a secret or the job's
token (by name, by index or whole), a job naming an environment or passing on secrets,
and a scope beyond ``contents: read``. The checkouts and setup-python read the token
through their default inputs, under ``contents: read``.

It runs on a dispatch, which :doc:`releasing` asks for on ``main`` before each tag,
and on a pull request into any branch that changes a file its jobs read:
:file:`conda/`, the :file:`LICENSE` the recipe names, :file:`pyproject.toml`, which
the recipe's ``pip install .`` builds, :file:`dictdumper/__init__.py`, whose
``__version__`` the package is built and tested at, either workflow,
:file:`.github/python-versions.toml`, and the :file:`util/` scripts the jobs run with
:file:`util/_actions.py`, which they import. Left out are the rest of the package's
code, which Unit Tests builds and imports on every pull request into ``main`` or
``develop``; :file:`README.md` and :file:`MANIFEST.in`, which the build reads but
builds without, and which Unit Tests' installs read on each of those, docs-only ones
included; and :file:`util/release_tags.py`, which only the tag checks run. No ruleset
requires its checks: a pull request it does not run on would wait on them.

A dispatch runs the workflow as the branch it names holds it, so the one on ``main``
needs :file:`conda-dry-run.yml` there, which ``develop``'s merge into ``main`` brings.

Deployment ``environment:``
---------------------------

The jobs holding the release App's key declare the environment it is stored in:
Python Versions' ``pr``, Issue and PR Kinds' ``pr``, Sync Develop's ``pr`` and Stable
Branch's ``mirror`` declare ``environment: release-app``, and Create Release's
``github`` declares ``github-release``, so the key reaches it only once the release is
approved. Sync Develop's ``merge`` and Create Release's ``tag`` declare ``conda-tag``,
for the deploy key they push with. GitHub gives an environment's secrets only to a job
that names it. Where ``vars.RELEASE_APP_CLIENT_ID`` is unset, ``github`` spends
``GITHUB_TOKEN`` (`Create Release`_) and the ``release-app`` jobs are skipped.
A skipped job logs nothing, so a job that runs warns instead: the job each ``pr``
needs, from its ``Say why no pull request opens`` step, and Stable Branch's ``explain``
(:issue:`364`). Where the variable is set but ``release-app`` holds no key, each job
naming it warns from its ``Check for the release App's key`` step and skips its other
steps.

.. _documentation-hosting:

Documentation Hosting
---------------------

**GitHub Pages** serves ``main``'s build at https://jarryshaw.github.io/DictDumper/
from the ``gh-pages`` branch. :file:`deploy-pages.yml` builds it with
:file:`docs/requirements.txt` after a green Unit Tests run on a push to ``main``
(`The Graph`_), on a pull request into ``main`` or ``develop`` that changes more than
:file:`tests/`, on the Saturday schedule and on a dispatch. ``publish-pages``
deploys every build but a pull request's and a dispatch's; a dispatch keeps its site
as the ``pages-html-<attempt>`` artifact. ``deploy-pages`` builds only on a result of
``success`` or ``skipped`` from ``gate``, the call to Unit Tests that runs only on the
schedule and a dispatch (`Project Pins`_): any other, the undocumented ``abandoned``
of a gate no runner acquired among them, holds the build (:issue:`567`).

**Read the Docs** builds each version from the :file:`.readthedocs.yaml` in its own
tree, installing as the Pages build does, and its ``stable`` from the ``stable``
branch (`Stable Branch`_); :file:`docs/source/conf.py` takes the canonical URL from
``READTHEDOCS_CANONICAL_URL``. A page's edit button edits ``develop`` on ``latest``, on
a tag other than a final or ``.postN`` release, and on a pull request, whose branch
Read the Docs does not expose; its own branch on a branch build other than ``latest``
and ``stable``, an ``rtd/<tag>`` one included; and ``main`` on the rest, as the owner
ruled on :issue:`232`. The owner ruled on :issue:`126` that it builds the existing
release tags too. :file:`tests/project/test_readthedocs_config.py` pins the
configuration.

**The version switch** under the sidebar brand opens the same page in another version:
``latest`` and the build's release on Read the Docs, and ``stable`` on the other host,
as GitHub Pages and Read the Docs' ``stable`` both serve ``main``'s build, as the owner
ruled on :issue:`231`. :file:`docs/source/conf.py` sets its ``html_context`` from
``READTHEDOCS_VERSION``, ``READTHEDOCS_VERSION_TYPE`` and
``READTHEDOCS_GIT_IDENTIFIER``, and :file:`tests/project/test_pages_versions.py` pins
it.
