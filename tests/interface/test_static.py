"""Checks of the page's own files (interface/static).

The page is plain HTML, CSS and JavaScript without a build step, served
under a content security policy that admits its own files only. These
checks keep it so: no inline script, style or handler; no address of
another site; nothing parsed as markup from a string; and every element
and icon the script names is in the page.
"""

import os
import re
import unittest
from html.parser import HTMLParser

from ehr_evidence_app.interface import app as interface

STATIC = interface.STATIC_DIR


def read(name):
    """Return one of the page's files."""
    with open(os.path.join(STATIC, name), "r", encoding="utf-8") as handle:
        return handle.read()


class InlineFinder(HTMLParser):
    """Finds what markup carries inline: each script that holds text, each
    style element, and each style or event-handler attribute. Tag and
    attribute names are read in any case, as a browser reads them."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.found = []
        self.script = None

    def handle_starttag(self, tag, attrs):
        """Note a style element and any style or handler attribute."""
        if tag == "script":
            self.script = []
        elif tag == "style":
            self.found.append("style element")
        self.found.extend("%s %s" % (tag, name) for name, _ in attrs
                          if name == "style" or name.startswith("on"))

    def handle_data(self, data):
        """Keep the text inside a script."""
        if self.script is not None:
            self.script.append(data)

    def handle_endtag(self, tag):
        """Note a script that holds text."""
        if tag == "script" and self.script is not None:
            if "".join(self.script).strip():
                self.found.append("script")
            self.script = None


def inline_parts(markup):
    """Return what markup carries inline, in the order it appears."""
    finder = InlineFinder()
    finder.feed(markup)
    finder.close()
    return finder.found


class StaticTests(unittest.TestCase):
    """The page, its script, its style sheet and its icon."""

    def test_files(self):
        """The page and exactly its named files are served."""
        self.assertEqual(sorted(os.listdir(STATIC)),
                         sorted(interface.ASSETS + (interface.PAGE,)))
        page = read(interface.PAGE)
        for name in interface.ASSETS:
            self.assertIn("/static/%s?v={{version}}" % name, page)

    def test_nothing_inline(self):
        """The page has no inline script, style or event handler, so that
        the policy need admit none; a script added at its end is found,
        so the whole page is read."""
        page = read(interface.PAGE)
        self.assertEqual(inline_parts(page), [])
        self.assertEqual(inline_parts(page.replace(
            "</body>", "<script>start()</script></body>")), ["script"])

    def test_inline_parts_in_any_form(self):
        """Inline parts are found in any case and spacing; a script loaded
        from a file, and text or a name that only looks like a handler,
        are not inline."""
        cases = (
            ('<script type="module" src="/static/app.js"></script>', []),
            ("<script>\n</script>", []),
            ("<script>start()</script>", ["script"]),
            ("<SCRIPT>start()</SCRIPT >", ["script"]),
            ('<script type="module">\n  start()\n</script>', ["script"]),
            ("<style>p {}</style>", ["style element"]),
            ("<Style>p {}</Style>", ["style element"]),
            ('<p style="color: red">Text</p>', ["p style"]),
            ('<p STYLE="color: red">Text</p>', ["p style"]),
            ('<button onclick="start()">Go</button>', ["button onclick"]),
            ('<body ONLOAD="start()">', ["body onload"]),
            ("<img src=x onerror=start()>", ["img onerror"]),
            ("<p>Click on = here</p>", []),
            ('<a href="#" data-on="x">Link</a>', []),
        )
        for markup, expected in cases:
            with self.subTest(markup=markup):
                self.assertEqual(inline_parts(markup), expected)

    def test_no_other_site(self):
        """No file names an address of another site; the SVG namespace
        is a name, not an address fetched."""
        for name in interface.ASSETS + (interface.PAGE,):
            text = read(name).replace("http://www.w3.org/2000/svg", "")
            self.assertNotRegex(text, r"https?://", name)
            self.assertNotRegex(text, r"@import|url\(", name)

    def test_script_builds_text_only(self):
        """The script never parses a string as markup or code."""
        script = read("app.js")
        for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML",
                     "document.write", "eval(", "new Function",
                     "setAttribute(\"style\"", "srcdoc"):
            self.assertNotIn(sink, script, sink)

    def test_named_elements_and_icons_exist(self):
        """Every element the script looks up, and every icon the page and
        the script use, is in the page."""
        page, script = read(interface.PAGE), read("app.js")
        ids = set(re.findall(r'\bid="([^"]+)"', page))
        wanted = set(re.findall(r'byId\("([^"]+)"\)', script))
        self.assertTrue(wanted)
        self.assertLessEqual(wanted, ids)
        symbols = {name[2:] for name in ids if name.startswith("i-")}
        used = set(re.findall(r'href="#i-([a-z-]+)"', page)) | set(
            re.findall(r'icon\("([a-z-]+)"', script))
        self.assertTrue(used)
        self.assertLessEqual(used, symbols)


if __name__ == "__main__":
    unittest.main()
