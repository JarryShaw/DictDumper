# -*- coding: utf-8 -*-
"""#167: every draw.io diagram is committed as its source beside its SVG export, and embedded.

PyPCAPKit's *Diagrams* convention commits a draw.io diagram as
:file:`docs/source/_static/diagrams/<name>.drawio` beside its SVG export
:file:`<name>.svg`, which a page embeds with an ``:alt:`` and which is re-exported after
every edit to the source.

* :class:`DiagramSourceTests` -- the directory holds a ``.drawio`` (#322), each ``.svg``
  there has its ``.drawio``, a dark twin ``<name>-dark.svg`` its own
  ``<name>-dark.drawio`` (#298), and each ``.drawio`` its ``.svg``. The helpers pass an
  empty or absent directory.
* :class:`DiagramExportTests` -- each export carries a copy of the diagram it was
  exported from, the same as its ``.drawio``, and both are uncompressed, so a source
  edited without a re-export fails (#298).
* :class:`DiagramEmbedTests` -- each export, a dark twin included, is embedded, and a
  page embeds one with an ``:alt:``.
* :class:`ReadmeImageTests` -- each README image has alt text, and each of its URLs is an
  absolute raw URL on ``main`` naming a file in the tree. PyPI renders the README,
  resolves no relative path and should show released files, not ``develop``'s (#291).
  The source distribution ships the README but not the files it names, so there,
  with no :file:`.github/` to mark a checkout, the file goes unchecked. A diagram is
  a ``<picture>`` whose dark ``<source>`` is its dark twin: GitHub follows it, and
  PyPI drops the ``<source>`` and shows the ``<img>``.
* :class:`ReadmeLinkTests` -- each README link is absolute, and one to a file of this
  repository is on ``main`` and names a file in the tree, for the same reasons; the
  source distribution again leaves the file unchecked (#272). A fragment, ``#name``, is a
  place on the page, not a path.
* :class:`DiagramThemeTests` -- each diagram takes the docs' Mermaid theme, so the two
  kinds look alike (#246): each ``.drawio`` cell and its ``.svg`` in the ``default``
  theme, and the dark twin in the ``dark`` one, its ``<name>-dark.drawio`` only
  recolouring ``<name>.drawio`` and its ``<name>-dark.svg`` drawing the same shapes,
  styled alike but for their paints. Each export draws its source's cells, each in its
  cell's look (#322) and each box and link where the source places it up to one offset
  for the whole export, a page shows the export and then its twin under one ``:alt:``,
  switched by furo's ``only-light`` and ``only-dark``, and each model keeps a draw.io
  re-export in its theme. A cell sets no style key but the theme's and its layout's, and
  an export paints each role in its colour, sets each label as :data:`TEXT` or
  :data:`HTML`, draws each link at its edge's width, undashed, with its arrowhead and
  label where draw.io puts them, and draws no opacity, filter, text decoration or border
  (#338). Each link label has a background where its edge sets one, round its text, as
  draw.io fits it (#319).

The checks read the tree's files, and import nothing of the package.

"""

from __future__ import annotations

import pathlib
import re
import subprocess  # nosec: B404
import sys
from collections import Counter
import tempfile
import unittest
import urllib.parse
import xml.etree.ElementTree as ET
from typing import TYPE_CHECKING

from tests import _workflows

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from typing import Optional

ROOT = _workflows.ROOT
README = ROOT / 'README.md'
SOURCE_DIR = ROOT / 'docs' / 'source'

#: The directory holding each diagram's source beside its export.
DIAGRAMS = SOURCE_DIR / '_static' / 'diagrams'

#: The suffix of a diagram's source, and that of the export a page embeds.
SOURCE, EXPORT = '.drawio', '.svg'
#: What the dark twin adds to its stem: ``<name>-dark.svg`` beside ``<name>.svg``, and its
#: source ``<name>-dark.drawio`` beside ``<name>.drawio``.
TWIN = '-dark'
#: How to re-export a diagram so it passes, named in each failure.
REEXPORT = ('export it again from its .drawio with the diagram included and uncompressed '
            '(draw.io: --embed-diagram --uncompressed)')

#: Where a README image is served from: this repository's ``main``, raw.
RAW = 'https://raw.githubusercontent.com/JarryShaw/DictDumper/main/'
#: Where a README link to a file of this repository points: its page on ``main``.
MAIN = 'https://github.com/JarryShaw/DictDumper/blob/main/'
#: A link to a file of this repository on any branch, capturing the branch and the path.
BRANCH = re.compile(r'https://github\.com/JarryShaw/DictDumper/blob/(?P<ref>[^/?#]+)/(?P<path>[^?#]*)')

#: A Markdown image, capturing its alt text and its URL ahead of any title, or the label of a reference to a
#: definition (:data:`DEFINITION`): full, ``![alt][label]``, collapsed, ``![alt][]``, or shortcut, ``![alt]``.
IMAGE = re.compile(r'!\[(?P<alt>[^\]]*)\](?:\((?P<url>[^)\s]+)(?:\s[^)]*)?\)|\[(?P<label>[^\]]*)\]|(?![(\[]))')
#: A tag's attributes, up to the ``>`` ending it, which a quoted value may hold. Each character has one way to
#: match: a quoted value after its ``=``, an ``=`` opening none, or any other character but ``>``. So a tag has
#: one parse, and a search for one with no ``>`` fails in linear time rather than trying every split.
HELD = r'''(?:=\s*"[^"]*"|=\s*'[^']*'|=(?!\s*"[^"]*"|\s*'[^']*')|[^>=])*'''
#: An HTML ``<picture>``, an ``<img>`` or ``<source>`` tag, in any case as HTML reads them, and a tag's attribute,
#: its value in double quotes, single quotes or none.
PICTURE = re.compile(r'<picture\b' + HELD + r'>(?P<body>.*?)</picture\s*>', re.S | re.I)
TAG = re.compile(r'<(?P<tag>img|source)\b(?P<attributes>' + HELD + ')>', re.I)
ATTRIBUTE = re.compile(r'''(?P<name>[^\s"'>/=]+)\s*=\s*'''
                       r'''(?:"(?P<double>[^"]*)"|'(?P<single>[^']*)'|(?P<bare>[^\s"'=<>`]+))''')
#: A Markdown link, capturing its URL ahead of any title, or the label of a reference to a definition: full,
#: ``[text][label]``, collapsed, ``[text][]``, or shortcut, ``[text]``; and an HTML ``<a>`` tag, in any case.
LINK = re.compile(r'\[(?P<text>[^\]]*)\](?:\((?P<url>[^)\s]+)(?:\s[^)]*)?\)|\[(?P<label>[^\]]*)\]|(?![(\[]))')
ANCHOR = re.compile(r'<a\b(?P<attributes>' + HELD + ')>', re.I)
#: A Markdown link reference definition, capturing its label and its URL, which may be in angle brackets; a
#: footnote's, ``[^label]:``, is none.
DEFINITION = re.compile(r'^ {0,3}\[(?!\^)(?P<label>[^\]]+)\]:[ \t]*\n?[ \t]*(?P<url><[^>\n]*>|\S+)[^\n]*', re.M)
#: The media a ``<picture>`` shows a diagram's dark twin under.
DARK = '(prefers-color-scheme: dark)'
#: A reST ``figure`` or ``image`` directive, capturing its indent, its kind and its target.
DIRECTIVE = re.compile(r'^(?P<indent>\s*)\.\. +(?P<kind>figure|image):: +(?P<target>\S+)\s*$')
#: One option of a directive, as ``:name: body``.
OPTION = re.compile(r'^:(?P<name>[\w-]+):\s*(?P<body>.*)$')

# The docs render Mermaid 12.4.1 (``mermaid_version`` in docs/source/conf.py) in its
# default theme, as conf.py sets none. Each value below is how that theme's flowchart
# styles paint a node, a link and a label.
#: Every label: ``"trebuchet ms", verdana, arial, sans-serif`` at 16px in ``#333``,
#: neither bold nor italic.
FONT = {'fontFamily': 'Trebuchet MS,Verdana,Arial,sans-serif', 'fontSize': '16', 'fontColor': '#333333',
        'fontStyle': '0'}
#: A node (``.node rect``): square, 1px and undashed.
NODE = {'fillColor': '#ECECFF', 'strokeColor': '#9370DB', 'strokeWidth': '1', 'dashPattern': None,
        'corner': 'square'}
#: A link (``.flowchart-link``) at 1px, its label's background (``.edgeLabel``), and the
#: ``endSize`` that draws Mermaid's filled 8px arrowhead, since draw.io adds the line's width.
EDGE = {'strokeColor': '#333333', 'strokeWidth': '1', 'dashPattern': None, 'labelBackgroundColor': '#E8E8E8',
        'endArrow': 'block', 'endFill': '1', 'endSize': '7'}

#: What a node's Mermaid equivalent changes, by diagram and draw.io cell id: a stadium's
#: round ends. The fixtures also override a node with :data:`ABSTRACT`, a ``classDef``
#: that dashes it and sets its label in italics.
ABSTRACT = {'dashPattern': '6 3', 'fontStyle': '2'}
STADIUM = {'corner': 'stadium'}
OVERRIDES = {
    'write-cycle': {'done': STADIUM},
}
#: The layout keys the sources use, which lay out a label, route a link or fix where it leaves and
#: enters its boxes.
LAYOUT = ('html', 'whiteSpace', 'edgeStyle', 'exitX', 'exitY', 'exitDx', 'exitDy', 'entryX', 'entryY', 'entryDx',
          'entryDy')
#: The style keys a cell may set: :func:`_look`'s, bar the ``corner`` it reads from ``rounded``
#: and ``arcSize``, and :data:`LAYOUT`'s. These are allowed rather than the others denied, as
#: draw.io's keys are open-ended; ``shadow``, ``opacity``, ``align`` and ``labelBorderColor``
#: each draw what Mermaid's theme does not (#338).
ALLOWED = frozenset((*FONT, *NODE, *EDGE, 'dashed', 'fixDash', 'rounded', 'arcSize', *LAYOUT)) - {'corner'}

#: The page behind the light export, opaque since the theme's dark ink is unreadable on a dark page.
BACKDROP = '#FFFFFF'
#: What keeps a model light when draw.io re-exports it: adaptive colours off, which would
#: invert the theme for a dark viewer, the backdrop, and no diagram-wide shadow, as
#: Mermaid's theme draws none.
LIGHT = {'adaptiveColors': 'none', 'background': BACKDROP, 'shadow': '0'}
#: What keeps a dark twin's model in its theme: :data:`LIGHT`'s, but no page, as Mermaid's
#: dark theme paints none.
CLEAR = {**LIGHT, 'background': 'none'}

#: The SVG namespace, which ElementTree prefixes to each tag.
SVG = '{http://www.w3.org/2000/svg}'
#: The paints, as attributes or ``style`` declarations: all a dark twin changes. Only the
#: light ``<svg>`` sets a ``background``, for its backdrop.
PAINT = frozenset(('fill', 'stroke', 'color', 'background-color', 'background'))
#: The elements that draw a shape rather than text.
SHAPES = {'rect', 'path', 'polygon', 'polyline', 'line', 'circle', 'ellipse'}
#: How far an export's coordinate may sit from its source's, as an export rounds to 0.01.
EPS = 0.01
#: A ``translate()`` in an SVG ``transform``, the one transform an export's offset may use.
TRANSLATE = re.compile(r'translate\(\s*(?P<x>[-+.\deE]+)(?:[\s,]+(?P<y>[-+.\deE]+))?\s*\)')
#: A token of a path's ``d``: a number, a command, a separator or anything else.
TOKEN = re.compile(r'(?P<number>[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)|(?P<command>[A-Za-z])|[\s,]+|(?P<other>.)')
#: The commands draw.io draws a link with, each by how many numbers it takes at a time.
ARITY = {'M': 2, 'L': 2, 'H': 1, 'V': 1, 'Q': 4, 'C': 6}
#: :data:`FONT`'s family as SVG spells it, lower-cased and unquoted.
STACK = 'trebuchet ms,verdana,arial,sans-serif'
#: How a ``<text>`` label is set: upright, at normal weight and centred on where draw.io places it.
TEXT = {'font-style': 'normal', 'font-weight': 'normal', 'text-anchor': 'middle'}
#: How draw.io sets an HTML label, by the property it writes: centred both ways in its box, as
#: Mermaid centres a node's, at draw.io's line height and wrapped.
HTML = {'text-align': 'center', 'justify-content': 'unsafe center', 'align-items': 'unsafe center',
        'line-height': '1.2', 'white-space': 'normal'}
#: What no element of an export sets, as an attribute or in its ``style``, but to ``none``: an
#: opacity, a filter, as draw.io draws a shadow, a text decoration or a border. Mermaid's theme
#: draws none of them.
EFFECTS = ('opacity', 'fill-opacity', 'stroke-opacity', 'filter', 'text-decoration', 'border')
# Under furo's dark mode, sphinxcontrib-mermaid renders in Mermaid's ``dark`` theme, so
# each export has a twin in it. Each role's colour in the ``default`` and ``dark`` themes,
# by the theme variable flowchart/styles.ts paints it with:
#: ``mainBkg``, ``nodeBorder``, ``lineColor`` (a link and its arrowhead),
#: ``edgeLabelBackground``, and ``textColor`` (every label).
PALETTE = {
    'node': ('#ECECFF', '#1F2020'),
    'border': ('#9370DB', '#CCCCCC'),
    'link': ('#333333', '#D3D3D3'),
    'label': ('#E8E8E8', '#585858'),
    'ink': ('#333333', '#CCCCCC'),
}
#: How the dark twin repaints each colour of its export, by whether the element paints text.
DARKER = {
    'shape': {**{light: dark for role, (light, dark) in PALETTE.items() if role != 'ink'}, 'none': 'none'},
    'text': {PALETTE['ink'][0]: PALETTE['ink'][1], 'none': 'none'},
}
#: :data:`NODE`, :data:`EDGE` and :data:`FONT` in the ``dark`` theme, which a
#: ``<name>-dark.drawio`` takes.
DARK_NODE = {**NODE, 'fillColor': PALETTE['node'][1], 'strokeColor': PALETTE['border'][1]}
DARK_EDGE = {**EDGE, 'strokeColor': PALETTE['link'][1], 'labelBackgroundColor': PALETTE['label'][1]}
DARK_FONT = {**FONT, 'fontColor': PALETTE['ink'][1]}
#: The style keys the two themes colour apart, which alone may differ between a
#: ``<name>-dark.drawio`` and its ``<name>.drawio``.
COLOURS = frozenset(key for light, dark in ((NODE, DARK_NODE), (EDGE, DARK_EDGE), (FONT, DARK_FONT))
                    for key, value in light.items() if value != dark[key])


def docs() -> 'None':
    """Skip the caller where the Sphinx project is missing, as in the source distribution, whose
    :file:`docs/` holds only the changelog pages (#427)."""
    conf = SOURCE_DIR / 'conf.py'
    if not conf.is_file():
        raise unittest.SkipTest(f'{conf.relative_to(ROOT).as_posix()} is not shipped in the source distribution')


def _unpaired(directory: 'pathlib.Path') -> 'tuple[list[str], list[str]]':
    """The names in ``directory`` of each export without its source, a dark twin's included, and the reverse."""
    if not directory.is_dir():
        return [], []
    sources = {path.stem for path in directory.glob(f'*{SOURCE}') if path.is_file()}
    exports = {path.stem for path in directory.glob(f'*{EXPORT}') if path.is_file()}
    return sorted(exports - sources), sorted(sources - exports)


def _model(mxfile: 'str') -> 'Optional[list[tuple]]':
    """Each page's ``<root>`` in a draw.io file, attributes sorted; :data:`None` if compressed."""

    def canon(element: 'ET.Element') -> 'tuple':
        return element.tag, tuple(sorted(element.attrib.items())), tuple(canon(child) for child in element)

    pages = ET.fromstring(mxfile).findall('diagram')
    roots = [page.find('mxGraphModel/root') for page in pages]
    if not pages or any(root is None for root in roots):
        return None
    return [canon(root) for root in roots if root is not None]


def _stale(directory: 'pathlib.Path') -> 'list[str]':
    """Why each export in ``directory`` does not carry the diagram its ``.drawio`` holds.

    A ``<name>-dark.svg`` carries its own ``<name>-dark.drawio``. Only each page's cells
    count, as draw.io may restamp the file's and the model's own attributes, such as its
    version and the view.

    """
    found = []
    for source in sorted(directory.glob(f'*{SOURCE}')):
        export = source.with_suffix(EXPORT)
        if not export.is_file():
            continue
        model = _model(source.read_text(encoding='utf-8'))
        if model is None:
            found.append(f'{source.name}: compressed, so save it uncompressed')
            continue
        embedded = ET.parse(export).getroot().get('content')
        if embedded is None:
            found.append(f'{export.name}: carries no copy of its diagram, so {REEXPORT}')
        elif _model(embedded) is None:
            found.append(f'{export.name}: carries a compressed copy, so {REEXPORT}')
        elif _model(embedded) != model:
            found.append(f'{export.name}: exported from another version of {source.name}, so {REEXPORT}')
    return found


