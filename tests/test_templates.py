"""Jinja static compilation and release templates, without starting a server."""
from pathlib import Path
import unittest
from jinja2 import Environment, FileSystemLoader, meta

ROOT=Path(__file__).resolve().parents[1]
class TemplatesTests(unittest.TestCase):
    def test_templates_compile_and_includes_resolve(self):
        env=Environment(loader=FileSystemLoader(ROOT/'templates'))
        for name in env.list_templates():
            with self.subTest(name=name):
                source=(ROOT/'templates'/name).read_text('utf-8')
                template=env.parse(source)
                for ref in meta.find_referenced_templates(template):
                    if ref:self.assertTrue((ROOT/'templates'/ref).exists(),ref)
    def test_readme_documents_official_partner_contract(self):
        text=(ROOT/'README.md').read_text(encoding='utf-8')
        self.assertIn('api/v1/affiliate-partner/races',text)
        self.assertIn('https://empiredrop.com/c/red/2000-code-red-leaderboard-7582tql1zt',text)
        self.assertIn('November 30, 2026',text)
        self.assertIn('December 30, 2026',text)

    def test_no_retired_templates(self):
        for name in ('boss.html','gaming.html','admin_boss.html','admin_gaming.html'):
            self.assertFalse((ROOT/'templates'/name).exists())
    def test_admin_sections_have_templates(self):
        for name in ('admin_overview','admin_shuffle','admin_empiredrop','admin_race','admin_players','admin_settings'):
            self.assertTrue((ROOT/'templates'/(name+'.html')).is_file())
if __name__=='__main__':unittest.main()
