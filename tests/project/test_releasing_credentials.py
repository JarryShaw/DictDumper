# -*- coding: utf-8 -*-
"""#160: the releasing page's release App setup and environments, against the workflows.

:file:`docs/source/contributing/releasing.rst` lists what the owner sets up for the
release App (#127), and which jobs a credential stored in an environment reaches.
Nothing else reads either, so either can drift from the workflow files unnoticed.

* :class:`TestTheAppSetup` -- *The Release App*'s one-time setup names, in bold as
  GitHub's settings spell it, each permission a step minting the App's token asks
  for (``permission-pull-requests`` as **Pull requests**), each
  ``vars.RELEASE_APP_*`` a workflow reads, and each job reading the App's key, by its
  environment, its id and, outside Create Release, its workflow. It names no other
  permission, variable, environment or workflow, and gives each of those jobs the
  scopes its own token asks for, naming the job as Sync Develop's ``pr``, or bare
  where it is Create Release's or the only such job of its id.
* :class:`TestTheEnvironments` -- *Environments and Credentials* tabulates each
  Create Release job naming an environment, with that environment, and its prose
  names each job of another workflow naming one of them, as Sync Develop's
  ``merge``, and no other job, since a credential stored there reaches it too.

Each check has a fault test on a copy of the page or the files with one fact broken.
The source distribution ships neither :file:`docs/` nor :file:`.github/`, so there
these skip before any subtest, as they do without PyYAML.

"""

from __future__ import annotations

import copy
import re
import unittest
from typing import TYPE_CHECKING

from tests import _workflows
from tests.project.test_workflows_at_a_glance import app_tokens, named

if TYPE_CHECKING:
    from typing import Any, Iterator, Optional

DOC = _workflows.ROOT / 'docs' / 'source' / 'contributing' / 'releasing.rst'
#: The workflow whose jobs the environments table lists.
RELEASE = 'create-release.yml'
#: A read of the App's key, as :func:`tests._workflows.job_reads` names it: by name
#: or by index, or every secret at once; and a read of a variable naming the App.
KEY = frozenset({'secrets.RELEASE_APP_PRIVATE_KEY', 'secrets'})
VARIABLE = re.compile(r'\bvars\.(RELEASE_APP_\w+)')
#: What the setup names: a permission in bold, a name of the App, any literal.
BOLD = re.compile(r'\*\*(?P<label>[^*]+)\*\*')
APP_NAME = re.compile(r'``(?P<name>RELEASE_APP_\w+)``')
LITERAL = re.compile(r'``(?P<text>[^`]+)``')
#: A job of another workflow, as the prose names it: Sync Develop's ``merge``.
NAMED_JOB = re.compile(r"(?P<workflow>[A-Z]\w*(?: [A-Z]\w*)*)'s? ``(?P<job>[\w-]+)``")
#: A job as the setup gives it scopes, by its workflow or bare: Sync Develop's ``pr``, or ``github``.
SCOPED_JOB = re.compile(r"(?:(?P<workflow>[A-Z]\w*(?: [A-Z]\w*)*)'s? )?``(?P<job>[\w-]+)``")
#: :data:`SCOPED_JOB` without its groups, which :data:`SCOPES` repeats.
_JOB = r"(?:[A-Z]\w*(?: [A-Z]\w*)*'s? )?``[\w-]+``"
#: A clause giving jobs their token's scopes: contents and workflows write for ``github`` and ``mirror``.
SCOPES = re.compile(r"(?:\band )?(?P<scopes>[a-z]+(?: [a-z]+)?(?:(?:, | and )[a-z]+(?: [a-z]+)?)*) "
                    r"(?P<level>read|write) for (?P<jobs>" + _JOB + r"(?:(?:,? and |, )" + _JOB + r")*)")
#: A row of the environments table: its job and that job's environment.
ROW = re.compile(r'(?m)^   \* - ``(?P<job>[\w-]+)``\n     - ``(?P<environment>[\w-]+)``')


def section(page: 'str', title: 'str') -> 'str':
    """The body of the section ``title`` of ``page``, up to the next heading."""
    found = re.search(rf'^{re.escape(title)}\n-+\n(?P<body>.*?)(?=^[^\n]+\n-{{3,}}\n|\Z)', page, re.M | re.S)
    if found is None:
        raise AssertionError(f'{DOC.name} has no section {title!r}')
    return found['body']