def _untwinned(directory: 'pathlib.Path') -> 'tuple[list[str], list[str]]':
    """The names in ``directory`` of each export without its dark twin, and the reverse."""
    if not directory.is_dir():
        return [], []
    stems = {path.stem for path in directory.glob(f'*{EXPORT}') if path.is_file()}
    exports = {stem for stem in stems if not stem.endswith(TWIN)}
    twins = {stem[:-len(TWIN)] for stem in stems if stem.endswith(TWIN)}
    return sorted(exports - twins), sorted(twins - exports)


def _embeds(text: 'str') -> 'list[tuple[str, str, tuple[str, ...]]]':
    """The target, the ``:alt:`` text, empty if none, and the classes of each directive in ``text``.

    A directive's options are its more-indented lines up to the first blank one, and an
    option runs on over the lines indented past it. The classes are those of the element
    furo shows or hides: a figure's ``:figclass:``, since its ``:class:`` reaches only the
    image inside, and an image's ``:class:``.

    """
    found = []  # type: list[tuple[str, str, tuple[str, ...]]]
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = DIRECTIVE.match(line)
        if match is None:
            continue
        indent, options, name = len(match['indent']), {}, None  # type: int, dict[str, list[str]], Optional[str]
        for option in lines[index + 1:]:
            if not option.strip() or len(option) - len(option.lstrip()) <= indent:
                break
            field = OPTION.match(option.strip())
            if field is not None:
                name = field['name']
                options[name] = [field['body'].strip()]
            elif name is not None:
                options[name].append(option.strip())
        holder = 'figclass' if match['kind'] == 'figure' else 'class'
        found.append((match['target'], ' '.join(part for part in options.get('alt', []) if part),
                      tuple(' '.join(options.get(holder, [])).split())))
    return found


def _page_embeds() -> 'list[tuple[pathlib.Path, pathlib.Path, str, tuple[str, ...]]]':
    """Each page's embeds, as (page, file named, alt text, classes)."""
    return [(page, _resolve(target, page), alt, classes)
            for page in sorted(SOURCE_DIR.rglob('*.rst'))
            for target, alt, classes in _embeds(page.read_text(encoding='utf-8'))]


def _definitions(text: 'str') -> 'dict[str, list[str]]':
    """The URLs of the link reference definitions in ``text``, in order, by their label as CommonMark matches
    one: case folded, its whitespace collapsed. CommonMark takes a label's first, but each is kept, so one read
    where none is (:func:`_readme_links`) cannot hide the one that counts."""
    found: 'dict[str, list[str]]' = {}
    for match in DEFINITION.finditer(text):
        url = match['url'][1:-1] if match['url'].startswith('<') else match['url']
        found.setdefault(_label(match['label']), []).append(url)
    return found


def _label(label: 'str') -> 'str':
    """The reference ``label``, as CommonMark matches one to its definition."""
    return ' '.join(label.split()).casefold()


def _marked(pattern: 're.Pattern[str]', text: 'str', definitions: 'dict[str, list[str]]',
            group: 'str') -> 'Iterator[tuple[re.Match[str], str]]':
    """Each image or link the :data:`IMAGE` or :data:`LINK` ``pattern`` finds in ``text``, with its URL: its own,
    or each one ``definitions`` give the label of its reference, its ``group`` but in a full one. A reference to
    no definition is text, so the search goes on past its first brackets."""
    position = 0
    while (match := pattern.search(text, position)) is not None:
        urls = ([match['url']] if match['url'] is not None
                else definitions.get(_label(match['label'] or match[group]), []))
        position = match.end() if urls else match.end(group) + 1
        yield from ((match, url) for url in urls)


def _attributes(text: 'str') -> 'dict[str, str]':
    """The attributes of a tag holding ``text``, by their names, lowercased as HTML reads them; the first of a
    name's counts."""
    found: 'dict[str, str]' = {}
    for match in ATTRIBUTE.finditer(text):
        value = next(value for value in (match['double'], match['single'], match['bare']) if value is not None)
        found.setdefault(match['name'].lower(), value)
    return found


def _readme_images(text: 'str') -> 'list[tuple[str, str, list[tuple[str, str]]]]':
    """Each image in ``text``: its alt text, its URL, and the media and URL of each ``<source>``.

    An image is a Markdown one, inline or a reference to its definition, or an
    ``<img>``; a ``<source>`` counts only in the ``<picture>`` holding the ``<img>``.

    """
    definitions = _definitions(text)
    pictures = [(match.start(), match.end(), match['body']) for match in PICTURE.finditer(text)]
    found: 'list[tuple[int, str, str, list[tuple[str, str]]]]' = [
        (match.start(), match['alt'].strip(), url, []) for match, url in _marked(IMAGE, text, definitions, 'alt')]
    for match in TAG.finditer(text):
        if match['tag'].lower() != 'img':
            continue
        attributes = _attributes(match['attributes'])
        body = next((body for start, end, body in pictures if start <= match.start() < end), '')
        sources = [_attributes(tag['attributes']) for tag in TAG.finditer(body) if tag['tag'].lower() == 'source']
        found.append((match.start(), attributes.get('alt', '').strip(), attributes.get('src', ''),
                      [(source.get('media', ''), source.get('srcset', '')) for source in sources]))
    return [(alt, url, sources) for _, alt, url, sources in sorted(found, key=lambda image: image[0])]


def _readme_faults(text: 'str', root: 'pathlib.Path', *, tree: 'bool' = True) -> 'list[str]':
    """Each image in ``text`` without alt text, and each URL of one off :data:`RAW` or, with ``tree``, naming
    no file under ``root``."""
    faults = []
    for alt, url, sources in _readme_images(text):
        if not alt:
            faults.append(f'{url}: no alt text')
        for link in (url, *(srcset for _, srcset in sources)):
            if not link.startswith(RAW):
                faults.append(f'{link}: not an absolute raw URL on main ({RAW})')
            elif tree and not (root / link[len(RAW):]).is_file():
                faults.append(f'{link}: names no file in the tree')
    return faults


def _readme_untwinned(text: 'str') -> 'list[str]':
    """Each image in ``text`` of a diagram's export without its dark twin as the :data:`DARK` ``<source>``."""
    diagrams = f'{RAW}{DIAGRAMS.relative_to(ROOT).as_posix()}/'
    faults = []
    for _, url, sources in _readme_images(text):
        if not url.startswith(diagrams) or not url.endswith(EXPORT):
            continue
        stem = url[:-len(EXPORT)]
        if stem.endswith(TWIN):
            faults.append(f'{url}: is a dark twin, so it belongs in a <source>')
        elif (DARK, f'{stem}{TWIN}{EXPORT}') not in sources:
            faults.append(f'{url}: carries no <source media="{DARK}" srcset="{stem}{TWIN}{EXPORT}">')
    return faults


def _readme_links(text: 'str') -> 'list[str]':
    """The URL of each link in ``text``, a Markdown one, inline or a reference to its definition, or an
    ``<a>``, in order.

    Each image and each definition is blanked first, as :data:`LINK` would read either as
    a link: a linked image then gives its link alone, and the image is left to
    :func:`_readme_faults`.

    Links and images are read in code spans, code blocks and HTML comments too, and so is
    a definition opening a line in a fenced block, an HTML comment or a paragraph's
    continuation line, all of which CommonMark reads as text. Each such read can only add
    a URL to check, and a reference checks every definition of its label
    (:func:`_definitions`), so these over-reads fail safe: a fault may be named where
    nothing renders, and none is hidden.

    """
    definitions = _definitions(text)
    spans = [match.span() for match, _ in _marked(IMAGE, text, definitions, 'alt')]
    for start, end in spans + [match.span() for match in DEFINITION.finditer(text)]:
        text = text[:start] + re.sub(r'[^\n]', ' ', text[start:end]) + text[end:]
    found = [(match.start(), url) for match, url in _marked(LINK, text, definitions, 'text')]
    for match in ANCHOR.finditer(text):
        attributes = _attributes(match['attributes'])
        if 'href' in attributes:
            found.append((match.start(), attributes['href']))
    return [url for _, url in sorted(found)]


def _readme_link_faults(text: 'str', root: 'pathlib.Path', *, tree: 'bool' = True) -> 'list[str]':
    """Each link in ``text`` that is relative, or to a file of this repository off ``main`` or, with
    ``tree``, naming no file under ``root``."""
    faults = []
    for url in _readme_links(text):
        parts, branch = urllib.parse.urlsplit(url), BRANCH.match(url)
        if not (parts.scheme or parts.netloc or url.startswith('#')):
            faults.append(f'{url}: not an absolute URL')
        elif branch is not None and branch['ref'] != 'main':
            faults.append(f'{url}: not on main ({MAIN})')
        elif branch is not None and tree and not (root / branch['path']).is_file():
            faults.append(f'{url}: names no file in the tree')
    return faults


def _resolve(target: 'str', page: 'pathlib.Path') -> 'pathlib.Path':
    """The file a directive on ``page`` names, a leading ``/`` being the source directory."""
    if target.startswith('/'):
        return (SOURCE_DIR / target.lstrip('/')).resolve()
    return (page.parent / target).resolve()


def _look(style: 'str') -> 'dict[str, Optional[str]]':
    """The themed keys of a draw.io ``style``, as it renders: a default is filled in.

    A dash pattern counts only on a dashed cell, and only fixed, since draw.io otherwise
    scales it by the stroke width; an unfixed one reads as ``"<pattern> scaled"``. A
    corner is ``square``, ``stadium`` (round ends, ``arcSize=50``) or its arc size.

    """
    keys = dict(token.partition('=')[::2] for token in style.split(';') if token)
    dash = None
    if keys.get('dashed') == '1':
        dash = keys.get('dashPattern', '3 3') + ('' if keys.get('fixDash') == '1' else ' scaled')
    corner = 'square'
    if keys.get('rounded') == '1':
        corner = 'stadium' if keys.get('arcSize') == '50' else f'arcSize {keys.get("arcSize", "15")}'
    look = {key: keys.get(key) for key in (*FONT, *NODE, *EDGE)}
    return {**look, 'strokeWidth': keys.get('strokeWidth', '1'), 'fontStyle': keys.get('fontStyle', '0'),
            'dashPattern': dash, 'corner': corner}


def _off_theme(directory: 'pathlib.Path',
               overrides: 'dict[str, dict[str, dict[str, str]]]') -> 'list[str]':
    """Each cell of each ``.drawio`` styled off its theme or by a key off :data:`ALLOWED`, and each override
    naming no cell.

    A ``<name>-dark.drawio`` is in the ``dark`` theme and any other in the ``default``
    one; both take the overrides listed for ``<name>``.

    """
    found = []
    for path in sorted(directory.glob(f'*{SOURCE}')):
        dark = path.stem.endswith(TWIN)
        node, edge, font = (DARK_NODE, DARK_EDGE, DARK_FONT) if dark else (NODE, EDGE, FONT)
        extra = dict(overrides.get(path.stem[:-len(TWIN)] if dark else path.stem, {}))
        for cell in ET.parse(path).getroot().iter('mxCell'):
            style = cell.get('style', '')
            look = _look(style)
            if cell.get('edge') == '1':
                want = {**edge, **font}
            elif cell.get('vertex') == '1':
                want = {**node, **font, **extra.pop(cell.get('id', ''), {})}
            else:
                continue
            found += [f'{path.name}: {cell.get("id")} has {key}={look[key]}, not {value}'
                      for key, value in want.items() if look[key] != value]
            found += [f'{path.name}: {cell.get("id")} has {key}={value}, off the theme'
                      for key, value in (token.partition('=')[::2] for token in style.split(';') if token)
                      if key not in ALLOWED]
        found += [f'{path.name}: the override for {name} names no cell' for name in extra]
    return found


def _drift(directory: 'pathlib.Path') -> 'list[str]':
    """Each cell of a ``<name>-dark.drawio`` that differs from ``<name>.drawio`` beyond its colours.

    Ids, values, geometry and every style key but :data:`COLOURS` must match, so the light
    file is the one source of the diagram and the dark one only recolours it.

    """

    def canon(element: 'ET.Element') -> 'tuple':
        attrib = dict(element.attrib)
        if 'style' in attrib:
            keys = dict(token.partition('=')[::2] for token in attrib['style'].split(';') if token)
            attrib['style'] = repr(sorted(item for item in keys.items() if item[0] not in COLOURS))
        return element.tag, tuple(sorted(attrib.items())), tuple(canon(child) for child in element)

    def cells(path: 'pathlib.Path') -> 'dict[str, tuple]':
        return {str(cell.get('id')): canon(cell) for cell in ET.parse(path).getroot().iter('mxCell')}

    found = []
    for dark in sorted(directory.glob(f'*{TWIN}{SOURCE}')):
        light = dark.with_name(dark.name[:-len(TWIN + SOURCE)] + SOURCE)
        if not light.is_file():
            continue
        ours, theirs = cells(dark), cells(light)
        found += [f'{dark.name}: {cell} differs from {light.name} beyond its colours'
                  for cell in sorted(ours.keys() | theirs.keys()) if ours.get(cell) != theirs.get(cell)]
    return found


def _not_light(directory: 'pathlib.Path') -> 'list[str]':
    """Each ``.drawio`` whose model a draw.io re-export would not keep in its theme, or with none to read.

    A ``<name>-dark.drawio`` keeps :data:`CLEAR` instead. A model without a ``background``
    paints no page, as PyPCAPKit's exports show, and one without a ``shadow`` draws none.

    """
    found = []
    for path in sorted(directory.glob(f'*{SOURCE}')):
        want = CLEAR if path.stem.endswith(TWIN) else LIGHT
        models = [{'background': 'none', 'shadow': '0', **model.attrib}
                  for model in ET.parse(path).getroot().iter('mxGraphModel')]
        if not models:
            found.append(f'{path.name}: holds no uncompressed model, so save it uncompressed')
        found += [f'{path.name}: its model has {key}={model.get(key)}, not {value}'
                  for model in models for key, value in want.items() if model.get(key) != value]
    return found


def _colour(value: 'str') -> 'str':
    """A paint as upper-case ``#RRGGBB``, as a draw.io export may lower-case or shorten it, or a browser
    write it as ``rgb()`` or ``white``."""
    value = {'white': '#FFFFFF'}.get(value.strip().lower(), value.strip())
    rgb = re.fullmatch(r'rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)', value)
    if rgb is not None:
        value = '#' + ''.join(f'{int(part):02X}' for part in rgb.groups())
    if re.fullmatch(r'#[0-9A-Fa-f]{3}', value):
        value = '#' + ''.join(digit * 2 for digit in value[1:])
    return value.upper() if value.startswith('#') else value


def _own(element: 'ET.Element', keys: 'Iterable[str]') -> 'dict[str, str]':
    """Which of ``keys`` ``element`` sets itself, by attribute or in its ``style``, which wins."""
    keys = set(keys)
    own = {key: value for key, value in element.attrib.items() if key in keys}
    for declaration in element.get('style', '').split(';'):
        key, _, value = declaration.partition(':')
        if key.strip() in keys:
            own[key.strip()] = value.strip()
    return own


def _paint(element: 'ET.Element') -> 'dict[str, str]':
    """The colours and font ``element`` sets itself: an SVG shape's fill and stroke, and an HTML label's colour
    and background."""
    return _own(element, ('fill', 'stroke', 'color', 'background-color', 'font-family', 'font-size'))


def _inherited(element: 'ET.Element', key: 'str', parents: 'dict[ET.Element, ET.Element]') -> 'Optional[str]':
    """The ``key`` ``element`` renders with: its own, else the nearest ancestor's in ``parents``; :data:`None`
    where none sets it."""
    here = element  # type: Optional[ET.Element]
    while here is not None:
        own = _own(here, (key,))
        if key in own:
            return own[key]
        here = parents.get(here)
    return None


def _painted(element: 'ET.Element', inherited: 'Optional[dict[str, str]]' = None
             ) -> 'Iterator[tuple[ET.Element, dict[str, str], dict[str, str]]]':
    """Each element from ``element`` down, with what it sets and what it renders with."""
    own = _paint(element)
    here = {**(inherited or {'fill': '#000000'}), **own}
    yield element, own, here
    for child in element:
        yield from _painted(child, here)


def _lines(element: 'ET.Element') -> 'list[str]':
    """The lines of the HTML from ``element`` down: its text, broken at each ``<br>``."""
    lines = [element.text or '']
    for child in element:
        if child.tag.rpartition('}')[2] == 'br':
            lines.append('')
        else:
            first, *rest = _lines(child)
            lines[-1] += first
            lines += rest
        lines[-1] += child.tail or ''
    return lines


