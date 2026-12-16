## 1.0.0 -- unreleased

A major release: Python 3.11 or later, the format dumpers moved into `dictdumper.formats`, a type registry that subclasses and other distributions extend, every built-in and common standard library type written in every format, and corrected output in each format, some of which its own reader could not load. Includes `1.0.0a1` (2026-12-15), a pre-release.

### Breaking Changes

- The package requires Python 3.11 or later, where 0.8.5 allowed 3.8; an older interpreter installs `dictdumper<1` ([#129](https://github.com/JarryShaw/DictDumper/issues/129), [#153](https://github.com/JarryShaw/DictDumper/pull/153)).

- `dictdumper.vuejs` and its `VueJS` dumper, deprecated since 0.8.0, are removed, with `dictdumper.dumper.deprecated`; use `JSON` ([#134](https://github.com/JarryShaw/DictDumper/issues/134), [#166](https://github.com/JarryShaw/DictDumper/pull/166)).

- `JSON`, `PLIST`, `Tree` and `XML` move into `dictdumper.formats`, and `dictdumper.json`, `dictdumper.plist`, `dictdumper.tree` and `dictdumper.xml` are removed with no alias: import a dumper from `dictdumper` or its new module. The helpers those modules held move to `dictdumper.utilities`, as `encode_string` to `dictdumper.utilities.escape` and `indent` to `dictdumper.utilities.textwrap` ([#183](https://github.com/JarryShaw/DictDumper/issues/183), [#209](https://github.com/JarryShaw/DictDumper/pull/209)).

- `Dumper` and `XML` are abstract, so instantiating either, or a subclass that leaves an abstract member undefined, raises `TypeError` ([#135](https://github.com/JarryShaw/DictDumper/issues/135), [#166](https://github.com/JarryShaw/DictDumper/pull/166)).

- A dumper takes the file name alone, so any other keyword raises `TypeError` before the file is created, and a call takes `name` by keyword only. A subclass with keywords of its own declares them on its `__init__` ([#136](https://github.com/JarryShaw/DictDumper/issues/136), [#174](https://github.com/JarryShaw/DictDumper/pull/174)).

- `__type__` maps each type to an encoder or the name of a writer, and a value takes the entry of the first type in its MRO, where it was a sequence of `(type, code)` pairs matched in order. `default()` returns a value to write in place of its argument, where it returned a writer's code, so a `default` returning `X` for a type `T` becomes `register(T, '_append_X')`; `object_hook()` sees every value before the dumper converts it; and a format implements `write_block()` in place of `_append_value` ([#165](https://github.com/JarryShaw/DictDumper/issues/165), [#187](https://github.com/JarryShaw/DictDumper/pull/187)).

- A value of a type `Dumper.__type__` holds a record for, such as `Decimal`, no longer reaches a subclass's `default` or a catch-all entry for `object`. To keep custom output for one, register it on a subclass or convert it in `object_hook` ([#151](https://github.com/JarryShaw/DictDumper/issues/151), [#241](https://github.com/JarryShaw/DictDumper/pull/241)).

- JSON escapes a character outside the Basic Multilingual Plane as a UTF-16 surrogate pair, as [RFC 8259 Section 7](https://datatracker.ietf.org/doc/html/rfc8259#section-7) prescribes, where its single `\u` escape read back as other characters, `\u1f600` as `ὠ0` ([#137](https://github.com/JarryShaw/DictDumper/issues/137), [#169](https://github.com/JarryShaw/DictDumper/pull/169)).

- PLIST writes `None` as a `NoneType` record, where it dropped the item. A string value holding a control character XML 1.0 forbids, `U+FFFE` or `U+FFFF` is written as `<data>` of its UTF-8 encoding, which `plistlib` reads back as `bytes`, and a key or block name holding one as a `\uXXXX` escape, warning with `UnicodeWarning`. Each was written raw, in a file `plistlib` could not read ([#138](https://github.com/JarryShaw/DictDumper/issues/138), [#170](https://github.com/JarryShaw/DictDumper/pull/170), [#172](https://github.com/JarryShaw/DictDumper/issues/172), [#178](https://github.com/JarryShaw/DictDumper/pull/178)).

- PLIST converts an aware `datetime` to UTC before writing it, where it wrote the local time with a `Z` suffix, and raises `OverflowError` for one whose UTC year falls outside 1 to 9999 ([#206](https://github.com/JarryShaw/DictDumper/issues/206), [#225](https://github.com/JarryShaw/DictDumper/pull/225)).

- Tree ends no row in a space (`a  -> NIL` is `a -> NIL`), keeps a string's newlines, wrapping each line on its own, and indents what a list's item holds under that item, the last item's included. To match, `Tree.check_newline` is false for an empty `dict`, and true for a non-empty `list` or a string holding a newline ([#141](https://github.com/JarryShaw/DictDumper/issues/141), [#163](https://github.com/JarryShaw/DictDumper/issues/163), [#164](https://github.com/JarryShaw/DictDumper/issues/164), [#171](https://github.com/JarryShaw/DictDumper/pull/171), [#173](https://github.com/JarryShaw/DictDumper/issues/173), [#175](https://github.com/JarryShaw/DictDumper/pull/175)).

- An `Enum` member mixing in `str`, `int` or `float`, and a subclass of `str` or of a number that overrides `__str__`, are written by their value or base type, as a value, a key and a block name. In JSON and PLIST a number replaces the member's name or the override (`N.A`, `OVR`), which left the file unreadable; in Tree, `Fl.F`, `S.X` and `OVR` become `1.5`, `hello` and `7`. As a key or block name, a member mixing in another type, such as `timedelta`, is written by that type's `__str__`, as `0:00:03` ([#242](https://github.com/JarryShaw/DictDumper/issues/242), [#247](https://github.com/JarryShaw/DictDumper/pull/247), [#248](https://github.com/JarryShaw/DictDumper/issues/248), [#254](https://github.com/JarryShaw/DictDumper/pull/254), [#256](https://github.com/JarryShaw/DictDumper/issues/256), [#265](https://github.com/JarryShaw/DictDumper/pull/265)).

- Every dumper writes UTF-8, as the PLIST and XML headers declare, whatever the locale: under Latin-1, PLIST and Tree write `é` as the bytes `\xc3\xa9`, where they wrote `\xe9` ([#143](https://github.com/JarryShaw/DictDumper/issues/143), [#174](https://github.com/JarryShaw/DictDumper/pull/174)).

### Added

- `register()` maps a type to an encoder or a writer on a dumper class and its subclasses, and serves as a decorator. A subclass overrides its base's entries; registering on a shipped dumper applies process-wide and warns with `RegistryWarning` ([#165](https://github.com/JarryShaw/DictDumper/issues/165), [#187](https://github.com/JarryShaw/DictDumper/pull/187)).

- `get_dumper()` finds a dumper by its format's name, built in or advertised by another distribution under the `dictdumper.formats` entry-point group, and raises `FormatError`, a `LookupError`, for an unknown or doubly advertised name ([#165](https://github.com/JarryShaw/DictDumper/issues/165), [#187](https://github.com/JarryShaw/DictDumper/pull/187)).

- Every format writes the built-in and common standard library types 0.8.5 could not, such as `complex`, `range`, `timedelta`, `Decimal`, `UUID`, `PurePath`, the `ipaddress` objects and `Enum` members, including one that mixes in another of these types. JSON and PLIST write each as a record of its `type` and `value` and the fields its text does not carry, and Tree writes most as their `repr()`. The encoders are public in `dictdumper.toolkit`, and the record builder is `make_object()` ([#151](https://github.com/JarryShaw/DictDumper/issues/151), [#241](https://github.com/JarryShaw/DictDumper/pull/241)).

- The package is annotated and ships `py.typed` ([#133](https://github.com/JarryShaw/DictDumper/issues/133), [#166](https://github.com/JarryShaw/DictDumper/pull/166)).

### Fixed

- JSON writes an `int` too large for a float by its digits, where it raised `OverflowError` ([#255](https://github.com/JarryShaw/DictDumper/issues/255), [#263](https://github.com/JarryShaw/DictDumper/pull/263)).

- PLIST writes a lone surrogate as `<data>` in a string value, and as a `\uXXXX` escape, warning with `UnicodeWarning`, in a key or block name, where it raised `UnicodeEncodeError` ([#172](https://github.com/JarryShaw/DictDumper/issues/172), [#178](https://github.com/JarryShaw/DictDumper/pull/178)).

- Tree writes a block name that is not a string, as JSON and PLIST do, so an unnamed block is titled `None`, where it raised `TypeError`, and writes a `complex`, where it raised as well ([#139](https://github.com/JarryShaw/DictDumper/issues/139), [#140](https://github.com/JarryShaw/DictDumper/issues/140), [#171](https://github.com/JarryShaw/DictDumper/pull/171)). It escapes a lone surrogate, as JSON does, where writing one raised `UnicodeEncodeError` ([#251](https://github.com/JarryShaw/DictDumper/issues/251), [#262](https://github.com/JarryShaw/DictDumper/pull/262)).

- A block that raises leaves the file as the last block that succeeded left it, and the dumper able to take the next block; a write failing partway, as on a full disk, is cut back off the file ([#144](https://github.com/JarryShaw/DictDumper/issues/144), [#174](https://github.com/JarryShaw/DictDumper/pull/174), [#224](https://github.com/JarryShaw/DictDumper/issues/224), [#229](https://github.com/JarryShaw/DictDumper/pull/229)).

### Documentation

- The documentation is built with Sphinx from `docs/` and published on GitHub Pages and Read the Docs, with a sidebar switch between versions ([#145](https://github.com/JarryShaw/DictDumper/issues/145), [#182](https://github.com/JarryShaw/DictDumper/pull/182), [#159](https://github.com/JarryShaw/DictDumper/issues/159), [#202](https://github.com/JarryShaw/DictDumper/pull/202), [#231](https://github.com/JarryShaw/DictDumper/issues/231), [#236](https://github.com/JarryShaw/DictDumper/pull/236)).

- Guide pages cover usage, the types each format writes and what it loses, and extending a dumper or writing one. Each API page lists its members in source order, and each documented object names the releases that added or changed it ([#146](https://github.com/JarryShaw/DictDumper/issues/146), [#249](https://github.com/JarryShaw/DictDumper/pull/249), [#250](https://github.com/JarryShaw/DictDumper/pull/250), [#227](https://github.com/JarryShaw/DictDumper/issues/227), [#237](https://github.com/JarryShaw/DictDumper/pull/237)).

- This changelog has a page per release from 0.5.0, with `CHANGELOG.md` generated from the newest ([#147](https://github.com/JarryShaw/DictDumper/issues/147), [#189](https://github.com/JarryShaw/DictDumper/pull/189)), and a contributing guide records the project's conventions ([#148](https://github.com/JarryShaw/DictDumper/issues/148), [#190](https://github.com/JarryShaw/DictDumper/pull/190)).

- Diagrams draw the class hierarchy and the write cycle, in the README and on the front page, where each class links to its API entry ([#167](https://github.com/JarryShaw/DictDumper/issues/167), [#199](https://github.com/JarryShaw/DictDumper/pull/199), [#228](https://github.com/JarryShaw/DictDumper/issues/228), [#233](https://github.com/JarryShaw/DictDumper/pull/233)). The README and Code of Conduct are refreshed, and `SECURITY.md` is added ([#132](https://github.com/JarryShaw/DictDumper/issues/132), [#142](https://github.com/JarryShaw/DictDumper/pull/142), [#210](https://github.com/JarryShaw/DictDumper/issues/210), [#223](https://github.com/JarryShaw/DictDumper/pull/223)).

### Packaging

- 1.0.0 supports CPython 3.11 to 3.15 and PyPy 3.12, which CI tests. `requires-python` is `>=3.11`, with no upper bound, and the classifiers name those CPython versions and PyPy ([#126](https://github.com/JarryShaw/DictDumper/issues/126), [#149](https://github.com/JarryShaw/DictDumper/issues/149), [#168](https://github.com/JarryShaw/DictDumper/pull/168)).

- The package builds from `pyproject.toml` alone, with an SPDX license expression, and its source distribution carries the test suite ([#129](https://github.com/JarryShaw/DictDumper/issues/129), [#153](https://github.com/JarryShaw/DictDumper/pull/153)).

- The conda package needs Python 3.11 or later, and refuses to install beside a `pypcapkit` of 1.11.2 or older, whose vendored copy of DictDumper an installed 1.0 would shadow ([#259](https://github.com/JarryShaw/DictDumper/issues/259), [#260](https://github.com/JarryShaw/DictDumper/pull/260)).

### Project Infrastructure

- The workflows, tests and tooling follow PyPCAPKit's: Unit Tests and Python Compatibility, Lint, CodeQL, a 100% coverage floor, Dependabot in place of PyUp, per-format pytest modules, and a gated Create Release publishing to PyPI, TestPyPI and Anaconda ([#131](https://github.com/JarryShaw/DictDumper/issues/131), [#149](https://github.com/JarryShaw/DictDumper/issues/149), [#150](https://github.com/JarryShaw/DictDumper/issues/150), [#155](https://github.com/JarryShaw/DictDumper/issues/155), [#156](https://github.com/JarryShaw/DictDumper/issues/156), [#160](https://github.com/JarryShaw/DictDumper/issues/160), [#161](https://github.com/JarryShaw/DictDumper/issues/161)).

---

Full changelog: <https://github.com/JarryShaw/DictDumper/releases>
