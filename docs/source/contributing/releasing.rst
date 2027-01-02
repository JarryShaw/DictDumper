Release Process
===============

.. important::

   The **operational contract** for cutting a release: what a maintainer touches by
   hand, and what Create Release does on its own.

   **The manual steps are the central changelog pull request, the docs sweep, the
   version bump, the Conda Dry Run dispatch, the approval and, at a minor or major
   release, the test-suite audit, merging**
   ``develop`` **into** ``main`` **from a** ``merge/develop-X.Y.0`` **copy, opening
   the next line's milestone before the release is published and closing its own once
   it is.** A patch release adds turning ``PATCH_PLANNED`` off once it is published,
   unless another is planned. The bump moves ``dictdumper.__version__``, with
   :file:`CITATION.cff` to match (`The Version Bump`_); the bump's push starts Create
   Release once it passes Unit Tests on ``main``, as pushing the ``v*`` tag or
   dispatching :file:`.github/workflows/create-release.yml` on ``main`` does by hand
   (`Starting a Release`_); and a reviewer of the ``github-release`` environment
   approves the release once its test gate has passed and that commit's Python
   Compatibility run and Conda Dry Run, dispatched on ``main``, are green. Everything
   after that -- the GitHub Release, the PyPI, TestPyPI and Anaconda uploads, the
   ``conda-*`` tag -- the workflow produces. It always builds conda build ``0``, from
   the ``DICTDUMPER_BUILD`` its ``conda-build`` job sets.

.. _release-lines:

Release Lines
-------------