def _backdrop(root: 'ET.Element') -> 'list[ET.Element]':
    """Each element painting an export's backdrop :data:`BACKDROP`: the ``<svg>``, where its style sets the page as a
    draw.io export's does, and the full-size ``<rect>`` such an export draws first; else the first ``<rect>``."""
    first = next(root.iter(f'{SVG}rect'), None)
    filled = [] if first is None or _colour(_paint(first).get('fill', '#000000')) != BACKDROP else [first]
    for declaration in root.get('style', '').split(';'):
        key, _, value = declaration.partition(':')
        if key.strip() in ('background', 'background-color') and _colour(value) == BACKDROP:
            return [root, *(rect for rect in filled if rect.get('width') == rect.get('height') == '100%')]
    return filled


def _roles(element: 'ET.Element', backgrounds: 'set[ET.Element]') -> 'dict[str, str]':
    """The :data:`PALETTE` role of each paint ``element`` may set, by key, as its cell's style colours it.

    A stroked ``<rect>`` is a box, filled as ``fillColor`` and stroked as ``strokeColor``,
    an unfilled ``<path>`` a link and any other ``<path>`` its arrowhead, each painted as
    ``strokeColor``, and a ``<rect>`` in ``backgrounds`` a link label's background, as
    ``labelBackgroundColor``. A ``<text>``'s fill and any ``color`` ink a label, as
    ``fontColor``.

    """
    tag, paint = element.tag.rpartition('}')[2], _paint(element)
    if element in backgrounds:
        roles = {'fill': 'label'}
    elif tag == 'rect' and paint.get('stroke', 'none') != 'none':
        roles = {'fill': 'node', 'stroke': 'border'}
    elif tag == 'path':
        roles = {'stroke': 'link'} if paint.get('fill') == 'none' else {'fill': 'link', 'stroke': 'link'}
    else:
        roles = {'fill': 'ink'} if tag == 'text' else {}
    return {**roles, 'color': 'ink'}


def _off_theme_exports(directory: 'pathlib.Path') -> 'list[str]':
    """Each export off its theme: a paint, a label's font, ink or setting, an effect, or the light export's backdrop.

    A paint takes its role's colour by :func:`_roles`, and one with no role any of the
    theme's. A link label's background is each ``<rect>`` beside its ``<text>`` in a
    ``<g>``. A label is a ``<text>``, inked by its fill and set as :data:`TEXT`, or an
    element of a ``<foreignObject>`` holding text, as draw.io draws one in HTML, inked by
    its colour and set as :data:`HTML`; each is read as its text renders. No element
    sets one of :data:`EFFECTS`. A ``<name>-dark.svg`` is in the dark theme and paints no
    backdrop, as Mermaid paints no page; any other export is in the light theme.

    """
    found = []
    for path in sorted(directory.glob(f'*{EXPORT}')):
        theme, side = ('dark', 1) if path.stem.endswith(TWIN) else ('light', 0)
        paints = {pair[side] for pair in PALETTE.values()} | {'none'}
        root = ET.parse(path).getroot()
        backdrop = [] if side else _backdrop(root)
        if not side and not backdrop:
            found.append(f'{path.name}: paints no {BACKDROP} backdrop, on its <svg> or as its first <rect>')
        html = {element for frame in root.iter(f'{SVG}foreignObject') for element in frame.iter()}
        parents = {child: parent for parent in root.iter() for child in parent}
        backgrounds = {child for group in root.iter(f'{SVG}g') if group.find(f'{SVG}text') is not None
                       for child in group.findall(f'{SVG}rect')}
        for element, own, here in _painted(root):
            tag = element.tag.rpartition('}')[2]
            page = 'background-color' if element is root else 'fill'
            roles = _roles(element, backgrounds)
            for key in ('fill', 'stroke', 'color', 'background-color'):
                if key not in own:
                    continue
                colour, role = _colour(own[key]), roles.get(key)
                if role is not None and colour != PALETTE[role][side]:
                    found.append(f"{path.name}: a <{tag}> has {key}={own[key]}, not the {theme} theme's {role} "
                                 f'{PALETTE[role][side]}')
                elif role is None and colour not in paints and not (element in backdrop and key == page
                                                                    and colour == BACKDROP):
                    found.append(f'{path.name}: a <{tag}> has {key}={own[key]}, not a {theme} theme colour')
            found += [f'{path.name}: a <{tag}> has {key}={value}, off the theme'
                      for key, value in _own(element, EFFECTS).items() if value != 'none']
            if tag == 'text':
                ink, label, look = 'fill', ''.join(element.itertext()).strip(), TEXT
            elif element in html and ''.join([element.text or '', *(child.tail or '' for child in element)]).strip():
                ink, label, look = 'color', ' '.join(line.strip() for line in _lines(element) if line.strip()), HTML
            else:
                continue
            family = here.get('font-family', '').split(',')
            font = {'font-family': ','.join(name.strip(' \'"').lower() for name in family),
                    'font-size': here.get('font-size', '').removesuffix('px'), ink: _colour(here.get(ink, ''))}
            want = {'font-family': STACK, 'font-size': '16', ink: PALETTE['ink'][side]}
            found += [f'{path.name}: "{label}" has {key}={font[key] or None}, not {value}'
                      for key, value in want.items() if font[key] != value]
            found += [f'{path.name}: "{label}" has {key}={got}, not {value}' for key, value in look.items()
                      for got in [_inherited(element, key, parents)] if (got or 'normal') != value]
    return found


def _pairs(light: 'ET.Element', dark: 'ET.Element',
           skip: 'list[ET.Element]') -> 'Optional[list[tuple[ET.Element, ET.Element]]]':
    """Each element of ``light`` but those in ``skip`` beside its place in ``dark``; :data:`None` where they draw
    apart.

    Each is read without its :data:`PAINT`, as an attribute or in its ``style``. The
    ``content`` copy of each one's source is no shape, and differs as the sources do.

    """

    def place(element: 'ET.Element') -> 'tuple':
        declarations = (declaration.partition(':') for declaration in element.get('style', '').split(';'))
        style = {key.strip(): value.strip() for key, _, value in declarations if key.strip() not in PAINT | {''}}
        return (element.tag, {key: value for key, value in element.attrib.items()
                              if key not in PAINT | {'style', 'content'}}, style, (element.text or '').strip())

    found, index = [(light, dark)], 0
    while index < len(found):
        before, after = found[index]
        children = [child for child in before if child not in skip]
        if place(before) != place(after) or len(children) != len(after):
            return None
        found += zip(children, after)
        index += 1
    return found


def _role(element: 'ET.Element', key: 'str') -> 'str':
    """``text`` where ``element``'s ``key`` paints only text, else ``shape``.

    It reaches each element below that sets no ``key`` of its own, so a label's ``<g>``
    holding the label's filled background ``<rect>`` paints text with its fill.

    """
    tags, stack = set(), [element]  # type: set[str], list[ET.Element]
    while stack:
        node = stack.pop()
        tags.add(node.tag.rpartition('}')[2])
        stack += [child for child in node if key not in _paint(child)]
    return 'text' if 'text' in tags and not tags & SHAPES else 'shape'


def _twin_faults(directory: 'pathlib.Path') -> 'list[str]':
    """Each dark twin drawing other shapes than its export, or repainting a colour off :data:`DARKER`."""
    found = []
    for path in sorted(directory.glob(f'*{TWIN}{EXPORT}')):
        export = path.with_name(f'{path.stem[:-len(TWIN)]}{EXPORT}')
        if not export.is_file():
            continue
        light = ET.parse(export).getroot()
        pairs = _pairs(light, ET.parse(path).getroot(), _backdrop(light))
        if pairs is None:
            found.append(f'{path.name}: draws other shapes than {export.name}')
            continue
        for before, after in pairs:
            was, now = _paint(before), _paint(after)
            for key in ('fill', 'stroke'):
                if key not in was and key not in now:
                    continue
                want = DARKER[_role(before, key)].get(_colour(was[key])) if key in was else None
                if key not in now or _colour(now[key]) != want:
                    found.append(f'{path.name}: a <{before.tag.rpartition("}")[2]}> paints {key} '
                                 f'{was.get(key)} as {now.get(key)}, not {want}')
    return found


def _size(element: 'ET.Element') -> 'Optional[tuple[float, float]]':
    """An element's width and height, :data:`None` where either is not a number."""
    try:
        return float(element.get('width', '')), float(element.get('height', ''))
    except ValueError:
        return None


def _undrawn(directory: 'pathlib.Path') -> 'list[str]':
    """Each export of a ``.drawio`` not drawing its cells: a label lacking or added, or a box of no cell's size.

    Both twins are read against ``<name>.drawio``, which :func:`_drift` holds
    ``<name>-dark.drawio`` to. A label is read from each ``<text>``, and from each
    ``<foreignObject>``, where draw.io draws one as HTML.

    """
    found = []
    for source in sorted(directory.glob(f'*{SOURCE}')):
        if source.stem.endswith(TWIN):
            continue
        cells = list(ET.parse(source).getroot().iter('mxCell'))
        labels = Counter(line for cell in cells for line in (cell.get('value') or '').splitlines() if line.strip())
        boxes = [(cell.get('id'), _size(geometry)) for cell in cells if cell.get('vertex') == '1'
                 for geometry in cell.findall('mxGeometry')]
        for export in (source.with_suffix(EXPORT), source.with_name(f'{source.stem}{TWIN}{EXPORT}')):
            if not export.is_file():
                continue
            root = ET.parse(export).getroot()
            lines = [''.join(text.itertext()) for text in root.iter(f'{SVG}text')]
            lines += [line for label in root.iter(f'{SVG}foreignObject') for line in _lines(label)]
            drawn = Counter(line.strip() for line in lines if line.strip())
            found += [f'{export.name}: lacks the label "{label}" of {source.name}' for label in sorted(labels - drawn)]
            found += [f'{export.name}: draws the label "{label}", in no cell of {source.name}'
                      for label in sorted(drawn - labels)]
            sizes = Counter(_size(rect) for rect in root.iter(f'{SVG}rect'))
            for ident, size in boxes:
                if size is not None and sizes[size] > 0:
                    sizes[size] -= 1
                else:
                    found.append(f'{export.name}: draws no box the size of {ident} in {source.name}')
    return found


def _shifted(root: 'ET.Element') -> 'list[tuple[ET.Element, Optional[tuple[float, float]]]]':
    """Each element from ``root`` down, with the translation it is drawn under; :data:`None` under another transform."""
    found = []  # type: list[tuple[ET.Element, Optional[tuple[float, float]]]]

    def walk(element: 'ET.Element', shift: 'Optional[tuple[float, float]]') -> 'None':
        transform = element.get('transform', '')
        if shift is not None and transform.strip():
            if TRANSLATE.sub('', transform).strip():
                shift = None
            else:
                for match in TRANSLATE.finditer(transform):
                    shift = (shift[0] + float(match['x']), shift[1] + float(match['y'] or 0))
        found.append((element, shift))
        for child in element:
            walk(child, shift)

    walk(root, (0.0, 0.0))
    return found


def _turns(points: 'list[tuple[float, float]]') -> 'list[tuple[float, float]]':
    """``points`` less each repeat and each point on the way between its neighbours: a polyline's ends and bends."""
    kept = []  # type: list[tuple[float, float]]
    for point in points:
        if kept and max(abs(point[0] - kept[-1][0]), abs(point[1] - kept[-1][1])) <= EPS:
            continue
        while len(kept) > 1:
            (ax, ay), (bx, by) = kept[-2], kept[-1]
            cross = (bx - ax) * (point[1] - ay) - (by - ay) * (point[0] - ax)
            if abs(cross) > EPS * max(abs(point[0] - ax), abs(point[1] - ay)) \
                    or (bx - ax) * (point[0] - bx) + (by - ay) * (point[1] - by) < 0:
                break
            kept.pop()
        kept.append(point)
    return kept


def _route(d: 'str', shift: 'tuple[float, float]') -> 'Optional[list[tuple[float, float]]]':
    """The ends and bends of a path's ``d`` under ``shift``, a curve bending at its control points.

    Each command of :data:`ARITY` is read absolute, or relative to the current point in
    lower case, as draw.io writes it, and repeats while numbers follow it. :data:`None`
    where ``d`` holds another command or a number out of place.

    """
    commands = []  # type: list[tuple[str, list[float]]]
    for token in TOKEN.finditer(d):
        if token['other'] or token['number'] and not commands:
            return None
        if token['command']:
            commands.append((token['command'], []))
        elif token['number']:
            commands[-1][1].append(float(token['number']))
    points, x, y = [], 0.0, 0.0  # type: list[tuple[float, float]], float, float
    for command, numbers in commands:
        arity = ARITY.get(command.upper())
        if arity is None or not numbers or len(numbers) % arity:
            return None
        for index in range(0, len(numbers), arity):
            group, (dx, dy) = numbers[index:index + arity], (x, y) if command.islower() else (0.0, 0.0)
            if command in 'Hh':
                group = [group[0], y - dy]
            elif command in 'Vv':
                group = [x - dx, group[0]]
            points += [(dx + gx, dy + gy) for gx, gy in zip(group[::2], group[1::2])]
            x, y = points[-1]
    return _turns([(px + shift[0], py + shift[1]) for px, py in points])


def _reach(keys: 'dict[str, str]') -> 'float':
    """How far short of its end point draw.io stops a link's line, for its arrowhead.

    draw.io's ``createArrow`` (``mxMarker.js``, the ``classic`` and ``block`` heads) pulls
    the tip back ``1.118`` times the stroke width, and the line a head's length behind it:
    ``endSize`` plus the stroke width, three quarters of that for ``classic``.

    """
    head = keys.get('endArrow', 'classic')
    if head == 'none':
        return 0.0
    size, width = float(keys.get('endSize', '6')), float(keys.get('strokeWidth', '1'))
    return (size + width) * (0.75 if head in ('classic', 'classicThin') else 1) + width * 1.118


def _head(base: 'tuple[float, float]', unit: 'tuple[float, float]',
          keys: 'dict[str, str]') -> 'list[tuple[float, float]]':
    """The outline of the ``block`` arrowhead draw.io draws where a link's line stops, at ``base``, heading
    along ``unit``.

    ``createArrow`` (``mxMarker.js``) draws its tip a head's length on, ``endSize`` plus the
    stroke width as in :func:`_reach`, and then its corners, half that to either side of
    ``base``.

    """
    length = float(keys.get('endSize', '6')) + float(keys.get('strokeWidth', '1'))
    (x, y), (ux, uy) = base, unit
    return [(x + ux * length, y + uy * length), (x - uy * length / 2, y + ux * length / 2),
            (x + uy * length / 2, y - ux * length / 2)]


