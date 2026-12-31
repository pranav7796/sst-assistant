import unittest

from ingest import SOURCE, chunks, extract


class IngestTests(unittest.TestCase):
    def setUp(self):
        self.sections = extract("""
            <h1 id="h.mu6f0tl4dme">Policy:</h1><h2 id="h.a">Leave</h2>
            <p>First</p><ul><li><p>Second</p></li></ul>
            <h2 id="h.b">Forms</h2>
            <p><a href="https://www.google.com/url?q=https%3A%2F%2Fexample.org">Form</a></p>
        """)

    def test_citations_and_links(self):
        first, second = chunks(self.sections, lambda h, lines: True)
        self.assertEqual(first, ("Policy / Leave", SOURCE + "#heading=h.a", "First\nSecond", []))
        self.assertEqual(second[3], [{"label": "Form", "url": "https://example.org"}])

    def test_split_preserves_source(self):
        rows = list(chunks(self.sections, lambda h, lines: len(lines) == 1))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0][1], rows[1][1])

    def test_wrong_tab(self):
        with self.assertRaises(ValueError):
            extract("<p>Sign in</p>")

    def test_no_silent_truncation(self):
        with self.assertRaises(ValueError):
            list(chunks(self.sections, lambda h, lines: False))