def setup_text(page: 'str') -> 'str':
    """*The Release App*'s one-time setup, its lead-in and its list, on one line."""
    found = re.search(r'^One-time setup\b.*?(?=\n\n(?![ #\n])|\Z)', section(page, 'The Release App'), re.M | re.S)
    if found is None:
        raise AssertionError(f'{DOC.name}: The Release App has no one-time setup')
    return ' '.join(found[0].split())


def strings(node: 'Any') -> 'Iterator[str]':
    """Every string in a parsed workflow node, its keys included."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for key, value in node.items():
            yield from strings(key)
            yield from strings(value)
    elif isinstance(node, list):
        for item in node:
            yield from strings(item)


def environment(job: 'dict[str, Any]') -> 'Optional[str]':
    """The environment ``job`` names, given bare or as a mapping with a ``name``."""
    given = job.get('environment')
    return given.get('name') if isinstance(given, dict) else given


def possessive(name: 'str') -> 'str':
    """``name``'s, or ``name``' for a name ending in *s*, as the pages write a workflow's job."""
    return f"{name}'" if name.endswith('s') else f"{name}'s"


def label(scope: 'str') -> 'str':
    """A ``permission-*`` scope as GitHub's settings spell it: ``pull-requests`` is *Pull requests*."""
    return scope.replace('-', ' ').capitalize()


def spelt(scopes: 'frozenset[tuple[str, str]]') -> 'str':
    """``scopes``, each a scope and its access, as the setup lists them: *contents and workflows write*."""
    parts = []  # type: list[str]
    for level in sorted({level for _, level in scopes}):
        names = sorted(name for name, given in scopes if given == level)
        parts.append(' and '.join([', '.join(names[:-1]), names[-1]] if len(names) > 1 else names) + f' {level}')
    return ' and '.join(parts) or 'no scopes'


def stated_scopes(text: 'str') -> 'dict[tuple[Optional[str], str], frozenset[tuple[str, str]]]':
    """The scopes ``text`` gives each job a clause of :data:`SCOPES` names, keyed by its workflow, or
    :data:`None` where it is named bare, and its id."""
    found = {}  # type: dict[tuple[Optional[str], str], frozenset[tuple[str, str]]]
    for clause in SCOPES.finditer(text):
        scopes = frozenset((name, clause['level']) for name in re.split(r', | and ', clause['scopes']))
        for job in SCOPED_JOB.finditer(clause['jobs']):
            found[(job['workflow'], job['job'])] = found.get((job['workflow'], job['job']), frozenset()) | scopes
    return found


