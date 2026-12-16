# -*- coding: utf-8 -*-
"""#167: every draw.io diagram is committed as its source beside its SVG export, and embedded.

PyPCAPKit's *Diagrams* convention commits a draw.io diagram as
:file:`docs/source/_static/diagrams/<name>.drawio` beside its SVG export
:file:`<name>.svg`, which a page embeds with an ``:alt:`` and which is re-exported after
every edit to the source.

* :class:`DiagramSourceTests` -- each ``.svg`` there has its ``.drawio``, and each
  ``.drawio`` its ``.svg``. An empty or absent directory passes.
* :class:`DiagramEmbedTests` -- each export, a dark twin included, is embedded, and a
  page embeds one with an ``:alt:``.
* :class:`ReadmeImageTests` -- each README image has alt text, and each of its URLs is an
  absolute raw URL on ``develop`` naming a file in the tree. PyPI renders the README and
  resolves no relative path, and ``main``, the released line, gains a file only at a
  release. The source distribution ships the README but not :file:`docs/`, so there the
  file goes unchecked. A diagram is a ``<picture>`` whose dark ``<source>`` is its dark
  twin: GitHub follows it, and PyPI drops the ``<source>`` and shows the ``<img>``.
* :class:`ReadmeLinkTests` -- each README link to a file of this repository is relative,
  as PyPCAPKit's are, and names a file in the tree, which the source distribution again
  leaves unchecked. A ``blob`` or ``tree`` link to the repository fails on any branch: one
  naming ``develop`` would need remapping when ``develop`` merges into ``main``. PyPI
  resolves no relative link, which the owner accepts (#290). A link to another site passes,
  and so does a fragment, ``#name``, a place on the page rather than a path.
* :class:`DiagramThemeTests` -- each diagram takes the docs' Mermaid theme, so the two
  kinds look alike (#246): each ``.drawio`` cell and its ``.svg`` in the ``default``
  theme, and the export's dark twin ``<name>-dark.svg`` in the ``dark`` one, drawing the
  same shapes. Each export draws its source's cells, each box and link where the source
  places it up to one offset for the whole export, a page shows the twins switched by
  furo's ``only-light`` and ``only-dark``, and each model keeps a draw.io re-export light.

The checks read the tree's files, and import nothing of the package.

"""

from __future__ import annotations

import pathlib
import re
from collections import Counter
import tempfile
import unittest
import urllib.parse
import xml.etree.ElementTree as ET
from typing import TYPE_CHECKING

from tests import _workflows

if TYPE_CHECKING:
    from collections.abc import Iterator
    from typing import Optional

ROOT = _workflows.ROOT
README = ROOT / 'README.md'
SOURCE_DIR = ROOT / 'docs' / 'source'

#: The directory holding each diagram's source beside its export.
DIAGRAMS = SOURCE_DIR / '_static' / 'diagrams'

#: The suffix of a diagram's source, and that of the export a page embeds.
SOURCE, EXPORT = '.drawio', '.svg'
#: What the dark twin adds to its export's stem: ``<name>-dark.svg`` beside ``<name>.svg``.
TWIN = '-dark'

#: Where a README image is served from: this repository's ``develop``, raw.
RAW = 'https://raw.githubusercontent.com/JarryShaw/DictDumper/develop/'
#: A link to a file or a directory of this repository on GitHub, on any branch: its ``blob`` or ``tree`` page.
GITHUB = re.compile(r'https?://github\.com/JarryShaw/DictDumper/(?:blob|tree)/')

#: A Markdown image, capturing its alt text and its URL.
IMAGE = re.compile(r'!\[(?P<alt>[^\]]*)\]\((?P<url>[^)\s]+)\)')
#: An HTML ``<picture>``, an ``<img>`` or ``<source>`` tag, and a tag's quoted attribute.
PICTURE = re.compile(r'<picture>(?P<body>.*?)</picture>', re.S)
TAG = re.compile(r'<(?P<tag>img|source)\b(?P<attributes>[^>]*)>')
ATTRIBUTE = re.compile(r'(?P<name>[\w-]+)="(?P<value>[^"]*)"')
#: A Markdown link, capturing its URL ahead of any title, and an HTML ``<a>`` tag.
LINK = re.compile(r'\[[^\]]*\]\((?P<url>[^)\s]+)(?:\s[^)]*)?\)')
ANCHOR = re.compile(r'<a\b(?P<attributes>[^>]*)>')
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

#: What a node's Mermaid equivalent changes, by diagram and draw.io cell id: the class
#: tree's ``classDef abstract`` on the front page, and a stadium's round ends.
ABSTRACT = {'dashPattern': '6 3', 'fontStyle': '2'}
STADIUM = {'corner': 'stadium'}
OVERRIDES = {
    'hierarchy': dict.fromkeys(('dumper', 'xml'), ABSTRACT),
    'write-cycle': {'done': STADIUM},
}

#: The page behind the light export, opaque since the theme's dark ink is unreadable on a dark page.
BACKDROP = '#FFFFFF'
#: What keeps a model light when draw.io re-exports it: adaptive colours off, which would
#: invert the theme for a dark viewer, and the backdrop.
LIGHT = {'adaptiveColors': 'none', 'background': BACKDROP}

