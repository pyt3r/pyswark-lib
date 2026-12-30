# Configuration file for the Sphinx documentation builder.
#
# This file only contains a selection of the most common options. For a full
# list see the documentation:
# https://www.sphinx-doc.org/en/master/usage/configuration.html

# -- Path setup --------------------------------------------------------------

# If extensions (or modules to document with autodoc) are in another directory,
# add these directories to sys.path here. If the directory is relative to the
# documentation root, use os.path.abspath to make it absolute, like shown here.
#

import os
import sys
import tomllib

here = os.path.abspath(os.path.dirname(__file__))
package_root = os.path.abspath(os.path.join(here, "..", "..", "pyswark-package"))
sys.path.insert(0, os.path.join(package_root, "src"))
with open(os.path.join(package_root, "pyproject.toml"), "rb") as project_file:
    project_meta = tomllib.load(project_file)["project"]


# -- Master document --------------------------------------------------------------
master_doc = 'index'


# -- Project information -----------------------------------------------------
author = project_meta["authors"][0]["name"]
project = project_meta["name"]
copyright = f'2024, {author}'
release = str(project_meta["version"])


# -- General configuration ---------------------------------------------------

# Add any Sphinx extension module names here, as strings. They can be
# extensions coming with Sphinx (named 'sphinx.ext.*') or your custom
# ones.
extensions = [
    'sphinx.ext.autodoc',
    'sphinx_rtd_theme',
    'sphinx_gallery.gen_gallery',
    'sphinx.ext.napoleon',
    #'sphinx.ext.intersphinx',
    'rst2pdf.pdfbuilder',
]

# Add any paths that contain templates here, relative to this directory.
templates_path = ['_templates']

# List of patterns, relative to source directory, that match files and
# directories to ignore when looking for source files.
# This pattern also affects html_static_path and html_extra_path.
exclude_patterns = []


# -- Options for HTML output -------------------------------------------------

# The theme to use for HTML and HTML Help pages.  See the documentation for
# a list of builtin themes.
#

html_theme = 'sphinx_rtd_theme'

# Add any paths that contain custom static files (such as style sheets) here,
# relative to this directory. They are copied after the builtin static files,
# so a file named "default.css" will overwrite the builtin "default.css".
html_static_path = ['_static']


# sphinx-gallery configuration
sphinx_gallery_conf = {
    # path to your example scripts
    'examples_dirs': [ os.path.join('..', '..', 'examples') ],
    # path to where to save gallery generated output
    'gallery_dirs': ['examples'],
    # specify that examples should be ordered according to filename
    #'within_subsection_order': FileNameSortKey,
    # directory where function granular galleries are stored
    #'backreferences_dir': 'gen_modules/backreferences',
    # Modules for which function level galleries are created.
    'doc_module': (project),
    # include all files in the examples_dirs, except __init__.py and the
    # multi-file Folio project, which the Folio guide links to
    'filename_pattern': '/',
    'ignore_pattern': r'__init__\.py|[\\/]folio[\\/]',
}


# -- Options for PDF output -------------------------------------------------s
pdf_documents = [('index', project, project+release, author)]