def setup_problems(page: 'str', documents: 'dict[str, Any]') -> 'list[str]':
    """Every way the setup disagrees with ``documents``, the parsed workflow files by name."""
    text, problems = setup_text(page), []  # type: str, list[str]
    labels, variables, environments = set(), set(), set()  # type: set[str], set[str], set[str]
    readers, every_environment = set(), set()  # type: set[tuple[str, str]], set[str]
    minted = {}  # type: dict[tuple[str, str], frozenset[tuple[str, str]]]
    for name, document in sorted(documents.items()):
        variables.update(found for value in strings(document) for found in VARIABLE.findall(value))
        for job_id, job in (document.get('jobs') or {}).items():
            every_environment.add(environment(job) or '')
            labels.update(label(key[len('permission-'):]) for inputs in app_tokens(job).values()
                          for key in inputs if key.startswith('permission-'))
            if KEY & _workflows.job_reads(document, job_id):
                if environment(job) is None:
                    problems.append(f"{name}: {job_id} reads the App's key in no environment")
                environments.add(environment(job) or '')
                readers.add((document['name'], job_id))
                minted[(document['name'], job_id)] = frozenset(
                    (key[len('permission-'):].replace('-', ' '), str(level)) for inputs in app_tokens(job).values()
                    for key, level in inputs.items() if key.startswith('permission-'))

    bold = {match['label'] for match in BOLD.finditer(text)}
    problems += [f'the setup names no **{found}** permission, which a token of the App asks for'
                 for found in sorted(labels - bold)]
    problems += [f'the setup names the **{found}** permission, which no token of the App asks for'
                 for found in sorted(bold - labels)]
    names = {match['name'] for match in APP_NAME.finditer(text)}
    problems += [f'the setup names no ``{found}``, which a workflow reads' for found in sorted(variables - names)]
    problems += [f'the setup names ``{found}``, which no workflow reads'
                 for found in sorted(names - variables - {'RELEASE_APP_PRIVATE_KEY'})]
    literals = {match['text'] for match in LITERAL.finditer(text)}
    problems += [f"the setup names no ``{found}``, where a job reads the App's key"
                 for found in sorted(environments - literals - {''})]
    problems += [f"the setup names ``{found}``, where no job reads the App's key"
                 for found in sorted((literals & every_environment) - environments)]

    release = documents[RELEASE]['name']
    workflows = named(text, {document['name'] for document in documents.values()})
    problems += [f"the setup does not name {possessive(workflow)} ``{job_id}``, which reads the App's key"
                 for workflow, job_id in sorted(readers)
                 if job_id not in literals or (workflow != release and workflow not in workflows)]
    problems += [f"the setup names {workflow}, which has no job reading the App's key"
                 for workflow in sorted(workflows - {workflow for workflow, _ in readers})]

    given = {}  # type: dict[tuple[str, str], frozenset[tuple[str, str]]]
    for (workflow, job_id), scopes in stated_scopes(text).items():
        # A job named bare is Create Release's, as elsewhere on the page, or the one reader of its id.
        if workflow is not None:
            matches = [(workflow, job_id)] if (workflow, job_id) in readers else []
        elif (release, job_id) in readers:
            matches = [(release, job_id)]
        else:
            matches = [reader for reader in sorted(readers) if reader[1] == job_id]
        if len(matches) != 1:
            named_as = f'{possessive(workflow)} ``{job_id}``' if workflow else f'``{job_id}``'
            problems.append(f"the setup gives scopes to {named_as}, which is not one job reading the App's key")
            continue
        given[matches[0]] = given.get(matches[0], frozenset()) | scopes
    for reader in sorted(readers):
        stated = given.get(reader, frozenset())
        if stated != minted[reader]:
            problems.append(f'the setup gives {possessive(reader[0])} ``{reader[1]}`` {spelt(stated)}, where its '
                            f'token asks for {spelt(minted[reader])}')
    return problems


def environment_problems(page: 'str', documents: 'dict[str, Any]') -> 'list[str]':
    """Every way *Environments and Credentials* disagrees with ``documents``."""
    prose, directive, table = section(page, 'Environments and Credentials').partition('.. list-table::')
    rows = {match['job']: match['environment'] for match in ROW.finditer(table)}
    if not directive or not rows:
        raise AssertionError(f'{DOC.name}: Environments and Credentials has no table this test can read')
    jobs = {job_id: environment(job) for job_id, job in documents[RELEASE]['jobs'].items() if environment(job)}
    problems = [] if rows == jobs else [f'the table pairs {rows}, the jobs {jobs}']  # type: list[str]

    release = documents[RELEASE]['name']
    sharers = {(document['name'], job_id): environment(job) for name, document in sorted(documents.items())
               if name != RELEASE for job_id, job in (document.get('jobs') or {}).items()
               if environment(job) in rows.values()}
    found = {(match['workflow'], match['job']) for match in NAMED_JOB.finditer(' '.join(prose.split()))}
    problems += [f"the prose does not name {possessive(workflow)} ``{job_id}``, which names ``{shared}`` too"
                 for (workflow, job_id), shared in sorted(sharers.items()) if (workflow, job_id) not in found]
    problems += [f"the prose names {possessive(workflow)} ``{job_id}``, which names none of the table's environments"
                 for workflow, job_id in sorted(found - set(sharers) - {(release, row) for row in rows})]
    return problems


