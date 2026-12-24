import unittest
from pathlib import Path

from jinja2 import Environment, FileSystemLoader


class VisualQuestionTests(unittest.TestCase):
    def render(self, statement, positions):
        path = Path(__file__).resolve().parents[1] / 'app/presentation/web/templates'
        template = Environment(loader=FileSystemLoader(path), autoescape=True).get_template('question_view.html')
        return template.module.show_question(219, statement, {219: positions})

    def test_graph_and_two_pages(self):
        html = self.render("Julgue o item relativo ao grafo precedente.", [0, 1])
        self.assertIn('class="fq-crop" open', html)
        self.assertEqual(html.count('<img'), 2)
        self.assertIn('/questions/219/recorte/0', html)

    def test_normal_text(self):
        html = self.render("Selecione a resposta correta.", [0])
        self.assertNotIn(' open', html)
        self.assertIn('Ver questão original', html)

    def test_no_image(self):
        html = self.render("Veja a figura <A>.", [])
        self.assertNotIn('<details', html)
        self.assertIn('&lt;A&gt;', html)
