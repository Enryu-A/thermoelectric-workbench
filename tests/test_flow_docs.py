"""Keep bilingual command sequences and the stage reference aligned with the tools."""
from pathlib import Path
import re
import unittest

from tools import stage_guide
from tools.flow import parser
from tools.teflow import config, results

ROOT = Path(__file__).resolve().parents[1]


class Guides(unittest.TestCase):
    def test_references(self):
        for language in ("", ".zh-CN"):
            path = ROOT / "docs" / ("stages" + language + ".md")
            expected = stage_guide.render(bool(language))
            self.assertEqual(path.read_text(encoding="utf-8"), expected)
            self.assertEqual(len(re.findall(r"^## \d+\. ", expected, re.M)), 27)

    def test_tutorial_commands(self):
        cli = parser()
        def commands(language):
            path = ROOT / "docs" / ("workflow" + language + ".md")
            return re.findall(r"^python tools/flow\.py (.+)$", path.read_text(encoding="utf-8"), re.M)
        lines = commands("")
        self.assertEqual(lines, commands(".zh-CN"))
        self.assertGreaterEqual(len(lines), 15)
        for args in lines:
            with self.subTest(args=args):
                cli.parse_args(args.split())

    def test_si_card_and_cell(self):
        folder = ROOT / "examples/si"
        card = config.read_json(folder / "scf.json")
        cell = results.attach_structure(config.read_json(folder / "scf.json"), folder / "Si.vasp")
        self.assertEqual(card, cell)
        self.assertEqual(cell["assets"], {"pseudo/Si.upf": "0" * 64})


if __name__ == "__main__":
    unittest.main()