def _middle(route: 'list[tuple[float, float]]') -> 'tuple[float, float]':
    """Where draw.io centres an edge's label on its ``route``, from end point to end point.

    ``getPoint`` (``mxGraphView.js``) goes half the route's length along it, rounded half
    up as JavaScript's ``Math.round`` rounds, as is each segment's end it passes.

    """
    lengths = [((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5 for (ax, ay), (bx, by) in zip(route, route[1:])]
    half, passed, index = int(sum(lengths) / 2 + 0.5), 0.0, 0
    while index < len(lengths) - 1 and half >= int(passed + lengths[index] + 0.5):
        passed, index = passed + lengths[index], index + 1
    (ax, ay), (bx, by) = route[index], route[index + 1]
    share = (half - passed) / lengths[index] if lengths[index] else 0.0
    return ax + (bx - ax) * share, ay + (by - ay) * share


def _vertices(cells: 'list[ET.Element]') -> 'list[tuple[ET.Element, ET.Element]]':
    """Each vertex among a ``.drawio``'s ``cells`` with its geometry, in order."""
    return [(cell, geometry) for cell in cells if cell.get('vertex') == '1'
            for geometry in [cell.find('mxGeometry')] if geometry is not None]


def _boxes(drawn: 'list[tuple[ET.Element, Optional[tuple[float, float]]]]'
           ) -> 'list[tuple[ET.Element, Optional[tuple[float, float]]]]':
    """Each stroked ``<rect>`` of an export, as :func:`_shifted` reads it: the n-th draws the n-th vertex."""
    return [(element, shift) for element, shift in drawn if element.tag == f'{SVG}rect'
            if _paint(element).get('stroke', 'none') != 'none']


def _links(drawn: 'list[tuple[ET.Element, Optional[tuple[float, float]]]]'
           ) -> 'list[tuple[ET.Element, Optional[tuple[float, float]]]]':
    """Each unfilled ``<path>`` of an export, as :func:`_shifted` reads it: the n-th draws the n-th edge."""
    return [(element, shift) for element, shift in drawn if element.tag == f'{SVG}path'
            if _paint(element).get('fill') == 'none']


def _heads(drawn: 'list[tuple[ET.Element, Optional[tuple[float, float]]]]') -> 'list[list[tuple[float, float]]]':
    """The outline of each filled and closed ``<path>`` of an export, as draw.io draws an arrowhead, under its
    translation; one under another transform, or unread by :func:`_route`, is left out."""
    closed = [(element.get('d', '').strip(), shift) for element, shift in drawn if element.tag == f'{SVG}path'
              if _paint(element).get('fill') != 'none' and shift is not None]
    return [outline for d, shift in closed if d[-1:] in ('z', 'Z')
            for outline in [_route(d[:-1], shift)] if outline is not None]


def _same(got: 'list[tuple[float, float]]', want: 'list[tuple[float, float]]') -> 'bool':
    """Whether two lists of points match, point by point, to :data:`EPS`."""
    return len(got) == len(want) and all(max(abs(a[0] - b[0]), abs(a[1] - b[1])) <= EPS for a, b in zip(got, want))


def _misplaced(directory: 'pathlib.Path') -> 'list[str]':
    """Each cell of a ``.drawio`` its export draws elsewhere, at one offset for the whole export.

    The n-th vertex is the export's n-th stroked ``<rect>``, and the n-th link its n-th
    unfilled ``<path>``. The offset, the export's border and any ``translate()``, is the
    one most vertices share; a vertex off it, and a link not through its source's end
    points and waypoints at it, are named. So is a ``block`` arrowhead not among the
    :func:`_heads` where :func:`_head` draws it, and each line of a link's ``<text>`` label
    off where ``plainText`` (``mxSvgCanvas2D.js``) sets it about the link's
    :func:`_middle`, read in its link's ``<path>`` coordinates, as draw.io draws text
    outside the translation it draws shapes under. So is a label whose link sets a
    ``labelBackgroundColor`` other than ``none`` but which has no background, and the
    background, each ``<rect>`` beside its ``<text>`` in a ``<g>``, off the box
    ``addTextBackground`` (``mxSvgCanvas2D.js``) fits round the text: centred on it
    within 1, since its width is the text's as measured, which an export does not
    record; its top a ``fontSize`` above the first line's baseline, give or take a
    quarter of one; and its bottom below the last line's by at most half of one. A cell
    inside a vertex is placed from that vertex's corner, as draw.io stores it. Both
    twins are read against ``<name>.drawio``, as in :func:`_undrawn`.

    """
    found = []
    for source in sorted(directory.glob(f'*{SOURCE}')):
        if source.stem.endswith(TWIN):
            continue
        cells = list(ET.parse(source).getroot().iter('mxCell'))
        boxes = {}  # type: dict[str, tuple[float, float, float, float]]
        for cell, geometry in _vertices(cells):
            x, y, width, height = (float(geometry.get(key, '0')) for key in ('x', 'y', 'width', 'height'))
            corner = boxes.get(cell.get('parent', ''), (0.0, 0.0))
            boxes[cell.get('id', '')] = (corner[0] + x, corner[1] + y, width, height)
        links = []  # type: list[tuple[str, Optional[list[tuple[float, float]]]]]
        heads = {}  # type: dict[str, list[tuple[float, float]]]
        labels = {}  # type: dict[str, list[tuple[str, tuple[float, float]]]]
        sizes = {}  # type: dict[str, float]
        backs = {}  # type: dict[str, str]
        for cell in cells:
            if cell.get('edge') != '1':
                continue
            ident = cell.get('id', '')
            keys = dict(token.partition('=')[::2] for token in cell.get('style', '').split(';') if token)
            ends = []  # type: list[tuple[float, float]]
            for side, terminal in (('exit', 'source'), ('entry', 'target')):
                box = boxes.get(cell.get(terminal, ''))
                if box is None or f'{side}X' not in keys or f'{side}Y' not in keys:
                    found.append(f'{source.name}: {ident} fixes no {side} point, with {side}X and {side}Y')
                    links.append((ident, None))
                    break
                x, y, width, height = box
                ends.append((x + float(keys[f'{side}X']) * width + float(keys.get(f'{side}Dx', '0')),
                             y + float(keys[f'{side}Y']) * height + float(keys.get(f'{side}Dy', '0'))))
            else:
                corner = boxes.get(cell.get('parent', ''), (0.0, 0.0))
                points = [(corner[0] + float(point.get('x', '0')), corner[1] + float(point.get('y', '0')))
                          for point in cell.iterfind('mxGeometry/Array/mxPoint')]
                start, end = ends[0], ends[1]
                last = points[-1] if points else start
                dx, dy = end[0] - last[0], end[1] - last[1]
                length = (dx * dx + dy * dy) ** 0.5
                stop = (end[0] - dx * _reach(keys) / length, end[1] - dy * _reach(keys) / length) if length else end
                links.append((ident, [start, *points, stop]))
                if length and keys.get('endArrow', 'classic') == 'block':
                    heads[ident] = _head(stop, (dx / length, dy / length), keys)
                lines = (cell.get('value') or '').split('\n')
                size = float(keys.get('fontSize', '11'))
                step, (x, y) = int(size * 1.2 + 0.5), _middle([start, *points, end])
                top = y + size - 1 - (size + (len(lines) - 1) * step) / 2
                labels[ident] = [(line.strip(), (x, top + index * step)) for index, line in enumerate(lines)
                                 if line.strip()]
                sizes[ident] = size
                backs[ident] = keys.get('labelBackgroundColor', 'none')
        for export in (source.with_suffix(EXPORT), source.with_name(f'{source.stem}{TWIN}{EXPORT}')):
            if not export.is_file():
                continue
            root = ET.parse(export).getroot()
            drawn = _shifted(root)
            rects, paths = _boxes(drawn), _links(drawn)
            if len(rects) != len(boxes):
                found.append(f'{export.name}: draws {len(rects)} boxes for the {len(boxes)} vertices '
                             f'of {source.name}')
                continue
            placed = []
            for (ident, (x, y, _, _)), (rect, shift) in zip(boxes.items(), rects):
                if shift is None:
                    found.append(f'{export.name}: draws {ident} of {source.name} under a transform '
                                 'other than translate()')
                    continue
                at = (float(rect.get('x', '0')) + shift[0], float(rect.get('y', '0')) + shift[1])
                placed.append((ident, at, (round(at[0] - x, 2), round(at[1] - y, 2))))
            if not placed:
                continue
            offset = Counter(shift for _, _, shift in placed).most_common(1)[0][0]
            for ident, at, shift in placed:
                if max(abs(shift[0] - offset[0]), abs(shift[1] - offset[1])) > EPS:
                    there = (at[0] - shift[0] + offset[0], at[1] - shift[1] + offset[1])
                    found.append(f'{export.name}: places {ident} of {source.name} at {_point(at)}, '
                                 f"not {_point(there)} at the others' offset")
            outlines = _heads(drawn)
            for ident, head in heads.items():
                want = [(x + offset[0], y + offset[1]) for x, y in head]
                match = next((index for index, got in enumerate(outlines) if _same(got, want)), None)
                if match is None:
                    found.append(f'{export.name}: ends {ident} of {source.name} in no head through '
                                 f'{" ".join(map(_point, want))}')
                else:
                    del outlines[match]
            if len(paths) != len(links):
                found.append(f'{export.name}: draws {len(paths)} links for the {len(links)} edges '
                             f'of {source.name}')
                continue
            texts = {}  # type: dict[tuple[str, ...], list[tuple[list[ET.Element], list[ET.Element]]]]
            for group in root.iter():
                lines = [child for child in group if child.tag == f'{SVG}text']
                if lines:
                    texts.setdefault(tuple(''.join(line.itertext()).strip() for line in lines), []).append(
                        (lines, [child for child in group if child.tag == f'{SVG}rect']))
            for (ident, route), (path, shift) in zip(links, paths):
                if route is None:
                    continue
                want = _turns([(x + offset[0], y + offset[1]) for x, y in route])
                got = None if shift is None else _route(path.get('d', ''), shift)
                if got is None:
                    found.append(f'{export.name}: draws {ident} of {source.name} with a path the check cannot read')
                elif not _same(got, want):
                    found.append(f'{export.name}: routes {ident} of {source.name} through '
                                 f'{" ".join(map(_point, got))}, not {" ".join(map(_point, want))}')
                group = texts.get(tuple(line for line, _ in labels[ident]))
                if shift is None or not group:
                    continue
                lines, backgrounds = group.pop(0)
                for text, (line, (x, y)) in zip(lines, labels[ident]):
                    at = (float(text.get('x', '0')), float(text.get('y', '0')))
                    there = (x + offset[0] - shift[0], y + offset[1] - shift[1])
                    if not _same([at], [there]):
                        found.append(f'{export.name}: labels {ident} of {source.name} with "{line}" at {_point(at)}, '
                                     f'not {_point(there)}')
                size, label = sizes[ident], ' '.join(line for line, _ in labels[ident])
                if not backgrounds and backs[ident] != 'none':
                    found.append(f'{export.name}: backs {ident} of {source.name} with no box round "{label}", '
                                 f'though it sets labelBackgroundColor={backs[ident]}')
                x, first, last = (float(lines[0].get('x', '0')), float(lines[0].get('y', '0')),
                                  float(lines[-1].get('y', '0')))
                for rect in backgrounds:
                    left, top, width, height = (float(rect.get(key, '0')) for key in ('x', 'y', 'width', 'height'))
                    if abs(left + width / 2 - x) > 1 + EPS or abs(top - (first - size)) > size / 4 \
                            or not last < top + height <= last + size / 2:
                        found.append(f'{export.name}: backs {ident} of {source.name} from {_point((left, top))} to '
                                     f'{_point((left + width, top + height))}, not round "{label}" at '
                                     f'{_point((x, first))}')
    return found


def _measure(value: 'Optional[str | float]') -> 'Optional[str]':
    """A length as ``%g`` to the precision an export keeps, so ``23``, ``23.0`` and ``23px`` read alike;
    :data:`None` stays, and a value that is no number reads as written."""
    if value is None:
        return None
    try:
        return f'{round(float(str(value).strip().removesuffix("px")), 2):g}'
    except ValueError:
        return str(value).strip()


def _dashes(pattern: 'str') -> 'str':
    """A dash pattern as its lengths by :func:`_measure`, a space apart, as SVG or draw.io spells it."""
    return ' '.join(str(_measure(length)) for length in pattern.replace(',', ' ').split())


def _stroke(keys: 'dict[str, str]', element: 'ET.Element',
            parents: 'dict[ET.Element, ET.Element]') -> 'dict[str, tuple[Optional[str], Optional[str]]]':
    """How ``element`` strokes a cell, against how the cell's style ``keys`` would, by SVG key.

    It takes the cell's ``strokeWidth``, and a ``stroke-dasharray`` of its ``dashPattern``
    only on a dashed cell, fixed as :func:`_off_theme` holds it.

    """
    dash = _inherited(element, 'stroke-dasharray', parents)
    return {
        'stroke-width': (_measure(_inherited(element, 'stroke-width', parents) or '1'),
                         _measure(keys.get('strokeWidth', '1'))),
        'stroke-dasharray': (None if dash in (None, 'none') else _dashes(dash),
                             _dashes(keys.get('dashPattern', '3 3')) if keys.get('dashed') == '1' else None),
    }


def _box_look(keys: 'dict[str, str]', geometry: 'ET.Element', rect: 'ET.Element',
              parents: 'dict[ET.Element, ET.Element]') -> 'dict[str, tuple[Optional[str], Optional[str]]]':
    """How ``rect`` draws a cell, against how the cell's style ``keys`` and ``geometry`` would, by SVG key.

    It takes :func:`_stroke`'s keys, and an ``rx`` and ``ry`` only on a rounded cell,
    draw.io's ``arcSize`` share of its shorter side.

    """
    corner = None
    if keys.get('rounded') == '1':
        side = min(float(geometry.get('width', '0')), float(geometry.get('height', '0')))
        corner = _measure(side * float(keys.get('arcSize', '15')) / 100)
    corners = _own(rect, ('rx', 'ry'))
    return {**_stroke(keys, rect, parents), 'rx': (_measure(corners.get('rx')), corner),
            'ry': (_measure(corners.get('ry')), corner)}


def _label_look(keys: 'dict[str, str]', rect: 'ET.Element', frame: 'ET.Element',
                parents: 'dict[ET.Element, ET.Element]') -> 'dict[str, tuple[Optional[str], Optional[str]]]':
    """How the HTML label ``frame`` sits on its box ``rect`` and renders, against how its cell's would.

    It is italic only where the cell's ``fontStyle`` has the italic bit, 2, never bold,
    and centred on the box as draw.io centres one: ``padding-top`` at its middle,
    ``margin-left`` 1 past its left side and ``width`` 2 short of its own.

    """
    x, y, width, height = (float(rect.get(key, '0')) for key in ('x', 'y', 'width', 'height'))
    placed = _own(next(iter(frame), frame), ('padding-top', 'margin-left', 'width'))
    texts = [element for element in frame.iter()
             if ''.join([element.text or '', *(child.tail or '' for child in element)]).strip()]
    slant = 'italic' if int(keys.get('fontStyle') or 0) & 2 else 'normal'
    slants = {'italic' if _inherited(element, 'font-style', parents) in ('italic', 'oblique') else 'normal'
              for element in texts}
    weights = [(_inherited(element, 'font-weight', parents) or 'normal').lower() for element in texts]
    bold = any(weight in ('bold', 'bolder') or weight.isdigit() and int(weight) >= 600 for weight in weights)
    return {
        'padding-top': (_measure(placed.get('padding-top')), _measure(y + height / 2)),
        'margin-left': (_measure(placed.get('margin-left')), _measure(x + 1)),
        'width': (_measure(placed.get('width')), _measure(width - 2)),
        'font-style': (next((other for other in sorted(slants) if other != slant), slant), slant),
        'font-weight': ('bold' if bold else 'normal', 'normal'),
    }


def _misdrawn(directory: 'pathlib.Path') -> 'list[str]':
    """Each box, link or HTML label an export draws off its cell's look, both twins read against ``<name>.drawio``.

    Boxes and links pair with vertices and edges as in :func:`_misplaced`, which names a
    count that differs, and are read by :func:`_box_look` and :func:`_stroke`. A label is
    the ``<foreignObject>`` whose lines are its cell's value, read by :func:`_label_look`.

    """
    found = []
    for source in sorted(directory.glob(f'*{SOURCE}')):
        if source.stem.endswith(TWIN):
            continue
        cells = list(ET.parse(source).getroot().iter('mxCell'))
        vertices, edges = _vertices(cells), [cell for cell in cells if cell.get('edge') == '1']
        for export in (source.with_suffix(EXPORT), source.with_name(f'{source.stem}{TWIN}{EXPORT}')):
            if not export.is_file():
                continue
            root = ET.parse(export).getroot()
            parents = {child: parent for parent in root.iter() for child in parent}
            drawn = _shifted(root)
            rects, paths = [rect for rect, _ in _boxes(drawn)], [path for path, _ in _links(drawn)]
            if len(paths) == len(edges):
                for cell, path in zip(edges, paths):
                    keys = dict(token.partition('=')[::2] for token in cell.get('style', '').split(';') if token)
                    found += [f'{export.name}: draws {cell.get("id", "")} of {source.name} with {key}={got}, '
                              f'not {want}' for key, (got, want) in _stroke(keys, path, parents).items() if got != want]
            if len(rects) != len(vertices):
                continue
            frames = {}  # type: dict[tuple[str, ...], list[ET.Element]]
            for frame in root.iter(f'{SVG}foreignObject'):
                frames.setdefault(tuple(line.strip() for line in _lines(frame) if line.strip()), []).append(frame)
            for (cell, geometry), rect in zip(vertices, rects):
                ident = cell.get('id', '')
                keys = dict(token.partition('=')[::2] for token in cell.get('style', '').split(';') if token)
                found += [f'{export.name}: draws {ident} of {source.name} with {key}={got}, not {want}'
                          for key, (got, want) in _box_look(keys, geometry, rect, parents).items() if got != want]
                lines = tuple(line.strip() for line in (cell.get('value') or '').splitlines() if line.strip())
                if frames.get(lines):
                    found += [f'{export.name}: labels {ident} of {source.name} with {key}={got}, not {want}'
                              for key, (got, want) in _label_look(keys, rect, frames[lines].pop(0), parents).items()
                              if got != want]
    return found


def _point(point: 'tuple[float, float]') -> 'str':
    """A point as ``(x, y)``, to the precision an export keeps."""
    return f'({round(point[0], 2):g}, {round(point[1], 2):g})'


def _page_directives() -> 'list[tuple[str, str, pathlib.Path, str, tuple[str, ...]]]':
    """Each page's embeds in page order, as (page, ``figure`` or ``image``, file named, alt text, classes)."""
    found = []  # type: list[tuple[str, str, pathlib.Path, str, tuple[str, ...]]]
    for page in sorted(SOURCE_DIR.rglob('*.rst')):
        text = page.read_text(encoding='utf-8')
        kinds = [match['kind'] for match in map(DIRECTIVE.match, text.splitlines()) if match is not None]
        found += [(str(page.relative_to(ROOT)), kind, _resolve(target, page), alt, classes)
                  for kind, (target, alt, classes) in zip(kinds, _embeds(text), strict=True)]
    return found


def _unswitched(embeds: 'list[tuple[str, str, pathlib.Path, str, tuple[str, ...]]]',
                directory: 'pathlib.Path') -> 'list[str]':
    """Each page's diagram not shown as a pair: its export under ``only-light``, then directly its twin under
    ``only-dark``, the same directive with the same ``:alt:``.

    ``embeds`` is :func:`_page_directives`'s, in page order; another image between the
    two leaves them a pair.

    """
    shown = [(page, kind, path.stem, alt, classes) for page, kind, path, alt, classes in embeds
             if path.parent == directory and path.suffix == EXPORT]
    stems = {(page, stem) for page, _, stem, _, _ in shown}
    found = []
    for index, (page, kind, stem, alt, classes) in enumerate(shown):
        dark = stem.endswith(TWIN)
        other, want = (stem[:-len(TWIN)], 'only-dark') if dark else (f'{stem}{TWIN}', 'only-light')
        if (page, other) not in stems:
            found.append(f'{page}: shows {stem}{EXPORT} without {other}{EXPORT}')
        if want not in classes:
            found.append(f'{page}: shows {stem}{EXPORT} without the {want} class')
        if not dark or (page, other) not in stems:
            continue
        before = shown[index - 1] if index else None
        if before is None or before[0] != page or before[2] != other:
            found.append(f'{page}: shows {stem}{EXPORT} other than directly after {other}{EXPORT}')
            continue
        if before[1] != kind:
            found.append(f'{page}: shows {stem}{EXPORT} by .. {kind}::, and {other}{EXPORT} by .. {before[1]}::')
        if before[3] != alt:
            found.append(f'{page}: shows {stem}{EXPORT} under another :alt: than {other}{EXPORT}')
    return found


class DiagramSourceTests(unittest.TestCase):
    """Each diagram's ``.drawio`` and ``.svg`` sit side by side."""

    def setUp(self) -> 'None':
        docs()

    def test_the_directory_holds_a_diagram(self) -> 'None':
        """A moved or emptied directory would leave every check of it passing vacuously."""
        self.assertTrue(DIAGRAMS.is_dir(), f'{DIAGRAMS} does not exist')
        self.assertTrue(any(DIAGRAMS.glob(f'*{SOURCE}')), f'{DIAGRAMS} holds no {SOURCE} diagram')

    def test_every_export_has_its_source(self) -> 'None':
        """An SVG without its ``.drawio`` cannot be edited and re-exported."""
        self.assertEqual(_unpaired(DIAGRAMS)[0], [],
                         f'commit the {SOURCE} source beside each of these {EXPORT} exports')

    def test_every_source_has_its_export(self) -> 'None':
        """A ``.drawio`` without its SVG is a diagram no page can embed."""
        self.assertEqual(_unpaired(DIAGRAMS)[1], [],
                         f'export each of these {SOURCE} sources to {EXPORT} beside it')

    def test_the_pairing_reports_each_side(self) -> 'None':
        """Absent and empty directories pass, and an unpaired file is named, a dark twin without its own source too."""
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch) / 'diagrams'
            self.assertEqual(_unpaired(directory), ([], []))
            directory.mkdir()
            self.assertEqual(_unpaired(directory), ([], []))
            for name in ('paired.drawio', 'paired.svg', 'paired-dark.drawio', 'paired-dark.svg', 'export.svg',
                         'source.drawio', 'twin.drawio', 'twin.svg', 'twin-dark.svg'):
                (directory / name).write_text('', encoding='utf-8')
            self.assertEqual(_unpaired(directory), (['export', 'twin-dark'], ['source']))


class DiagramExportTests(unittest.TestCase):
    """Each export was made from the ``.drawio`` committed beside it (#298)."""

    def test_every_export_carries_its_source(self) -> 'None':
        docs()
        self.assertEqual(_stale(DIAGRAMS), [])

    def test_a_stale_export_is_named(self) -> 'None':
        """A copy draw.io stamped passes; an edited source, a missing or compressed copy, a twin carrying
        its light diagram and a compressed source each fail."""
        page = ('<mxfile><diagram id="p"><mxGraphModel><root><mxCell id="0"/>'
                '<mxCell id="a" value="{}" vertex="1" parent="0"/></root></mxGraphModel></diagram></mxfile>')
        stamped = (page.replace('<mxfile>', '<mxfile host="Electron" version="29.0.0">')
                   .replace('<mxGraphModel>', '<mxGraphModel dx="1326" dy="798">')
                   .replace('vertex="1" parent="0"', 'parent="0" vertex="1"').replace('><', '>\n  <'))
        compressed = ('<mxfile><diagram id="p">7ZRNb4MwDIZ/jY+TCKFbe1wZ3S6Teuh5CsQFpICjEArbr18YoS3Kpm3SduAk'
                      '</diagram></mxfile>')
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch)

            def pair(name: 'str', source: 'str', content: 'Optional[str]') -> 'None':
                (directory / f'{name}{SOURCE}').write_text(source, encoding='utf-8')
                svg = ET.Element('svg', {} if content is None else {'content': content})
                ET.ElementTree(svg).write(directory / f'{name}{EXPORT}', encoding='unicode')

            pair('fresh', page.format('label'), stamped.format('label'))
            pair(f'fresh{TWIN}', page.format('dark label'), page.format('dark label'))
            self.assertEqual(_stale(directory), [])
            pair('edited', page.format('new label'), page.format('label'))
            pair('bare', page.format('label'), None)
            pair('packed', page.format('label'), compressed)
            pair(f'lit{TWIN}', page.format('dark label'), page.format('label'))
            pair('zipped', compressed, compressed)
            self.assertEqual(_stale(directory), [
                f'bare.svg: carries no copy of its diagram, so {REEXPORT}',
                f'edited.svg: exported from another version of edited.drawio, so {REEXPORT}',
                f'lit-dark.svg: exported from another version of lit-dark.drawio, so {REEXPORT}',
                f'packed.svg: carries a compressed copy, so {REEXPORT}',
                'zipped.drawio: compressed, so save it uncompressed',
            ])


