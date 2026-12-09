import importlib.util
import tempfile
import unittest
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "check_comment_orders",
    Path(__file__).parents[1] / "scripts" / "check_comment_orders.py",
)
cco = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cco)


def write(root: Path, name: str, text: str) -> str:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return name


class CommentOrdersTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_flags_orders_in_comment_docstring_and_docs_header(self):
        files = [
            write(self.root, "a.py", "x = 1  # Do not edit this, owner approved\n"),
            write(self.root, "b.py", '"""Frozen after the owner copies it."""\n'),
            write(self.root, "docs/c.md", "<!-- approved by the owner -->\n\nbody\n"),
        ]
        hits = cco.find_hits(self.root, files)
        self.assertEqual(
            {(h[0], h[1]) for h in hits}, {("a.py", 1), ("b.py", 1), ("docs/c.md", 1)}
        )
        self.assertLessEqual(
            {"do not edit", "owner approved", "frozen", "owner copies"},
            {h[2] for h in hits},
        )

    def test_clean_text_and_terms_of_art_pass(self):
        files = [
            write(self.root, "a.py", "# Why: the lock is taken first (ADR-018).\n"),
            write(
                self.root,
                "b.py",
                '"""Frozen tests for the parser."""\nx = "do not edit"\n',
            ),
            write(self.root, "docs/c.md", "Status: frozen at 1.0\n"),
            write(self.root, "docs/d.md", "intro\n" * 12 + "do not edit\n"),
        ]
        self.assertEqual(cco.find_hits(self.root, files), [])

    def test_allow_list_silences_a_hit(self):
        files = [write(self.root, "docs/handoff/card.md", "Do not edit the seed.\n")]
        self.assertEqual(len(cco.find_hits(self.root, files)), 1)
        write(
            self.root,
            ".github/comment-orders-allow.txt",
            "docs/handoff/* | do not edit | Cards give orders.\n",
        )
        self.assertEqual(cco.find_hits(self.root, files), [])


if __name__ == "__main__":
    unittest.main()
