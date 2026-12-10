from django.test import SimpleTestCase

from apps.portfolio.sanitizer import (
    MAX_HTML_BYTES,
    PortfolioValidationError,
    sanitize_portfolio_html,
)


class PortfolioSanitizerTests(SimpleTestCase):
    def test_rejects_payload_exceeding_256kb(self):
        oversized = '<p>' + ('a' * MAX_HTML_BYTES) + '</p>'
        with self.assertRaises(PortfolioValidationError):
            sanitize_portfolio_html(oversized)

    def test_strips_scripts_event_handlers_iframes_and_forms(self):
        dirty = (
            '<h1>Halo</h1>'
            '<script>alert(1)</script>'
            '<img src="https://example.com/a.png" onerror="fetch(\'//evil.com\')">'
            '<iframe src="https://evil.com"></iframe>'
            '<form action="https://evil.com"><input type="text"></form>'
            '<a href="javascript:alert(1)">Klik</a>'
        )
        cleaned = sanitize_portfolio_html(dirty)
        self.assertIn('<h1>Halo</h1>', cleaned)
        self.assertNotIn('<script', cleaned)
        self.assertNotIn('alert(1)', cleaned)
        self.assertNotIn('onerror', cleaned)
        self.assertNotIn('<iframe', cleaned)
        self.assertNotIn('<form', cleaned)
        self.assertNotIn('<input', cleaned)
        self.assertNotIn('javascript:', cleaned)

    def test_strips_dangerous_css_import_and_javascript_urls(self):
        dirty_css = (
            '<style>'
            '@import url("https://evil.com/steal.css");'
            'body { background: url("javascript:alert(1)"); width: expression(alert(1)); }'
            'h1 { color: #1E3A5F; }'
            '</style>'
            '<div style="background: url(http://insecure.local/x.png); color: #0F172A;">Isi</div>'
        )
        cleaned = sanitize_portfolio_html(dirty_css)
        self.assertNotIn('@import', cleaned)
        self.assertNotIn('javascript:', cleaned)
        self.assertNotIn('expression(', cleaned)
        self.assertNotIn('http://insecure.local', cleaned)
        self.assertIn('color: #1E3A5F;', cleaned)
        self.assertIn('color: #0F172A;', cleaned)

    def test_preserves_safe_semantic_html_and_inline_styles(self):
        safe = (
            '<style>h1 { color: #1E3A5F; }</style>'
            '<section><h1>Tirta</h1><p>Mahasiswa UI</p>'
            '<a href="https://github.com/tirta">GitHub</a></section>'
        )
        cleaned = sanitize_portfolio_html(safe)
        self.assertIn('<section><h1>Tirta</h1>', cleaned)
        self.assertIn('color: #1E3A5F;', cleaned)
        self.assertIn('href="https://github.com/tirta"', cleaned)
        self.assertIn('rel="noopener noreferrer nofollow"', cleaned)

    def test_blocks_rawtext_style_entity_and_comment_breakout_and_malformed_urls(self):
        payloads = (
            '<style>&lt;/style&gt;&lt;script&gt;alert(1)&lt;/script&gt;</style>',
            '<style>body{color:red}</st/**/yle><script>alert(1)</script></style>',
            '<style>body{background:url("https://example.com/a\\"b;color:red")}</style>',
        )
        for payload in payloads:
            cleaned = sanitize_portfolio_html(payload)
            self.assertNotIn('<script', cleaned.lower())
            self.assertNotIn('</style><script', cleaned.lower())
            self.assertNotIn('a\\"b', cleaned)

    def test_inline_style_attr_unescapes_obfuscated_javascript_url_and_keeps_valid_https(self):
        dirty = (
            '<div style="background:url(&#x6a;avascript:alert(1));color:#111">'
            '<span style="background:url(https://cdn.example.com/bg.png)">Ok</span>'
            '</div>'
        )
        cleaned = sanitize_portfolio_html(dirty)
        self.assertNotIn('javascript:', cleaned.lower())
        self.assertIn('url(&quot;https://cdn.example.com/bg.png&quot;)', cleaned)

    def test_sanitize_portfolio_css_blocks_imports_expressions_and_oversized_payload(self):
        from apps.portfolio.sanitizer import MAX_CSS_BYTES, sanitize_portfolio_css

        dirty = (
            '@import url("https://evil.com/x.css");'
            '.card { color: #111827; background: url("javascript:alert(1)"); }'
            '</style><script>alert(1)</script>'
        )
        cleaned = sanitize_portfolio_css(dirty)
        self.assertIn('color: #111827;', cleaned)
        self.assertNotIn('@import', cleaned)
        self.assertNotIn('javascript:', cleaned.lower())
        self.assertNotIn('</style', cleaned.lower())
        self.assertNotIn('<script', cleaned.lower())

        with self.assertRaises(PortfolioValidationError):
            sanitize_portfolio_css('a' * (MAX_CSS_BYTES + 1))

    def test_build_custom_portfolio_srcdoc_sanitizes_html_css_and_sets_strict_csp(self):
        from apps.portfolio.sanitizer import build_custom_portfolio_srcdoc

        doc = build_custom_portfolio_srcdoc(
            '<section><h2>Karya</h2><script>alert(1)</script><a href="https://example.com">Link</a></section>',
            'h2 { color: #1D4ED8; }',
            allow_http_images=True,
        )
        self.assertIn('<!DOCTYPE html>', doc)
        self.assertIn("script-src 'none'", doc)
        self.assertIn('img-src https: http:', doc)
        self.assertIn('<h2>Karya</h2>', doc)
        self.assertIn('color: #1D4ED8;', doc)
        self.assertNotIn('<script', doc.lower())
        self.assertIn('target="_blank"', doc)
        self.assertIn('noopener noreferrer nofollow', doc)

    def test_build_custom_portfolio_srcdoc_forces_target_blank_on_all_anchors(self):
        from apps.portfolio.sanitizer import build_custom_portfolio_srcdoc

        doc = build_custom_portfolio_srcdoc(
            '<a href="https://example.com" target="_self" title="target=fake">Klik</a>',
            '',
        )
        self.assertIn('target="_blank"', doc)
        self.assertNotIn('target="_self"', doc)
