.. _documentation:

Writing the Documentation
-------------------------

Rules for the documentation itself: the reStructuredText under :file:`docs/source/`,
the :mod:`dictdumper` docstrings the API reference renders from, and the Markdown
files outside it. As on :ref:`process`, every ruling is **paraphrased rather than
quoted**.

Concision
~~~~~~~~~

**Every page, docstring and comment is as short as it can be while staying
accurate.** Cut restatement, hedging, narration, and any sentence that would survive
deletion unnoticed; keep the specific fact, name and reference. Where the content is
structure or a run of parallel items, a diagram (`Diagrams`_) or a table says it in
less. This reaches the Markdown documents and every code comment too.

**Cut timed context** -- when a thing changed and what it used to do -- everywhere but
version-bounded prose: changelog entries, breaking-change and deprecation notes, and
the version directives. **Keep a design decision**: where a reader would otherwise
undo a deliberate choice, its reason is tightened rather than removed.

Heading Case and Shape
~~~~~~~~~~~~~~~~~~~~~~

**Title Case, and short.** Sentence case is only for a heading that genuinely is a
sentence, and a sentence should rarely be a title at all. Title Case is the
conventional kind: ``a``, ``an``, ``the``, ``and``, ``or``, ``of``, ``in``, ``for``
and ``to`` stay lowercase unless they lead, as in *Issue and Pull Request Labels*.

**Casing is the easy half.** A correctly cased heading still breaks the rule if it is
a clause. A **finite verb** makes a heading a sentence and earns a rewrite; a gerund or
infinitive phrase is a noun phrase and needs only re-casing, so *Running the tests*
becomes *Running the Tests*. A heading must also describe its section; check that on
any rewrite.

**A module docstring's** ``=`` **title underline runs six past the title**, as every
module under :file:`dictdumper/` has it:

.. code-block:: python

   """Base Dumper
   =================

   """

Renaming a Heading
~~~~~~~~~~~~~~~~~~

**Re-measure the underline against the new text.** A case flip usually keeps the
length; a rewrite rarely does.

**A heading is a link target, so a rename is a repository-wide sweep**, not a
:file:`docs/source/` one: ``.rst`` prose, ``:ref:`` and ``:doc:`` link text, toctree
entries, implicit ```Text`_`` references, :mod:`dictdumper` docstrings,
:file:`tests/` and the Markdown files. **Derive the old headings from the pre-change
file, not from the diff**, which drops any heading whose underline is outside the
hunk.

The Docs build job in :file:`.github/workflows/unit-tests.yml` runs Sphinx with
``-W -n``, so a dead cross-reference in rendered text fails it. Nothing catches a
stale name in a Markdown file, a test or a comment, nor the prose around a renamed
heading, such as a following *it* left without its antecedent.

Diagrams
~~~~~~~~

**Draw the structure, and keep the prose beside it short.** A pipeline, a hierarchy, a
dispatch chain, a lifecycle or a decision procedure gets a diagram rather than ASCII
art, even where its paragraph reads well, since a graph reads faster. Within these
bounds:

*  **A short sequence does not earn a graph.** Two steps read well as a sentence.
*  **A rationale stays prose.** A diagram carries structure and sequence, not *why* a
   choice was made.
*  **Do not redraw a graph another page already has.**
*  **Every node and edge traces to the code or to the page**, so `Accuracy`_ applies
   to each.

**Neither Mermaid nor draw.io is the default**: draw each diagram in whichever lays
its shape out better, judged on the render. Ruled by the owner on :issue:`148`, with
draw.io optional rather than required. What each does well:

*  **Mermaid** sits inline in the source, diffs as text, renders in GitHub issue and
   pull request prose too, and links a node to a page on the built site, which an SVG
   embedded as an image cannot, so **a diagram whose nodes link to pages stays
   Mermaid**. The flows on :doc:`../releasing`, :doc:`../maintenance` and
   :doc:`../workflows` are Mermaid; the write cycle on the :doc:`front page </index>`
   is draw.io.
