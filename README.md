# bookmark-triage

Clean up a browser bookmark export before re-importing it. Chrome,
Firefox and Edge all export bookmarks in the same Netscape HTML format;
this tool reads that file and:

- Finds **duplicates**, including sneaky copies that differ only by
  tracking parameters, fragments, case, or a trailing slash.
- Strips tracking parameters (`utm_*`, `fbclid`, `gclid`, ...) from the
  URLs it keeps.
- Writes a cleaned, deduplicated bookmark file you can import back into
  the browser.
- Works **fully offline**. It never checks whether links are alive, so
  it is fast and leaks nothing about your browsing.

No dependencies beyond Python 3.8+.

## Usage

```sh
# Export bookmarks from your browser first (Bookmarks manager -> Export)
python3 bookmark_triage.py bookmarks.html

# Also write a cleaned file to re-import
python3 bookmark_triage.py bookmarks.html --write bookmarks-clean.html
```

The report lists every duplicate pair: which copy was kept, which was
dropped, and which folder each was in, so you can review before
importing the cleaned file.

## Development

```sh
python3 -m unittest test_bookmark_triage -v
```

## Status

Initial release.

## License

MIT. See LICENSE.
