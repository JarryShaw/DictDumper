# Configuration file for the Sphinx documentation builder.
#
# This file only contains a selection of the most common options. For a full
# list see the documentation:
# https://www.sphinx-doc.org/en/master/usage/configuration.html

import datetime
import os

import dictdumper

# -- Path setup --------------------------------------------------------------

# If extensions (or modules to document with autodoc) are in another directory,
# add these directories to sys.path here. If the directory is relative to the
# documentation root, use os.path.abspath to make it absolute, like shown here.
#
# import os
# import sys
# sys.path.insert(0, os.path.abspath('.'))


# -- Project information -----------------------------------------------------

project = 'DictDumper'
copyright = f'2018-{datetime.date.today().year}, Jarry Shaw'  # pylint: disable=redefined-builtin
author = 'Jarry Shaw'

# The full version, including alpha/beta/rc tags
release = dictdumper.__version__


# -- General configuration ---------------------------------------------------

# Add any Sphinx extension module names here, as strings. They can be
# extensions coming with Sphinx (named 'sphinx.ext.*') or your custom
# ones.
extensions = [
    'sphinx.ext.viewcode',
    'sphinx.ext.intersphinx',
    'sphinx.ext.autodoc',
    'sphinx.ext.extlinks',
    'sphinx.ext.napoleon',
    'sphinx.ext.todo',

    'sphinx_autodoc_typehints',

    'sphinxext.opengraph',

    'sphinx_copybutton',

    'sphinxcontrib.mermaid',
]

# Roles for tracker references, since a bare ``#NNN`` renders as plain text. Both
# captions are ``#%s``, so converting a bare citation keeps its rendered text, and
# ``:discussion:`` links a number that is a GitHub Discussion rather than an issue.
extlinks = {
    'issue': ('https://github.com/JarryShaw/DictDumper/issues/%s', '#%s'),
    'pr': ('https://github.com/JarryShaw/DictDumper/pull/%s', '#%s'),
    'discussion': ('https://github.com/JarryShaw/DictDumper/discussions/%s', '#%s'),
}

intersphinx_mapping = {
    'python': ('https://docs.python.org/3', None),
}

# Bounds the connect and each read of every inventory fetch, in seconds. Sphinx's
# default is none, so a host that accepts and never answers stalls the build; 30 is
# Sphinx's own ``linkcheck_timeout`` default.
intersphinx_timeout = 30

autodoc_default_options = {
    'member-order': 'bysource',
    'exclude-members': '__weakref__, _abc_impl',
    'ignore-module-all': True,
    'show-inheritance': True,
}
autodoc_typehints = 'signature'
# NOTE: a default renders as its source text, since its ``repr()`` can name the
# build host's value or an object's address.
autodoc_preserve_defaults = True
autoclass_content = 'class'

# Napoleon settings
napoleon_google_docstring = True
napoleon_numpy_docstring = True
napoleon_include_init_with_doc = True
napoleon_include_private_with_doc = True
napoleon_include_special_with_doc = True
napoleon_use_admonition_for_examples = True
napoleon_use_admonition_for_notes = True
napoleon_use_admonition_for_references = True
napoleon_use_ivar = True
napoleon_use_param = True
napoleon_use_rtype = True
napoleon_use_keyword = True
napoleon_custom_sections = None
napoleon_preprocess_types = True
napoleon_attr_annotations = True

todo_include_todos = True

typehints_fully_qualified = False
always_document_param_types = False
typehints_document_rtype = True
# NOTE: a ``:rtype: None`` repeats the signature, and one inserted before a
# docstring's trailing directive splits that directive from its content.
typehints_document_rtype_none = False

# NOTE: ``True`` adds every documented object to furo's page-local table of contents;
# measured, a dumper page's goes from its 3 headings to 12-27 entries.
toc_object_entries = False

# Add any paths that contain templates here, relative to this directory.
templates_path = ['_templates']

# List of patterns, relative to source directory, that match files and
# directories to ignore when looking for source files.
# This pattern also affects html_static_path and html_extra_path.
exclude_patterns = []  # type: list[str]


# -- Options for HTML output -------------------------------------------------

# The theme to use for HTML and HTML Help pages.  See the documentation for
# a list of builtin themes.
#
html_theme = 'furo'

# Add any paths that contain custom static files (such as style sheets) here,
# relative to this directory. They are copied after the builtin static files,
# so a file named "default.css" will overwrite the builtin "default.css".
html_static_path = ['_static']

#: Whether Read the Docs is building this, which sets ``READTHEDOCS`` and gives the
#: version's URL in ``READTHEDOCS_CANONICAL_URL``.
READTHEDOCS = bool(os.environ.get('READTHEDOCS'))

# Theme options are theme-specific and customize the look and feel of a theme
# further.  For a list of options available for each theme, see the
# documentation.
html_theme_options = {
    'sidebar_hide_name': False,
    'navigation_with_keys': True,
    'top_of_page_button': 'edit',

    'source_repository': 'https://github.com/JarryShaw/DictDumper/',
    'source_branch': 'main',
    'source_directory': 'docs/source/',

    'light_css_variables': {
        'font-stack': 'Georgia, serif',
        'font-stack--monospace': "'Consolas', 'Menlo', 'DejaVu Sans Mono', 'Bitstream Vera Sans Mono', monospace",
    },
    'dark_css_variables': {
        'font-stack': 'Georgia, serif',
        'font-stack--monospace': "'Consolas', 'Menlo', 'DejaVu Sans Mono', 'Bitstream Vera Sans Mono', monospace",
    },
}
html_title = 'DictDumper'

# Where this build is served, which each page's canonical link and Open Graph URL
# name: the version's own URL on Read the Docs, and otherwise the GitHub Pages
# site root, which serves ``main``'s build.
if READTHEDOCS:
    ogp_site_url = os.environ['READTHEDOCS_CANONICAL_URL']
else:
    ogp_site_url = 'https://jarryshaw.github.io/DictDumper/'
html_baseurl = ogp_site_url

# Mermaid diagrams render at their natural size and shrink only to fit the page
# width. The ``sphinxcontrib-mermaid`` defaults -- ``mermaid_height = '500px'`` with
# the SVG stretched to the full page width -- fit every diagram into the same fixed
# box, so a tall diagram shrinks until its text cannot be read. ``useMaxWidth`` has
# to be off as well, or Mermaid writes ``width="100%"`` on the SVG in place of its
# own size and ``fit-content`` has nothing to size the box from. Each diagram type
# reads its own copy, so a new type needs its own entry. ``startOnLoad`` repeats the
# plugin's default, which this setting replaces wholesale. ``_static/mermaid.css``
# centres a diagram narrower than the page, as the full-width box did.
#
# ``securityLevel`` repeats Mermaid's default. Its schema says ``'strict'`` disables
# ``click``, but only a callback needs ``'loose'``: an ``href`` link still renders as
# an SVG ``<a>``, which is how the front page's classes link to their entries.
mermaid_width = 'fit-content'
mermaid_height = 'auto'
mermaid_init_config = {
    'startOnLoad': False,
    'securityLevel': 'strict',
    'flowchart': {'useMaxWidth': False},
    'state': {'useMaxWidth': False},
    'sequence': {'useMaxWidth': False},
}
html_css_files = ['mermaid.css']