#: The SVG namespace, which ElementTree prefixes to each tag.
SVG = '{http://www.w3.org/2000/svg}'
#: The attributes that paint rather than place: all a dark twin changes.
PAINT = {'fill', 'stroke', 'style'}
#: The elements that draw a shape rather than text.
SHAPES = {'rect', 'path', 'polygon', 'polyline', 'line', 'circle', 'ellipse'}
#: How far an export's coordinate may sit from its source's, as an export rounds to 0.01.
EPS = 0.01
#: A ``translate()`` in an SVG ``transform``, the one transform an export's offset may use.
TRANSLATE = re.compile(r'translate\(\s*(?P<x>[-+.\deE]+)(?:[\s,]+(?P<y>[-+.\deE]+))?\s*\)')
#: A command of a path's ``d``, and a number in it.
COMMAND = re.compile(r'[A-Za-z]')
NUMBER = re.compile(r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?')
#: :data:`FONT`'s family as SVG spells it, lower-cased and unquoted.
STACK = 'trebuchet ms,verdana,arial,sans-serif'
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


def docs() -> 'None':
    """Skip the caller where :file:`docs/` is missing, as in the source distribution."""
    if not SOURCE_DIR.is_dir():
        raise unittest.SkipTest('docs/ is not shipped in the source distribution')


def _unpaired(directory: 'pathlib.Path') -> 'tuple[list[str], list[str]]':
    """The names in ``directory`` of each export without its source, and the reverse."""
    if not directory.is_dir():
        return [], []
    sources = {path.stem for path in directory.glob(f'*{SOURCE}') if path.is_file()}
    exports = {path.stem for path in directory.glob(f'*{EXPORT}')
               if path.is_file() and not path.stem.endswith(TWIN)}
    return sorted(exports - sources), sorted(sources - exports)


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


def _readme_images(text: 'str') -> 'list[tuple[str, str, list[tuple[str, str]]]]':
    """Each image in ``text``: its alt text, its URL, and the media and URL of each ``<source>``.

    An image is a Markdown one or an ``<img>``; a ``<source>`` counts only in the
    ``<picture>`` holding the ``<img>``.

    """
    pictures = [(match.start(), match.end(), match['body']) for match in PICTURE.finditer(text)]
    found: 'list[tuple[int, str, str, list[tuple[str, str]]]]' = [
        (match.start(), match['alt'].strip(), match['url'], []) for match in IMAGE.finditer(text)]
    for match in TAG.finditer(text):
        if match['tag'] != 'img':
            continue
        attributes = dict(ATTRIBUTE.findall(match['attributes']))
        body = next((body for start, end, body in pictures if start <= match.start() < end), '')
        sources = [dict(ATTRIBUTE.findall(tag['attributes'])) for tag in TAG.finditer(body) if tag['tag'] == 'source']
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
                faults.append(f'{link}: not an absolute raw URL on develop ({RAW})')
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
    """The URL of each link in ``text``, a Markdown one or an ``<a>``, in order.

    Each image is blanked first, as :data:`LINK` would read it as a link: a linked image
    then gives its link alone, and the image is left to :func:`_readme_faults`.

    """
    text = IMAGE.sub(lambda match: ' ' * len(match[0]), text)
    found = [(match.start(), match['url']) for match in LINK.finditer(text)]
    for match in ANCHOR.finditer(text):
        attributes = dict(ATTRIBUTE.findall(match['attributes']))
        if 'href' in attributes:
            found.append((match.start(), attributes['href']))
    return [url for _, url in sorted(found)]


def _readme_link_faults(text: 'str', root: 'pathlib.Path', *, tree: 'bool' = True) -> 'list[str]':
    """Each link in ``text`` to a :data:`GITHUB` page of this repository and, with ``tree``, each relative one
    naming no file under ``root``."""
    faults = []
    for url in _readme_links(text):
        parts = urllib.parse.urlsplit(url)
        relative = not (parts.scheme or parts.netloc or url.startswith('#'))
        if GITHUB.match(url):
            faults.append(f'{url}: names a branch, so link it relatively')
        elif relative and tree and not (root / urllib.parse.unquote(parts.path)).is_file():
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
    """Each cell of each ``.drawio`` styled off the theme, and each override naming no cell."""
    found = []
    for path in sorted(directory.glob(f'*{SOURCE}')):
        extra = dict(overrides.get(path.stem, {}))
        for cell in ET.parse(path).getroot().iter('mxCell'):
            look = _look(cell.get('style', ''))
            if cell.get('edge') == '1':
                want = {**EDGE, **FONT}
            elif cell.get('vertex') == '1':
                want = {**NODE, **FONT, **extra.pop(cell.get('id', ''), {})}
            else:
                continue
            found += [f'{path.name}: {cell.get("id")} has {key}={look[key]}, not {value}'
                      for key, value in want.items() if look[key] != value]
        found += [f'{path.name}: the override for {name} names no cell' for name in extra]
    return found


def _not_light(directory: 'pathlib.Path') -> 'list[str]':
    """Each ``.drawio`` whose model a draw.io re-export would not keep light, or with none to read."""
    found = []
    for path in sorted(directory.glob(f'*{SOURCE}')):
        models = list(ET.parse(path).getroot().iter('mxGraphModel'))
        if not models:
            found.append(f'{path.name}: holds no uncompressed model, so save it uncompressed')
        found += [f'{path.name}: its model has {key}={model.get(key)}, not {value}'
                  for model in models for key, value in LIGHT.items() if model.get(key) != value]
    return found


def _colour(value: 'str') -> 'str':
    """A paint as upper-case ``#RRGGBB``, as a draw.io export may lower-case or shorten it."""
    value = value.strip()
    if re.fullmatch(r'#[0-9A-Fa-f]{3}', value):
        value = '#' + ''.join(digit * 2 for digit in value[1:])
    return value.upper() if value.startswith('#') else value


def _paint(element: 'ET.Element') -> 'dict[str, str]':
    """The fill, stroke and font ``element`` sets itself, by attribute or in its ``style``."""
    keys = ('fill', 'stroke', 'font-family', 'font-size')
    own = {key: value for key, value in element.attrib.items() if key in keys}
    for declaration in element.get('style', '').split(';'):
        key, _, value = declaration.partition(':')
        if key.strip() in keys:
            own[key.strip()] = value.strip()
    return own


def _painted(element: 'ET.Element', inherited: 'Optional[dict[str, str]]' = None
             ) -> 'Iterator[tuple[ET.Element, dict[str, str], dict[str, str]]]':
    """Each element from ``element`` down, with what it sets and what it renders with."""
    own = _paint(element)
    here = {**(inherited or {'fill': '#000000'}), **own}
    yield element, own, here
    for child in element:
        yield from _painted(child, here)


def _backdrop(root: 'ET.Element') -> 'Optional[ET.Element]':
    """An export's backdrop: its first ``<rect>``, where that is filled :data:`BACKDROP`."""
    first = next(root.iter(f'{SVG}rect'), None)
    if first is not None and _colour(_paint(first).get('fill', '#000000')) == BACKDROP:
        return first
    return None


def _off_theme_exports(directory: 'pathlib.Path') -> 'list[str]':
    """Each export off its theme: a paint, a text's font, or the light export's backdrop.

    A ``<name>-dark.svg`` is in the dark theme and paints no backdrop, as Mermaid paints no
    page; any other export is in the light theme.

    """
    found = []
    for path in sorted(directory.glob(f'*{EXPORT}')):
        theme, side = ('dark', 1) if path.stem.endswith(TWIN) else ('light', 0)
        paints = {pair[side] for pair in PALETTE.values()} | {'none'}
        text = {'font-family': STACK, 'font-size': '16', 'fill': PALETTE['ink'][side]}
        root = ET.parse(path).getroot()
        backdrop = None if side else _backdrop(root)
        if not side and backdrop is None:
            found.append(f'{path.name}: paints no {BACKDROP} backdrop as its first <rect>')
        for element, own, here in _painted(root):
            tag = element.tag.rpartition('}')[2]
            found += [f'{path.name}: a <{tag}> has {key}={own[key]}, not a {theme} theme colour'
                      for key in ('fill', 'stroke') if key in own and _colour(own[key]) not in paints
                      and not (element is backdrop and key == 'fill')]
            if tag != 'text':
                continue
            family = here.get('font-family', '').split(',')
            font = {'font-family': ','.join(name.strip(' \'"').lower() for name in family),
                    'font-size': here.get('font-size', '').removesuffix('px'), 'fill': _colour(here['fill'])}
            label = ''.join(element.itertext()).strip()
            found += [f'{path.name}: "{label}" has {key}={font[key] or None}, not {value}'
                      for key, value in text.items() if font[key] != value]
    return found


def _pairs(light: 'ET.Element', dark: 'ET.Element',
           skip: 'Optional[ET.Element]') -> 'Optional[list[tuple[ET.Element, ET.Element]]]':
    """Each element of ``light`` but ``skip`` beside its place in ``dark``; :data:`None` where they draw apart."""

    def place(element: 'ET.Element') -> 'tuple':
        return (element.tag, {key: value for key, value in element.attrib.items() if key not in PAINT},
                (element.text or '').strip())

    found, index = [(light, dark)], 0
    while index < len(found):
        before, after = found[index]
        children = [child for child in before if child is not skip]
        if place(before) != place(after) or len(children) != len(after):
            return None
        found += zip(children, after)
        index += 1
    return found


def _role(element: 'ET.Element') -> 'str':
    """``text`` where ``element`` paints only text, else ``shape``."""
    tags = {node.tag.rpartition('}')[2] for node in element.iter()}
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
                want = DARKER[_role(before)].get(_colour(was[key])) if key in was else None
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
    """Each export of a ``.drawio`` not drawing its cells: a label lacking or added, or a box of no cell's size."""
    found = []
    for source in sorted(directory.glob(f'*{SOURCE}')):
        cells = list(ET.parse(source).getroot().iter('mxCell'))
        labels = Counter(line for cell in cells for line in (cell.get('value') or '').splitlines() if line.strip())
        boxes = [(cell.get('id'), _size(geometry)) for cell in cells if cell.get('vertex') == '1'
                 for geometry in cell.findall('mxGeometry')]
        for export in (source.with_suffix(EXPORT), source.with_name(f'{source.stem}{TWIN}{EXPORT}')):
            if not export.is_file():
                continue
            root = ET.parse(export).getroot()
            drawn = Counter(line for line in (''.join(text.itertext()).strip() for text in root.iter(f'{SVG}text'))
                            if line)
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

    :data:`None` where ``d`` holds a command other than an absolute ``M``, ``L``, ``Q`` or
    ``C``, the ones a draw.io export draws a link with.

    """
    points = []
    for command, body in zip(COMMAND.findall(d), COMMAND.split(d)[1:]):
        numbers = [float(number) for number in NUMBER.findall(body)]
        if command not in 'MLQC' or not numbers or len(numbers) % 2:
            return None
        points += [(x + shift[0], y + shift[1]) for x, y in zip(numbers[::2], numbers[1::2])]
    return _turns(points)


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


def _misplaced(directory: 'pathlib.Path') -> 'list[str]':
    """Each cell of a ``.drawio`` its export draws elsewhere, at one offset for the whole export.

    The n-th vertex is the export's n-th stroked ``<rect>``, and the n-th link its n-th
    unfilled ``<path>``. The offset, the export's border and any ``translate()``, is the
    one most vertices share; a vertex off it, and a link not through its source's end
    points and waypoints at it, are named.

    """
    found = []
    for source in sorted(directory.glob(f'*{SOURCE}')):
        cells = list(ET.parse(source).getroot().iter('mxCell'))
        boxes = {}  # type: dict[str, tuple[float, float, float, float]]
        for cell in cells:
            geometry = cell.find('mxGeometry')
            if cell.get('vertex') == '1' and geometry is not None:
                x, y, width, height = (float(geometry.get(key, '0')) for key in ('x', 'y', 'width', 'height'))
                boxes[cell.get('id', '')] = (x, y, width, height)
        links = []  # type: list[tuple[str, Optional[list[tuple[float, float]]]]]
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
                points = [(float(point.get('x', '0')), float(point.get('y', '0')))
                          for point in cell.iterfind('mxGeometry/Array/mxPoint')]
                start, end = ends[0], ends[1]
                last = points[-1] if points else start
                dx, dy = end[0] - last[0], end[1] - last[1]
                scale = _reach(keys) / (dx * dx + dy * dy) ** 0.5 if dx or dy else 0.0
                links.append((ident, [start, *points, (end[0] - dx * scale, end[1] - dy * scale)]))
        for export in (source.with_suffix(EXPORT), source.with_name(f'{source.stem}{TWIN}{EXPORT}')):
            if not export.is_file():
                continue
            drawn = _shifted(ET.parse(export).getroot())
            rects = [(element, shift) for element, shift in drawn if element.tag == f'{SVG}rect'
                     if _paint(element).get('stroke', 'none') != 'none']
            paths = [(element, shift) for element, shift in drawn if element.tag == f'{SVG}path'
                     if _paint(element).get('fill') == 'none']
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
            if len(paths) != len(links):
                found.append(f'{export.name}: draws {len(paths)} links for the {len(links)} edges '
                             f'of {source.name}')
                continue
            for (ident, route), (path, shift) in zip(links, paths):
                if route is None:
                    continue
                want = _turns([(x + offset[0], y + offset[1]) for x, y in route])
                got = None if shift is None else _route(path.get('d', ''), shift)
                if got is None:
                    found.append(f'{export.name}: draws {ident} of {source.name} with a path the check cannot read')
                elif len(got) != len(want) or any(max(abs(a[0] - b[0]), abs(a[1] - b[1])) > EPS
                                                  for a, b in zip(got, want)):
                    found.append(f'{export.name}: routes {ident} of {source.name} through '
                                 f'{" ".join(map(_point, got))}, not {" ".join(map(_point, want))}')
    return found


def _point(point: 'tuple[float, float]') -> 'str':
    """A point as ``(x, y)``, to the precision an export keeps."""
    return f'({round(point[0], 2):g}, {round(point[1], 2):g})'


def _unswitched(embeds: 'list[tuple[str, pathlib.Path, tuple[str, ...]]]', directory: 'pathlib.Path') -> 'list[str]':
    """Each page showing one twin of a diagram without the other, or either without its furo class."""
    shown = {}  # type: dict[str, dict[str, tuple[str, ...]]]
    for page, path, classes in embeds:
        if path.parent == directory and path.suffix == EXPORT:
            shown.setdefault(page, {})[path.stem] = classes
    found = []
    for page, stems in shown.items():
        for stem, classes in stems.items():
            other, want = (stem[:-len(TWIN)], 'only-dark') if stem.endswith(TWIN) else (f'{stem}{TWIN}', 'only-light')
            if other not in stems:
                found.append(f'{page}: shows {stem}{EXPORT} without {other}{EXPORT}')
            if want not in classes:
                found.append(f'{page}: shows {stem}{EXPORT} without the {want} class')
    return found


class DiagramSourceTests(unittest.TestCase):
    """Each diagram's ``.drawio`` and ``.svg`` sit side by side."""

    def setUp(self) -> 'None':
        docs()

    def test_the_static_directory_exists(self) -> 'None':
        """A moved ``_static`` would leave the pairing below passing vacuously."""
        self.assertTrue(DIAGRAMS.parent.is_dir(), f'{DIAGRAMS.parent} does not exist')

    def test_every_export_has_its_source(self) -> 'None':
        """An SVG without its ``.drawio`` cannot be edited and re-exported."""
        self.assertEqual(_unpaired(DIAGRAMS)[0], [],
                         f'commit the {SOURCE} source beside each of these {EXPORT} exports')

    def test_every_source_has_its_export(self) -> 'None':
        """A ``.drawio`` without its SVG is a diagram no page can embed."""
        self.assertEqual(_unpaired(DIAGRAMS)[1], [],
                         f'export each of these {SOURCE} sources to {EXPORT} beside it')

    def test_the_pairing_reports_each_side(self) -> 'None':
        """Absent and empty directories pass, and an unpaired file is named."""
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch) / 'diagrams'
            self.assertEqual(_unpaired(directory), ([], []))
            directory.mkdir()
            self.assertEqual(_unpaired(directory), ([], []))
            for name in ('paired.drawio', 'paired.svg', 'export.svg', 'source.drawio'):
                (directory / name).write_text('', encoding='utf-8')
            self.assertEqual(_unpaired(directory), (['export'], ['source']))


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

    def test_the_readme_has_an_image(self) -> 'None':
        """A README whose images the parser misses would pass the checks below vacuously."""
        self.assertTrue(_readme_images(README.read_text(encoding='utf-8')), 'README.md has no image')

    def test_every_readme_image_is_a_raw_url_on_develop(self) -> 'None':
        """``main`` lacks a file until it is released, and PyPI resolves no relative path."""
        text = README.read_text(encoding='utf-8')
        self.assertEqual(_readme_faults(text, ROOT, tree=SOURCE_DIR.is_dir()), [])

    def test_every_readme_diagram_carries_its_dark_twin(self) -> 'None':
        """Without it, GitHub's dark mode shows the light export on a white card."""
        self.assertEqual(_readme_untwinned(README.read_text(encoding='utf-8')), [])

    def test_the_check_reports_each_fault(self) -> 'None':
        """A missing alt, a ``main`` URL, a relative path and a missing file are each named."""
        with tempfile.TemporaryDirectory() as scratch:
            root = pathlib.Path(scratch)
            (root / 'docs').mkdir()
            (root / 'docs' / 'here.svg').write_text('', encoding='utf-8')
            main = RAW.replace('/develop/', '/main/')
            text = (f'![Here]({RAW}docs/here.svg) ![]({RAW}docs/here.svg) '
                    f'![Main]({main}docs/here.svg) ![Relative](docs/here.svg) ![Gone]({RAW}docs/gone.svg)')
            self.assertEqual(_readme_faults(text, root), [
                f'{RAW}docs/here.svg: no alt text',
                f'{main}docs/here.svg: not an absolute raw URL on develop ({RAW})',
                f'docs/here.svg: not an absolute raw URL on develop ({RAW})',
                f'{RAW}docs/gone.svg: names no file in the tree',
            ])

    def test_the_check_reads_a_picture(self) -> 'None':
        """A picture's ``<img>`` and ``<source>`` are each checked, and a diagram needs its dark twin there."""
        with tempfile.TemporaryDirectory() as scratch:
            root = pathlib.Path(scratch)
            (root / DIAGRAMS.relative_to(ROOT)).mkdir(parents=True)
            for name in ('a.svg', 'a-dark.svg'):
                (root / DIAGRAMS.relative_to(ROOT) / name).write_text('', encoding='utf-8')
            light = f'{RAW}{DIAGRAMS.relative_to(ROOT).as_posix()}/a.svg'
            dark, main = light.replace('a.svg', 'a-dark.svg'), light.replace('/develop/', '/main/')
            image = f'<img src="{light}" alt="A">'
            good = f'<picture>\n  <source media="{DARK}" srcset="{dark}">\n  {image}\n</picture>\n'
            self.assertEqual(_readme_images(good), [('A', light, [(DARK, dark)])])
            self.assertEqual(_readme_faults(good, root) + _readme_untwinned(good), [])
            text = (f'<picture>{image}</picture> <picture><source media="{DARK}" srcset="{main}">{image}</picture> '
                    f'<picture><source media="(prefers-color-scheme: light)" srcset="{dark}">{image}</picture> '
                    f'![A]({light}) <img src="{dark}" alt="">')
            self.assertEqual(_readme_faults(text, root), [
                f'{main}: not an absolute raw URL on develop ({RAW})',
                f'{dark}: no alt text',
            ])
            self.assertEqual(_readme_untwinned(text), [
                *[f'{light}: carries no <source media="{DARK}" srcset="{dark}">'] * 4,
                f'{dark}: is a dark twin, so it belongs in a <source>',
            ])

    def test_the_check_without_the_tree_skips_only_the_file(self) -> 'None':
        """As in the source distribution: the alt and URL faults stand, a missing file does not."""
        with tempfile.TemporaryDirectory() as scratch:
            main = RAW.replace('/develop/', '/main/')
            text = f'![Gone]({RAW}docs/gone.svg) ![]({main}docs/gone.svg)'
            self.assertEqual(_readme_faults(text, pathlib.Path(scratch), tree=False), [
                f'{main}docs/gone.svg: no alt text',
                f'{main}docs/gone.svg: not an absolute raw URL on develop ({RAW})',
            ])


