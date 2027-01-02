.. _process:

Running the Repository
----------------------

The rulings on running the repository -- which Pythons it supports, what the issue
and pull request labels mean, how a changelog page groups its entries, and how the
branches, milestones and project board are kept. Each is **paraphrased rather than
quoted**; the issue named beside it, or the pull request whose review gave it, holds
the original wording.

Supported Pythons
~~~~~~~~~~~~~~~~~

**DictDumper supports the Pythons that are not end-of-life**: CPython 3.11 to 3.15
and PyPy 3.12 (:issue:`126`). **It installs on every Python from the oldest whose
parser reads its code**, 3.8, with :mod:`dictdumper.utilities.compat` porting what an
older standard library lacks, rather than giving up the newer grammar or features the
code uses (:issue:`639`). An older interpreter installs ``dictdumper<1``.

:file:`.github/python-versions.toml` lists the versions CI runs, in two tiers. The
supported tier blocks, and is what the classifiers claim. The KTLO tier holds every
end-of-life CPython version at or above ``requires-python`` with a stable setup-python
build on a hosted Ubuntu image, in legs that never block (:issue:`638`), so it follows
the floor. A version without one for every image ``ubuntu-latest`` may mean names the
newest image that has one as its ``runner``, which its legs run on (:issue:`639`). A
PyPy version is KTLO where it is at or above ``requires-python``, is not in PyPy's
newest stable release, and has a stable Linux x64 build. Python Versions proposes
each change (:doc:`../workflows`).

Issue and Pull Request Labels
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

**Almost every label is applied by hand**, so a label is generally a statement
someone made rather than a value derived from the change. That matters most for the ``review:`` family
below: such a label records that a verdict was given, not the evidence for it.

Some paths are automated, and a label they set has had no human judgement behind it:

*  **Dependabot** puts ``dependencies``, ``python`` and ``github_actions`` on its own
   pull requests: :file:`.github/dependabot.yml` configures the ``pip`` and
   ``github-actions`` ecosystems and no ``labels:`` key, so each update takes
   Dependabot's defaults -- ``dependencies`` always, with ``python`` on a ``pip``
   update and ``github_actions`` on a workflow update. PyUp opens no pull requests
   here: :file:`.pyup.yml` sets ``update: False``.
*  **The issue templates** apply an issue-kind label from their front matter, before
   anyone reads the issue -- :file:`.github/ISSUE_TEMPLATE/bug_report.md` carries
   ``labels: bug`` and :file:`.github/ISSUE_TEMPLATE/feature_request.md` carries
   ``labels: enhancement``. So ``bug`` and ``enhancement`` on a template-opened issue
   are defaults rather than assessments.

The groups below stack rather than compete: a pull request carries one from the
first group, unless it is Dependabot's, and as many of the rest as apply. The
repository also has GitHub's own defaults, ``duplicate``, ``invalid``, ``wontfix``,
``help wanted`` and ``good first issue``. An issue closed as unnecessary takes
``invalid``, or the nearest that applies, rather than ``bug``, since it was not a
defect.

**Type -- what kind of change it is.** Each corresponds to the subject prefix of the
commit (``CONTRIBUTING.md``), so on a pull request whose subject carries a type the
label and the message agree by construction, Dependabot's pull requests aside:

.. list-table::
   :header-rows: 1
   :widths: 22 78

   * - Label
     - Applies to
   * - ``feat``
     - a new capability
   * - ``fix``
     - a defect repaired
   * - ``refactor``
     - restructuring for its own sake -- neither a fix nor a new capability
   * - ``perf``
     - a performance improvement
   * - ``docs``
     - documentation only
   * - ``test``
     - tests added or corrected
   * - ``ci``
     - CI or workflow configuration
   * - ``chore``
     - packaging, tooling and repository hygiene, with no library behaviour change
   * - ``release``
     - version bumps and distribution rollups

.. note::

   ``build`` has no row, as no subject here takes it. Dependabot's subjects read
   ``chore(deps):`` or ``chore(deps-dev):``, prefixes of its own choosing, as
   :file:`.github/dependabot.yml` sets no ``commit-message``. Its pull requests take
   no type label, only ``dependencies`` and their ecosystem's label (*Scope*,
   below), so the generated release notes file them under *Dependencies*
   (:file:`.github/release.yml`). A packaging change of our own is ``chore``.

**Issue kind**, for issues rather than pull requests: ``design`` marks a pattern being
decided rather than a defect or a request, alongside ``bug``, ``enhancement`` and
``question``.

**State -- what is happening to it now.** An open issue carries one of these, so its
status is readable without opening it:

*  ``pending`` -- accepted and unstarted: nobody is on it and nothing blocks it. The
   default for a freshly filed issue, and what ``wip`` reverts to if the work is
   abandoned without the issue being closed.
*  ``wip`` -- in flight: a covering pull request is open, or an agent is on it.
*  ``blocked`` -- waiting on one of these, which the last comment states as a
   *checkable* condition, a command someone else can run and get an answer from:

   *  **a release**: ``gh release view vX.Y.Z`` succeeds;
   *  **another issue or pull request landing**: the issue closed as completed, or
      the pull request merged;
   *  **a third-party condition**, such as a dependent's release reaching PyPI.

