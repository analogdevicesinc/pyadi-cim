"""Sphinx configuration for the pyadi-cim documentation (ADI cosmic theme)."""

import datetime

import adicim

repository = "pyadi-cim"
project = "pyadi-cim"
year_now = datetime.datetime.now().year
copyright = f"{year_now}, Analog Devices, Inc"
author = "Analog Devices, Inc."
release = adicim.__version__
version = release

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.githubpages",
    "myst_parser",
    "sphinxcontrib.mermaid",
    "adi_doctools",
]
needs_extensions = {"adi_doctools": "0.4.21"}

templates_path = ["_templates"]
exclude_patterns: list[str] = []

autodoc_member_order = "bysource"
autodoc_typehints = "signature"
autodoc_default_options = {"members": True, "show-inheritance": False}

rst_prolog = f"""
.. |cim_version| replace:: {adicim.CIM_VERSION}
.. |cim_commit| replace:: ``{adicim.CIM_COMMIT}``
"""

html_theme = "cosmic"
html_static_path = ["_static"]
html_css_files = ["css/diagrams.css"]