*  **draw.io** lays a diagram out precisely and carries many components, dense
   cross-links and architecture views, and it renders where Mermaid does not: PyPI
   shows a Mermaid block in the README as code, so a README diagram is a draw.io
   export. It takes the styling of Mermaid's themes, so the two kinds look alike, as
   the owner ruled on :issue:`246`: the source and its SVG export in the ``default``
   theme, and a dark twin in the ``dark`` one, which the docs render under furo's
   dark mode. Commit the source as
   :file:`docs/source/_static/diagrams/<name>.drawio` beside its SVG export
   :file:`<name>.svg`, and its dark twin, the same file recoloured on no backdrop, as
   :file:`<name>-dark.drawio` beside :file:`<name>-dark.svg`. Re-export both after
   every edit, each including an uncompressed copy of its source (:issue:`298`).
   Fix both ends of every link with ``exitX``, ``exitY``, ``entryX`` and ``entryY``, as
   the test matches each export's links to those ends and fails an auto-routed link.
   A page shows both exports as two ``.. image::`` directives with the same ``:alt:``
   saying what it shows, ``:class: only-light`` and then ``:class: only-dark``, so
   furo shows one per mode; a ``.. figure::`` pair takes ``:figclass:`` instead, so
   one caption shows. A README image is an absolute raw URL on ``main``, since PyPI
   resolves no relative path and should show released files (:issue:`291`), and a
   diagram there is a ``<picture>`` whose ``(prefers-color-scheme: dark)``
   ``<source>`` is its twin: GitHub follows it, and PyPI drops it for the ``<img>``.
   :file:`tests/project/test_docs_diagram_sources_unit.py` pins these rules
   (:issue:`167`), and fails on a file without its pair or its twin, an export
   not drawing its source's cells or not carrying an uncompressed copy of its
   current source, a cell or an export styled off its theme, and a twin that
   changes more than colours or is shown alone, out of order or under another
   ``:alt:``. A README link to a repository file is an
   absolute ``blob/main`` URL too, for the same reasons, and
   :file:`tests/project/test_docs_diagram_sources_unit.py` fails on a relative link,
   one off ``main`` and one naming no file (:issue:`272`, :issue:`291`).

**The logo is the owner's artwork, not a diagram**: :file:`docs/DictDumper.svg` and its
PNG, :file:`docs/DictDumper.png`, sit outside the draw.io, source and dark-twin rules
above (:issue:`579`).

**Every diagram is vertical**, of either kind, because a horizontal one renders too
small to read. Vertical means the flow runs top to bottom. Where a vertical layout
runs wide or piles up its labels, regroup it, break its long labels or split it --
never turn it on its side. **In Mermaid**, that means:

*  A flowchart is ``flowchart TD`` or ``flowchart TB``, and so is every subgraph in
   one. A subgraph with no edge to a node outside it takes the other direction unless
   it sets its own, so it sets ``direction TB``.
*  A state diagram is ``stateDiagram-v2`` with ``direction TB``.
*  A sequence diagram is allowed only while its participants are few, since they lay
   out side by side; ``wrap: true``, ``width`` and ``actorMargin`` in its front matter
   wrap its messages between narrow participants.
*  A layout that runs wide stacks siblings with an invisible link (``A ~~~ B``),
   groups nodes in subgraphs, breaks a long label with ``<br/>`` or lowers
   ``nodeSpacing`` in the front matter. In a top-down flowchart, the ``dagre`` layout
   ranks a node from the nodes below it, so a short chain of invisible links sinks to
   the bottom: every chain in a grid ends on its bottom row.
*  A subgraph title wraps at 200 pixels and clips past its first line. A longer one
   sets ``themeCSS: ".cluster-label div { max-width: none !important; }"`` in the
   front matter.

:file:`tests/project/test_docs_mermaid_layout_unit.py` holds every flowchart,
subgraph and state diagram to the directions above.

The rest of the Mermaid mechanics:

*  **A diagram is a bare** ``.. mermaid::`` **with no directive options.** Leave the
   sizing and layout to :file:`docs/source/conf.py`. Its ``mermaid_init_config`` sets
   the dagre layout and the classic look for every diagram. Each diagram type reads its
   own copy of the rest: ``useMaxWidth`` is off for flowchart, state and sequence
   diagrams, so a diagram renders at its own size, and flowchart and state labels wrap
   at 200 pixels (``wrappingWidth``) with no minimum node width (``minNodeWidth``). A
   new diagram type needs its own entry there.
