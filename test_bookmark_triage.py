import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout

import bookmark_triage as m

SAMPLE = """<!DOCTYPE NETSCAPE-Bookmark-file-1>
<TITLE>Bookmarks</TITLE>
<H1>Bookmarks</H1>
<DL><p>
    <DT><H3>News</H3>
    <DL><p>
        <DT><A HREF="https://example.com/article?utm_source=newsletter&id=7">Article</A>
        <DT><A HREF="https://example.com/article?id=7">Article again</A>
        <DT><A HREF="https://other.site/page">Other</A>
    </DL><p>
    <DT><H3>Docs</H3>
    <DL><p>
        <DT><A HREF="https://example.com/article?id=7#top">Third copy</A>
    </DL><p>
</DL><p>
"""


class TestParse(unittest.TestCase):
    def test_parses_bookmarks_with_folders(self):
        bms = m.parse_bookmarks(SAMPLE)
        self.assertEqual(len(bms), 4)
        self.assertEqual(bms[0].folder, "News")
        self.assertEqual(bms[0].title, "Article")
        self.assertEqual(bms[3].folder, "Docs")

    def test_empty_file(self):
        self.assertEqual(m.parse_bookmarks(""), [])


class TestNormalize(unittest.TestCase):
    def test_strips_tracking_params(self):
        self.assertEqual(
            m.normalize_url("https://a.com/x?utm_source=z&id=1"),
            "https://a.com/x?id=1",
        )

    def test_case_and_trailing_slash(self):
        self.assertEqual(
            m.normalize_url("HTTPS://A.COM/x/"),
            "https://a.com/x",
        )

    def test_fragment_ignored(self):
        self.assertEqual(m.normalize_url("https://a.com/x#y"), "https://a.com/x")

    def test_default_ports_dropped(self):
        self.assertEqual(m.normalize_url("http://a.com:80/x"), "http://a.com/x")
        self.assertEqual(m.normalize_url("https://a.com:8443/x"), "https://a.com:8443/x")

    def test_non_http_schemes_untouched(self):
        self.assertEqual(m.normalize_url("file:///tmp/a b"), "file:///tmp/a b")


class TestTriage(unittest.TestCase):
    def test_dedupes_tracking_variants(self):
        bms = m.parse_bookmarks(SAMPLE)
        unique, duplicates = m.triage(bms)
        self.assertEqual(len(unique), 2)
        self.assertEqual(len(duplicates), 2)
        kept_urls = {b.url for b in unique}
        self.assertIn("https://other.site/page", kept_urls)

    def test_first_occurrence_kept(self):
        bms = m.parse_bookmarks(SAMPLE)
        unique, duplicates = m.triage(bms)
        self.assertEqual(unique[0].title, "Article")
        self.assertEqual(duplicates[0][0].title, "Article again")


class TestRender(unittest.TestCase):
    def test_roundtrip_keeps_unique_set(self):
        bms = m.parse_bookmarks(SAMPLE)
        unique, _ = m.triage(bms)
        rendered = m.render_clean_html(unique)
        reparsed = m.parse_bookmarks(rendered)
        self.assertEqual(len(reparsed), len(unique))

    def test_render_strips_tracking(self):
        bms = [m.Bookmark("https://a.com/?fbclid=zz&id=3", "T", "")]
        rendered = m.render_clean_html(bms)
        self.assertIn('HREF="https://a.com/?id=3"', rendered)
        self.assertNotIn("fbclid", rendered)


class TestCli(unittest.TestCase):
    def test_report_and_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "bm.html")
            out = os.path.join(tmp, "clean.html")
            with open(src, "w", encoding="utf-8") as fh:
                fh.write(SAMPLE)
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = m.main([src, "--write", out])
            self.assertEqual(rc, 0)
            text = buf.getvalue()
            self.assertIn("bookmarks: 4", text)
            self.assertIn("duplicates: 2", text)
            with open(out, encoding="utf-8") as fh:
                cleaned = fh.read()
            self.assertEqual(len(m.parse_bookmarks(cleaned)), 2)




class TestRobustness(unittest.TestCase):
    def test_normalize_url_with_bad_port_returns_input(self):
        bad = "http://example.com:abc/page"
        self.assertEqual(m.normalize_url(bad), bad)

    def test_render_escapes_html_and_roundtrips(self):
        bms = [m.Bookmark("http://ex.com/?a=1&b=2", 'Tom & "Jerry" <3', "Fun & Games")]
        out = m.render_clean_html(bms)
        self.assertIn("Tom &amp; &quot;Jerry&quot; &lt;3", out)
        self.assertIn("Fun &amp; Games", out)
        self.assertIn("a=1&amp;b=2", out)
        back = m.parse_bookmarks(out)
        self.assertEqual(len(back), 1)
        self.assertEqual(back[0].title, 'Tom & "Jerry" <3')
        self.assertEqual(back[0].folder, "Fun & Games")
        self.assertEqual(back[0].url, "http://ex.com/?a=1&b=2")

    def test_duplicate_report_marks_untitled(self):
        text = ("<DL><p>"
                '<DT><A HREF="https://x.test/">t</A>'
                '<DT><A HREF="https://x.test/"></A>'
                "</DL><p>")
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as fh:
            fh.write(text)
            path = fh.name
        try:
            buf = io.StringIO()
            with redirect_stdout(buf):
                m.main([path])
            self.assertIn("DUPLICATE: (untitled)", buf.getvalue())
        finally:
            os.unlink(path)

if __name__ == "__main__":
    unittest.main()