A minor release, ``X.Y.0``, opens a line, and its patch releases, ``X.Y.Z``, ship
fixes to it, plus the upkeep ``main`` needs to keep CI and the release running; a
feature waits for the next minor (PyPCAPKit's `issue 4398
<https://github.com/JarryShaw/PyPCAPKit/issues/4398>`__). A line is planned on its
milestone and its scope issue (:ref:`process`). ``main`` **is the released line, and**
``develop`` **carries only the next minor or major release** (:issue:`126`,
:issue:`613`): a fix to the released line or that upkeep merges to ``main``, and Sync
Develop merges ``main`` into ``develop`` (:doc:`workflows`); ``develop`` merges into
``main`` only at a minor or major release.

**A major release may bundle several changes.** 1.0.0 carries the fixes, the
infrastructure ported from PyPCAPKit and the raised Python floor together, as the
owner ruled on :issue:`126`, where PyPCAPKit keeps a major release to one change to its
core model.

A final release runs these steps in order (:issue:`126`):

#. **The release's other issues and pull requests close.**
#. **One central changelog pull request** carries the release's entries, in
   :file:`docs/source/changelog/<version>.rst`, with :file:`CHANGELOG.md` regenerated
   from the newest by ``python util/changelog_md.py``: feature pull requests carry
   none (``CONTRIBUTING.md``), and each one's entry, or each issue's for a pair, is
   folded into it once it merges (:doc:`maintenance`);
   :ref:`a direct change <maintenance-direct-changes>` may fix a nit in an entry the
   changelog already has, its wording or a claim the entry gets wrong (:issue:`319`).
#. **A docs sweep** runs once they have closed and before the bump: the documentation
   re-checked against the code and the rules on :ref:`documentation`.

   .. _sweep-rounds:

   It runs in rounds over the scope the release's scope issue sets, each on
   ``develop``'s tip, ``main``'s for a patch release, once the previous round's
   fixes have landed, and each reviewing those fixes too. The rounds end at the
   first one that finds nothing, or once two
   rounds in a row find only nits, whose nits are fixed before the release goes on
   (:issue:`550`). A finding is **substantive** when the package, CI, a workflow, a
   bot or the release does the wrong thing; when a user page, docstring or changelog
   entry states wrongly what a typical call does; when it is a security exposure; or
   when its fix needs the owner's decision or a change to the repository's settings.
   Any other finding, such as an edge case worded loosely, a comment, help text or a
   missing test pin, is a **nit**.
#. **At a minor or major release, a test-suite audit** runs in the docs sweep's rounds
   (:issue:`295`). Its changes land in ``develop`` before ``develop`` merges into
   ``main``: straight to it where :ref:`a direct change <maintenance-direct-changes>`
   is allowed, and through a pull request otherwise. Each keeps
   the coverage of every :mod:`dictdumper` module it touches, and drops a test only
   when a named mutation shows another still catches what it guarded.
#. **At a minor or major release,** ``develop`` **merges into** ``main``, once
   everything the scope issue lists as holding before that merge does. The merge's
   pull request is opened from ``merge/develop-X.Y.0``, a copy of ``develop`` kept at
   its tip until the merge; Milestone reads that name as ``develop``'s own
   (``ships_in_released_line`` in :file:`util/milestone.py`). The repository deletes
   a merged pull request's head branch, which removes the copy and leaves
   ``develop``, so nothing is deleted by hand (:issue:`311`).
#. **At a minor or major release, the next line's milestone opens** by hand unless
   it is open already, with that line's scope issue in it (:ref:`process`), before
   the release is published, since on publication the Project Status reconcile counts
   a line as started only once its milestone is open (``started_milestones`` in
   :file:`util/project_status.py`). Milestone creates none: once this line's closes,
   it gives new items the lowest open one above it (``target_milestone`` in
   :file:`util/milestone.py`).
#. **The version-bump push, which dates the release's changelog entry**
   (`The Version Bump`_), with the changelog pull request merged no later, **which
   starts Create Release once it passes Unit Tests, then a Conda Dry Run dispatch on**
   ``main`` **and, once its run and that commit's Python Compatibility run are green,
   the owner's approval** (`Starting a Release`_), since the start waits on Unit Tests
   alone.

   .. _release-freeze:

   **The release freeze** holds ``main`` from that push until Create Release has
   started and Conda Dry Run is dispatched: nothing else lands on it. Create Release
   ships the commit whose Unit Tests run started it, and Conda Dry Run builds
   ``main``'s tip at its dispatch, so a push before both either ships without the docs
   sweep or leaves the release's commit without its dry run. That commit's Unit Tests,
   Python Compatibility and Conda Dry Run runs must be green (`Starting a Release`_).
   If the bump leaves ``main`` red, reject the approval its run waits on, if it has
   one, since the next run on ``main`` waits behind it. The fix goes straight to
   ``main`` where it is :ref:`a direct change <maintenance-direct-changes>` and through
   a pull request otherwise, and the freeze restarts from that fix. Once the release
   has started and the dry run is dispatched, ``main`` moves freely: a release ships
   the commit its run was created for, however long its approval waits
   (`One Commit per Release`_), so a later push ships in the next one. Re-run a failed
   dry run rather than dispatching another, which would build the later tip.
#. **At a minor or major release, the line's milestone closes once the release is
   published** (:issue:`295`, :ref:`process`). The published release also dispatches
   the Project Status reconcile, which moves the next line's issues to *Todo*
   (:doc:`workflows`).
#. **At a patch release,** ``PATCH_PLANNED`` **in** :file:`util/milestone.py` **turns
   off once the release is published**, by a one-line commit to ``main``, unless
   another patch of the line is planned: ``main``'s next pull requests then take the
   next release's milestone, as their work ships there (PyPCAPKit's `issue 4265
   <https://github.com/JarryShaw/PyPCAPKit/issues/4265>`__, :ref:`process`). It was
   turned on as the patch's scope issue was filed.

The Version Bump
----------------

:file:`util/bump_version.py` bumps ``dictdumper.__version__``; its docstring is
the authority. It reads the current version from :file:`dictdumper/__init__.py`
through :mod:`ast` rather than by importing :mod:`dictdumper`, works out the next one
under :pep:`440` -- a ``devN``, pre-release or ``postN`` counter goes up by one, and a
final release gains ``.post1`` -- and then:

*  rewrites the ``__version__`` assignment, refusing, before anything is written, a
   rewrite that would not read back as the new version;
*  moves :file:`CITATION.cff`'s ``version`` and ``date-released`` fields, the latter
   to the bump's UTC date rather than the later publication date.

