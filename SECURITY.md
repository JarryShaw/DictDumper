# Security Policy

## Supported Versions

Security fixes land on the current stable line. Older lines are not patched; upgrade instead.

| Version | Supported | Notes             |
| ------- | --------- | ----------------- |
| 1.2.x   | ✅        | current stable    |
| 1.1.x   | ❌        | no longer patched |
| 1.0.x   | ❌        | no longer patched |
| 0.x     | ❌        | no longer patched |

Supported interpreters are the ones CI tests: CPython 3.11 through 3.15, and PyPy 3.12. A report
that only reproduces on another interpreter is still welcome.

## Reporting a Vulnerability

**Please do not open a public issue for a security problem.** Use GitHub's private
vulnerability reporting instead:

- <https://github.com/JarryShaw/DictDumper/security/advisories/new>

It opens an advisory visible only to the maintainer, so a patch can be prepared
before anything is public, and a CVE issued if one is warranted. If you cannot use
it, email the maintainer address in [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) and
say the report is a security issue.

Please include whatever you have:

- the version of `dictdumper` and the Python interpreter,
- what an attacker gains, and what they need in order to get it,
- a short script that reproduces it -- **strip anything sensitive from the input
  first**, since data from a real system tends to carry more than the bug.

## What to Expect

This is a single-maintainer project, so response is best-effort:

- an acknowledgement that the report arrived, normally within a week,
- once reproduced, an assessment of whether it is accepted and a rough severity,
- a fix on the supported lines above, released as a patch version, with credit in
  the changelog unless you would rather not be named.

If a report is declined, you are told why -- most often that it describes expected
behaviour, which the threat model below covers.

## Threat Model

DictDumper writes whatever the caller passes it, and those values often come from an
untrusted source: a parsed packet, a request, another program's output. Vulnerabilities
in how they are written are in scope, in particular:

- a block name, key or value that changes the structure of a `JSON`, `JSONL`,
  `PLIST`, `TOML` or `YAML` document -- ending its string or element early, or adding
  a key, element, line, table or document the input did not have -- rather than
  reading back as the text it was. A character a format cannot hold, a surrogate or a
  code point XML forbids, is written as the
  [type table](https://jarryshaw.github.io/DictDumper/formats.html#type-table) says,
  such as the text of its `\uXXXX` escape in `TOML` and `YAML`, with a
  `UnicodeWarning`; one in a block name reads back as in a key. Each of these formats
  escapes all three for this reason
  ([#121](https://github.com/JarryShaw/DictDumper/issues/121),
  [#125](https://github.com/JarryShaw/DictDumper/issues/125)), a line break included,
  so a `JSONL` block stays on its line,
- anything that executes code, or reads or writes a file other than the one the dumper
  was given, as a result of the *contents* of a value.

Out of scope:

- the output path. A dumper opens the path it is given and truncates it, and never
  derives a path from a value; keeping untrusted input out of that path is the
  caller's job,
- `Tree` output, which writes values as a view for people to read rather than a format
  to parse back, so a value that imitates the lines around it is not a vulnerability,
- output that is wrong, or that a standard reader such as `json`, `plistlib`, `tomllib`
  or a YAML safe loader rejects, without the input choosing its structure; that is an
  ordinary bug and belongs in a public issue.

## Handling Untrusted Values

- **Keep untrusted input out of the path.** Creating a dumper truncates the file it
  names, so a path built from input can overwrite any file the process can write.
- **Read the output with the format's own reader**, such as `json` (a line at a time
  for `JSONL`), `plistlib`, `tomllib` or a YAML safe loader such as PyYAML's
  `safe_load_all`, rather than by matching its text.
- **Expect failure.** A value of an unsupported type raises
  `dictdumper.utilities.exceptions.DumperError`, and deeply nested input can raise
  `RecursionError`. Either is raised before the file is opened, so the file stays as
  it was after the last block that succeeded and the dumper can go on to the next
  block. An `OSError` while writing, such as a full disk, can leave the file partway
  through the block only when restoring it afterwards fails too; the error then says so
  in a note, and the next block that succeeds repairs the file.
