## 1.2.0 -- unreleased

A minor release: TOML writes `None` as the `NoneType` record PLIST writes, where 1.1.2 left it out with a warning, and the API reference mirrors the package in folders.

### Breaking Changes

- `TOML` writes `None`, as a key's value or an array's item, as the `NoneType` record `PLIST` writes, `{'type': 'NoneType', 'value': 'None'}`, placed as any other `dict` and written by the `dict` entry, a subclass's own included, with no warning, where 1.1.x left it out and 1.1.2 warned with `UserWarning`. A key whose value is `None` is spelt and checked as any other, so `{1: None, '1': 2}` is refused with `ValueError`, and one whose spelling raises refuses the block. A subclass registering a type to `_append_null`, the writer that is gone, by its `__type__` or `register()`, raises `TypeError` ([#626](https://github.com/JarryShaw/DictDumper/issues/626), [#630](https://github.com/JarryShaw/DictDumper/pull/630)).

### Documentation

- The API reference mirrors the package in folders, as PyPCAPKit's does: a package's page is its folder's `index.html` and a module's is named after it there, so `dictdumper.formats.json.html` is `dictdumper/formats/json.html`. No page redirects a flat one, so a flat page's URL resolves only in an earlier release's documentation ([#632](https://github.com/JarryShaw/DictDumper/issues/632), [#633](https://github.com/JarryShaw/DictDumper/pull/633)).

---

Full changelog: <https://jarryshaw.github.io/DictDumper/changelog.html>