class ReadmeLinkTests(unittest.TestCase):
    """Each README link to a file of this repository is relative and names a file in the tree (#290)."""

    def test_the_readme_has_a_link(self) -> 'None':
        """A README whose links the parser misses would pass the check below vacuously."""
        self.assertTrue(_readme_links(README.read_text(encoding='utf-8')), 'README.md has no link')

    def test_every_readme_link_to_a_repository_file_is_relative(self) -> 'None':
        """A link naming ``develop`` would need remapping when ``develop`` merges into ``main``."""
        text = README.read_text(encoding='utf-8')
        self.assertEqual(_readme_link_faults(text, ROOT, tree=SOURCE_DIR.is_dir()), [])

    def test_the_check_reports_each_fault(self) -> 'None':
        """A ``blob`` or ``tree`` link to this repository, on any branch, and a relative link naming no file are
        each named, in Markdown and in an ``<a>``; a fragment, another site, the releases page and an image pass,
        and without the tree only the branch links stand."""
        with tempfile.TemporaryDirectory() as scratch:
            root = pathlib.Path(scratch)
            (root / 'HERE.md').write_text('', encoding='utf-8')
            github = 'https://github.com/JarryShaw/DictDumper'
            text = (f'[Here](HERE.md#a) [Titled](HERE.md "Title") [Gone](GONE.md) '
                    f'[Develop]({github}/blob/develop/HERE.md) [Main]({github}/blob/main/HERE.md) '
                    f'[Directory]({github}/tree/develop/docs) [Releases]({github}/releases) [Page](#usage) '
                    f'[Site](https://example.com/a.md) ![Image](a.svg) [![Badge]({RAW}a.svg)](GONE.md) '
                    f'<a name="top"></a> <a href="docs/">Docs</a>')
            branches = [f'{github}/{page}: names a branch, so link it relatively'
                        for page in ('blob/develop/HERE.md', 'blob/main/HERE.md', 'tree/develop/docs')]
            self.assertEqual(_readme_link_faults(text, root), [
                'GONE.md: names no file in the tree', *branches, 'GONE.md: names no file in the tree',
                'docs/: names no file in the tree'])
            self.assertEqual(_readme_link_faults(text, root, tree=False), branches)