class DiagramEmbedTests(unittest.TestCase):
    """Each export is shown somewhere, and a page shows it with an ``:alt:``."""

    def setUp(self) -> 'None':
        docs()
        #: Each page's diagram embeds, as (page, file named, alt text, classes).
        self.embeds = _page_embeds()

    def test_every_page_embed_has_alt_text(self) -> 'None':
        """Without an ``:alt:``, a reader who cannot see the diagram gets nothing."""
        missing = [f'{page.relative_to(ROOT)}: {path.name}'
                   for page, path, alt, _ in self.embeds if path.parent == DIAGRAMS.resolve() and not alt]
        self.assertEqual(missing, [], 'give each of these figures an :alt: saying what it shows')

    def test_every_export_is_embedded(self) -> 'None':
        """An export nothing embeds is a diagram nobody sees, left to go stale; a README ``<source>`` counts."""
        readme = {link for _, url, sources in _readme_images(README.read_text(encoding='utf-8'))
                  for link in (url, *(srcset for _, srcset in sources))}
        shown = {path for _, path, _, _ in self.embeds}
        unshown = [path.name for path in sorted(DIAGRAMS.glob(f'*{EXPORT}'))
                   if path.resolve() not in shown and f'{RAW}{path.relative_to(ROOT).as_posix()}' not in readme]
        self.assertEqual(unshown, [], 'embed each of these exports on a page or in the README')

    def test_the_parser_reads_each_option_form(self) -> 'None':
        """An ``:alt:`` is found among other options and over its continuation lines, and the
        classes are a figure's ``:figclass:`` and an image's ``:class:``.

        """
        text = ('.. figure:: /_static/diagrams/a.svg\n'
                '   :width: 50%\n'
                '   :class: only-dark\n'
                '   :alt: first line\n'
                '         second line\n'
                '   :figclass: only-light\n'
                '   :align: center\n'
                '\n'
                '   Caption, not an option.\n'
                '\n'
                '.. image:: b.svg\n'
                '   :class: only-dark wide\n'
                '\n'
                '   .. figure:: c.svg\n'
                '      :alt: nested\n')
        self.assertEqual(_embeds(text), [('/_static/diagrams/a.svg', 'first line second line', ('only-light',)),
                                         ('b.svg', '', ('only-dark', 'wide')), ('c.svg', 'nested', ())])


class ReadmeImageTests(unittest.TestCase):
    """Each README image renders on GitHub and on PyPI alike."""

    def test_every_readme_image_is_a_raw_url_on_main(self) -> 'None':
        """PyPI resolves no relative path, and should show released files."""
        text = README.read_text(encoding='utf-8')
        self.assertEqual(_readme_faults(text, ROOT, tree=_workflows.WORKFLOWS.is_dir()), [])

    def test_every_readme_diagram_carries_its_dark_twin(self) -> 'None':
        """Without it, GitHub's dark mode shows the light export on a white card."""
        self.assertEqual(_readme_untwinned(README.read_text(encoding='utf-8')), [])

    def test_the_check_reports_each_fault(self) -> 'None':
        """A missing alt, a ``develop`` URL, a relative path and a missing file are each named, and a relative path
        in each form an image takes: with a title, by a full, collapsed or shortcut reference to a definition, its
        label matched in any case and its URL in angle brackets or not, and in an ``<img>`` or a ``<picture>``'s
        ``<source>`` whose attributes are single-quoted, unquoted or in upper case, as its tags are, or a quoted
        value holds a ``>``, or whose ``<picture>`` holds an attribute; a reference to no definition is text."""
        with tempfile.TemporaryDirectory() as scratch:
            root = pathlib.Path(scratch)
            (root / 'docs').mkdir()
            (root / 'docs' / 'here.svg').write_text('', encoding='utf-8')
            develop, here = RAW.replace('/main/', '/develop/'), f'<img src="{RAW}docs/here.svg" alt="Here">'
            text = (f'![Here]({RAW}docs/here.svg) ![]({RAW}docs/here.svg) '
                    f'![Develop]({develop}docs/here.svg) ![Relative](docs/here.svg) ![Gone]({RAW}docs/gone.svg) '
                    '![Titled](docs/titled.svg "Title") ![Full][full] ![Collapsed][] ![Shortcut] ![Undefined] '
                    "<img src='docs/single.svg' alt='Single'> <img src=docs/bare.svg alt=Bare> "
                    '<IMG SRC="docs/upper.svg" ALT="Upper"> '
                    f'<PICTURE><SOURCE MEDIA="{DARK}" SRCSET="docs/upper-source.svg">{here}</PICTURE> '
                    f'<picture id="p"><source media="{DARK}" srcset="docs/held-source.svg">{here}</picture> '
                    '<img alt="a>b" src="docs/quoted.svg"> '
                    f'<picture title="a>b"><source title="a>b" media="{DARK}" srcset="docs/quoted-source.svg">'
                    f'{here}</picture>\n\n'
                    '[full]: docs/full.svg\n[collapsed]: docs/collapsed.svg\n[SHORTCUT]: <docs/shortcut.svg> "Title"\n')
            self.assertEqual(_readme_faults(text, root), [
                f'{RAW}docs/here.svg: no alt text',
                f'{develop}docs/here.svg: not an absolute raw URL on main ({RAW})',
                f'docs/here.svg: not an absolute raw URL on main ({RAW})',
                f'{RAW}docs/gone.svg: names no file in the tree',
                *[f'docs/{name}.svg: not an absolute raw URL on main ({RAW})'
                  for name in ('titled', 'full', 'collapsed', 'shortcut', 'single', 'bare', 'upper', 'upper-source',
                               'held-source', 'quoted', 'quoted-source')],
            ])

    def test_the_check_reads_a_picture(self) -> 'None':
        """A picture's ``<img>`` and ``<source>`` are each checked, and a diagram needs its dark twin there."""
        with tempfile.TemporaryDirectory() as scratch:
            root = pathlib.Path(scratch)
            (root / DIAGRAMS.relative_to(ROOT)).mkdir(parents=True)
            for name in ('a.svg', 'a-dark.svg'):
                (root / DIAGRAMS.relative_to(ROOT) / name).write_text('', encoding='utf-8')
            light = f'{RAW}{DIAGRAMS.relative_to(ROOT).as_posix()}/a.svg'
            dark, develop = light.replace('a.svg', 'a-dark.svg'), light.replace('/main/', '/develop/')
            image = f'<img src="{light}" alt="A">'
            good = f'<picture>\n  <source media="{DARK}" srcset="{dark}">\n  {image}\n</picture>\n'
            self.assertEqual(_readme_images(good), [('A', light, [(DARK, dark)])])
            self.assertEqual(_readme_faults(good, root) + _readme_untwinned(good), [])
            text = (f'<picture>{image}</picture> <picture><source media="{DARK}" srcset="{develop}">{image}</picture> '
                    f'<picture><source media="(prefers-color-scheme: light)" srcset="{dark}">{image}</picture> '
                    f'![A]({light}) <img src="{dark}" alt="">')
            self.assertEqual(_readme_faults(text, root), [
                f'{develop}: not an absolute raw URL on main ({RAW})',
                f'{dark}: no alt text',
            ])
            self.assertEqual(_readme_untwinned(text), [
                *[f'{light}: carries no <source media="{DARK}" srcset="{dark}">'] * 4,
                f'{dark}: is a dark twin, so it belongs in a <source>',
            ])

    def test_the_check_without_the_tree_skips_only_the_file(self) -> 'None':
        """As in the source distribution: the alt and URL faults stand, a missing file does not."""
        with tempfile.TemporaryDirectory() as scratch:
            develop = RAW.replace('/main/', '/develop/')
            text = f'![Gone]({RAW}docs/gone.svg) ![]({develop}docs/gone.svg)'
            self.assertEqual(_readme_faults(text, pathlib.Path(scratch), tree=False), [
                f'{develop}docs/gone.svg: no alt text',
                f'{develop}docs/gone.svg: not an absolute raw URL on main ({RAW})',
            ])