The bump moves no conda build number: Create Release always builds conda build
``0``, from the ``DICTDUMPER_BUILD`` its ``conda-build`` job sets and
:file:`conda/dictdumper/meta.yaml` reads (:issue:`378`).

**A new final release is a hand edit**, since the script takes no target version:
one commit sets ``__version__`` and moves :file:`CITATION.cff`'s ``version`` and
``date-released`` to match.
:file:`tests/project/test_bump_version.py`'s
``test_the_citation_file_names_the_packaged_version`` fails where the citation names
another version.

**The same commit dates the release's changelog entry**, which reads ``unreleased``
until then (:issue:`268`), with the commit's UTC date, as ``date-released``:

*  :file:`docs/source/changelog/<version>.rst`'s title goes from
   ``<version> -- unreleased`` to ``<version> -- YYYY-MM-DD``;
*  the version's line in :file:`docs/source/changelog.rst` goes from
   ``(unreleased)`` to ``(YYYY-MM-DD)``;
*  ``python util/changelog_md.py`` regenerates :file:`CHANGELOG.md` from the entry.

**The entry is dated before the tag**, since the release ships the tagged commit
(`One Commit per Release`_): the source distribution's :file:`CHANGELOG.md`, the tag's
Read the Docs build and the entry leading the release body all come from its tree.
:file:`tests/project/test_bump_version.py`'s
``test_the_citation_dates_its_version_as_the_changelog_does`` fails where the entry of
the version :file:`CITATION.cff` cites is not dated with its ``date-released``, and
``github``'s "Select release body" step warns, without failing, if its heading reads
``unreleased``.
:file:`tests/project/test_changelog_md.py` fails a half-dated one, where a version's
line is out of step with its page's title or :file:`CHANGELOG.md` is stale.

**An** ``X.Y.0`` **release's commit also moves the supported versions in**
:file:`SECURITY.md`: its ``current stable`` row names the new ``X.Y.x`` line, and its
``no longer patched`` row the line before it and older. A patch release leaves the
table as it is.

Starting a Release
------------------

**Create Release starts from** Unit Tests passing on a push to ``main``, a pushed
``v*`` tag, or a dispatch on ``main``, as
``gh workflow run create-release.yml --ref main``. Each chooses **which commit** to
release, not which version: ``version_check`` reads ``__version__`` from the run's
tree, and every tag and release name downstream comes from its ``DICTDUMPER_VERSION``
output.

*  **Unit Tests passing on a push to** ``main`` starts a ``workflow_run`` for the
   commit it tested, which goes ahead only while that commit is still ``main``'s tip;
   otherwise it skips, and the newer commit's own Unit Tests run starts another. It
   releases a ``v<version>`` not tagged yet, which ``github`` creates there once
   approved, so a version bump waits for the approval. Where ``v<version>`` is
   tagged already, at any commit, as on a push after a release that leaves
   ``__version__`` alone, the gate and every publisher skip, nothing asks for an
   approval, and ``release_status`` reports *Nothing to release*. Any other Unit
   Tests run, a pull request's, ``develop``'s or one that did not pass, skips every
   job at once.
*  **A tag push** releases the tagged commit, so name the tag ``v<version>``: a run
   whose ``v<version>`` tag is missing or names another commit fails in
   ``version_check``, before anything publishes.
*  **A dispatch** releases the tip of ``main`` it ran on, and ``github`` creates the
   ``v<version>`` tag there once approved. ``version_check`` fails a dispatch on any
   other ref, and one whose ``v<version>`` names another commit. One whose tag already
   names its commit runs as that tag's push would, approval included.

**Only one run creates the tag.** A ``workflow_run`` that goes ahead and a dispatch on
``main`` share ``main``'s concurrency group, so on one tip the later waits for the
earlier and then finds the tag it created.

**The tag** ``github`` **creates starts a run of its own**, since the release App's
token raises events, and ``unit-tests`` and ``github`` skip that run, as the run that
created the tag releases its commit: ``release_status`` reports *Nothing to release*.

**A** ``.devN`` **version releases nothing**: ``python-versions``, ``version_check``
and ``release_status`` run, every other job skips, and ``release_status`` reports
*Nothing to release*.

