Testing
=======

What the suite has to prove, and what a change has to bring to it, is ruled on
:ref:`test-coverage`. This page has the commands.

Running the Tests
-----------------

The tests need the package and its ``test`` extra, and nothing else:

.. code-block:: shell

   python -m pip install -e '.[test]'
   python -m pytest tests -q

The tests gated on Sphinx, furo or Jinja2 skip without the ``docs`` extra, so
``pip install -e '.[test,docs]'`` runs them too, as the ``Project tests`` job does,
but for :file:`tests/project/test_readthedocs_config.py`'s
``test_its_python_satisfies_the_pinned_sphinx``: it needs the Sphinx release
:file:`docs/requirements.txt` pins, which ``pip install -r docs/requirements.txt``
installs, and skips under any other, saying why.

``make test`` runs pytest through ``pipenv run``, in the environment ``make setup``
creates in :file:`.venv/`, whose :file:`Pipfile` carries the ``test`` extra too
(:issue:`196`). **Assert that** :mod:`dictdumper` **imports from the tree
under test** -- ``python -c 'import dictdumper; print(dictdumper.__file__)'`` -- since
an editable install of another checkout otherwise wins. Read pytest's summary line
(``N passed, M failed``) for the result, not an exit code read through a pipe.

Each test runs under a 300-second timeout, from pytest-timeout in the ``test``
extra: a backstop for a hang, not a speed limit (:issue:`432`). A test still
running then ends the whole run. Between two ``Timeout`` banners pytest-timeout
prints the test's captured output and every thread's stack, the main thread's
ending in the hung test, and the process exits with status 1, leaving no summary
line and, under ``coverage run``, no coverage data.

CI runs the suite in parts, in :file:`.github/workflows/unit-tests.yml`:

*  **The unit tests**, :file:`tests/test_*_unit.py`, exercise :mod:`dictdumper`. The
   ``test`` job runs them on every supported Python, and its ``latest`` leg measures
   coverage (:ref:`test-coverage`).
*  **The project pins**, the modules under :file:`tests/project/` whose run does not
   vary by interpreter, as they read the repository's own text -- the workflows, the
   configuration, these pages -- or drive a :file:`util/` script. A module there that
   imports :mod:`dictdumper`, or compares ``sys.version_info``, ``sys.implementation``
   or the like, is no pin, as its answer can vary by interpreter, so the ``test`` job
   runs it with the unit tests, on every Python and under coverage
   (:issue:`252`). :file:`tests/_pins.py` decides, by the rule :ref:`project-pins`
   gives. The ``Project tests`` job runs the pins once, on ``latest``, and the ``test``
   job leaves them out. The workflow checks parse YAML through :file:`tests/_workflows.py`
   and skip without PyYAML, which the ``test`` extra installs.

Building the Documentation
--------------------------

.. code-block:: shell

   python -m pip install -r docs/requirements.txt -e .
   python -m sphinx -b html -W -n docs/source /tmp/dictdumper-docs

That is what the Docs build job runs: nitpicky, with warnings as errors, on the pins
Read the Docs and GitHub Pages install. ``make docs`` builds without either flag.
:file:`docs/requirements.txt` pins a Sphinx that needs Python 3.13 or later.

Linting
-------

The ``make`` targets carry the linters' flags, and the Lint workflow runs these same
targets; ``CONTRIBUTING.md``'s *Coding Style* has which of them block. ``make isort``
sorts the imports in place.

.. code-block:: shell

   make pycodestyle pylint mypy bandit vermin-ci
