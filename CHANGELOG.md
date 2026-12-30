## 1.1.0 -- unreleased

A minor release: JSON Lines, TOML and YAML dumpers, which need no new dependency and append each block without rewriting the blocks before it, Python 3.15's `frozendict` and `sentinel` written in every format, and a setuptools build floor past its advisories.

### Breaking Changes

- `jsonl`, `toml` and `yaml` are built-in format names, so `get_dumper()` returns the built-in dumper for one, where 1.0.0 returned the dumper an installed distribution advertised under it in the `dictdumper.formats` entry-point group. Registering another dumper under one, by a `format` class keyword or `register_dumper()`, replaces the built-in one and warns with `RegistryWarning`, where it was silent ([#219](https://github.com/JarryShaw/DictDumper/issues/219), [#220](https://github.com/JarryShaw/DictDumper/issues/220), [#563](https://github.com/JarryShaw/DictDumper/pull/563), [#221](https://github.com/JarryShaw/DictDumper/issues/221), [#565](https://github.com/JarryShaw/DictDumper/pull/565)).

- On Python 3.15, a `frozendict` or a `sentinel` no longer reaches the `default()`, or a catch-all entry for `object`, of a subclass of a built-in dumper, since every format has an entry for each, and on any other `Dumper` subclass a `sentinel` becomes the record of its text that `Dumper` holds, a `dict`, so it reaches them only where that subclass has no entry for a `dict`. To keep custom output for one, register it on a subclass or convert it in `object_hook()` ([#584](https://github.com/JarryShaw/DictDumper/issues/584), [#589](https://github.com/JarryShaw/DictDumper/pull/589)).

- On Python 3.15, `Tree.check_newline` is true for a `frozendict` that is true, as for a `dict`, where it was false ([#584](https://github.com/JarryShaw/DictDumper/issues/584), [#589](https://github.com/JarryShaw/DictDumper/pull/589)).

### Added

- `JSONL`, a `JSON` subclass, writes JSON Lines: each block is one line, `{"name": <name>, "value": <block>}`, its value written as JSON writes it. The file has no head or tail, so a block never rewrites the lines before it, and the file can be followed as it grows ([#219](https://github.com/JarryShaw/DictDumper/issues/219), [#563](https://github.com/JarryShaw/DictDumper/pull/563)).

- `YAML` writes a YAML stream, which PyYAML's `safe_load_all` reads, each block a document of its own: `---`, then a mapping of its `name` and `value`. Each string, key and block name is double-quoted, so it reads back as a string, and a key whose quoted text is longer than 1024 characters, the most YAML reads as an implicit key, is written as an explicit key, `? "key"` and then `: value`; `bytes` are `!!binary`, a date or a datetime a timestamp, save a datetime whose UTC offset holds a fraction of a minute, a string, a NaN or infinite float `.nan`, `.inf` or `-.inf`, and `None` `null`. A surrogate, a high one directly before a low one included, is written as the text of its `\uXXXX` escape, warning with `UnicodeWarning`, since libyaml refuses the escape. A document cut short can load, as data the block did not hold ([#220](https://github.com/JarryShaw/DictDumper/issues/220), [#563](https://github.com/JarryShaw/DictDumper/pull/563), [#576](https://github.com/JarryShaw/DictDumper/issues/576), [#577](https://github.com/JarryShaw/DictDumper/issues/577), [#578](https://github.com/JarryShaw/DictDumper/pull/578)).

- `TOML` writes each block as a table of its own, `["Frame 1"]`, which `tomllib.load()` reads. In a table, a `dict` is a sub-table and a `list` of them an array of tables, each after the table's other keys, and a `dict` in an array is an inline table. A date, a datetime and a naive time are TOML's own, and an aware time, or a datetime whose UTC offset holds a fraction of a minute, a string. TOML has no null, so a key whose value is `None` is left out, and so is `None` in an array. A block named as an earlier one, a second unnamed one included, or holding two keys of one spelling in a table, such as `1` and `'1'`, raises `ValueError` and leaves the file as it was, since TOML defines a table or a key once. A surrogate, a high one directly before a low one included, is written as the text of its `\uXXXX` escape, warning with `UnicodeWarning` ([#221](https://github.com/JarryShaw/DictDumper/issues/221), [#565](https://github.com/JarryShaw/DictDumper/pull/565)).

- On Python 3.15, every format writes a `frozendict` in a block as it writes a `dict`, and a `sentinel` as a record of its `repr()`, Tree as the repr itself, where 1.0.0's dumpers raised `DumperError` for each ([#584](https://github.com/JarryShaw/DictDumper/issues/584), [#589](https://github.com/JarryShaw/DictDumper/pull/589)).

### Documentation

- The usage page shows what each new format writes, the type table on the formats page gains a TOML and a YAML column, each cell read back with the format's reader, and `SECURITY.md` takes JSON Lines, TOML and YAML into its scope ([#563](https://github.com/JarryShaw/DictDumper/pull/563), [#565](https://github.com/JarryShaw/DictDumper/pull/565)).

- The documentation shows the DictDumper logo in its sidebar and as its favicon, and the README shows it above its title ([#579](https://github.com/JarryShaw/DictDumper/issues/579), [#580](https://github.com/JarryShaw/DictDumper/pull/580)).

### Packaging

- Building the package, from its source distribution or its conda recipe, needs setuptools 84.1.0 or later, the first release past every advisory the GitHub Advisory Database lists for setuptools, where 1.0.0 needed 77.0.1 ([#557](https://github.com/JarryShaw/DictDumper/issues/557), [#558](https://github.com/JarryShaw/DictDumper/pull/558)).

- Importing `dictdumper` loads neither `xml.sax.saxutils` nor `urllib.request`, and on Python 3.15 it imports `inspect` at the first call to `warn()`, and `importlib.metadata` at the first `get_dumper()` call given a name no dumper is registered under, where 1.0.0 imported all four with `dictdumper` ([#583](https://github.com/JarryShaw/DictDumper/issues/583), [#582](https://github.com/JarryShaw/DictDumper/pull/582)).

---

Full changelog: <https://jarryshaw.github.io/DictDumper/changelog.html>