**The release test gate runs the full suite on** ``latest`` **alone**, so release a
commit whose Unit Tests and Python Compatibility runs on ``main`` are green.
``github`` asks for its approval only once the gate has passed, and every other
publisher waits on ``github``.

**Once the bump is on** ``main``, **dispatch Conda Dry Run there**, as
``gh workflow run conda-dry-run.yml --ref main``, **and approve the release of the
commit it ran on only once it is green**: Create Release builds and install-tests the
conda package only after the approval (:doc:`workflows`).

The Release Pipeline
--------------------

.. mermaid::

   flowchart TD
       accTitle: Create Release pipeline
       accDescr: Flowchart: a pushed v* tag, Unit Tests passing on a push to main, or a dispatch on main runs python-versions, version_check, the unit-tests release test gate and github, which creates the GitHub Release once approved in github-release. After github, pypi builds one py3-none-any wheel and the source distribution on latest and publishes them to PyPI, TestPyPI and the release assets, after which pypi-ktlo installs that wheel on each KTLO Python and uploads nothing, and tag pushes the conda tag, after which conda-build builds the one noarch package, conda-test installs it on each platform and Python, and conda publishes it to Anaconda and the release assets. After pypi and conda, release_status says why the run did or did not release.

       TAG["push: tag v*, Unit Tests passing on a push<br/>to main, or a dispatch on main"] --> PV["python-versions<br/>latest, the pypi-ktlo and conda-test matrices"]
       PV --> VC["version_check<br/>reads dictdumper.__version__"]
       VC --> UT["unit-tests, the release test gate<br/>Unit Tests with gate-only"]
       UT --> GH["github, approved in github-release<br/>the GitHub Release"]
       GH --> TG["tag<br/>the conda-&lt;version&gt;+0 tag"]
       GH --> PY["pypi, on latest<br/>one py3-none-any wheel and the sdist<br/>PyPI, TestPyPI, release assets"]
       PY --> PK["pypi-ktlo, per KTLO Python<br/>installs that wheel, uploads nothing"]
       TG --> CB["conda-build<br/>one noarch package"]
       CB --> CT["conda-test, per platform and Python<br/>installs the package"]
       CT --> CD["conda<br/>Anaconda, release assets"]
       PY --> RS["release_status<br/>why the run did or did not release"]
       CD --> RS

A transitive reduction: each job after ``unit-tests`` also needs ``version_check``
itself, and each after ``github`` but ``pypi-ktlo`` and ``conda-test`` needs
``unit-tests`` and ``github``; ``pypi``, ``pypi-ktlo``, ``conda-build`` and
``conda-test`` need ``python-versions``, ``conda`` needs ``conda-build`` and ``tag``, and
``release_status`` needs every job but ``python-versions`` and ``pypi-ktlo``, which no
job needs. ``python-versions`` skips a ``workflow_run`` that does not go
ahead, and so every job; a ``.devN`` version, and a ``workflow_run`` whose
``v<version>`` is tagged already, skip ``unit-tests`` and ``github``, and so every job
after them. No job's ``if:`` calls a status-check function but ``release_status``'s
``!cancelled()``, so GitHub's implicit ``success()`` holds each publisher until the
gate and the approval have both succeeded.

*  ``version_check`` reads ``__version__`` through :file:`util/bump_version.py`'s
   :mod:`ast` reader, and outputs it with whether it is a pre-release or a ``.devN``
   release, and its Anaconda label: ``dev`` for a pre-release, ``main`` otherwise. On
   a ``workflow_run`` its tag check outputs whether ``v<version>`` exists, at any
   commit, as ``DICTDUMPER_TAG_EXISTS``.
*  ``unit-tests`` calls Unit Tests with ``gate-only: true``, which runs its ``gate``
   job alone: the full suite on ``latest`` (:doc:`workflows`).
*  ``github`` creates the release ``DictDumper v<version>`` on the ``v<version>`` tag,
   a pre-release where the version is one. For a dispatch or a ``workflow_run`` it
   creates a missing tag through ``action-gh-release``'s ``tag_name``, with
   ``target_commitish`` the run's commit, never whatever ``main`` is by the approval.
   Where :file:`CHANGELOG.md`'s heading names this version, the entry leads the body;
   GitHub's generated notes follow, filed under :file:`.github/release.yml`'s
   categories, and are the whole body otherwise, with a warning. An undated entry,
   headed ``unreleased``, warns too.