class ReadmeLinkTests(unittest.TestCase):
    """Each README link resolves on GitHub and on PyPI alike (#272)."""

    def test_the_readme_has_a_link(self) -> 'None':
        """A README whose links the parser misses would pass the check below vacuously."""
        self.assertTrue(_readme_links(README.read_text(encoding='utf-8')), 'README.md has no link')

    def test_every_readme_link_is_absolute(self) -> 'None':
        """PyPI resolves no relative path, and should show released files."""
        text = README.read_text(encoding='utf-8')
        self.assertEqual(_readme_link_faults(text, ROOT, tree=_workflows.WORKFLOWS.is_dir()), [])

    def test_the_check_reports_each_fault(self) -> 'None':
        """A relative path, a ``develop`` link and a missing file are each named, in Markdown and in an ``<a>``;
        a fragment, another site and an image pass, and without the tree only the file goes unchecked. A relative
        path is named in each form a link takes: by a full, collapsed or shortcut reference to a definition, its
        label matched in any case and its URL in angle brackets or not, and in an ``<a>`` whose ``href`` is
        single-quoted, unquoted or in upper case, as its tag is, or whose quoted value holds a ``>``; a reference
        to no definition, or one to an image's, is no link, and an inline link after a reference to no definition
        is still read. A link to a release tag is named as a ``develop`` one is, and so is an ``href`` spaced
        around its ``=``."""
        with tempfile.TemporaryDirectory() as scratch:
            root = pathlib.Path(scratch)
            (root / 'HERE.md').write_text('', encoding='utf-8')
            develop = MAIN.replace('/main/', '/develop/')
            tag = MAIN.replace('/main/', '/v1.0.0/')
            text = (f'[Here]({MAIN}HERE.md#a) [Relative](HERE.md "Title") [Develop]({develop}HERE.md) '
                    f'[Gone]({MAIN}GONE.md) [Tag]({tag}HERE.md) [Page](#usage) [Site](https://example.com/a.md) '
                    '![Image](a.svg) '
                    f'[![Badge]({RAW}a.svg)](badge.md) <a name="top"></a> <a href="docs/">Docs</a> '
                    '[Full][full] [Collapsed][] [Shortcut] [Undefined] ![Picture][picture] [Text][undefined](after/) '
                    "<a href='single/'>Single</a> <a href=bare/>Bare</a> <A HREF=\"upper/\">Upper</A> "
                    '<a title="a>b" href="quoted/">Quoted</a> <a href = "spaced/">Spaced</a>\n\n'
                    '[full]: full/\n[collapsed]: collapsed/\n[SHORTCUT]: <shortcut/> "Title"\n[picture]: a.svg\n')
            faults = ['HERE.md: not an absolute URL', f'{develop}HERE.md: not on main ({MAIN})',
                      f'{MAIN}GONE.md: names no file in the tree', f'{tag}HERE.md: not on main ({MAIN})',
                      'badge.md: not an absolute URL',
                      'docs/: not an absolute URL',
                      *[f'{name}/: not an absolute URL'
                        for name in ('full', 'collapsed', 'shortcut', 'after', 'single', 'bare', 'upper', 'quoted',
                                     'spaced')]]
            self.assertEqual(_readme_link_faults(text, root), faults)
            self.assertEqual(_readme_link_faults(text, root, tree=False), faults[:2] + faults[3:])

    def test_a_link_read_where_none_renders_fails_safe(self) -> 'None':
        """A code span, a fenced block, an HTML comment and a definition on a paragraph's continuation line are read
        as Markdown too, which only adds faults, since a reference checks every definition of its label: one read
        in a fenced block hides none after it."""
        text = ('`[code]` and\n```\n[Fenced](fenced/)\n[shadow]: https://example.com/\n```\n\n'
                '[Shadow][shadow] [Code]\n\n- Item\n  [continued]: continued/\n\n[Continued]\n\n'
                '<!-- [Commented](commented/) -->\n\n[shadow]: shadow/\n[code]: code/\n')
        with tempfile.TemporaryDirectory() as scratch:
            self.assertEqual(_readme_link_faults(text, pathlib.Path(scratch)), [
                f'{name}/: not an absolute URL'
                for name in ('code', 'fenced', 'shadow', 'code', 'continued', 'commented')])

    def test_a_quote_opens_a_value_only_after_its_equals_sign(self) -> 'None':
        """As HTML reads a tag, a quote inside an unquoted value is text, though a later quote follows, and a quote
        never closed opens no value: that tag ends at its first ``>`` and names no ``href``, as CommonMark writes
        it as text."""
        with tempfile.TemporaryDirectory() as scratch:
            root = pathlib.Path(scratch)
            self.assertEqual(_readme_link_faults("<a href=x/ title=it's>X</a>", root), ['x/: not an absolute URL'])
            self.assertEqual(_readme_link_faults("<a title=it's href=\"rel/\">Rel</a> and 'q'", root),
                             ['rel/: not an absolute URL'])
        unclosed = '<a href="rel/>Rel</a> and more'
        self.assertEqual(ANCHOR.search(unclosed)['attributes'], ' href="rel/')
        self.assertEqual(_readme_links(unclosed), [])

    def test_a_tag_with_no_end_fails_fast(self) -> 'None':
        """A tag has one parse (:data:`HELD`), so a search for an ``<a>``, an ``<img>`` or a ``<picture>`` with no
        ``>``, or a ``<picture>`` with no ``</picture>``, fails in linear time, not trying every split of its
        quoted values; each runs in a subprocess, which a timeout stops."""
        held = ' b="c"' * 40
        code = 'import re, sys; re.compile(sys.argv[1], int(sys.argv[2])).search(sys.argv[3])'
        for name, pattern, tag in (('a', ANCHOR, f'<a{held}'), ('img', TAG, f'<img{held}'),
                                   ('picture', PICTURE, f'<picture{held}'), ('body', PICTURE, f'<picture{held}>')):
            with self.subTest(tag=name):
                try:
                    argv = [sys.executable, '-c', code, pattern.pattern, str(pattern.flags), tag]
                    subprocess.run(argv, check=True, timeout=30)  # nosec: B603
                except subprocess.TimeoutExpired:
                    self.fail(f'a search for {name} with no end ran past 30 seconds')