*  **Mermaid is pinned** by ``mermaid_version`` in :file:`docs/source/conf.py`
   (:issue:`234`), so a bump re-checks every diagram under the new release.
*  **Quote a node label whose text Mermaid would otherwise parse**, and leave a bare
   identifier bare. A graph whose labels are prose quotes all of them.
*  **Inside a quoted label**, ``<br/>`` breaks the line and a literal ``<`` or ``>`` is
   ``&lt;`` or ``&gt;``. A flowchart label is plain text, so an underscore is written as
   it is -- ``__type__``, ``dictdumper.__version__``. Only a state diagram's label is
   Markdown, and there an underscore that opens or closes a name is ``\_``, or the name
   renders as emphasis. :file:`tests/project/test_docs_mermaid_labels_unit.py` fails on
   a ``\_`` in a flowchart.
*  **A** ``click`` **is a link**, ``click <node> href "<page>.html#<anchor>"``, its
   target relative to its page: GitHub Pages serves the site under ``/DictDumper/``,
   so a target starting with ``/`` resolves outside it. A callback needs
   ``securityLevel: 'loose'``; :file:`docs/source/conf.py` keeps ``'strict'``, under
   which a link still renders. Sphinx's ``-n`` checks no target, so
   :file:`tests/project/test_docs_mermaid_links_unit.py` checks that each targets
   the ``id`` the build writes for the entry of an indexed ``auto…`` directive on
   the linked page, a name taking the module a ``module``, ``currentmodule`` or
   ``automodule`` directive above it names, or the ``id`` of the class or exception
   directive it is nested in: a click to a member needs that member's own
   directive, and one only ``:members:`` writes fails, as does one to a directive
   whose ``id`` the test does not derive, such as one nested two classes deep.
*  **A diagram's text alternative** is its ``accTitle`` and ``accDescr``, which
   Mermaid writes into the SVG as its title and description, since the pinned
   ``sphinxcontrib-mermaid`` takes an ``:alt:`` but drops it from the ``raw`` HTML
   :file:`docs/source/conf.py` keeps by setting no ``mermaid_output_format``. The
   description names the diagram's kind and walks its nodes and edges.
   :file:`tests/project/test_docs_mermaid_text_unit.py` fails on a diagram missing
   either.

API Page Paths
~~~~~~~~~~~~~~

**The API reference mirrors the package in folders**, as PyPCAPKit's does, which the
owner asked for on :issue:`611`. A package's page is the ``index.rst`` of its folder
under :file:`docs/source/`, and a module's page is named after the module in its
package's folder: :mod:`dictdumper.formats` is
:file:`docs/source/dictdumper/formats/index.rst`, and :mod:`dictdumper.formats.json` is
:file:`docs/source/dictdumper/formats/json.rst`. The root *API Reference* toctree names
``dictdumper/index``, and a package page's toctree names its pages relative to it, as
``json`` or ``formats/index``. :file:`tests/project/test_docs_config.py` fails on a
module declared anywhere else.

Toctree Captions
~~~~~~~~~~~~~~~~

**A caption renders wherever its own toctree renders.** A toctree in the **root**
document renders into the global sidebar, so its caption is visible from every page;
a **nested** toctree renders only in its own page's body. So the root toctrees in
:file:`docs/source/index.rst` carry captions, and are ``:hidden:`` so that each
caption does not render twice on the root page, in the body and in the sidebar; a
nested toctree, as on :doc:`/dictdumper/index` or :doc:`index`, takes none.

For the same reason, add no inline ``.. contents::``: ``furo`` already renders a
sticky page-local table of contents on every page. The one in
:file:`docs/source/index.rst` is commented out and stays so.

**The toctree on** :doc:`/dictdumper/index` **takes** ``:maxdepth: 1``, so it lists only
the pages it names: furo's sidebar already lists every page under them
(:issue:`363`).

Paraphrasing a Ruling
~~~~~~~~~~~~~~~~~~~~~

Write a ruling in your own words. **Do not quote the owner verbatim.** A quotation is
pinned to the moment it was said, so it cannot be corrected when its subject moves,
and a test asserting on it fails when the wording is tidied rather than when the claim
stops being true. Say what was ruled and where, and leave the wording there.