*  ``tag`` runs :file:`util/release_tags.py` ``conda``, which tags the run's commit
   ``conda-<version>+0`` and pushes that tag alone through the maintenance deploy
   key. A ``conda-<version>+0`` already naming the commit gets a notice and no push;
   one naming another commit fails the job and is never moved.
*  ``pypi`` builds once, on ``latest``, the release's two files: one ``py3-none-any``
   wheel, which installs on every Python from the ``requires-python`` floor, the KTLO
   tier's included, and the source distribution (:issue:`639`). "Check the
   distributions" fails the job before any upload unless :file:`dist/` holds those
   two files alone.
   It publishes to PyPI and TestPyPI by trusted publishing, skipping
   files already there, a TestPyPI failure leaving the job green, and attaches the
   files to the release through :file:`util/release_upload.py`. The TestPyPI
   upload has a cap of its own, so a stalled one fails at it rather than cancelling
   the job before that attachment (:issue:`425`). Then, for each
   index, :file:`util/index_listed.py` reads its simple API, retrying briefly for
   its lag, and fails where it does not list each file by name, since skipping a
   file already there also passes a refused one (:issue:`230`); TestPyPI's
   check runs only after an upload that passed, and leaves the job green too,
   annotating a warning where PyPI's annotates an error.
   Both checks follow the GitHub upload, so an index the job cannot read fails
   the job without holding back that upload (:issue:`406`). A read's timeout
   holds for each address the index resolves to in turn, so a check's reads and
   waits share one deadline, past which the files are unchecked; each check's
   step has a cap a minute longer, and both caps fit inside the job's
   (:issue:`411`). Last, it uploads the wheel as an artifact named by attempt for
   ``pypi-ktlo``, a step with a cap of its own that leaves the job green.
*  ``pypi-ktlo`` installs ``pypi``'s wheel, building nothing (:issue:`639`), on each
   KTLO version Unit Tests' ``test-ktlo`` runs (:ref:`ktlo-tier`). It downloads the
   artifact by pattern and takes the highest attempt's up to the run's own, as
   ``conda-test`` takes its package (:issue:`443`), installs it in a venv of its
   own and checks, as ``conda-test`` does, that ``dictdumper`` imports at the
   version being released, under ``-I`` outside the checkout. It tests the install
   alone and uploads nothing, as the owner ruled on :issue:`638`: it names no
   environment, reads no secret, holds ``contents: read`` alone, and no job needs it,
   so it never holds the release. Each of its steps continues on error, and each
   before ``KTLO summary`` takes a cap; ``KTLO summary`` warns of each that failed,
   a leg below the checked-out ``requires-python`` skips by name, and an empty tier
   skips the job.
*  ``conda-build`` builds :file:`conda/dictdumper/` once, as build ``0`` of one
   ``noarch: python`` package, through :file:`util/release_conda.py`, on Ubuntu with
   ``latest`` as the recipe's host Python (:issue:`384`).
*  ``conda-test`` installs that package from a local channel beside conda-forge on
   conda's ``linux-64``, ``linux-aarch64``, ``osx-64``, ``osx-arm64`` and ``win-64``
   platforms, for each CPython of the ``conda`` matrix, the supported tier's, and
   checks that ``dictdumper`` imports at the version being released.
*  ``conda``, once every ``conda-test`` leg has passed, uploads the package to the
   ``jarryshaw`` channel under ``version_check``'s label, unless Anaconda already
   has it, and attaches it to the release. :file:`util/release_conda.py` reads
   whether Anaconda has it, retrying a read that fails as ``curl --retry 3`` would,
   within a deadline (:issue:`425`).
*  ``release_status`` posts one annotation from those jobs' results, through
   :file:`util/release_status.py`: the release complete, blocked before it started,
   blocked by the test gate, not completed, or nothing to release. A skip it cannot
   account for fails the run.

