from django.test import SimpleTestCase

from apps.portfolio.template_engine import (
    MAX_LOOP_ITERATIONS,
    MAX_TEMPLATE_BYTES,
    TemplateRenderError,
    TemplateSyntaxError,
    render_project_template,
    validate_project_template,
)


class ProjectTemplateEngineTests(SimpleTestCase):
    def setUp(self):
        self.sample_projects = [
            {
                'title': 'Sistem <Air> & Udara',
                'description': 'Monitoring kampus.',
                'role': 'Lead Dev',
                'timeframe': 'Jan 2026 - Mar 2026',
                'is_ongoing': False,
                'is_verified': True,
                'url': 'https://github.com/ui/air',
                'url_label': 'Lihat Repository',
                'cover': 'https://cdn.example.com/1.webp',
                'images': ['https://cdn.example.com/1.webp', 'https://cdn.example.com/2.webp'],
                'reviews': [
                    {
                        'reviewer_name': 'Budi',
                        'reviewer_avatar': 'https://cdn.example.com/a.svg',
                        'reviewer_url': 'https://campumatch.test/@budi/',
                        'comment': 'Sangat solid',
                    }
                ],
            }
        ]

    def test_renders_loop_conditionals_forloop_and_html_escapes_values(self):
        tpl = (
            '{# hidden comment #}'
            '{% for project in projects %}'
            '<article data-i="{{ forloop.index }}" data-first="{{ forloop.first }}">'
            '<h2>{{ project.title }}</h2>'
            '{% if project.is_verified and not project.is_ongoing %}<span>Verified</span>{% endif %}'
            '{% if project.images.length %}<span>{{ project.images.0 }}</span>{% endif %}'
            '{% if project.role == "Lead Dev" %}<em>Lead</em>{% elif project.role != "" %}<em>Member</em>{% else %}<em>None</em>{% endif %}'
            '</article>'
            '{% empty %}<p>Kosong</p>{% endfor %}'
        )
        self.assertEqual(validate_project_template(tpl), [])
        out = render_project_template(tpl, self.sample_projects)
        self.assertIn('<article data-i="1" data-first="True">', out)
        self.assertIn('Sistem &lt;Air&gt; &amp; Udara', out)
        self.assertIn('<span>Verified</span>', out)
        self.assertIn('<span>https://cdn.example.com/1.webp</span>', out)
        self.assertIn('<em>Lead</em>', out)
        self.assertNotIn('hidden comment', out)

    def test_empty_projects_triggers_empty_branch(self):
        tpl = '{% for project in projects %}<li>{{ project.title }}</li>{% empty %}<p>Belum ada proyek</p>{% endfor %}'
        self.assertEqual(render_project_template(tpl, []), '<p>Belum ada proyek</p>')

    def test_blocks_non_project_roots_dunder_and_unknown_tags(self):
        out = render_project_template('{{ user.email }}{{ profile.bio }}{{ project.__class__ }}', self.sample_projects)
        self.assertEqual(out, '')
        errors = validate_project_template('{% include "secret.html" %}')
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]['line'], 1)
        with self.assertRaises(TemplateSyntaxError):
            render_project_template('{% if projects %}no endif', self.sample_projects)

    def test_enforces_size_nesting_and_iteration_limits(self):
        with self.assertRaises(TemplateSyntaxError):
            render_project_template('a' * (MAX_TEMPLATE_BYTES + 1), [])
        deep = ('{% if projects %}' * 8) + 'x' + ('{% endif %}' * 8)
        errors = validate_project_template(deep)
        self.assertTrue(errors)

        many_projects = [{'title': f'P{i}'} for i in range(MAX_LOOP_ITERATIONS + 1)]
        with self.assertRaises(TemplateRenderError):
            render_project_template('{% for project in projects %}{{ project.title }}{% endfor %}', many_projects)

    def test_all_starter_templates_validate_and_render_with_projects_and_empty_state(self):
        from apps.portfolio.sanitizer import sanitize_portfolio_css, sanitize_portfolio_html
        from apps.portfolio.starter_templates import (
            DEFAULT_STARTER_KEY,
            STARTER_TEMPLATES,
            get_starter_template,
        )

        self.assertGreaterEqual(len(STARTER_TEMPLATES), 3)
        self.assertIsNotNone(get_starter_template(DEFAULT_STARTER_KEY))
        self.assertIsNone(get_starter_template('nonexistent'))

        for tpl in STARTER_TEMPLATES:
            self.assertEqual(validate_project_template(tpl['html']), [])
            rendered_full = render_project_template(tpl['html'], self.sample_projects)
            self.assertIn('Sistem &lt;Air&gt; &amp; Udara', rendered_full)
            self.assertTrue(sanitize_portfolio_html(rendered_full))
            self.assertTrue(sanitize_portfolio_css(tpl['css']))
            rendered_empty = render_project_template(tpl['html'], [])
            self.assertTrue(rendered_empty.strip())

    def test_handles_invalid_escapes_non_ascii_strings_and_huge_digit_tokens_safely(self):
        # Malformed escape raises TemplateSyntaxError (never UnicodeDecodeError)
        errors = validate_project_template('{% if project.title == "\\x" %}ok{% endif %}')
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]['line'], 1)

        # Valid UTF-8 + escaped newline preserves non-ASCII characters
        tpl_utf8 = '{% for project in projects %}{% if project.title == "Kafé\\nUI" %}hit{% endif %}{% endfor %}'
        self.assertEqual(render_project_template(tpl_utf8, [{'title': 'Kafé\nUI'}]), 'hit')

        # >4300-digit path index or condition literal never raises ValueError
        huge_digits = '9' * 5000
        self.assertEqual(
            render_project_template('{% for project in projects %}{{ project.images.' + huge_digits + ' }}{% endfor %}', self.sample_projects),
            '',
        )
        cond_errors = validate_project_template('{% if project.role == ' + huge_digits + ' %}ok{% endif %}')
        self.assertEqual(len(cond_errors), 1)
