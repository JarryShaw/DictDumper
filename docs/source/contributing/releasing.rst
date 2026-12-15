Release Process
===============

.. important::

   The **operational contract** for cutting a release: what a maintainer touches by
   hand, and what Create Release does on its own.

   **The manual steps are the version bump and the tag.** The bump moves
   ``dictdumper.__version__``, with :file:`CITATION.cff` and :file:`conda/build`
   to match (`The Version Bump`_), and pushing the ``v*`` tag starts
   :file:`.github/workflows/create-release.yml`. Everything after it -- the GitHub
   Release, the PyPI, TestPyPI and Anaconda uploads, the ``conda-*`` tag -- the
   workflow produces.

.. _release-lines:

Release Lines
-------------

A minor release, ``X.Y.0``, opens a line, and its patch releases, ``X.Y.Z``, ship
fixes to it. A line is planned on its milestone and its scope issue
(:ref:`process`). ``main`` **is the released line, and** ``develop`` **carries the
next release** (:issue:`126`): a fix merges to ``main``, and Sync Develop merges
``main`` into ``develop`` (:doc:`workflows`).

**A major release may bundle several changes.** 1.0.0 carries the fixes, the
infrastructure ported from PyPCAPKit and the raised Python floor together, as the
owner ruled on :issue:`126`, where PyPCAPKit keeps a major release to one change to its
core model.

A final release runs these steps in order, as 1.0.0's scope issue lists them
(:issue:`126`):

#. **The release's other issues and pull requests close.**
#. **One central changelog pull request** carries the release's entries, in
   :file:`docs/source/changelog/<version>.rst`, with :file:`CHANGELOG.md` regenerated
   from the newest by ``python util/changelog_md.py``: feature pull requests carry
   none (``CONTRIBUTING.md``), and each one's entry is folded into it once it merges
   (:doc:`maintenance`).
#. **A docs sweep** runs once they have closed and before the bump: the documentation
   re-checked against the code and the rules on :ref:`documentation`.
#. **At a minor or major release,** ``develop`` **merges into** ``main``, once
   everything the scope issue lists as holding before that merge does.
#. **The version-bump push** (`The Version Bump`_), with the changelog pull request
   merged no later, **then the owner's tag** (`Starting a Release`_).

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
   to the bump's UTC date rather than the later publication date;
*  resets :file:`conda/build`, the conda build number, to ``0``.

**A new final release is a hand edit**, since the script takes no target version:
one commit sets ``__version__``, moves :file:`CITATION.cff`'s ``version`` and
``date-released`` to match, and checks that :file:`conda/build` reads ``0``.
:file:`tests/project/test_bump_version.py`'s
``test_the_citation_file_names_the_packaged_version`` fails where the citation names
another version.

Starting a Release
------------------

**Pushing a** ``v*`` **tag starts Create Release**, its one trigger. The tag chooses
**which commit** to release, not which version: ``version_check`` reads
``__version__`` from the tagged tree, and every tag and release name downstream comes
from its ``DICTDUMPER_VERSION`` output. So name the tag after the version.

**Create Release runs no tests and waits for no approval**, so tag a commit whose
Unit Tests and Python Compatibility runs on ``main`` are green.

The Release Pipeline
--------------------

.. mermaid::

   flowchart TD
       TAG["push: tag v*"] --> VC
       TAG --> PV
       VC["version_check<br/>reads dictdumper.\_\_version\_\_"]
       PV["python-versions<br/>the pypi and conda matrices"]
       VC --> GH["github<br/>the GitHub Release"]
       VC --> TG["tag<br/>conda/build at 0,<br/>the conda-&lt;version&gt;+0 tag"]
       GH --> PY["pypi, per Python<br/>PyPI, TestPyPI, release assets"]
       PV --> PY
       GH --> CD["conda, per platform and Python<br/>Anaconda"]
       TG --> CD
       PV --> CD

A transitive reduction: ``pypi`` and ``conda`` also need ``version_check``, which
``github`` already implies.

*  ``github`` writes the release notes with ``Bullrich/generate-release-changelog``,
   and creates or updates the release ``DictDumper v<version>``, a pre-release where
   the version is one.
*  ``tag`` commits :file:`conda/build` reset to ``0``, a no-op after a bump, then cuts
   ``conda-<version>+0``, force-pushing it so a retried run can recreate it.
*  ``pypi`` builds from the ``v<version>`` tag on each Python of the ``pypi`` matrix,
   every CPython and PyPy in :file:`.github/python-versions.toml`.
   :file:`util/wheel_rename.py` retags each wheel for that interpreter, and only one
   leg keeps the source distribution. It publishes to PyPI and TestPyPI by trusted
   publishing, skipping files already there, and attaches the files to the release.
*  ``conda`` builds :file:`conda/dictdumper/` from the ``conda-<version>+0`` tag on
   macOS and Ubuntu for each CPython of the ``conda`` matrix, and uploads it to the
   ``jarryshaw`` channel, labelled ``dev`` for a pre-release and ``main`` otherwise.

The Release's Documentation
---------------------------

No release job publishes the documentation. GitHub Pages republishes ``main``'s
build on the bump's push to ``main``, and Read the Docs builds ``stable`` from the
``stable`` branch, which Stable Branch keeps at ``main``'s head
(:ref:`documentation-hosting`).

Precautions
-----------

**Recover a failed run by re-running its failed jobs**, not by deleting and
re-pushing its tag: a push of a tag that already names the commit changes nothing and
starts no run. ``pypi`` skips files PyPI already has, ``github`` updates the existing
release, and ``tag`` recreates its tag.

**A release is not read-only on the repository.** ``tag`` pushes with the
``DICTDUMPER`` token, so a :file:`conda/build` that did not read ``0`` gains a commit,
beside the ``conda-*`` tag every run cuts.
