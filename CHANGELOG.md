## 0.8.5 -- 2026-10-30

Fixes to escaping in `JSON` and `PLIST` and to `PLIST`'s dates, Python 3.8 or later required, and packaging moved to `pyproject.toml`. Includes `0.8.4.post1` and `0.8.4.post2` (both 2020-06-06), `0.8.4.post3` (2024-06-27), and `0.8.4.post4` and `0.8.4.post6` (both 2024-11-03); `0.8.4.post5` was never published.

- **Fixed** -- `JSON` escapes a key as it does a string value, and `PLIST` escapes `&`, `<` and `>` in keys and string values, so a key or string holding one no longer breaks the document ([#121](https://github.com/JarryShaw/DictDumper/issues/121), [#123](https://github.com/JarryShaw/DictDumper/pull/123)).

- **Fixed** -- `PLIST` writes a `<date>` as `YYYY-MM-DDThh:mm:ssZ`, without the fractional seconds that left `plistlib` unable to read the file ([#122](https://github.com/JarryShaw/DictDumper/issues/122), [#124](https://github.com/JarryShaw/DictDumper/pull/124)).

- **Fixed** -- `JSON` escapes a vertical tab as `\u000b`, where it wrote it raw. `0.8.4.post1` wrote `\U000b`, which JSON has no escape for, and `0.8.4.post2` corrected it.

- **Changed** -- The package requires Python 3.8 or later, where `>=2.7` was declared, and drops the `typing-extensions` requirement `0.8.4.post3` added for Pythons before 3.8.

- **Changed** -- The package builds from `pyproject.toml` and gives its version as `dictdumper.__version__` (`0.8.4.post3`). `0.8.4.post4` and `0.8.4.post6` changed only how it builds and uploads.

---

Full changelog: <https://github.com/JarryShaw/DictDumper/releases>
