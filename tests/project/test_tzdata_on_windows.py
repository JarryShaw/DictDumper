# -*- coding: utf-8 -*-
"""#454: the ``test`` extra installs ``tzdata`` on Windows.

The tests build time zones by key, ``zoneinfo.ZoneInfo('UTC')`` among them.
``zoneinfo`` reads a zone from the system's time zone database and, where there is
none, as on Windows, from the ``tzdata`` package, so without it the suite stops at
collection there. So the extra's requirements, their markers evaluated as on
Windows, include ``tzdata`` on every Python and implementation the classifiers
name. :mod:`dictdumper` builds no zone, so the package itself needs none.

"""

from __future__ import annotations

import pathlib
import re
import tomllib
import unittest

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = pathlib.Path(__file__).resolve().parents[2]
#: The marker variables that tell Windows apart, as CPython and PyPy set them there.
WINDOWS = {'os_name': 'nt', 'sys_platform': 'win32', 'platform_system': 'Windows'}
#: A classifier naming a supported minor version, and one naming an implementation.
VERSION = re.compile(r'Programming Language :: Python :: (3\.\d+)\Z')
IMPLEMENTATION = re.compile(r'Programming Language :: Python :: Implementation :: (\w+)\Z')


def environments(classifiers: 'list[str]', platform: 'dict[str, str]') -> 'list[dict[str, str]]':
    """The marker variables on ``platform``, one set per version and implementation ``classifiers`` name."""
    versions = [match[1] for match in map(VERSION.match, classifiers) if match]
    implementations = [match[1] for match in map(IMPLEMENTATION.match, classifiers) if match]
    return [{**platform, 'python_version': version, 'python_full_version': f'{version}.0',
             'implementation_name': implementation.lower(), 'platform_python_implementation': implementation}
            for version in versions for implementation in implementations]


def installs(requirements: 'list[str]', environment: 'dict[str, str]') -> 'set[str]':
    """The distributions ``requirements`` installs where the marker variables are ``environment``."""
    return {canonicalize_name(requirement.name) for requirement in map(Requirement, requirements)
            if requirement.marker is None or requirement.marker.evaluate(environment)}


class TzdataOnWindowsTests(unittest.TestCase):
    """The ``test`` extra installs ``tzdata`` on every supported Python on Windows."""

    def test_the_scan(self) -> None:
        classifiers = ['Programming Language :: Python :: 3 :: Only', 'Programming Language :: Python :: 3.11',
                       'Programming Language :: Python :: 3.15',
                       'Programming Language :: Python :: Implementation :: PyPy']
        found = environments(classifiers, WINDOWS)
        self.assertEqual([(each['python_version'], each['implementation_name']) for each in found],
                         [('3.11', 'pypy'), ('3.15', 'pypy')])
        requirements = ["tzdata; sys_platform == 'win32'", "wheel; python_version >= '3.12'", 'pytest']
        self.assertEqual([installs(requirements, each) for each in found],
                         [{'tzdata', 'pytest'}, {'tzdata', 'wheel', 'pytest'}])
        linux = {**found[0], 'os_name': 'posix', 'sys_platform': 'linux', 'platform_system': 'Linux'}
        self.assertEqual(installs(requirements, linux), {'pytest'})

    def test_the_test_extra_installs_tzdata_on_windows(self) -> None:
        with (ROOT / 'pyproject.toml').open('rb') as file:
            project = tomllib.load(file)['project']
        found = environments(project['classifiers'], WINDOWS)
        self.assertTrue(found, 'the classifiers name no Python version or implementation')
        for environment in found:
            with self.subTest(python=environment['python_version'], implementation=environment['implementation_name']):
                self.assertIn('tzdata', installs(project['optional-dependencies']['test'], environment),
                              'without tzdata, zoneinfo finds no zone on Windows and the suite stops at collection')


if __name__ == '__main__':
    unittest.main()