*  ``needs: decision`` -- waiting on the owner, and on nothing else.

They are **mutually exclusive**, so moving between them is a swap rather than an
addition. The one legal pair is ``wip`` with ``needs: decision``, when the bulk of an
issue is being worked and one sub-question is held for the owner. ``pending`` exists
because an unlabelled issue cannot tell *accepted but untouched* from *nobody has
looked at the labels*; an open issue with no state label is a gap to close.

**Review -- the cross-review verdict on the current patch.** Separate from CI, which
has a status of its own. ``review: pending`` means no verdict **and nobody producing
one** -- never reviewed, the patch changed since the last verdict, or a review ended
without one; ``review: running`` means a cross-review is in flight against this head;
``review: good-to-go`` and ``review: needs-changes`` are the verdicts. A verdict is
keyed on the pull request's patch, as ``git patch-id --stable`` identifies it: a push
that leaves the id unchanged, such as a rebase or a branch update, keeps the verdict,
and one that changes it resets the label, since a verdict that outlives the patch it
was given on is worse than none (:issue:`358`). The reset is to ``review: running``
where a review of the new patch has begun and is still in flight, as a fix round's
delta review is from its first sha until it ends, and otherwise to
``review: pending`` until a re-review is dispatched. ``review: running`` keeps a sweep
from dispatching a second reviewer on top of one already at work. It is not a verdict,
so a push while it runs returns the label to ``review: pending`` whatever the patch,
and the next review is dispatched on the new head. A review whose reviewer ended
without a verdict, or was stopped past its budget, returns the label to
``review: pending`` too, so one is dispatched afresh on the head. During a fix round
the label stays the verdict the round began from, not ``review: running``, even once
its delta review has ended, and the squash folds the commits under review, with any
the round added after that review began, into the new head, so ``review: running``
then covers that head while that review is still in flight. A delta verdict that lands
before the squashed push is held for it, and the label goes straight to that verdict
where the pushed patch's ``git patch-id --stable`` matches the reviewed stack's. Where
it does not, or the delta review ended without one, the push takes
``review: pending``, so the next wave reviews the pushed head. A delta verdict that
lands after the push takes the label by the same test, as does the verdict of a pull
request's first cross-review, begun on a sha its pushed head may have moved past;
where the patch does not match, the label goes to ``review: pending``, so the next
wave reviews the head.

**Scope.** ``dependencies``, ``python`` and ``github_actions`` say which files a pull
request updates. They are Dependabot's default labels on its own pull requests, and
hand-applied on any other.

The ``breaking`` Label
~~~~~~~~~~~~~~~~~~~~~~

``breaking`` is **additive** -- it goes on alongside the type label, never instead of
it, and marks a change to public-facing behaviour or API. The question it answers is
not "how big is this change" but **"can a caller observe the difference without
changing their code"**.

A breaking change's commit carries the mark too: its subject is ``type(scope)!:``,
with one ``BREAKING-CHANGE:`` footer per break (``CONTRIBUTING.md``'s *Format of the
Commit Message*).

**1.0.0 takes breaking changes**, ruled on :issue:`126`. For example, the Python
floor rises (:issue:`129`), ``VueJS``, deprecated since 0.8.0, is removed
(:issue:`134`), :class:`~dictdumper.dumper.Dumper` and
:class:`~dictdumper.formats.xml.XML` become abstract (:issue:`135`), every dumper
takes a closed keyword set with ``name`` keyword-only (:issue:`136`,
:ref:`public-signatures`), and each dumper's ``__type__`` becomes a registry mapping
a type to its encoder or writer (:issue:`165`). The full list is the *Breaking
Changes* section of :doc:`1.0.0's changelog </changelog/1.0.0>`. A change to what a
dumper writes for an input it already accepted is breaking too, as PLIST writing a
``None`` rather than dropping it (:issue:`138`).

**Changing which of two refusals a call meets first is not breaking**, though a caller
sees another raise, since the call fails before the change and after it: a
:func:`~dictdumper.formats.register_dumper` call whose ``format`` is no :class:`str`
and whose ``dumper`` is no :class:`~dictdumper.dumper.Dumper` subclass. Ruled in
review of PyPCAPKit's `pull request 3823
<https://github.com/JarryShaw/PyPCAPKit/pull/3823>`__ (`issue 3816
<https://github.com/JarryShaw/PyPCAPKit/issues/3816>`__).

When a pull request's prose and its label disagree, settle it on what a caller can
observe, and fix whichever of the two is wrong.

Changelog Entry Granularity
~~~~~~~~~~~~~~~~~~~~~~~~~~~

**A release page groups its entries in sections by kind**, in this order:
*Breaking Changes*, *Added*, *Fixed*, *Documentation*, *Packaging* and *Project
Infrastructure*, leaving out any that would be empty. A small page, such as a patch
release's, may keep the flat bullets led by their kind (``* **Fixed** --``) that
0.8.5's page uses. PyPCAPKit groups a large page by top-level module, but
DictDumper's package is too flat for module sections to add anything; ruled in
review of :pr:`269` (:issue:`268`).