class DiagramThemeTests(unittest.TestCase):
    """Each draw.io diagram takes the docs' Mermaid theme, so the two kinds look alike (#246)."""

    def setUp(self) -> 'None':
        docs()

    def test_every_cell_is_in_the_theme(self) -> 'None':
        self.assertEqual(_off_theme(DIAGRAMS, OVERRIDES), [])

    def test_every_model_stays_light(self) -> 'None':
        """A draw.io re-export would otherwise invert the theme for a dark viewer, or drop the page."""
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
        """An export not redrawn after a box or a link moved shows each where it was."""
        self.assertEqual(_misplaced(DIAGRAMS), [])

    def test_every_page_shows_both_twins(self) -> 'None':
        """Each mode shows one twin, so a page embeds both, each under its furo class."""
        embeds = [(str(page.relative_to(ROOT)), path, classes) for page, path, _, classes in _page_embeds()]
        self.assertEqual(_unswitched(embeds, DIAGRAMS.resolve()), [])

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

    def test_a_model_not_kept_light_is_named(self) -> 'None':
        """Adaptive colours left on, a clear page and a compressed diagram each fail."""
        model = '<mxfile><diagram><mxGraphModel {}><root/></mxGraphModel></diagram></mxfile>'
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch)
            for name, attributes in (('light', 'adaptiveColors="none" background="#FFFFFF"'),
                                     ('adaptive', 'background="#FFFFFF"'),
                                     ('clear', 'adaptiveColors="none" background="none"')):
                (directory / f'{name}{SOURCE}').write_text(model.format(attributes), encoding='utf-8')
            (directory / f'packed{SOURCE}').write_text('<mxfile><diagram id="p">7ZRNb4Mw</diagram></mxfile>',
                                                       encoding='utf-8')
            self.assertEqual(_not_light(directory), [
                'adaptive.drawio: its model has adaptiveColors=None, not none',
                'clear.drawio: its model has background=none, not #FFFFFF',
                'packed.drawio: holds no uncompressed model, so save it uncompressed',
            ])

    def test_an_off_theme_export_is_named(self) -> 'None':
        """An inherited font and a shortened colour pass; a lost backdrop, an old paint and an old
        font fail, and a twin is held to the dark theme.

        """
        svg = '<svg xmlns="http://www.w3.org/2000/svg">{}</svg>'
        font = 'font-family="\'Trebuchet MS\', Verdana, Arial, sans-serif" font-size="16"'
        good = ('<rect fill="#FFFFFF"/><rect fill="#ececff" stroke="#9370DB"/>'
                '<g fill="#333" font-size="16px" style="font-family: Trebuchet MS,Verdana,Arial,sans-serif">'
                f'<text>inherited</text></g><text {font} fill="#333333">own</text>')
        bad = ('<rect fill="#ECECFF"/><rect fill="#FFFFFF" stroke="#333333"/>'
               '<text font-family="Helvetica" font-size="15" fill="#222222">old</text>'
               '<path style="stroke: #9370db; fill: none"/><polygon fill="#000"/><text>bare</text>')
        night = f'<rect fill="#1f2020" stroke="#ccc"/><path stroke="#D3D3D3"/><text {font} fill="#CCCCCC">dark</text>'
        lit = f'<rect fill="#ECECFF" stroke="#9370DB"/><text {font} fill="#333333">lit</text>'
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch)
            for name, body in (('good', good), ('bad', bad), ('empty', ''), ('good-dark', night), ('old-dark', lit)):
                (directory / f'{name}{EXPORT}').write_text(svg.format(body), encoding='utf-8')
            self.assertEqual(_off_theme_exports(directory), [
                'bad.svg: paints no #FFFFFF backdrop as its first <rect>',
                'bad.svg: a <rect> has fill=#FFFFFF, not a light theme colour',
                'bad.svg: a <text> has fill=#222222, not a light theme colour',
                'bad.svg: "old" has font-family=helvetica, not trebuchet ms,verdana,arial,sans-serif',
                'bad.svg: "old" has font-size=15, not 16',
                'bad.svg: "old" has fill=#222222, not #333333',
                'bad.svg: a <polygon> has fill=#000, not a light theme colour',
                'bad.svg: "bare" has font-family=None, not trebuchet ms,verdana,arial,sans-serif',
                'bad.svg: "bare" has font-size=None, not 16',
                'bad.svg: "bare" has fill=#000000, not #333333',
                'empty.svg: paints no #FFFFFF backdrop as its first <rect>',
                'old-dark.svg: a <rect> has fill=#ECECFF, not a dark theme colour',
                'old-dark.svg: a <rect> has stroke=#9370DB, not a dark theme colour',
                'old-dark.svg: a <text> has fill=#333333, not a dark theme colour',
                'old-dark.svg: "lit" has fill=#333333, not #CCCCCC',
            ])

    def test_the_twinning_reports_each_side(self) -> 'None':
        """An absent directory passes, an export or a twin alone is named, and no twin needs a source."""
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch) / 'diagrams'
            self.assertEqual(_untwinned(directory), ([], []))
            directory.mkdir()
            for name in ('paired.svg', 'paired-dark.svg', 'light.svg', 'dark-dark.svg', 'source.drawio'):
                (directory / name).write_text('', encoding='utf-8')
            self.assertEqual(_untwinned(directory), (['light'], ['dark']))
            self.assertEqual(_unpaired(directory), (['light', 'paired'], ['source']))

    def test_a_twin_drawn_differently_is_named(self) -> 'None':
        """A repainted twin passes; another shape, the backdrop, a colour off its role and a lost paint fail."""
        svg = '<svg xmlns="http://www.w3.org/2000/svg">{}</svg>'
        light = ('<rect width="9" height="9" fill="#FFFFFF"/><rect x="1" fill="#ECECFF" stroke="#9370DB"/>'
                 '<path d="M 0 0" stroke="#333333"/><text fill="#333333">a</text>')
        node = '<rect x="1" fill="#1F2020" stroke="#CCCCCC"/>'
        rest = '<path d="M 0 0" stroke="#D3D3D3"/><text fill="#CCCCCC">a</text>'
        twins = {
            'good': '<rect x="1" fill="#1f2020" stroke="#ccc"/>' + rest,
            'moved': '<rect x="2" fill="#1F2020" stroke="#CCCCCC"/>' + rest,
            'lit': '<rect width="9" height="9" fill="#1F2020"/>' + node + rest,
            'ink': node + rest.replace('#D3D3D3', '#CCCCCC'),
            'bare': '<rect x="1" fill="#1F2020"/>' + rest,
        }
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch)
            for name, twin in twins.items():
                (directory / f'{name}{EXPORT}').write_text(svg.format(light), encoding='utf-8')
                (directory / f'{name}{TWIN}{EXPORT}').write_text(svg.format(twin), encoding='utf-8')
            (directory / f'alone{TWIN}{EXPORT}').write_text(svg.format(rest), encoding='utf-8')
            self.assertEqual(_twin_faults(directory), [
                'bare-dark.svg: a <rect> paints stroke #9370DB as None, not #CCCCCC',
                'ink-dark.svg: a <path> paints stroke #333333 as #CCCCCC, not #D3D3D3',
                'lit-dark.svg: draws other shapes than lit.svg',
                'moved-dark.svg: draws other shapes than moved.svg',
            ])

    def test_an_export_off_its_source_is_named(self) -> 'None':
        """A lost label, an added one and a box of no cell's size each fail, in either twin."""
        source = ('<mxfile><diagram><mxGraphModel><root>'
                  '<mxCell id="box" value="one&#xa;two" vertex="1"><mxGeometry width="100" height="66"/></mxCell>'
                  '<mxCell id="link" value="label" edge="1"><mxGeometry relative="1"/></mxCell>'
                  '</root></mxGraphModel></diagram></mxfile>')
        svg = '<svg xmlns="http://www.w3.org/2000/svg">{}</svg>'
        drawn = '<rect width="9" height="9"/><rect width="100" height="66"/><text>one</text><text>two</text>'
        stale = '<rect width="100" height="46"/><text>one two</text>'
        with tempfile.TemporaryDirectory() as scratch:
            directory = pathlib.Path(scratch)
            (directory / f'page{SOURCE}').write_text(source, encoding='utf-8')
            (directory / f'page{EXPORT}').write_text(svg.format(f'{drawn}<text>label</text>'), encoding='utf-8')
            twin = directory / f'page{TWIN}{EXPORT}'
            twin.write_text(svg.format(f'{stale}<text>label</text>'), encoding='utf-8')
            self.assertEqual(_undrawn(directory), [
                'page-dark.svg: lacks the label "one" of page.drawio',
                'page-dark.svg: lacks the label "two" of page.drawio',
                'page-dark.svg: draws the label "one two", in no cell of page.drawio',
                'page-dark.svg: draws no box the size of box in page.drawio',
            ])

    def test_a_misplaced_cell_is_named(self) -> 'None':
        """A box or a link off its source, at the export's one offset, is named in either twin."""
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
        links = ('<path d="M 59.5 59.5 L 59.5 110.38" fill="none"/><path d="M 59.5 110.38 L 55.5 102.38 Z"/>'
                 '<path d="M 109.5 39.5 L 249.5 39.5 Q 259.5 39.5 259.5 49.5 L 259.5 119.5" fill="none"/>')
        svg = ('<svg xmlns="http://www.w3.org/2000/svg"><rect width="400" height="200" fill="#FFFFFF"/>'
               '<g transform="translate(0.5,0.5)">{}</g></svg>')
        last = box.format(209.5, 119.5)
        good = svg.format(box.format(9.5, 19.5) + box.format(9.5, 119.5) + last + links)
        odd = good.replace(last, f'<g transform="rotate(90)">{last}</g>').replace('M 59.5 59.5 L', 'm 59.5 59.5 l')
        cases = {
            'good': (source(), good, good),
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
                    (directory / f'{name}{TWIN}{EXPORT}').write_text(dark, encoding='utf-8')
            self.assertEqual(_misplaced(directory), [
                'bent.svg: routes ac of bent.drawio through (110, 40) (260, 40) (260, 120), '
                'not (110, 40) (270, 40) (260, 120)',
                "dark-dark.svg: places c of dark.drawio at (250, 120), not (210, 120) at the others' offset",
                'loose.drawio: ab fixes no exit point, with exitX and exitY',
                "moved.svg: places a of moved.drawio at (10, 20), not (50, 20) at the others' offset",
                'moved.svg: routes ab of moved.drawio through (60, 60) (60, 110.88), not (100, 60) (65.06, 112.41)',
                'moved.svg: routes ac of moved.drawio through (110, 40) (260, 40) (260, 120), '
                'not (150, 40) (260, 40) (260, 120)',
                'odd.svg: draws c of odd.drawio under a transform other than translate()',
                'odd.svg: draws ab of odd.drawio with a path the check cannot read',
                'short.svg: draws 2 boxes for the 3 vertices of short.drawio',
            ])

    def test_an_unswitched_embed_is_named(self) -> 'None':
        """A lone export and a twin without its class are named; an image elsewhere is left alone."""
        directory = pathlib.Path('/diagrams')
        embeds = [
            ('both.rst', directory / 'a.svg', ('only-light',)),
            ('both.rst', directory / 'a-dark.svg', ('only-dark',)),
            ('lone.rst', directory / 'a.svg', ('only-light',)),
            ('bare.rst', directory / 'a.svg', ()),
            ('bare.rst', directory / 'a-dark.svg', ('only-light',)),
            ('other.rst', pathlib.Path('/elsewhere/a.svg'), ()),
        ]
        self.assertEqual(_unswitched(embeds, directory), [
            'lone.rst: shows a.svg without a-dark.svg',
            'bare.rst: shows a.svg without the only-light class',
            'bare.rst: shows a-dark.svg without the only-dark class',
        ])


if __name__ == '__main__':
    unittest.main()