One Commit per Release
----------------------

**Every job releases the commit the run was created for**, however long ``github``
waits on its approval. Each but ``conda-test``, which installs ``conda-build``'s
package and checks nothing out, checks out ``github.sha`` rather than a branch or the
tag, and each publisher runs :file:`util/release_tags.py` before it publishes, as
``conda-build`` does before it builds: ``github`` and ``pypi`` check ``v<version>``,
``conda-build`` and ``conda`` that and ``conda-<version>+0``, and
``tag``'s ``conda`` command checks ``v<version>`` itself. The check fetches each tag
from ``origin`` afresh, so a tag moved while the run waited fails the job rather than
being published from. ``github`` checks before it creates the release because
``action-gh-release`` creates it on the existing ``v<version>`` wherever that tag
points. For a dispatch or a ``workflow_run``, that check passes a ``v<version>`` not
created yet, and a second, after the release, checks the tag it created. On a
``workflow_run`` the run's commit is the one Unit Tests tested, since the run goes
ahead only where that is ``github.sha``.

The Release App
---------------

**A release made with** ``GITHUB_TOKEN`` **starts no workflow**, so it would not fire
the ``release`` event Project Status on Release listens for (:doc:`workflows`), and
``GITHUB_TOKEN`` cannot be allowed to modify workflows, which GitHub requires of a
token creating a release whose target changes a workflow file. So ``github``'s "Mint
the release App's token" step mints a GitHub App token, with contents and workflows
write, scoped to this repository and revoked when the job ends, and "Create Release"
spends it. While ``vars.RELEASE_APP_CLIENT_ID`` is unset the step skips and
``GITHUB_TOKEN`` is spent instead.

One-time setup (:issue:`127`), which also serves the App's other jobs, Python
Versions', Issue and PR Kinds' and Sync Develop's ``pr`` and Stable Branch's
``mirror`` (:doc:`workflows`):

#. A GitHub App with the **Contents**, **Pull requests** and **Workflows** repository
   permissions at read and write, installed on this repository. Each job mints its
   token with only the scopes it needs: contents and workflows write for ``github``
   and ``mirror``, contents and pull requests write for Python Versions' ``pr`` and
   Issue and PR Kinds' ``pr``, and contents, pull requests and workflows write for
   Sync Develop's ``pr``.
#. The repository variables ``RELEASE_APP_CLIENT_ID``, the App's Client ID, and
   ``RELEASE_APP_BOT_ID``, its bot's user id
   (``gh api "/users/<app-slug>[bot]" --jq .id``), which Python Versions' and Issue
   and PR Kinds' ``pr`` write into the author email of their commits, and leave out
   while unset, and by which Create Release skips the App's push of a ``v*`` tag.
#. The release App as a bypass actor of the *release tags* ruleset, an entry of its
   own: for a dispatch or a ``workflow_run``, ``github``'s "Create Release" creates
   the ``v*`` tag with the token minted from ``RELEASE_APP_CLIENT_ID``, and the
   ruleset leaves creating one to its bypass actors (:doc:`workflows`). Another App on
   that list, the agent App included, does not stand in for it, nor does the
   ``GITHUB_TOKEN`` fallback, so a dispatch or a ``workflow_run`` without the entry is
   refused when it creates the tag. A tag push needs no bypass.
#. The App's private key as the ``RELEASE_APP_PRIVATE_KEY`` secret of each
   environment below, the same value in each, since an environment's secrets reach
   only the jobs naming it:

   *  ``github-release``, for ``github``, which reads it only once the release is
      approved;
   *  ``release-app``, for the other jobs, created with no required reviewer and its
      deployment branches limited to ``main``, where they run. Where it holds no key,
      or ``RELEASE_APP_CLIENT_ID`` is unset, each skips with a warning.

A refused release, a 404 or a 403 "Resource not accessible by integration", is
explained by "Explain a refused release" according to the token spent. For a final
release, delete any draft ``v<version>`` the refused run left before re-running
``github``: ``action-gh-release`` creates a final release as a draft and publishes it
in the same step, and a re-run would reuse the draft.

Environments and Credentials
----------------------------

