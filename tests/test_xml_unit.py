# -*- coding: utf-8 -*-
"""The ``XML`` base dumper, through ``PLIST`` and a subclass defined here.

``XML`` is abstract, so only its subclasses are constructed (#135).

"""

import os
import unittest
import xml.dom.minidom
import xml.etree.ElementTree
from xml.sax.saxutils import quoteattr

import dictdumper
from tests._support import make_tempdir, read_text

#: What a new ``XML`` dumper writes before any call.
XML_EMPTY = '<?xml version="1.0" encoding="UTF-8"?>\n<content>\n</content>\n'


class Elements(dictdumper.XML):
    """Writes each block as one element, its items as attributes."""

    def _append_value(self, value: dict, file, name: str) -> None:
        file.seek(self._sptr, os.SEEK_SET)
        attrs = ''.join(f' {key}={quoteattr(str(item))}' for key, item in value.items())
        file.write(f'<{name}{attrs}/>\n')


class TestXMLIsAbstract(unittest.TestCase):
    """``XML`` cannot be constructed until ``_append_value`` is defined (#135)."""

    def setUp(self) -> None:
        self.path = os.path.join(make_tempdir(self), 'out.xml')

    def test_abstract_methods(self) -> None:
        self.assertEqual(dictdumper.XML.__abstractmethods__, frozenset({'_append_value'}))

    def test_xml_raises_and_writes_nothing(self) -> None:
        with self.assertRaisesRegex(TypeError, "abstract class XML"):
            dictdumper.XML(self.path)  # type: ignore[abstract]
        self.assertFalse(os.path.exists(self.path))

    def test_subclass_without_append_value_raises(self) -> None:
        bare = type('Bare', (dictdumper.XML,), {})
        with self.assertRaisesRegex(TypeError, '_append_value'):
            bare(self.path)
        self.assertFalse(os.path.exists(self.path))


class TestXMLSubclass(unittest.TestCase):
    """What ``XML`` gives a subclass that only writes its blocks."""

    def setUp(self) -> None:
        self.path = os.path.join(make_tempdir(self), 'out.xml')

    def test_kind_and_filename(self) -> None:
        dumper = Elements(self.path)
        self.assertEqual(dumper.kind, 'xml')
        self.assertEqual(dumper.filename, self.path)

    def test_new_file_is_an_empty_content_element(self) -> None:
        Elements(self.path)
        self.assertEqual(read_text(self.path), XML_EMPTY)

    def test_blocks_go_inside_the_content_element(self) -> None:
        dumper = Elements(self.path)
        expected = []
        for name, value in (('first', {'a': '1'}), ('second', {}), ('third', {'b': 'x<y&z'})):
            self.assertIs(dumper(value, name=name), dumper)
            expected.append((name, value))
            with self.subTest(name=name):
                root = xml.etree.ElementTree.parse(self.path).getroot()
                self.assertEqual(root.tag, 'content')
                self.assertEqual([(child.tag, child.attrib) for child in root], expected)


class TestPLISTAsXML(unittest.TestCase):
    """``PLIST`` is an ``XML`` dumper whose file stays well-formed XML."""

    def setUp(self) -> None:
        self.path = os.path.join(make_tempdir(self), 'out.plist')

    def assertPlistDocument(self, keys: list) -> None:
        """Parse the file as XML: one ``plist`` root holding a ``dict`` with ``keys``."""
        self.assertTrue(read_text(self.path).startswith('<?xml version="1.0" encoding="UTF-8"?>\n'))
        document = xml.dom.minidom.parse(self.path)
        self.addCleanup(document.unlink)
        self.assertEqual(document.doctype.name, 'plist')
        self.assertEqual(document.doctype.publicId, '-//Apple//DTD PLIST 1.0//EN')

        root = document.documentElement
        self.assertEqual(root.tagName, 'plist')
        self.assertEqual(root.getAttribute('version'), '1.0')
        elements = [node for node in root.childNodes if node.nodeType == node.ELEMENT_NODE]
        self.assertEqual([node.tagName for node in elements], ['dict'])

        found = [node.firstChild.data for node in elements[0].childNodes
                 if node.nodeType == node.ELEMENT_NODE and node.tagName == 'key']
        self.assertEqual(found, keys)

    def test_plist_is_an_xml_dumper(self) -> None:
        self.assertTrue(issubclass(dictdumper.PLIST, dictdumper.XML))
        self.assertIsInstance(dictdumper.PLIST(self.path), dictdumper.XML)

    def test_every_call_keeps_the_file_well_formed(self) -> None:
        dumper = dictdumper.PLIST(self.path)
        self.assertPlistDocument([])

        keys = []
        for name in ('first', 'a<b&c>d', 'third'):
            dumper({'k': name, 'nested': {'list': [1, 'two']}}, name=name)
            keys.append(name)
            with self.subTest(name=name):
                self.assertPlistDocument(keys)

    def test_none_and_forbidden_characters_keep_the_file_well_formed(self) -> None:
        """``None`` and control characters XML 1.0 forbids are encoded, not written raw (#138)."""
        dumper = dictdumper.PLIST(self.path)
        dumper({'none': None, 'list': [None, 'a\x00b'], 'vt': '\x0b', 'esc': '\x1b[0m'}, name='block')
        self.assertPlistDocument(['block'])
        self.assertNotRegex(read_text(self.path), '[\x00-\x08\x0b\x0c\x0e-\x1f]')
        block = xml.etree.ElementTree.parse(self.path).getroot().find('dict/dict')
        self.assertEqual([key.text for key in block.findall('key')], ['none', 'list', 'vt', 'esc'])


if __name__ == '__main__':
    unittest.main()
