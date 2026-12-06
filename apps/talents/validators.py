"""Shared validation helpers for public handles and external links."""

import re
import urllib.parse

from django.core.exceptions import ValidationError

RESERVED_SLUGS: frozenset[str] = frozenset({
    'admin',
    'accounts',
    'api',
    'login',
    'logout',
    'callback',
    'dev-login',
    'sso',
    'projects',
    'talents',
    'execution',
    'portfolio',
    'manage',
    'people',
    'announcements',
    'dashboard',
    'static',
    'media',
    'settings',
    'staff',
    'support',
    'campumatch',
    'about',
    'help',
    'health',
})

SLUG_RE = re.compile(r'^[a-z0-9._-]{3,30}$')
DICEBEAR_CC0_STYLES: tuple[tuple[str, str], ...] = (
    ('notionists', 'Notionists'),
    ('notionists-neutral', 'Notionists Neutral'),
    ('lorelei', 'Lorelei'),
    ('lorelei-neutral', 'Lorelei Neutral'),
    ('open-peeps', 'Open Peeps'),
    ('pixel-art', 'Pixel Art'),
    ('pixel-art-neutral', 'Pixel Art Neutral'),
    ('identicon', 'Identicon'),
    ('initials', 'Initials'),
    ('shapes', 'Shapes'),
    ('glass', 'Glass'),
    ('rings', 'Rings'),
    ('thumbs', 'Thumbs'),
    ('fun-emoji', 'Fun Emoji'),
)
DICEBEAR_CC0_STYLE_KEYS: frozenset[str] = frozenset(style for style, _ in DICEBEAR_CC0_STYLES)
ALLOWED_SOCIAL_LINK_KEYS: frozenset[str] = frozenset({
    'github',
    'linkedin',
    'behance',
    'dribbble',
    'website',
})


def validate_public_slug(value: str) -> str:
    """Normalize and validate a public /@<slug>/ handle."""
    normalized = (value or '').strip().lower()
    if (
        not SLUG_RE.match(normalized)
        or normalized.startswith('.')
        or normalized.endswith('.')
        or '..' in normalized
    ):
        raise ValidationError(
            'Handle harus 3-30 karakter dan hanya boleh huruf kecil, angka, titik (.), tanda hubung (-), atau garis bawah (_).'
        )
    if normalized in RESERVED_SLUGS:
        raise ValidationError('Handle tersebut dicadangkan oleh sistem dan tidak dapat digunakan.')
    return normalized


def validate_avatar_style(value: str) -> str:
    """Validate a DiceBear style slug against the royalty-free CC0 1.0 allowlist."""
    normalized = (value or '').strip().lower() or 'notionists'
    if normalized not in DICEBEAR_CC0_STYLE_KEYS:
        raise ValidationError('Gaya avatar harus berasal dari koleksi DiceBear CC0 1.0 yang diizinkan.')
    return normalized


def build_dicebear_url(style: str, seed: str) -> str:
    """Build a safe DiceBear v9 SVG URL for a validated CC0 1.0 style and seed."""
    safe_style = style if style in DICEBEAR_CC0_STYLE_KEYS else 'notionists'
    safe_seed = urllib.parse.quote((seed or 'campumatch').strip() or 'campumatch', safe='')
    return f'https://api.dicebear.com/9.x/{safe_style}/svg?seed={safe_seed}'


def validate_http_url(value: str) -> str:
    """Ensure an external link uses http or https with a valid host."""
    cleaned = (value or '').strip()
    if not cleaned:
        return ''
    parsed = urllib.parse.urlsplit(cleaned)
    if parsed.scheme.lower() not in {'http', 'https'} or not parsed.netloc:
        raise ValidationError('Tautan harus berupa URL http:// atau https:// yang valid.')
    return cleaned


def validate_social_links(links: dict[str, str]) -> dict[str, str]:
    """Validate social link mapping keys and http(s) URL values."""
    if links is None:
        return {}
    if not isinstance(links, dict):
        raise ValidationError('Tautan sosial harus berupa objek key-value.')

    cleaned: dict[str, str] = {}
    for raw_key, raw_url in links.items():
        key = str(raw_key).strip().lower()
        if key not in ALLOWED_SOCIAL_LINK_KEYS:
            raise ValidationError(f'Kunci tautan sosial tidak diizinkan: {key}.')
        if raw_url is None:
            continue
        if not isinstance(raw_url, str):
            raise ValidationError(f'URL untuk {key} harus berupa teks.')
        normalized_url = validate_http_url(raw_url)
        if normalized_url:
            cleaned[key] = normalized_url
    return cleaned