Each publisher names an environment, and a credential stored in one reaches only the
jobs naming it: its publisher alone, but for ``conda-tag``, which Sync Develop's
``merge`` names too, to push ``develop`` with the same deploy key (:doc:`workflows`).
The release's approval is ``github-release``'s required reviewer, and no other
environment needs one.

.. list-table::
   :header-rows: 1

   * - Job
     - Environment
     - Credential
   * - ``github``
     - ``github-release``
     - ``RELEASE_APP_PRIVATE_KEY``, or ``GITHUB_TOKEN`` with ``contents: write``
   * - ``tag``
     - ``conda-tag``
     - ``DICTDUMPER_ACTIONS_DEPLOY_KEY``, the maintenance deploy key, which pushes;
       its ``GITHUB_TOKEN`` only reads
   * - ``pypi``
     - ``pypi``, the name PyPI's and TestPyPI's trusted publishers match
     - an OIDC token, and ``GITHUB_TOKEN`` with ``contents: write`` for the assets
   * - ``conda``
     - ``anaconda``
     - ``ANACONDA_TOKEN``, and ``GITHUB_TOKEN`` with ``contents: write`` for the
       assets

Settings no test can check (:issue:`426`):

*  **Create each environment before the first tag**, ``github-release`` with its
   required reviewer: an ``environment:`` naming one that does not exist creates
   it with no protection rules, and its job runs unapproved.
*  **Leave each one's** *Deployment branches and tags* **at** *No restriction*: these
   jobs run on the ``v*`` tag, and on ``main`` for a dispatch or a ``workflow_run``,
   and a policy not listing it fails the job rather than holding it for approval.
   ``conda-tag`` runs on ``main`` too, for Sync Develop's ``merge``, so it cannot take
   ``release-app``'s ``main``-only policy (`The Release App`_).

The Release's Documentation
---------------------------

No release job publishes the documentation. GitHub Pages republishes ``main``'s
build once the bump's push to ``main`` passes Unit Tests, so its ``versions.json``
may predate the tag, which the next publish lists: the next push to ``main`` or the
Saturday schedule. Read the Docs builds ``stable`` from the ``stable`` branch, which
Stable Branch keeps at ``main``'s head, and a final or ``.postN`` release's tag, once
it is pushed, as a version of its own. Until that build is done, ``stable``'s version
switch links a page Read the Docs does not have yet; a tag whose build fails is
listed in ``UNBUILT`` in :file:`util/pages_versions.py`
(:ref:`documentation-hosting`). Read the Docs' automation rule, which
``AUTOMATED_RELEASE`` in :file:`docs/source/conf.py` mirrors, builds no pre-release
or ``.devN`` tag, so one that is pushed joins ``UNBUILT`` too, or GitHub Pages'
version switch links it to a page Read the Docs never builds.

Precautions
-----------

**Recover a failed run by re-running its failed jobs**, not by deleting and
re-pushing its tag: a push of a tag that already names the commit changes nothing and
starts no run. Each job is safe to re-run:

*  ``github`` updates the release it made rather than making a second.
*  ``tag`` leaves a ``conda-<version>+0`` that already names the commit.
*  ``pypi`` skips the files PyPI and TestPyPI have, and ``conda`` the package
   Anaconda has.
*  :file:`util/release_upload.py` leaves a release asset already ``uploaded``, since a
   rebuild is not byte-identical, and replaces one in any other state.

**One run per tag at a time**, or on ``main`` for a dispatch or a ``workflow_run``
that goes ahead, a tagged version's included, never cancelled in progress, since a run
part-way through its uploads has to finish them. Only a dispatch on another ref and a
``workflow_run`` that skips every job at once, which release nothing, get a group of
their own, so neither displaces a run pending on ``main``.

**A release writes one ref, or two where** ``github`` **creates the** ``v*`` **tag.**
``tag`` pushes ``conda-<version>+0`` alone, and no job pushes a branch. A ``v*`` tag
pushed to start a release needs a bypass actor's push, and one ``github`` creates, on
a dispatch or a ``workflow_run``, goes through the release App, which needs a bypass
entry of its own (:doc:`workflows`).