class _PageTests(unittest.TestCase):
    """Reads the page and every workflow file, skipping where either is not shipped."""

    def setUp(self) -> 'None':
        for path in (DOC, _workflows.WORKFLOWS):
            if not path.exists():
                self.skipTest(f'{path.relative_to(_workflows.ROOT).as_posix()} is not shipped in the source '
                              'distribution')
        self.page = DOC.read_text(encoding='utf-8')
        files = sorted([*_workflows.WORKFLOWS.glob('*.yml'), *_workflows.WORKFLOWS.glob('*.yaml')])
        self.documents = {path.name: _workflows.load(path.name) for path in files}

    def edited(self, old: 'str', new: 'str') -> 'str':
        """The page with ``old``, which it holds once, replaced by ``new``."""
        self.assertEqual(self.page.count(old), 1, f'{old!r} is not on the page once')
        return self.page.replace(old, new)

    def copied(self) -> 'dict[str, Any]':
        """The parsed workflow files, to break one fact in."""
        return copy.deepcopy(self.documents)


class TestTheAppSetup(_PageTests):
    """*The Release App*'s one-time setup, against the jobs spending the App's token."""

    def test_it_names_what_the_workflows_need(self) -> 'None':
        self.assertEqual(setup_problems(self.page, self.documents), [])

    def test_a_dropped_name_is_caught(self) -> 'None':
        cases = {
            'a permission': ('**Contents**, **Pull requests** and **Workflows**', '**Contents** and **Workflows**',
                             'the setup names no **Pull requests** permission, which a token of the App asks for'),
            'a variable': ('``RELEASE_APP_BOT_ID``, its bot', 'its bot',
                           'the setup names no ``RELEASE_APP_BOT_ID``, which a workflow reads'),
            'an environment': ('``release-app``, for the other jobs', 'another, for the other jobs',
                               "the setup names no ``release-app``, where a job reads the App's key"),
            'a job': (" and Stable Branch's ``mirror``", '',
                      "the setup does not name Stable Branch's ``mirror``, which reads the App's key"),
        }
        for case, (old, new, want) in cases.items():
            with self.subTest(case):
                self.assertEqual(setup_problems(self.edited(old, new), self.documents), [want])

    def test_a_name_no_job_needs_is_caught(self) -> 'None':
        cases = {
            'a permission': ('**Contents**, **Pull', '**Contents**, **Issues**, **Pull',
                             ['the setup names the **Issues** permission, which no token of the App asks for']),
            'a variable': ('``RELEASE_APP_BOT_ID``', '``RELEASE_APP_SLUG``',
                           ['the setup names no ``RELEASE_APP_BOT_ID``, which a workflow reads',
                            'the setup names ``RELEASE_APP_SLUG``, which no workflow reads']),
            'an environment': ('``release-app``, for the other jobs',
                               '``release-app`` and ``conda-tag``, for the other jobs',
                               ["the setup names ``conda-tag``, where no job reads the App's key"]),
            'a workflow': ("Python\nVersions'", "Unit Tests', Python\nVersions'",
                           ["the setup names Unit Tests, which has no job reading the App's key"]),
        }
        for case, (old, new, want) in cases.items():
            with self.subTest(case):
                self.assertEqual(setup_problems(self.edited(old, new), self.documents), want)

    def test_a_new_reader_is_caught(self) -> 'None':
        """A job reading the key in a workflow the setup does not name, with a scope and a variable it lacks."""
        documents = self.copied()
        documents['milestone.yml']['jobs']['app'] = {'environment': 'release-app', 'steps': [
            {'uses': f'actions/create-github-app-token@{"0" * 40}',
             'with': {'client-id': '${{ vars.RELEASE_APP_OTHER_ID }}',
                      'private-key': '${{ secrets.RELEASE_APP_PRIVATE_KEY }}', 'permission-issues': 'write'}},
        ]}
        self.assertEqual(setup_problems(self.page, documents), [
            'the setup names no **Issues** permission, which a token of the App asks for',
            'the setup names no ``RELEASE_APP_OTHER_ID``, which a workflow reads',
            "the setup does not name Milestone's ``app``, which reads the App's key",
            "the setup gives Milestone's ``app`` no scopes, where its token asks for issues write",
        ])
        del documents['milestone.yml']['jobs']['app']['environment']
        self.assertIn("milestone.yml: app reads the App's key in no environment", setup_problems(self.page, documents))

    def test_a_reader_outside_its_steps_or_not_by_name_is_caught(self) -> 'None':
        """The key read in the workflow's env, by index, in any case, or with every secret, makes a reader."""
        for where, value in (('workflow', '${{ secrets.RELEASE_APP_PRIVATE_KEY }}'),
                             ('job', "${{ secrets['RELEASE_APP_PRIVATE_KEY'] }}"),
                             ('job', '${{ SECRETS.release_app_private_key }}'), ('job', '${{ toJSON(secrets) }}')):
            with self.subTest(where=where, value=value):
                documents = self.copied()
                target = documents['milestone.yml']
                target = target['jobs']['milestone'] if where == 'job' else target
                target.setdefault('env', {})['LEAK'] = value
                self.assertIn("milestone.yml: milestone reads the App's key in no environment",
                              setup_problems(self.page, documents))

    def test_a_job_given_the_wrong_scopes_is_caught(self) -> 'None':
        """Each job's scopes are held to its own token, so two jobs swapping theirs are caught."""
        versions, develop = "Python Versions' ``pr``", "Sync Develop's ``pr``"
        cases = {
            'two jobs swapped': (
                f'{versions}, and\n   contents, pull requests and workflows write for {develop}',
                f'{develop}, and\n   contents, pull requests and workflows write for {versions}',
                [f'the setup gives {versions} contents, pull requests and workflows write, where its token asks for '
                 'contents and pull requests write',
                 f'the setup gives {develop} contents and pull requests write, where its token asks for contents, '
                 'pull requests and workflows write']),
            'a job left out': ('``github``\n   and ``mirror``,', '``github``,',
                               ["the setup gives Stable Branch's ``mirror`` no scopes, where its token asks for "
                                'contents and workflows write']),
            'a bare id two jobs share': (f'write for {versions}', 'write for ``pr``', [
                "the setup gives scopes to ``pr``, which is not one job reading the App's key",
                f'the setup gives {versions} no scopes, where its token asks for contents and pull requests write']),
        }
        for case, (old, new, want) in cases.items():
            with self.subTest(case):
                self.assertEqual(setup_problems(self.edited(old, new), self.documents), want)

    def test_a_scope_one_token_gains_is_caught(self) -> 'None':
        """Caught job by job: another token asks for the scope too, so the setup's permissions already name it."""
        documents = self.copied()
        mint = next(step for step in documents['cron-python-versions.yml']['jobs']['pr']['steps']
                    if step.get('id') == 'app')
        mint['with']['permission-workflows'] = 'write'
        self.assertEqual(setup_problems(self.page, documents), [
            "the setup gives Python Versions' ``pr`` contents and pull requests write, where its token asks for "
            'contents, pull requests and workflows write'])


