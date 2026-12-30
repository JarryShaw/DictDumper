## 1.1.1 -- unreleased

A patch release: Create Release can start from a dispatch on `main`, with no tag pushed first. The package itself behaves as 1.1.0 does.

### Project Infrastructure

- Create Release also starts from a dispatch on `main`, and then creates a missing `v<version>` tag at the dispatched commit once the release is approved, where it started only from a pushed `v*` tag. A dispatch on another ref, or one whose `v<version>` tag names another commit, fails before anything is published ([#614](https://github.com/JarryShaw/DictDumper/issues/614), [#615](https://github.com/JarryShaw/DictDumper/pull/615)).

---

Full changelog: <https://jarryshaw.github.io/DictDumper/changelog.html>
