## 1.1.2 -- unreleased

A patch release: TOML warns where it leaves out `None`, and dumps N blocks in time linear in N. Create Release also starts once Unit Tests passes on a push to `main`.

### Fixed

- `TOML` warns with `UserWarning`, once per block, naming where in the block each `None` it leaves out was, where it left them out silently ([#623](https://github.com/JarryShaw/DictDumper/issues/623), [#629](https://github.com/JarryShaw/DictDumper/pull/629)).

- Dumping N blocks with `TOML` takes time linear in N, where each call copied the name of every block before it ([#624](https://github.com/JarryShaw/DictDumper/issues/624), [#629](https://github.com/JarryShaw/DictDumper/pull/629)).

### Project Infrastructure

- Create Release also starts once Unit Tests passes on a push to `main`, for the commit that run tested while it is still `main`'s tip, where it started only from a pushed `v*` tag or a dispatch on `main`. After a version bump it creates the missing `v<version>` tag there once the release is approved; where `v<version>` is tagged already, at any commit, it skips its gate and every publisher and asks for no approval. Any other Unit Tests run releases nothing ([#620](https://github.com/JarryShaw/DictDumper/issues/620), [#621](https://github.com/JarryShaw/DictDumper/pull/621)).

- Python Versions counts a commit on `bot/python-versions` as its own only when it carries the `Python-Versions-Proposal` trailer and the release App's committer, so once the versions move, while the proposal's pull request is open, it refuses to force-push over a fix amended into the proposal, or over GitHub's "Update with rebase" of it, where it overwrote either ([#627](https://github.com/JarryShaw/DictDumper/issues/627), [#628](https://github.com/JarryShaw/DictDumper/pull/628)).

---

Full changelog: <https://jarryshaw.github.io/DictDumper/changelog.html>
