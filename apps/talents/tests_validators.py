from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from apps.talents.validators import (
    AVATAR_PICKER_STYLES,
    DICEBEAR_CC0_STYLES,
    DICEBEAR_CC0_STYLE_KEYS,
    RESERVED_SLUGS,
    build_avatar_presets,
    build_dicebear_url,
    build_linkedin_url,
    normalize_linkedin_username,
    validate_avatar_style,
    validate_http_url,
    validate_public_slug,
    validate_social_links,
)


class ValidatorsTests(SimpleTestCase):
    def test_validate_public_slug_accepts_valid_and_normalizes_case(self):
        self.assertEqual(validate_public_slug(' Tirta_01-ui '), 'tirta_01-ui')
        self.assertEqual(validate_public_slug('John.Doe'), 'john.doe')
        self.assertEqual(validate_public_slug('abc'), 'abc')

    def test_validate_public_slug_rejects_reserved_and_invalid_patterns(self):
        for slug in ('admin', 'Projects', 'recruitments', 'api', 'campumatch', 'manage', 'people', 'community', 'announcements', 'dashboard'):
            self.assertIn(slug.lower(), RESERVED_SLUGS)
            with self.assertRaises(ValidationError):
                validate_public_slug(slug)

        for bad in ('', 'ab', 'a' * 31, 'bad slug', 'tirta@ui', '.john', 'john.', 'john..doe'):
            with self.assertRaises(ValidationError):
                validate_public_slug(bad)

    def test_validate_avatar_style_enforces_cc0_allowlist(self):
        self.assertGreaterEqual(len(DICEBEAR_CC0_STYLES), 14)
        self.assertEqual(validate_avatar_style(' Notionists '), 'notionists')
        self.assertIn('notionists', build_dicebear_url('notionists', 'john.doe'))
        with self.assertRaises(ValidationError):
            validate_avatar_style('avataaars')

    def test_validate_http_url_allows_only_http_and_https(self):
        self.assertEqual(validate_http_url(''), '')
        self.assertEqual(validate_http_url(' https://github.com/tirta '), 'https://github.com/tirta')
        self.assertEqual(validate_http_url('http://example.com'), 'http://example.com')

        for unsafe in ('javascript:alert(1)', 'data:text/html,<script>', 'ftp://example.com', '/relative/path'):
            with self.assertRaises(ValidationError):
                validate_http_url(unsafe)

    def test_validate_social_links_enforces_allowed_keys_and_safe_urls(self):
        cleaned = validate_social_links({
            'LinkedIn': ' https://linkedin.com/in/tirta ',
            'website': 'https://tirta.dev',
        })
        self.assertEqual(
            cleaned,
            {
                'linkedin': 'https://linkedin.com/in/tirta',
                'website': 'https://tirta.dev',
            },
        )
        self.assertEqual(validate_social_links({'website': ''}), {})

        for disallowed_key in ('twitter', 'github', 'behance', 'dribbble'):
            with self.assertRaises(ValidationError):
                validate_social_links({disallowed_key: 'https://example.com/tirta'})

        with self.assertRaises(ValidationError):
            validate_social_links({'linkedin': 'javascript:alert(1)'})

    def test_flat_avatar_presets_and_linkedin_prefix(self):
        presets = build_avatar_presets('tirta', count=24)
        self.assertEqual(len(presets), 24)
        urls = [item['url'] for item in presets]
        self.assertEqual(len(set(urls)), 24)
        for item in presets:
            self.assertEqual(set(item.keys()), {'style', 'seed', 'label', 'url'})
            self.assertIn(item['style'], DICEBEAR_CC0_STYLE_KEYS)
            self.assertIn(item['style'], AVATAR_PICKER_STYLES)
            self.assertTrue(item['url'].startswith('https://api.dicebear.com/9.x/'))

        self.assertEqual(normalize_linkedin_username('vicky-ibr'), 'vicky-ibr')
        self.assertEqual(
            normalize_linkedin_username('https://www.linkedin.com/in/vicky-ibr/'),
            'vicky-ibr',
        )
        self.assertEqual(build_linkedin_url('vicky-ibr'), 'https://linkedin.com/in/vicky-ibr')
        with self.assertRaises(ValidationError):
            normalize_linkedin_username('https://github.com/vicky-ibr')
