## 1.2.0 -- 2027-01-02

A minor release: TOML writes `None` as the `NoneType` record PLIST writes, where 1.1.2 left it out with a warning, and the API reference mirrors the package in folders.

### Breaking Changes

- `TOML` writes `None`, as a key's value or an array's item, as the `NoneType` record `PLIST` writes, `{'type': 'NoneType', 'value': 'None'}`, with no warning, where 1.1.x left it out (1.1.2 with a `UserWarning`). The record is placed as any other `dict` is, and written by the `dict` entry, a subclass's own included. A key whose value is `None` is now spelt and checked as any other, so `{1: None, '1': 2}` raises `ValueError`, and a key whose spelling raises now raises, writing none of the block. `_append_null` is gone, so a subclass that registers a type to it, by `__type__` or `register()`, raises `TypeError` ([#626](https://github.com/JarryShaw/DictDumper/issues/626), [#630](https://github.com/JarryShaw/DictDumper/pull/630)).

### Documentation

- The API reference mirrors the package in folders, as PyPCAPKit's does: a package's page is its folder's `index.html`, and a module's page is named after the module inside that folder, so `dictdumper.formats.json.html` is now `dictdumper/formats/json.html`. There are no redirects, so an old URL resolves only in an earlier release's documentation ([#632](https://github.com/JarryShaw/DictDumper/issues/632), [#633](https://github.com/JarryShaw/DictDumper/pull/633)).

---

Full changelog: <https://jarryshaw.github.io/DictDumper/changelog.html>
