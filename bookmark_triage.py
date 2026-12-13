#!/usr/bin/env python3
"""bookmark-triage: clean up a browser bookmark export.

Reads a Netscape-format bookmark file (what Chrome, Firefox and Edge
export), finds duplicates, strips tracking parameters, and can write a
cleaned file you can re-import. Fully offline: it never checks links
over the network.
"""
import argparse
import html
import html.parser
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "utm_id", "fbclid", "gclid", "dclid", "mc_cid", "mc_eid", "igshid",
    "ref", "ref_src", "spm", "si",
}


class Bookmark:
    def __init__(self, url, title, folder):
        self.url = url
        self.title = title
        self.folder = folder

    def __repr__(self):
        return "Bookmark(%r, %r, %r)" % (self.url, self.title, self.folder)


class _BookmarkHTMLParser(html.parser.HTMLParser):
    """Collect <A HREF=...> entries and their folder context."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.bookmarks = []
        self._folder_stack = []
        self._pending_h3 = False
        self._folder_dl_next = False  # a folder name was just read; next <dl> belongs to it
        self._current_link = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "h3":
            self._pending_h3 = True
        elif tag == "dl":
            if self._folder_dl_next:
                self._folder_dl_next = False
            else:
                self._folder_stack.append("")
            self._pending_h3 = False
        elif tag == "a" and "href" in attrs:
            self._current_link = {"url": attrs["href"], "title": ""}

    def handle_endtag(self, tag):
        if tag == "dl" and self._folder_stack:
            self._folder_stack.pop()
        elif tag == "a" and self._current_link is not None:
            folder = "/".join(f for f in self._folder_stack if f)
            self.bookmarks.append(
                Bookmark(self._current_link["url"],
                         self._current_link["title"].strip(), folder))
            self._current_link = None

    def handle_data(self, data):
        if self._pending_h3 and data.strip():
            self._folder_stack.append(data.strip())
            self._pending_h3 = False
            self._folder_dl_next = True
        if self._current_link is not None:
            self._current_link["title"] += data


def parse_bookmarks(text):
    parser = _BookmarkHTMLParser()
    parser.feed(text)
    return parser.bookmarks


def normalize_url(url):
    """Normalize for deduplication: lowercase scheme/host, strip default
    ports, drop tracking params, drop fragment and a single trailing /."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    if parts.scheme not in ("http", "https"):
        return url
    host = (parts.hostname or "").lower()
    try:
        port = parts.port
    except ValueError:
        return url  # unparseable port; leave the URL as-is
    netloc = host
    if port and not ((parts.scheme == "http" and port == 80)
                     or (parts.scheme == "https" and port == 443)):
        netloc = "%s:%d" % (host, port)
    query = urlencode(
        [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
         if k.lower() not in TRACKING_PARAMS]
    )
    path = parts.path
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    return urlunsplit((parts.scheme.lower(), netloc, path, query, ""))


def stripped_url(url):
    """Return the URL with tracking parameters removed (keeps fragment)."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    query = urlencode(
        [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
         if k.lower() not in TRACKING_PARAMS]
    )
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))


def triage(bookmarks):
    """Group bookmarks by normalized URL. Returns (unique, duplicates)."""
    seen = {}
    unique, duplicates = [], []
    for bm in bookmarks:
        key = normalize_url(bm.url)
        if key in seen:
            duplicates.append((bm, seen[key]))
        else:
            seen[key] = bm
            unique.append(bm)
    return unique, duplicates


def render_clean_html(bookmarks, title="Bookmarks"):
    lines = [
        "<!DOCTYPE NETSCAPE-Bookmark-file-1>",
        '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">',
        "<TITLE>%s</TITLE>" % title,
        "<H1>%s</H1>" % title,
        "<DL><p>",
    ]
    open_folder = None
    for bm in bookmarks:
        if bm.folder != open_folder:
            if open_folder is not None:
                lines.append("</DL><p>")
            if bm.folder:
                lines.append("    <DT><H3>%s</H3>" % html.escape(bm.folder))
                lines.append("    <DL><p>")
            open_folder = bm.folder
        lines.append('        <DT><A HREF="%s">%s</A>'
                     % (html.escape(stripped_url(bm.url), quote=True),
                        html.escape(bm.title)))
    if open_folder is not None:
        lines.append("</DL><p>")
    lines.append("</DL><p>")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Find duplicate bookmarks and strip tracking parameters. "
                    "Offline: never fetches anything.")
    parser.add_argument("file", help="bookmark export (Netscape HTML)")
    parser.add_argument("--write", metavar="OUT",
                        help="write a cleaned, deduplicated bookmark file")
    args = parser.parse_args(argv)

    with open(args.file, encoding="utf-8") as fh:
        bookmarks = parse_bookmarks(fh.read())
    unique, duplicates = triage(bookmarks)

    print("bookmarks: %d" % len(bookmarks))
    print("unique:    %d" % len(unique))
    print("duplicates: %d" % len(duplicates))
    for dup, original in duplicates:
        print("\nDUPLICATE: %s" % (dup.title or "(untitled)"))
        print("  kept:   [%s] %s" % (original.folder or "-", original.url))
        print("  dropped:[%s] %s" % (dup.folder or "-", dup.url))

    if args.write:
        with open(args.write, "w", encoding="utf-8") as fh:
            fh.write(render_clean_html(unique))
        print("\nwrote cleaned file: %s" % args.write)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