**Name the issue, not the pull request.** A pull request describes the day it merged;
the issue, where the ruling was asked for and given, outlives the work. **Cite a ruling
given in a pull request's review by the issue that pull request closes**, as
``ruled in review of <PR> (:issue:`N`)``. Where it closes several, cite the one the
ruling concerns. Where it closes none, cite the pull request with ``:pr:`` and say
that no issue holds the ruling. The changelog and :file:`tests/` are
exempt: a changelog entry cites its pull request so a reader can find the change, and
a test often cites the pull request whose body holds the fact it pins.

Accuracy
~~~~~~~~

**Verify a claim against the code it describes, never against another document.**
Where prose and code disagree the code wins and the prose is fixed.

**State no count.** A count of things in the codebase or the documentation drifts as
soon as what it counts changes, so living prose words the claim without one -- *every
dumper*, *the remaining entries*. Format quantities, code constants, versions and
issue numbers are not counts, and a measurement that justifies a design choice stays,
stated as a measurement. Released changelogs are a frozen record and keep theirs.

**Treat** ``every``, ``all``, ``each`` **and** ``none`` **as a claim about members, and
check the members one at a time.** A keyword search is not a sweep: take every cited
repository path in each form it is written in -- slash path, dotted module, bare
filename -- and re-check each against the diff since the merge base.

Resolvable Targets
~~~~~~~~~~~~~~~~~~

**A** ``.. module::`` **target must name a file on disk.** A dangling one adds a
module-index entry for a module that does not exist and a cross-reference target that
resolves to nothing.

**Under a** ``.. module::``, **a hand-written** ``.. data::`` **or** ``.. function::``
**takes the bare name.** The module directive supplies the prefix, so a dotted name
there registers the prefix twice.

When something is removed, its documentation entry goes too: with a deprecation note
where a user could have depended on it, deleted outright where it never shipped.

.. _documentation-member-lists:

Class Member Lists
~~~~~~~~~~~~~~~~~~

**An** ``autoclass`` **lists its members in source order**, as :issue:`146` asked of
the API pages. For a class whose body has section comments (:ref:`member-sections`):

*  **Each section comment titles its members with a** ``.. rubric::``, the comment in
   Title Case (`Heading Case and Shape`_) without its period, so ``# Data models.``
   gives *Data Models*. The rubrics run in the order the body gives the comments.
*  **The class takes** ``:no-members:`` **and an explicit list** rather than
   ``:members:``, which cannot carry the rubrics. Each entry names its member bare,
   as ``.. autoproperty:: kind``, by the directive of its kind: ``autoproperty`` for a
   property, ``autoattribute`` for a class attribute or an instance annotation, and
   ``automethod`` for any other method.
*  **The list holds what the body binds, overrides included, and no inherited
   member**, which is documented once, on the class defining it, and reached through
   the base that ``:show-inheritance:`` links. So a format's page lists the
   ``write_block`` it overrides, but not the ``write`` it inherits from
   :class:`~dictdumper.dumper.Dumper`. PyPCAPKit lists an inherited member after the
   class's own; DictDumper does not (:issue:`146`).
*  **A private class attribute is listed only if something public links to it**, as
   the owner ruled on :issue:`352`: an ``:attr:`` role in the docstring of a public
   module, class or function, or on a user page, any page under :file:`docs/source/`
   outside :file:`contributing/`. Code that only uses the attribute does not count,
   and a rubric left with no member goes too. So
   :class:`~dictdumper.dumper.Dumper` lists ``_sptr``, which
   :class:`~dictdumper.utilities.io.Record` links, and the ``_hsrt`` and ``_hend``
   :doc:`/ext` links, but not ``_file`` or ``_tctr``.

A class with no section comments, such as :class:`~dictdumper.utilities.io.Record`,
takes ``:members:``, which the ``member-order: bysource`` default in
:file:`docs/source/conf.py` lists in source order. Each section of a page lists the
module members it documents in the order the module defines them.

:file:`tests/project/test_docs_member_order_unit.py` fails on a class block that takes
``:members:`` despite its section comments or is out of step with its body under
these rules, naming the page and the class, and on a page section out of its
module's order. It finds the links by scanning the docstrings and the pages.

Whatever the list's form:

*  **A** ``__type__`` **entry takes** ``:no-value:``, as the owner ruled on
   :issue:`347`: the registry's value names private writers and helps no reader, and
   the option drops it but keeps the type hint.
   :file:`tests/project/test_docs_type_registry_unit.py` fails on an entry without it.