class DiagramThemeTests(unittest.TestCase):
    """Each draw.io diagram takes the docs' Mermaid theme, so the two kinds look alike (#246)."""

    def setUp(self) -> 'None':
        docs()

    def test_every_cell_is_in_the_theme(self) -> 'None':
        self.assertEqual(_off_theme(DIAGRAMS, OVERRIDES), [])

    def test_every_dark_twin_only_recolours_its_light_diagram(self) -> 'None':
        """A ``-dark.drawio`` drawn apart from its light one is a second diagram to keep in step."""
        self.assertEqual(_drift(DIAGRAMS), [])

    def test_every_model_stays_light(self) -> 'None':
        """A draw.io re-export would otherwise invert the theme for a dark viewer, drop the light export's
        page, paint one behind its twin or shadow each shape."""
        self.assertEqual(_not_light(DIAGRAMS), [])

    def test_every_export_is_in_the_theme(self) -> 'None':
        """An export not redrawn from its restyled source still shows the old look."""
        self.assertEqual(_off_theme_exports(DIAGRAMS), [])

    def test_every_export_has_its_dark_twin(self) -> 'None':
        """Without one, furo's dark mode shows the light export beside Mermaid's dark diagrams."""
        self.assertEqual(_untwinned(DIAGRAMS), ([], []))

    def test_every_twin_repaints_its_export(self) -> 'None':
        """A twin drawn from other geometry, or in a colour off the dark theme, is another diagram."""
        self.assertEqual(_twin_faults(DIAGRAMS), [])

    def test_every_export_draws_its_sources_cells(self) -> 'None':
        """An export not redrawn after an edit to its source shows the diagram as it was."""
        self.assertEqual(_undrawn(DIAGRAMS), [])

    def test_every_export_places_its_sources_cells(self) -> 'None':
        """An export not redrawn after a box or a link moved shows each, with its arrowhead and label, where it
        was."""
        self.assertEqual(_misplaced(DIAGRAMS), [])

    def test_every_export_draws_each_cell_in_its_look(self) -> 'None':
        """An export restyled by hand, or not redrawn after a cell was, shows a look its source does not have."""
        self.assertEqual(_misdrawn(DIAGRAMS), [])

    def test_every_page_shows_both_twins(self) -> 'None':
        """Each mode shows one twin, so a page shows the pair, alike but for each one's furo class."""
        self.assertEqual(_unswitched(_page_directives(), DIAGRAMS.resolve()), [])

    def test_an_off_theme_cell_is_named(self) -> 'None':
        """A wrong colour, font, weight, corner, link width or dash, and a stale override, each fail."""
        font = 'fontFamily=Trebuchet MS,Verdana,Arial,sans-serif;fontSize=16;fontColor=#333333;'
        node = f'rounded=0;fillColor=#ECECFF;strokeColor=#9370DB;{font}'
        link = f'strokeColor=#333333;labelBackgroundColor=#E8E8E8;endArrow=block;endFill=1;endSize=7;{font}'
        cells = {
            'node': node,
            'pill': node.replace('rounded=0', 'rounded=1;arcSize=50'),
            'link': link,
            'abstract': f'{node}fontStyle=2;dashed=1;dashPattern=6 3;fixDash=1;',
            'pink': node.replace('#ECECFF', '#FFC0CB'),
            'helvetica': 'fillColor=#ECECFF;strokeColor=#9370DB;fontSize=16;fontColor=#333333;',
            'bold': f'{node}fontStyle=1;',
            'rounded': node.replace('rounded=0', 'rounded=1;arcSize=12'),
            'wide': f'{link}strokeWidth=1.5;',
            'scaled': f'{node}fontStyle=2;dashed=1;dashPattern=6 3;',
        }
        body = ''.join(
            f'<mxCell id="{name}" style="{style}" {"edge" if "endArrow" in style else "vertex"}="1"/>'
            for name, style in cells.items())
        overrides = {'page': {'pill': STADIUM, 'abstract': ABSTRACT, 'scaled': ABSTRACT}}
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch)
            (directory / f'page{SOURCE}').write_text(
                f'<mxfile><diagram><mxGraphModel><root>{body}</root></mxGraphModel></diagram></mxfile>',
                encoding='utf-8')
            self.assertEqual(_off_theme(directory, overrides), [
                'page.drawio: pink has fillColor=#FFC0CB, not #ECECFF',
                'page.drawio: helvetica has fontFamily=None, not Trebuchet MS,Verdana,Arial,sans-serif',
                'page.drawio: bold has fontStyle=1, not 0',
                'page.drawio: rounded has corner=arcSize 12, not square',
                'page.drawio: wide has strokeWidth=1.5, not 1',
                'page.drawio: scaled has dashPattern=6 3 scaled, not 6 3',
            ])
            overrides['page']['gone'] = STADIUM
            self.assertEqual(_off_theme(directory, overrides)[-1], 'page.drawio: the override for gone names no cell')

    def test_a_dark_cell_takes_the_dark_palette(self) -> 'None':
        """A twin's source passes in the dark theme, taking the overrides listed under its light name, and a
        light colour in it fails."""
        font = 'fontFamily=Trebuchet MS,Verdana,Arial,sans-serif;fontSize=16;fontColor=#CCCCCC;'
        node = f'rounded=0;fillColor=#1F2020;strokeColor=#CCCCCC;{font}'
        link = f'strokeColor=#D3D3D3;labelBackgroundColor=#585858;endArrow=block;endFill=1;endSize=7;{font}'
        cells = {
            'node': node,
            'link': link,
            'abstract': f'{node}fontStyle=2;dashed=1;dashPattern=6 3;fixDash=1;',
            'light': node.replace('#1F2020', '#ECECFF'),
            'ink': link.replace('#D3D3D3', '#333333'),
        }
        body = ''.join(
            f'<mxCell id="{name}" style="{style}" {"edge" if "endArrow" in style else "vertex"}="1"/>'
            for name, style in cells.items())
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch)
            (directory / f'page{TWIN}{SOURCE}').write_text(
                f'<mxfile><diagram><mxGraphModel><root>{body}</root></mxGraphModel></diagram></mxfile>',
                encoding='utf-8')
            self.assertEqual(_off_theme(directory, {'page': {'abstract': ABSTRACT}}), [
                'page-dark.drawio: light has fillColor=#ECECFF, not #1F2020',
                'page-dark.drawio: ink has strokeColor=#333333, not #D3D3D3',
            ])

    def test_a_drifted_twin_is_named(self) -> 'None':
        """A recoloured cell passes; a moved, relabelled, restyled, dropped or added one fails, and a twin's
        source without its light one is left to the pairing."""

        def page(cells: 'str') -> 'str':
            return f'<mxfile><diagram><mxGraphModel><root>{cells}</root></mxGraphModel></diagram></mxfile>'

        def cell(name: 'str', style: 'str', value: 'str' = 'label', x: 'str' = '0') -> 'str':
            return (f'<mxCell id="{name}" value="{value}" style="{style}" vertex="1">'
                    f'<mxGeometry x="{x}" y="0" width="80" height="40" as="geometry"/></mxCell>')

        light = 'rounded=0;fillColor=#ECECFF;strokeColor=#9370DB;fontColor=#333333;'
        dark = 'rounded=0;fillColor=#1F2020;strokeColor=#CCCCCC;fontColor=#CCCCCC;'
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch)
            (directory / f'page{SOURCE}').write_text(page(''.join(
                cell(name, light) for name in ('same', 'moved', 'relabelled', 'reshaped', 'dropped'))),
                encoding='utf-8')
            (directory / f'page{TWIN}{SOURCE}').write_text(page(
                cell('same', dark) + cell('moved', dark, x='10') + cell('relabelled', dark, value='other')
                + cell('reshaped', dark.replace('rounded=0', 'rounded=1')) + cell('added', dark)), encoding='utf-8')
            (directory / f'lone{TWIN}{SOURCE}').write_text(page(cell('a', dark)), encoding='utf-8')
            self.assertEqual(_drift(directory), [
                'page-dark.drawio: added differs from page.drawio beyond its colours',
                'page-dark.drawio: dropped differs from page.drawio beyond its colours',
                'page-dark.drawio: moved differs from page.drawio beyond its colours',
                'page-dark.drawio: relabelled differs from page.drawio beyond its colours',
                'page-dark.drawio: reshaped differs from page.drawio beyond its colours',
            ])

    def test_a_model_not_kept_light_is_named(self) -> 'None':
        """Adaptive colours left on, a clear page, a page behind a twin, a diagram-wide shadow and a compressed
        diagram each fail; a twin setting no background has none, and a model setting no shadow draws none."""
        model = '<mxfile><diagram><mxGraphModel {}><root/></mxGraphModel></diagram></mxfile>'
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch)
            for name, attributes in (('light', 'adaptiveColors="none" background="#FFFFFF"'),
                                     ('adaptive', 'background="#FFFFFF"'),
                                     ('clear', 'adaptiveColors="none" background="none"'),
                                     (f'light{TWIN}', 'adaptiveColors="none" background="none"'),
                                     (f'unset{TWIN}', 'adaptiveColors="none"'),
                                     (f'lit{TWIN}', 'adaptiveColors="none" background="#FFFFFF"'),
                                     ('shaded', 'adaptiveColors="none" background="#FFFFFF" shadow="1"')):
                (directory / f'{name}{SOURCE}').write_text(model.format(attributes), encoding='utf-8')
            (directory / f'packed{SOURCE}').write_text('<mxfile><diagram id="p">7ZRNb4Mw</diagram></mxfile>',
                                                       encoding='utf-8')
            self.assertEqual(_not_light(directory), [
                'adaptive.drawio: its model has adaptiveColors=None, not none',
                'clear.drawio: its model has background=none, not #FFFFFF',
                'lit-dark.drawio: its model has background=#FFFFFF, not none',
                'packed.drawio: holds no uncompressed model, so save it uncompressed',
                'shaded.drawio: its model has shadow=1, not 0',
            ])

    def test_an_off_theme_export_is_named(self) -> 'None':
        """An inherited font and setting, a shortened colour, a backdrop on the ``<svg>`` in each spelling, the
        full-size ``<rect>`` a draw.io export draws on it and an HTML label in the theme pass; a lost backdrop, that
        ``<rect>`` in another colour or not full-size, a paint off its role or the theme, an old font or setting and
        an HTML label in another ink, size, font or background fail, and a twin is held to the dark theme.

        """

        def label(text: 'str', ink: 'str', extra: 'str' = '') -> 'str':
            return (f'<foreignObject><div xmlns="http://www.w3.org/1999/xhtml" style="align-items:unsafe center;'
                    f'justify-content:unsafe center;font-size:0;text-align:center;color:{ink}">'
                    f'<div style="font-size:16px;font-family:\'Trebuchet MS\',Verdana,Arial,sans-serif;color:{ink};'
                    f'line-height:1.2;{extra}">{text}</div></div></foreignObject>')

        svg = '<svg xmlns="http://www.w3.org/2000/svg">{}</svg>'
        font = 'font-family="\'Trebuchet MS\', Verdana, Arial, sans-serif" font-size="16" text-anchor="middle"'
        good = ('<rect fill="#FFFFFF"/><rect fill="#ececff" stroke="#9370DB"/><g fill="#333" font-size="16px" '
                'text-anchor="middle" style="font-family: Trebuchet MS,Verdana,Arial,sans-serif">'
                f'<text>inherited</text></g><text {font} fill="#333333">own</text>')
        bad = ('<rect fill="#ECECFF"/><rect fill="#FFFFFF" stroke="#333333"/>'
               '<text font-family="Helvetica" font-size="15" fill="#222222">old</text>'
               '<path style="stroke: #9370db; fill: none"/><polygon fill="#000"/><text>bare</text>')
        night = f'<rect fill="#1f2020" stroke="#ccc"/><path stroke="#D3D3D3"/><text {font} fill="#CCCCCC">dark</text>'
        lit = f'<rect fill="#ECECFF" stroke="#9370DB"/><text {font} fill="#333333">lit</text>'
        html = ('<rect fill="#FFFFFF"/>' + label('one<br />two', '#333333') + label('red', '#333333', 'color:#FF0000')
                + label('small', '#333333', 'font-size:12px')
                + label('comic', '#333333', "font-family:'Comic Sans MS',cursive")
                + label('shaded', '#333333', 'background-color:#FFC0CB')
                + label('<br />late', '#333333', 'font-size:12px'))
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch)
            for name, body in (('good', good), ('bad', bad), ('empty', ''), ('good-dark', night), ('old-dark', lit),
                               ('html', html), ('html-dark', label('one', '#CCCCCC') + label('kept', '#333333'))):
                (directory / f'{name}{EXPORT}').write_text(svg.format(body), encoding='utf-8')
            canvas = '<rect fill="#FFFFFF" width="100%" height="100%" x="0" y="0" style="fill:#fff"/>'
            for name, style, page in (
                    ('rgb', 'background-color: rgb(255, 255, 255); color-scheme: light', ''),
                    ('white', 'background:white', ''), ('hex', 'background-color:#ffffff', ''),
                    ('grey', 'background-color:#EEEEEE', ''),
                    ('mixed', 'background:#FFFFFF;background-color:#EEEEEE', ''),
                    ('drawio', 'background:#FFFFFF;background-color:#FFFFFF;color-scheme:light', canvas),
                    ('tinted', 'background:#FFFFFF', canvas.replace('#fff"', '#F5F5F5"')),
                    ('boxed', 'background:#FFFFFF', canvas.replace('width="100%"', 'width="50%"'))):
                (directory / f'{name}{EXPORT}').write_text(svg.replace('<svg ', f'<svg style="{style}" ').format(
                    f'{page}<rect fill="#ececff" stroke="#9370db"/>'), encoding='utf-8')
            self.assertEqual(_off_theme_exports(directory), [
                'bad.svg: paints no #FFFFFF backdrop, on its <svg> or as its first <rect>',
                "bad.svg: a <rect> has fill=#FFFFFF, not the light theme's node #ECECFF",
                "bad.svg: a <rect> has stroke=#333333, not the light theme's border #9370DB",
                "bad.svg: a <text> has fill=#222222, not the light theme's ink #333333",
                'bad.svg: "old" has font-family=helvetica, not trebuchet ms,verdana,arial,sans-serif',
                'bad.svg: "old" has font-size=15, not 16',
                'bad.svg: "old" has fill=#222222, not #333333',
                'bad.svg: "old" has text-anchor=None, not middle',
                "bad.svg: a <path> has stroke=#9370db, not the light theme's link #333333",
                'bad.svg: a <polygon> has fill=#000, not a light theme colour',
                'bad.svg: "bare" has font-family=None, not trebuchet ms,verdana,arial,sans-serif',
                'bad.svg: "bare" has font-size=None, not 16',
                'bad.svg: "bare" has fill=#000000, not #333333',
                'bad.svg: "bare" has text-anchor=None, not middle',
                'boxed.svg: a <rect> has fill=#fff, not a light theme colour',
                'empty.svg: paints no #FFFFFF backdrop, on its <svg> or as its first <rect>',
                'grey.svg: paints no #FFFFFF backdrop, on its <svg> or as its first <rect>',
                'grey.svg: a <svg> has background-color=#EEEEEE, not a light theme colour',
                "html-dark.svg: a <div> has color=#333333, not the dark theme's ink #CCCCCC",
                "html-dark.svg: a <div> has color=#333333, not the dark theme's ink #CCCCCC",
                'html-dark.svg: "kept" has color=#333333, not #CCCCCC',
                "html.svg: a <div> has color=#FF0000, not the light theme's ink #333333",
                'html.svg: "red" has color=#FF0000, not #333333',
                'html.svg: "small" has font-size=12, not 16',
                'html.svg: "comic" has font-family=comic sans ms,cursive, not trebuchet ms,verdana,arial,sans-serif',
                'html.svg: a <div> has background-color=#FFC0CB, not a light theme colour',
                'html.svg: "late" has font-size=12, not 16',
                'mixed.svg: a <svg> has background-color=#EEEEEE, not a light theme colour',
                "old-dark.svg: a <rect> has fill=#ECECFF, not the dark theme's node #1F2020",
                "old-dark.svg: a <rect> has stroke=#9370DB, not the dark theme's border #CCCCCC",
                "old-dark.svg: a <text> has fill=#333333, not the dark theme's ink #CCCCCC",
                'old-dark.svg: "lit" has fill=#333333, not #CCCCCC',
                'tinted.svg: a <rect> has fill=#F5F5F5, not a light theme colour',
            ])

    def test_the_twinning_reports_each_side(self) -> 'None':
        """An absent directory passes, an export or a twin alone is named, and each needs its own source."""
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch) / 'diagrams'
            self.assertEqual(_untwinned(directory), ([], []))
            directory.mkdir()
            for name in ('paired.svg', 'paired-dark.svg', 'light.svg', 'dark-dark.svg', 'source.drawio'):
                (directory / name).write_text('', encoding='utf-8')
            self.assertEqual(_untwinned(directory), (['light'], ['dark']))
            self.assertEqual(_unpaired(directory), (['dark-dark', 'light', 'paired', 'paired-dark'], ['source']))

    def test_a_twin_drawn_differently_is_named(self) -> 'None':
        """A repainted twin passes, carrying its own source's copy too or lacking the full-size ``<rect>`` a draw.io
        export draws, and a label's ``<g>`` takes the ink round the label's own background; another or an extra
        shape, the backdrop, a colour off its role and a lost paint fail."""
        svg = '<svg xmlns="http://www.w3.org/2000/svg">{}</svg>'
        light = ('<rect width="9" height="9" fill="#FFFFFF"/><rect x="1" fill="#ECECFF" stroke="#9370DB"/>'
                 '<path d="M 0 0" stroke="#333333"/><text fill="#333333">a</text>'
                 '<g fill="#333333"><rect fill="#E8E8E8"/><text>b</text></g>')
        node = '<rect x="1" fill="#1F2020" stroke="#CCCCCC"/>'
        rest = ('<path d="M 0 0" stroke="#D3D3D3"/><text fill="#CCCCCC">a</text>'
                '<g fill="#CCCCCC"><rect fill="#585858"/><text>b</text></g>')
        twins = {
            'good': '<rect x="1" fill="#1f2020" stroke="#ccc"/>' + rest,
            'moved': '<rect x="2" fill="#1F2020" stroke="#CCCCCC"/>' + rest,
            'lit': '<rect width="9" height="9" fill="#1F2020"/>' + node + rest,
            'ink': node + rest.replace('#D3D3D3', '#CCCCCC'),
            'label': node + rest.replace('<g fill="#CCCCCC">', '<g fill="#D3D3D3">'),
            'bare': '<rect x="1" fill="#1F2020"/>' + rest,
        }
        drawio = svg.replace('<svg ', '<svg style="background:#FFFFFF" ').format(
            light.replace('width="9" height="9"', 'width="100%" height="100%"'))
        pages = [(name, svg.format(light), twin) for name, twin in twins.items()]
        pages += [('drawio', drawio, twins['good']),
                  ('extra', drawio, '<rect width="100%" height="100%" fill="#1F2020"/>' + twins['good'])]
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch)
            for name, page, twin in pages:
                (directory / f'{name}{EXPORT}').write_text(page, encoding='utf-8')
                (directory / f'{name}{TWIN}{EXPORT}').write_text(svg.format(twin), encoding='utf-8')
            (directory / f'alone{TWIN}{EXPORT}').write_text(svg.format(rest), encoding='utf-8')
            for name, body, copy in (('copied', light, 'light'), (f'copied{TWIN}', twins['good'], 'dark')):
                (directory / f'{name}{EXPORT}').write_text(svg.format(body).replace('<svg ', f'<svg content="{copy}" '),
                                                           encoding='utf-8')
            self.assertEqual(_twin_faults(directory), [
                'bare-dark.svg: a <rect> paints stroke #9370DB as None, not #CCCCCC',
                'extra-dark.svg: draws other shapes than extra.svg',
                'ink-dark.svg: a <path> paints stroke #333333 as #CCCCCC, not #D3D3D3',
                'label-dark.svg: a <g> paints fill #333333 as #D3D3D3, not #CCCCCC',
                'lit-dark.svg: draws other shapes than lit.svg',
                'moved-dark.svg: draws other shapes than moved.svg',
            ])

    def test_a_restyled_twin_is_named(self) -> 'None':
        """write-cycle's twin as committed passes; one with a label moved, set in italics or aligned left fails."""
        light = (DIAGRAMS / f'write-cycle{EXPORT}').read_text(encoding='utf-8')
        dark = (DIAGRAMS / f'write-cycle{TWIN}{EXPORT}').read_text(encoding='utf-8')
        cases = {'same': ('', ''),
                 'moved': ('padding-top:33px;margin-left:49px', 'padding-top:233px;margin-left:249px'),
                 'italic': ('word-wrap:normal">', 'word-wrap:normal;font-style:italic">'),
                 'left': ('text-align:center', 'text-align:left')}
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch)
            for name, (old, new) in cases.items():
                self.assertIn(old, dark)
                (directory / f'{name}{EXPORT}').write_text(light, encoding='utf-8')
                (directory / f'{name}{TWIN}{EXPORT}').write_text(dark.replace(old, new), encoding='utf-8')
            self.assertEqual(_twin_faults(directory), [f'{name}-dark.svg: draws other shapes than {name}.svg'
                                                       for name in ('italic', 'left', 'moved')])

    def test_an_export_off_its_source_is_named(self) -> 'None':
        """A label drawn in ``<text>`` or as draw.io's HTML, a line to each ``<br>``, passes; a lost label, an
        added one and a box of no cell's size each fail, in either twin, which is read against the light source
        alone."""
        source = ('<mxfile><diagram><mxGraphModel><root>'
                  '<mxCell id="box" value="one&#xa;two" vertex="1"><mxGeometry width="100" height="66"/></mxCell>'
                  '<mxCell id="link" value="label" edge="1"><mxGeometry relative="1"/></mxCell>'
                  '</root></mxGraphModel></diagram></mxfile>')
        svg = '<svg xmlns="http://www.w3.org/2000/svg">{}</svg>'
        html = '<foreignObject><div xmlns="http://www.w3.org/1999/xhtml"><div><div>{}</div></div></div></foreignObject>'
        drawn = '<rect width="9" height="9"/><rect width="100" height="66"/>' + html.format('one<br />two')
        stale = '<rect width="100" height="46"/>' + html.format('one two')
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch)
            for name in ('page', f'page{TWIN}'):
                (directory / f'{name}{SOURCE}').write_text(source, encoding='utf-8')
            (directory / f'page{EXPORT}').write_text(svg.format(f'{drawn}<text>label</text>'), encoding='utf-8')
            (directory / f'page{TWIN}{EXPORT}').write_text(svg.format(stale), encoding='utf-8')
            self.assertEqual(_undrawn(directory), [
                'page-dark.svg: lacks the label "label" of page.drawio',
                'page-dark.svg: lacks the label "one" of page.drawio',
                'page-dark.svg: lacks the label "two" of page.drawio',
                'page-dark.svg: draws the label "one two", in no cell of page.drawio',
                'page-dark.svg: draws no box the size of box in page.drawio',
            ])

    def test_a_misplaced_cell_is_named(self) -> 'None':
        """A box, a link or its arrowhead off its source, at the export's one offset, is named in either twin,
        which is read against the light source alone; a cell inside a vertex is placed from that vertex's
        corner."""
        cell = '<mxCell id="{}" vertex="1"><mxGeometry x="{}" y="{}" width="100" height="40"/></mxCell>'
        link = ('<mxCell id="{}" edge="1" source="a" target="{}" style="{}entryX=0.5;entryY=0;">'
                '<mxGeometry relative="1">{}</mxGeometry></mxCell>')
        page = '<mxfile><diagram><mxGraphModel><root>{}</root></mxGraphModel></diagram></mxfile>'

        def source(a: 'int' = 0, bend: 'int' = 250, start: 'str' = 'exitX=0.5;exitY=1;') -> 'str':
            return page.format(
                cell.format('a', a, 0) + cell.format('b', 0, 100) + cell.format('c', 200, 100)
                + link.format('ab', 'b', f'endArrow=block;endSize=7;{start}', '')
                + link.format('ac', 'c', 'endArrow=none;exitX=1;exitY=0.5;',
                              f'<Array as="points"><mxPoint x="{bend}" y="20"/></Array>'))

        box = '<rect x="{}" y="{}" width="100" height="40" stroke="#9370DB"/>'
        links = ('<path d="M 59.5 59.5 L 59.5 110.38" fill="none"/>'
                 '<path d="M 59.5 118.38 L 55.5 110.38 L 63.5 110.38 Z" fill="#333333"/>'
                 '<path d="M 109.5 39.5 L 249.5 39.5 Q 259.5 39.5 259.5 49.5 L 259.5 119.5" fill="none"/>')
        svg = ('<svg xmlns="http://www.w3.org/2000/svg"><rect width="400" height="200" fill="#FFFFFF"/>'
               '<g transform="translate(0.5,0.5)">{}</g></svg>')
        last = box.format(209.5, 119.5)
        good = svg.format(box.format(9.5, 19.5) + box.format(9.5, 119.5) + last + links)
        odd = good.replace(last, f'<g transform="rotate(90)">{last}</g>').replace('L 59.5 110', 'A 5 5 0 0 1 59.5 110')
        inner = cell.format('c', 200, 0).replace('vertex="1"', 'vertex="1" parent="b"')
        nested = (source().replace(cell.format('c', 200, 100), inner)
                  .replace('id="ac" edge="1"', 'id="ac" edge="1" parent="b"').replace('y="20"/>', 'y="-80"/>'))
        cases = {
            'good': (source(), good, good),
            'nested': (nested, good, None),
            'moved': (source(a=40), good, None),
            'bent': (source(bend=260), good, None),
            'dark': (source(), good, good.replace('x="209.5"', 'x="249.5"')),
            'loose': (source(start=''), good, None),
            'odd': (source(), odd, None),
            'short': (source(), good.replace(last, ''), None),
        }
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch)
            for name, (drawio, light, dark) in cases.items():
                (directory / f'{name}{SOURCE}').write_text(drawio, encoding='utf-8')
                (directory / f'{name}{EXPORT}').write_text(light, encoding='utf-8')
                if dark is not None:
                    (directory / f'{name}{TWIN}{SOURCE}').write_text(drawio, encoding='utf-8')
                    (directory / f'{name}{TWIN}{EXPORT}').write_text(dark, encoding='utf-8')
            self.assertEqual(_misplaced(directory), [
                'bent.svg: routes ac of bent.drawio through (110, 40) (260, 40) (260, 120), '
                'not (110, 40) (270, 40) (260, 120)',
                "dark-dark.svg: places c of dark.drawio at (250, 120), not (210, 120) at the others' offset",
                'loose.drawio: ab fixes no exit point, with exitX and exitY',
                "moved.svg: places a of moved.drawio at (10, 20), not (50, 20) at the others' offset",
                'moved.svg: ends ab of moved.drawio in no head through (60.62, 119.07) (61.73, 110.19) (68.39, 114.63)',
                'moved.svg: routes ab of moved.drawio through (60, 60) (60, 110.88), not (100, 60) (65.06, 112.41)',
                'moved.svg: routes ac of moved.drawio through (110, 40) (260, 40) (260, 120), '
                'not (150, 40) (260, 40) (260, 120)',
                'odd.svg: draws c of odd.drawio under a transform other than translate()',
                'odd.svg: draws ab of odd.drawio with a path the check cannot read',
                'short.svg: draws 2 boxes for the 3 vertices of short.drawio',
            ])

    def test_a_cell_drawn_off_its_look_is_named(self) -> 'None':
        """write-cycle as committed passes; in either twin, a stadium without its round ends, a square box dashed,
        stroked wider or rounded, and a label moved, narrowed, bold or italic on an upright cell each fail."""
        edits = {
            f'write-cycle{EXPORT}': ((' rx="23" ry="23"', ''), ('y="10" ', 'y="10" stroke-dasharray="6 3" '),
                                     ('y="90" ', 'y="90" stroke-width="3" '), ('y="610" ', 'y="610" rx="5" ry="5" ')),
            f'write-cycle{TWIN}{EXPORT}': (
                ('padding-top:33px;margin-left:49px', 'padding-top:233px;margin-left:249px'),
                ('width:298px;height:1px;padding-top:293px', 'width:200px;height:1px;padding-top:293px'),
                ('normal">the block', 'normal;font-weight:bold">the block'),
                ('normal">seek', 'normal;font-style:italic">seek')),
        }
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch)
            for name in (f'write-cycle{SOURCE}', *edits):
                (directory / name).write_text((DIAGRAMS / name).read_text(encoding='utf-8'), encoding='utf-8')
            self.assertEqual(_misdrawn(directory), [])
            for name, changes in edits.items():
                text = (directory / name).read_text(encoding='utf-8')
                for old, new in changes:
                    self.assertEqual(text.count(old), 1, f'{name} holds {old!r} other than once')
                    text = text.replace(old, new)
                (directory / name).write_text(text, encoding='utf-8')
            cell = 'of write-cycle.drawio with'
            self.assertEqual(_misdrawn(directory), [
                f'write-cycle.svg: draws init {cell} stroke-dasharray=6 3, not None',
                f'write-cycle.svg: draws header {cell} stroke-width=3, not 1',
                f'write-cycle.svg: draws done {cell} rx=None, not 23',
                f'write-cycle.svg: draws done {cell} ry=None, not 23',
                f'write-cycle.svg: draws tail {cell} rx=5, not None',
                f'write-cycle.svg: draws tail {cell} ry=5, not None',
                f'write-cycle-dark.svg: labels init {cell} padding-top=233, not 33',
                f'write-cycle-dark.svg: labels init {cell} margin-left=249, not 49',
                f'write-cycle-dark.svg: labels next {cell} width=200, not 298',
                f'write-cycle-dark.svg: labels encode {cell} font-weight=bold, not normal',
                f'write-cycle-dark.svg: labels seek {cell} font-style=italic, not normal',
            ])

    def test_an_abstract_cell_drawn_plain_is_named(self) -> 'None':
        """A cell styled as :data:`ABSTRACT` passes drawn dashed with its label in italics, and fails drawn without
        either; a dash pattern is read in either spelling."""
        style = f'dashed=1;dashPattern={ABSTRACT["dashPattern"]};fixDash=1;fontStyle={ABSTRACT["fontStyle"]};'
        source = (f'<mxfile><diagram><mxGraphModel><root><mxCell id="base" value="Base" style="{style}" vertex="1">'
                  '<mxGeometry width="100" height="40"/></mxCell></root></mxGraphModel></diagram></mxfile>')
        svg = ('<svg xmlns="http://www.w3.org/2000/svg"><rect width="100" height="40" stroke="#9370DB"{}/>'
               '<foreignObject><div xmlns="http://www.w3.org/1999/xhtml" style="padding-top:20px;margin-left:1px;'
               'width:98px"><div style="{}">Base</div></div></foreignObject></svg>')
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch)
            (directory / f'page{SOURCE}').write_text(source, encoding='utf-8')
            (directory / f'page{EXPORT}').write_text(svg.format(' stroke-dasharray="6,3"', 'font-style:italic'),
                                                     encoding='utf-8')
            (directory / f'page{TWIN}{EXPORT}').write_text(svg.format('', ''), encoding='utf-8')
            self.assertEqual(_misdrawn(directory), [
                'page-dark.svg: draws base of page.drawio with stroke-dasharray=None, not 6 3',
                'page-dark.svg: labels base of page.drawio with font-style=normal, not italic',
            ])

    def _write_cycle(self, edits: 'dict[str, tuple[tuple[str, str, str], ...]]') -> 'pathlib.Path':
        """A scratch copy of write-cycle's files, in each one named the first ``old`` from its one ``anchor`` on
        made ``new``."""
        directory = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        for path in DIAGRAMS.glob('write-cycle*'):
            text = path.read_text(encoding='utf-8')
            for anchor, old, new in edits.get(path.name, ()):
                self.assertEqual(text.count(anchor), 1, f'{path.name} holds {anchor!r} other than once')
                at = text.index(old, text.index(anchor))
                text = text[:at] + new + text[at + len(old):]
            (directory / path.name).write_text(text, encoding='utf-8')
        return directory

    def test_a_cell_keyed_off_the_theme_is_named(self) -> 'None':
        """In either twin's source, a key off :data:`ALLOWED` fails: a shadow, an opacity, an alignment and a label
        border each draw what the theme does not."""
        init = 'id="init" value="a dumper is created on its file" style="'
        directory = self._write_cycle({
            f'write-cycle{SOURCE}': ((init, init, f'{init}shadow=1;opacity=20;'),),
            f'write-cycle{TWIN}{SOURCE}': ((init, init, f'{init}align=left;labelBorderColor=#FF0000;'),),
        })
        self.assertEqual(_off_theme(directory, OVERRIDES), [
            'write-cycle-dark.drawio: init has align=left, off the theme',
            'write-cycle-dark.drawio: init has labelBorderColor=#FF0000, off the theme',
            'write-cycle.drawio: init has shadow=1, off the theme',
            'write-cycle.drawio: init has opacity=20, off the theme',
        ])

    def test_a_paint_off_its_role_is_named(self) -> 'None':
        """In either twin, a box's fill, a link's stroke, an arrowhead's paints and a link label's background each
        fail in another role's colour, though one of the theme's."""
        directory = self._write_cycle({
            f'write-cycle{EXPORT}': (
                ('y="10" ', 'fill:#ececff', 'fill:#333'), ('d="M198 56v24.88"', 'stroke:#333', 'stroke:#9370db'),
                ('d="m198 188.88-4-8h8z"', 'fill:#333;stroke:#333', 'fill:#ececff;stroke:#9370db'),
                ('fill:#e8e8e8', 'fill:#e8e8e8', 'fill:#ececff')),
            f'write-cycle{TWIN}{EXPORT}': (
                ('y="10" ', 'fill:#1f2020', 'fill:#d3d3d3'), ('d="M198 56v24.88"', 'stroke:#d3d3d3', 'stroke:#ccc'),
                ('fill:#585858', 'fill:#585858', 'fill:#1f2020')),
        })
        self.assertEqual(_off_theme_exports(directory), [
            "write-cycle-dark.svg: a <rect> has fill=#d3d3d3, not the dark theme's node #1F2020",
            "write-cycle-dark.svg: a <path> has stroke=#ccc, not the dark theme's link #D3D3D3",
            "write-cycle-dark.svg: a <rect> has fill=#1f2020, not the dark theme's label #585858",
            "write-cycle.svg: a <rect> has fill=#333, not the light theme's node #ECECFF",
            "write-cycle.svg: a <path> has stroke=#9370db, not the light theme's link #333333",
            "write-cycle.svg: a <path> has fill=#ececff, not the light theme's link #333333",
            "write-cycle.svg: a <path> has stroke=#9370db, not the light theme's link #333333",
            "write-cycle.svg: a <rect> has fill=#ececff, not the light theme's label #E8E8E8",
        ])

    def test_a_label_set_off_the_theme_is_named(self) -> 'None':
        """In either twin, a ``<text>`` label in italics, bold or anchored at its start, and an HTML label aligned
        right, set at its box's start either way, at another line height or unwrapped, each fail."""
        directory = self._write_cycle({
            f'write-cycle{EXPORT}': (
                ('padding-top:33px', 'text-align:center', 'text-align:right'),
                ('padding-top:33px', 'line-height:1.2', 'line-height:4'),
                ('padding-top:123px', 'white-space:normal', 'white-space:nowrap'),
                ('<text x="447" y="380">', '">', '" style="font-style:italic;font-weight:bold">')),
            f'write-cycle{TWIN}{EXPORT}': (
                ('y="270" ', 'justify-content:unsafe center', 'justify-content:flex-start'),
                ('y="350" ', 'align-items:unsafe center', 'align-items:flex-start'),
                ('text-anchor="middle"', 'middle', 'start')),
        })
        header = '"_dump_header writes _hsrt, marks _sptr and writes _hend"'
        self.assertEqual(_off_theme_exports(directory), [
            'write-cycle-dark.svg: "a call passes one block" has justify-content=flex-start, not unsafe center',
            'write-cycle-dark.svg: "the block is encoded in memory" has align-items=flex-start, not unsafe center',
            'write-cycle-dark.svg: "raises" has text-anchor=start, not middle',
            'write-cycle.svg: "a dumper is created on its file" has text-align=right, not center',
            'write-cycle.svg: "a dumper is created on its file" has line-height=4, not 1.2',
            f'write-cycle.svg: {header} has white-space=nowrap, not normal',
            'write-cycle.svg: "raises" has font-style=italic, not normal',
            'write-cycle.svg: "raises" has font-weight=bold, not normal',
        ])

    def test_an_effect_off_the_theme_is_named(self) -> 'None':
        """In either twin, an opacity, a filter, a text decoration and a border each fail."""
        box, label = 'stroke:#9370db"', 'display:inline-block;'
        directory = self._write_cycle({
            f'write-cycle{EXPORT}': (
                ('y="10" ', box, 'stroke:#9370db;opacity:0.2"'), ('y="90" ', box, 'stroke:#9370db;fill-opacity:0"'),
                ('y="190" ', box, 'stroke:#9370db;filter:drop-shadow(4px 4px 2px #000)"')),
            f'write-cycle{TWIN}{EXPORT}': (
                ('padding-top:213px', label, f'{label}text-decoration:underline;'),
                ('padding-top:453px', label, f'{label}border:2px solid #FF0000;'),
                ('d="M198 236v24.88"', 'stroke:#d3d3d3"', 'stroke:#d3d3d3;stroke-opacity:0.5"'),
                ('<text x="447" y="380">', '">', '" style="text-decoration:underline">')),
        })
        self.assertEqual(_off_theme_exports(directory), [
            'write-cycle-dark.svg: a <div> has text-decoration=underline, off the theme',
            'write-cycle-dark.svg: a <div> has border=2px solid #FF0000, off the theme',
            'write-cycle-dark.svg: a <path> has stroke-opacity=0.5, off the theme',
            'write-cycle-dark.svg: a <text> has text-decoration=underline, off the theme',
            'write-cycle.svg: a <rect> has opacity=0.2, off the theme',
            'write-cycle.svg: a <rect> has fill-opacity=0, off the theme',
            'write-cycle.svg: a <rect> has filter=drop-shadow(4px 4px 2px #000), off the theme',
        ])

    def test_a_link_drawn_off_its_look_is_named(self) -> 'None':
        """In either twin, a link stroked wider or dashed fails; an export drawing another number of links is left
        to :func:`_misplaced`, which names the count."""
        wide = ('d="M198 56v24.88"', 'stroke:#333"', 'stroke:#333;stroke-width:4"')
        directory = self._write_cycle({
            f'write-cycle{EXPORT}': (wide,),
            f'write-cycle{TWIN}{EXPORT}': (('d="M348 373h130q10 0 10 10v37.88"', 'stroke:#d3d3d3"',
                                            'stroke:#d3d3d3;stroke-dasharray:8 4"'),),
        })
        self.assertEqual(_misdrawn(directory), [
            'write-cycle.svg: draws init-header of write-cycle.drawio with stroke-width=4, not 1',
            'write-cycle-dark.svg: draws encode-undo of write-cycle.drawio with stroke-dasharray=8 4, not None',
        ])
        link = ('<path d="M198 156v24.88" fill="none" stroke="#333333" stroke-miterlimit="10" pointer-events="stroke" '
                'style="stroke:#333"/>')
        directory = self._write_cycle({f'write-cycle{EXPORT}': (wide, (link, link, ''))})
        self.assertEqual(_misdrawn(directory), [])
        self.assertIn('write-cycle.svg: draws 9 links for the 10 edges of write-cycle.drawio', _misplaced(directory))

    def test_a_misplaced_head_or_label_is_named(self) -> 'None':
        """In either twin, an arrowhead deleted, drawn larger or moved off its link's end, and a link's label moved
        off its midpoint, away from its background too, each fail."""
        head = ('<path d="m198 88.88-4-8h8z" fill="#333333" stroke="#333333" stroke-miterlimit="10" '
                'pointer-events="all" style="fill:#333;stroke:#333"/>')
        directory = self._write_cycle({
            f'write-cycle{EXPORT}': (
                (head, head, ''), ('d="m198 188.88-4-8h8z"', '-4-8h8z', '-12-24h24z'),
                ('<text x="447" y="380">', 'x="447" y="380"', 'x="147" y="80"')),
            f'write-cycle{TWIN}{EXPORT}': (('d="m349.12 213 8-4v8z"', '213', '223'),),
        })
        ends = 'of write-cycle.drawio in no head through'
        self.assertEqual(_misplaced(directory), [
            f'write-cycle.svg: ends init-header {ends} (198.5, 89.38) (194.5, 81.38) (202.5, 81.38)',
            f'write-cycle.svg: ends header-done {ends} (198.5, 189.38) (194.5, 181.38) (202.5, 181.38)',
            'write-cycle.svg: labels encode-undo of write-cycle.drawio with "raises" at (147, 80), not (447, 380)',
            'write-cycle.svg: backs encode-undo of write-cycle.drawio from (423, 364) to (472, 384), '
            'not round "raises" at (147, 80)',
            f'write-cycle-dark.svg: ends undo-done {ends} (349.62, 213.5) (357.62, 209.5) (357.62, 217.5)',
        ])

    def test_a_label_background_off_its_text_is_named(self) -> 'None':
        """A link label's background moved or shrunk alike in both twins fails, though the twins still draw the same
        shapes."""
        anchors = {f'write-cycle{EXPORT}': '<rect fill="#E8E8E8"', f'write-cycle{TWIN}{EXPORT}': '<rect fill="#585858"'}
        for fault, old, new, box in (('moved', 'x="423" y="364"', 'x="100" y="100"', '(100, 100) to (149, 120)'),
                                     ('shrunk', 'width="49" height="20"', 'width="5" height="2"',
                                      '(423, 364) to (428, 366)')):
            with self.subTest(fault=fault):
                directory = self._write_cycle({name: ((anchor, old, new),) for name, anchor in anchors.items()})
                self.assertEqual(_twin_faults(directory), [])
                self.assertEqual(_misplaced(directory), [
                    f'write-cycle{side}{EXPORT}: backs encode-undo of write-cycle.drawio from {box}, '
                    'not round "raises" at (447, 380)' for side in ('', TWIN)])

    def test_a_missing_label_background_is_named(self) -> 'None':
        """A link label's background deleted from both twins fails, though the twins still draw the same shapes."""
        backgrounds = {
            f'write-cycle{EXPORT}': '<rect fill="#E8E8E8" stroke="none" x="423" y="364" width="49" height="20" '
                                    'stroke-width="0" style="fill:#e8e8e8"/>',
            f'write-cycle{TWIN}{EXPORT}': '<rect fill="#585858" stroke="none" x="423" y="364" width="49" height="20" '
                                          'stroke-width="0" style="fill:#585858"/>',
        }
        directory = self._write_cycle({name: ((rect, rect, ''),) for name, rect in backgrounds.items()})
        self.assertEqual(_twin_faults(directory), [])
        self.assertEqual(_misplaced(directory), [
            f'write-cycle{side}{EXPORT}: backs encode-undo of write-cycle.drawio with no box round "raises", '
            'though it sets labelBackgroundColor=#E8E8E8' for side in ('', TWIN)])

    def test_a_route_is_read_in_each_form(self) -> 'None':
        """Each link command is read absolute or relative and repeated, as draw.io writes it, a rounded corner
        bending at its control point; another command, or a number out of place, is unread."""
        corner = [(470.0, 110.0), (470.0, 160.0), (450.0, 160.0)]
        for d in ('M 470 110 L 470 150 Q 470 160 460 160 L 450 160', 'M470 110v40q0 10-10 10h-10',
                  'm470 110 0 40 q0 10 -10 10 l-10 0', 'M470 110V150Q470 160 460 160H450',
                  'M 470 110 L 470 120 470 150 C 470 160 470 160 460 160 L 450 160',
                  'M470 110l0 10 0 30c0 10 0 10-10 10h-5-5'):
            with self.subTest(d=d):
                self.assertEqual(_route(d, (0.0, 0.0)), corner)
        self.assertEqual(_route('M470 110v40.88', (0.5, 0.5)), [(470.5, 110.5), (470.5, 151.38)])
        for d in ('M 0 0 A 5 5 0 0 1 10 10', 'M 0 0 L 9 9 Z', 'M 0 0 L 10', '10 10 L 20 20', 'M 0 0 L 1 # 2'):
            with self.subTest(d=d):
                self.assertIsNone(_route(d, (0.0, 0.0)))

    def test_an_unswitched_embed_is_named(self) -> 'None':
        """A lone export, a twin without its class, out of order, in another directive or under another ``:alt:``
        are named; an image elsewhere passes, between a pair too."""
        directory, photo = pathlib.Path('/diagrams'), pathlib.Path('/elsewhere/a.svg')
        light, dark = directory / 'a.svg', directory / 'a-dark.svg'

        def pair(page: 'str', kind: 'str' = 'figure', alt: 'str' = 'A'
                 ) -> 'list[tuple[str, str, pathlib.Path, str, tuple[str, ...]]]':
            return [(page, 'figure', light, 'A', ('only-light',)), (page, kind, dark, alt, ('only-dark',))]

        embeds = [
            *pair('both.rst'),
            pair('lone.rst')[0],
            ('bare.rst', 'figure', light, 'A', ()), ('bare.rst', 'figure', dark, 'A', ('only-light',)),
            ('other.rst', 'image', photo, '', ()),
            *pair('order.rst')[::-1],
            *pair('kind.rst', kind='image'),
            *pair('alt.rst', alt='B'),
            pair('between.rst')[0], ('between.rst', 'image', photo, 'A photo', ()), pair('between.rst')[1],
        ]
        self.assertEqual(_unswitched(embeds, directory), [
            'lone.rst: shows a.svg without a-dark.svg',
            'bare.rst: shows a.svg without the only-light class',
            'bare.rst: shows a-dark.svg without the only-dark class',
            'order.rst: shows a-dark.svg other than directly after a.svg',
            'kind.rst: shows a-dark.svg by .. image::, and a.svg by .. figure::',
            'alt.rst: shows a-dark.svg under another :alt: than a.svg',
        ])


if __name__ == '__main__':
    unittest.main()