class TestTheEnvironments(_PageTests):
    """*Environments and Credentials*, against the jobs naming each environment."""

    def test_it_names_every_job_an_environment_reaches(self) -> 'None':
        self.assertEqual(environment_problems(self.page, self.documents), [])

    def test_a_dropped_sharer_is_caught(self) -> 'None':
        page = self.edited("which Sync Develop's\n``merge`` names too", 'which another job names too')
        self.assertEqual(environment_problems(page, self.documents),
                         ["the prose does not name Sync Develop's ``merge``, which names ``conda-tag`` too"])

    def test_a_sharer_the_files_do_not_give_is_caught(self) -> 'None':
        documents = self.copied()
        del documents['sync-develop.yml']['jobs']['merge']['environment']
        self.assertEqual(environment_problems(self.page, documents),
                         ["the prose names Sync Develop's ``merge``, which names none of the table's environments"])

    def test_a_new_sharer_is_caught(self) -> 'None':
        documents = self.copied()
        documents['stable-branch.yml']['jobs']['mirror']['environment'] = {'name': 'anaconda'}
        self.assertEqual(environment_problems(self.page, documents),
                         ["the prose does not name Stable Branch's ``mirror``, which names ``anaconda`` too"])

    def test_a_table_off_the_jobs_is_caught(self) -> 'None':
        documents = self.copied()
        documents[RELEASE]['jobs']['pypi']['environment'] = 'testpypi'
        problems = environment_problems(self.page, documents)
        self.assertEqual(len(problems), 1, problems)
        self.assertTrue(problems[0].startswith('the table pairs '), problems)

    def test_a_table_it_cannot_read_is_refused(self) -> 'None':
        with self.assertRaisesRegex(AssertionError, 'no table this test can read'):
            environment_problems(self.edited('.. list-table::', '.. table::'), self.documents)


if __name__ == '__main__':
    unittest.main()