*  **A class docstring carries no** ``Attributes`` **section**, as the owner ruled on
   :issue:`352`: Napoleon renders one as a *Variables* field list of private state,
   and each attribute keeps its ``#:`` comment instead.
   :file:`tests/project/test_docs_class_docstrings_unit.py` fails on one.

Version Directives
~~~~~~~~~~~~~~~~~~

**One** ``versionadded`` **per version in a docstring or prose block**; same-version
directives merge. **A body that only names the thing added and cites its issue or pull
request is dropped**, leaving the bare tag, since the summary already names it. A body
with content of its own stays, such as a move, a rename or a takeover.

**Every release that changed a documented object's output or behaviour gets a**
``versionchanged`` **on that object**, a changelog *Fixed* entry as much as a
*Changed* one, as the owner ruled on :issue:`377`: the release that brought a
regression and the one that fixed it get one each.
A change to which exception a call raises is recorded too, where both releases refuse
the call, though it is not breaking (:ref:`process`): a ``versionchanged`` on the object
and a clause on the release's changelog page, as the owner ruled on :issue:`533`.

**A directive names a release**: a changelog page's, a post-release such a page names
with its date, the release ``__version__`` leads up to or the patch, minor or major one
after it, since a directive may name the release in progress before its page exists;
never a pre-release, a development release or a version that never shipped
(:issue:`227`, :issue:`564`). :file:`tests/project/test_docs_version_directives_unit.py`
fails on any other in a :mod:`dictdumper` module or on a page under
:file:`docs/source/`. **An object keeps the first such release that shipped it,
wherever it has moved since**, and each move is recorded once, on the page of the module
it moved to, which carries no other ``versionadded`` for that release. **A name shipped
with a leading underscore and made public without it counts as new in the release that
publishes it, not the one that first shipped it**, since its underscore kept it out of
the public contract, even where a release documented it: it carries no
``versionchanged`` for that release or an earlier one and no earlier ``versionadded``,
and where it moved, its move note says it is public, in place of a ``versionadded`` of
its own (:issue:`403`).

Format and Mechanics
~~~~~~~~~~~~~~~~~~~~

*  **reStructuredText under** :file:`docs/source/`, **Markdown outside it.** The
   Markdown files at the repository root and the templates under :file:`.github/` are
   Markdown because GitHub and PyPI render them rather than Sphinx.
*  **Cite an issue, a pull request or a Discussion by role wherever Sphinx renders
   the text.** In an ``.rst`` page, a docstring or a ``#:`` doc-comment an issue is
   ``:issue:`NNN```, a pull request ``:pr:`NNN``` and a Discussion
   ``:discussion:`NNN```, by what the number is: a bare ``#NNN`` renders as plain text
   there. The roles are ``extlinks`` in :file:`docs/source/conf.py`, each rendering as
   ``#NNN``. A plain ``#`` comment, a workflow's YAML comment, :file:`tests/` and any
   other unrendered file keep ``#NNN``, which GitHub links. A link into another
   repository keeps its URL, as does one to an issue, a pull request or a Discussion
   with a fragment, a further path or a suffix, such as a comment, a pull request's
   files or its ``.diff``, which no role can express.
   :file:`tests/project/test_docs_issue_pr_roles_unit.py` fails on a bare number, the
   URL of an issue, a pull request or a Discussion, in a link of any form or on its
   own, or a role of the wrong kind in rendered text (:issue:`437`), taking
   each number's kind from :file:`tests/project/issue_pr_roles_fixtures/kinds.json`,
   a snapshot of the tracker's issues and pull requests: it skips a number above the
   file's highest until the file records one at least as high, and takes a lower one
   the file lacks as a Discussion's, since GitHub numbers all three from one sequence.
   So an ``:issue:`` or ``:pr:`` role fails on a number the file records as the other
   kind or lacks, and a ``:discussion:`` role on one the file records.
   ``python util/issue_pr_kinds.py`` rewrites the file, and the weekly Issue and PR
   Kinds workflow proposes the rewrite (:doc:`/contributing/workflows`).
*  **Prose names the real defining module, not a re-export**:
   ``dictdumper.formats.json.JSON`` rather than ``dictdumper.JSON``.
