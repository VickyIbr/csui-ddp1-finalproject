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
    'recruitments',
    'talents',
    'execution',
    'portfolio',
    'manage',
    'people',
    'community',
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
    'linkedin',
    'website',
})
AVATAR_PICKER_STYLES: tuple[str, ...] = (
    'notionists',
    'lorelei',
    'open-peeps',
    'pixel-art',
    'thumbs',
    'fun-emoji',
    'notionists-neutral',
    'lorelei-neutral',
)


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


def build_avatar_presets(batch_seed: str = 'campumatch', count: int = 24) -> list[dict[str, str]]:
    """Build flat uncategorized CC0 1.0 DiceBear v9 avatar options across verified styles."""
    base = (batch_seed or 'campumatch').strip() or 'campumatch'
    style_labels = dict(DICEBEAR_CC0_STYLES)
    presets: list[dict[str, str]] = []
    for idx in range(count):
        style = AVATAR_PICKER_STYLES[idx % len(AVATAR_PICKER_STYLES)]
        seed = f'{base}-{style}-{idx + 1}'
        presets.append(
            {
                'style': style,
                'seed': seed,
                'label': f'{style_labels.get(style, style)} #{idx + 1}',
                'url': build_dicebear_url(style, seed),
            }
        )
    return presets


def build_grouped_avatar_presets(seed_basis: str = 'campumatch', per_style: int = 6) -> list[dict]:
    """Deprecated temporary shim removed once views switch to flat build_avatar_presets."""
    base = (seed_basis or 'campumatch').strip() or 'campumatch'
    groups: list[dict] = []
    for style, label in DICEBEAR_CC0_STYLES:
        options = []
        for idx in range(1, per_style + 1):
            seed = f'{base}-{style}-{idx}'
            options.append(
                {
                    'style': style,
                    'seed': seed,
                    'label': f'{label} #{idx}',
                    'url': build_dicebear_url(style, seed),
                }
            )
        groups.append({'style': style, 'label': label, 'options': options})
    return groups


_LINKEDIN_USERNAME_RE = re.compile(r'^[A-Za-z0-9._%-]{3,100}$')


def normalize_linkedin_username(raw: str) -> str:
    """Extract and validate a LinkedIn profile username from handle or linkedin.com/in/ URL."""
    cleaned = (raw or '').strip()
    if not cleaned:
        return ''
    if '://' in cleaned or cleaned.lower().startswith(('linkedin.com', 'www.linkedin.com')):
        candidate_url = cleaned if '://' in cleaned else f'https://{cleaned}'
        parsed = urllib.parse.urlsplit(candidate_url)
        host = parsed.netloc.lower()
        if host not in {'linkedin.com', 'www.linkedin.com'}:
            raise ValidationError('Tautan LinkedIn harus berasal dari domain linkedin.com.')
        parts = [seg for seg in parsed.path.split('/') if seg]
        if len(parts) < 2 or parts[0].lower() != 'in':
            raise ValidationError('Tautan LinkedIn harus berformat https://linkedin.com/in/<username>.')
        cleaned = parts[1]
    else:
        cleaned = cleaned.lstrip('@').strip('/')

    if not _LINKEDIN_USERNAME_RE.match(cleaned):
        raise ValidationError('Username LinkedIn harus 3-100 karakter (huruf, angka, tanda hubung, titik, atau garis bawah).')
    return cleaned


def build_linkedin_url(username: str) -> str:
    """Return canonical https://linkedin.com/in/<username> URL or empty string."""
    normalized = normalize_linkedin_username(username)
    return f'https://linkedin.com/in/{normalized}' if normalized else ''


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
        if key == 'linkedin':
            normalized_url = build_linkedin_url(raw_url)
        else:
            normalized_url = validate_http_url(raw_url)
        if normalized_url:
            cleaned[key] = normalized_url
    return cleaned