Branches
~~~~~~~~

``main`` is the released line and the default branch, and ``develop`` carries only
the next minor or major release (:issue:`126`, :issue:`613`). **A patch release,**
``X.Y.Z``, **ships fixes to the released line, plus the upkeep** ``main`` **needs to
keep CI and the release running**, and that work targets ``main``, through a pull
request or a direct push; **everything else, a feature included, targets**
``develop`` for the next minor, ``X.Y.0``, or major, ``N.0.0``, release (PyPCAPKit's
`issue 4398 <https://github.com/JarryShaw/PyPCAPKit/issues/4398>`__). ``develop``
merges into ``main`` only at a minor or major release (:ref:`release-lines`), and
Sync Develop merges ``main`` into ``develop`` after every push to ``main``
(:issue:`158`, :doc:`../workflows`).

**A pull request into** ``develop`` **is linked to its issues, and they are closed,
by hand.** GitHub acts on a closing keyword only in a pull request into the default
branch, so one into ``develop`` creates no link and closes nothing. Each issue is
linked as the pull request opens and closed as completed once it merges
(:doc:`../maintenance`).

Milestones and the Project Board
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

**Milestones are release lines**, titled by minor version (``DictDumper v0.8``,
``DictDumper v1.0``). A milestone collects the work of its line, its ``X.Y.0`` and
the patch releases after it. Milestone sets each item's as it opens, reopens and
closes, by the rule in :file:`util/milestone.py`'s docstring (:issue:`157`,
:doc:`../workflows`). **While a patch release of the released line is planned, a
pull request into** ``main`` **and the issues it closes take that line's milestone**,
the one ``main``'s ``__version__`` names; **while none is, they take the one every
other item takes**, since their work ships in the next release through Sync Develop
(PyPCAPKit's `issue 4265 <https://github.com/JarryShaw/PyPCAPKit/issues/4265>`__).
``PATCH_PLANNED`` in :file:`util/milestone.py` records which: a one-line commit to
``main`` turns it on as the patch's scope issue is filed, and :ref:`the release
steps <release-lines>` turn it off once that patch is published, unless another is
planned. A manual run is a dry run, reporting what a backfill would change, unless
its ``dry_run`` input is unticked. A backfill takes the items without one above the
bound that file's ``backfill_bound`` draws at the previous release, and none where
no release precedes; a pull request into ``main`` among them brings the issues it
closes while a patch is planned, as a run on it does, even one at or below the bound
or holding a milestone. The workflow never creates a milestone: opening the next
line's is a release step done by hand.

**The scope issue is the line's plan**: ``release: X.Y.0 scope``, in the milestone,
listing the owner's rulings for the line and its closing steps. 1.0.0's is
:issue:`126`. Its milestone closes once that release is published (:issue:`295`).
A patch release's scope issue is ``release: X.Y.Z scope``, in its line's milestone.

**The project board records state that the labels drop.** The state labels are
stripped when an item closes, so they say only what is live. The `DictDumper project
<https://github.com/users/JarryShaw/projects/3>`__ keeps a *Status* per item that
outlives the close. **The labels stay authoritative**: where Status and a label
disagree, the label wins and Status is corrected. Project Status derives it on every
label change, open, reopen and close, on a draft pull request marked ready for review,
on an issue's milestone being set or removed or its status changing, and nightly,
first match winning (:issue:`157`):

======================  ======================================================================
Status                  When
======================  ======================================================================
*Done*                  the item is closed or merged
*Needs decision*        it carries ``needs: decision``
*Blocked*               it carries ``blocked``
*In review*             it is an open pull request, or an issue linked to one ready for review
*WIP*                   it carries ``wip``
*Pending*               anything else open
======================  ======================================================================

**Each open issue's own status is derived the same way.** GitHub moves it on a linked
pull request but never on a label or a milestone, so the same runs set it, first
match winning:

==============  ================================================================
Issue status    When
==============  ================================================================
*In review*     a linked pull request is open and not a draft
*In progress*   it carries ``wip``, or a linked pull request is an open draft
*Todo*          it carries ``pending``, or its milestone has started
*Backlog*       anything else open
==============  ================================================================

**A milestone has started** when it is open and every milestone below it, open or
closed, has its ``vX.Y.0`` tag, so a closed line without its tag holds back every
line above it (:issue:`128`). A closed issue's status is never written.
``status_for`` and ``issue_status_for`` in :file:`util/project_status.py` apply the
tables, which its docstring repeats.

**Milestone and Project Status depend on a repository Actions policy** allowing
``pull_request_target`` for them (:issue:`127`): without it their runs on that event
end ``startup_failure`` with no jobs. The policy lists the events it allows, so a
trigger added to either file is blocked until the policy lists it too, and a published
release reaches Project Status as a dispatch from Project Status on Release rather
than as a ``release`` trigger.

Link neither the board nor a milestone from docstrings, code comments or Markdown
files: both are tracking metadata that changes as work moves.
