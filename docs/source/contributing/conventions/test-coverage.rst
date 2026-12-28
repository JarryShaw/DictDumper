.. _test-coverage:

Testing a Change
----------------

What the test suite has to prove, and what a change has to bring to it.
:doc:`../testing` has the commands.

Dumper Test Assertions
~~~~~~~~~~~~~~~~~~~~~~

Each format has a unit module of its own, :file:`tests/test_<format>_unit.py`, and
the base classes theirs, :file:`tests/test_dumper_unit.py` and
:file:`tests/test_xml_unit.py`, which construct a subclass defined in the test since
:class:`~dictdumper.dumper.Dumper` and :class:`~dictdumper.formats.xml.XML` are abstract.
:mod:`dictdumper.formats`, the format registry, has :file:`tests/test_formats_unit.py`.

*  **The golden files pin the exact text of JSON, PLIST and Tree.** ``check_golden``
   in :file:`tests/_support.py` dumps ``golden_blocks`` one call at a time and
   compares the file after each against :file:`tests/fixtures/<format>/`. After an
   intended output change, ``python -m tests._support`` rewrites them from the
   current dumpers; review the diff before committing it.
*  **Every other case reads the file back** where a reader exists, and compares
   values rather than text, so it holds for any equivalent layout: JSON and, a
   line at a time, JSONL through :mod:`json`, PLIST through :mod:`plistlib`, TOML
   through :mod:`tomllib` and YAML through PyYAML, each of which every value in
   ``ROUND_TRIP`` must survive unchanged. A case whose point is the written text is
   the exception: it compares that text, and its module's docstring names it. A
   reader that does not share the writer's code is the check that a closed cycle is
   not a shared error. Tree has no reader, so its cases compare text.
*  **A defect gets a test that names it**: the case cites its issue, as ``(#144)`` in
   the test's docstring, and asserts the behaviour the issue asks for.

Raising Coverage
~~~~~~~~~~~~~~~~

**Every change keeps or raises coverage, and each new test is shown to fail without
its fix, or to catch a named mutation where the behaviour already holds.** A test of a
fix that also passes on the unfixed tree cannot tell the fix from its absence, so it
pins nothing. For a fix, before handing the change over, take it out, run the new
test, put it back, and say that you did: in the pull request, or, for
:ref:`a direct change <maintenance-direct-changes>`, in its report to the coordinator.
Diff the committed fix from
the merge base, with three dots, against ``origin/<base>``, the branch the change
targets: a two-dot ``git diff origin/<base>`` also carries the commits the base has
and the branch lacks, as reverse deltas. The diff goes in the worktree's own git
directory, so parallel worktrees on one host never overwrite each other's. Each recipe
here starts at the worktree's top level, since ``git diff`` reads its pathspec
relative to the current directory and ``git apply`` skips the paths outside it.

.. code-block:: shell

   cd "$(git rev-parse --show-toplevel)"
   fix="$(git rev-parse --git-dir)/fix.diff"
   git diff origin/<base>...HEAD -- dictdumper/ > "$fix"
   git apply -R "$fix"
   python -m pytest tests/test_<name>_unit.py -q    # must fail
   git apply "$fix"
   python -m pytest tests/test_<name>_unit.py -q    # must pass

A pin under :file:`tests/project/` proves the same against the base branch's tree,
exported with ``git archive``, since what it pins is usually text rather than
:file:`dictdumper/`.

**A test of behaviour that already holds has no fix to take out, so it is shown to
catch a named mutation instead** (:issue:`365`): a deliberate break in what the test
pins, as in :doc:`the release's test-suite audit <../releasing>`. The test fails on
the mutated tree and passes on the unmutated one. Report both runs where the
fail-without-fix proof goes, naming the mutation. With the change committed, make
the break in a tracked file, since ``git diff`` leaves out a new one, then:

.. code-block:: shell

   cd "$(git rev-parse --show-toplevel)"
   mutation="$(git rev-parse --git-dir)/mutation.diff"
   git diff > "$mutation"
   python -m pytest tests/test_<name>_unit.py -q    # must fail
   git apply -R "$mutation"
   python -m pytest tests/test_<name>_unit.py -q    # must pass

The Coverage Floor and the No-Drop Gate
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

**Coverage has one floor, and must not drop.** The owner ruled for both on
:issue:`126`, and :issue:`150` set them:

*  **The floor** is ``fail_under = 100`` in :file:`pyproject.toml`'s
   ``[tool.coverage.report]``. The ``coverage`` job in
   :file:`.github/workflows/unit-tests.yml` fails a total below it. There is no
   per-module floor.
*  **The no-drop gate** is that job's ``Compare with the base`` step, on the
   workflow's own pull request run: it measures the merge commit's first parent as
   ``test`` measured the head, and fails a lower total.

Both gate through ``Required checks passed``. Locally, measure with ``coverage run``,
which reads :file:`pyproject.toml`'s ``[tool.coverage.*]``, and narrow at report time:

.. code-block:: shell

   python -m coverage run -m pytest tests/test_<format>_unit.py -q
   python -m coverage report --include='dictdumper/formats/<format>.py'

Adding a Dumper
~~~~~~~~~~~~~~~

A new format brings, on top of the fail-without-fix proof above, a unit module
:file:`tests/test_<format>_unit.py` that pins its exact text, either with golden
files under :file:`tests/fixtures/<format>/` from ``GOLDEN_FORMATS`` in
:file:`tests/_support.py` or, as JSONL, TOML and YAML do, with a layout test of its
own; a read-back through the format's standard reader where one exists; and its
class in the signature checks of :file:`tests/test_package_unit.py`
(:ref:`public-signatures`). A built-in one also takes its name in ``BUILTIN`` in
:mod:`dictdumper.formats` and in :file:`pyproject.toml`'s ``dictdumper.formats``
entry points, which :file:`tests/test_formats_unit.py` holds equal.
