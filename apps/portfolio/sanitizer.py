"""HTML5 and inline CSS sanitization for user-published portfolio pages."""

import html
import re

import nh3

MAX_HTML_BYTES = 262_144  # 256 KB
PORTFOLIO_CSP = (
    "default-src 'none'; "
    "style-src 'unsafe-inline'; "
    "img-src https:; "
    "script-src 'none'; "
    "form-action 'none'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'"
)

SAFE_TAGS: set[str] = {
    'a', 'abbr', 'article', 'aside', 'b', 'blockquote', 'br', 'code',
    'dd', 'div', 'dl', 'dt', 'em', 'figcaption', 'figure', 'footer',
    'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'header', 'hr', 'i', 'img',
    'li', 'main', 'mark', 'nav', 'ol', 'p', 'pre', 's', 'section',
    'small', 'span', 'strong', 'style', 'sub', 'sup', 'table', 'tbody',
    'td', 'tfoot', 'th', 'thead', 'time', 'tr', 'u', 'ul',
}

SAFE_ATTRIBUTES: dict[str, set[str]] = {
    '*': {'class', 'id', 'lang', 'style', 'title'},
    'a': {'href', 'target'},
    'img': {'alt', 'height', 'loading', 'src', 'width'},
    'td': {'colspan', 'rowspan'},
    'th': {'colspan', 'rowspan', 'scope'},
    'time': {'datetime'},
}

CLEAN_CONTENT_TAGS: set[str] = {
    'embed', 'iframe', 'math', 'noscript', 'object', 'script', 'svg', 'template',
}

_CSS_COMMENT_RE = re.compile(r'/\*.*?\*/', re.DOTALL)
_CSS_AT_RULE_RE = re.compile(r'@(?:import|charset|namespace)\b[^;{}]*(?:;|\{[^}]*\})?', re.IGNORECASE)
_CSS_URL_RE = re.compile(r'url\s*\(([^)]*)\)', re.IGNORECASE)
_CSS_UNSAFE_TOKEN_RE = re.compile(
    r'(?:expression\s*\(|javascript\s*:|vbscript\s*:|-moz-binding\s*:|behavior\s*:)',
    re.IGNORECASE,
)
_STYLE_TAG_RE = re.compile(r'(<style\b[^>]*>)(.*?)(</style>)', re.IGNORECASE | re.DOTALL)
_STYLE_ATTR_RE = re.compile(r'(\sstyle\s*=\s*)(["\'])(.*?)\2', re.IGNORECASE | re.DOTALL)


class PortfolioValidationError(Exception):
    """Raised when an uploaded portfolio HTML payload violates size or safety rules."""


def _scrub_css(css_text: str, *, unescape_entities: bool = False) -> str:
    """Remove external CSS imports, CSS expressions, and non-HTTPS/unsafe url() references."""
    working = html.unescape(css_text) if unescape_entities else css_text
    cleaned = _CSS_COMMENT_RE.sub('', working)
    cleaned = _CSS_AT_RULE_RE.sub('', cleaned)

    def _filter_url(match: re.Match[str]) -> str:
        inner = match.group(1).strip().strip('"\'').strip()
        if (
            not inner.lower().startswith('https://')
            or any(ch.isspace() for ch in inner)
            or any(ch in inner for ch in ('"', "'", '\\', '\r', '\n', ')', '<', '>'))
        ):
            return 'none'
        return f'url("{inner}")'

    cleaned = _CSS_URL_RE.sub(_filter_url, cleaned)
    cleaned = _CSS_UNSAFE_TOKEN_RE.sub('/*blocked*/', cleaned)
    if not unescape_entities:
        # RAWTEXT <style> blocks cannot contain HTML tags; strip '<' after comment/at-rule removal.
        cleaned = cleaned.replace('<', '')
    return cleaned


def sanitize_portfolio_html(raw_html: str) -> str:
    """Validate size and return mXSS-safe sanitized HTML/CSS for sandboxed rendering."""
    content = raw_html or ''
    if len(content.encode('utf-8')) > MAX_HTML_BYTES:
        raise PortfolioValidationError(
            f'Ukuran berkas HTML melebihi batas maksimum {MAX_HTML_BYTES // 1024} KB.'
        )

    cleaned = nh3.clean(
        content,
        tags=SAFE_TAGS,
        attributes=SAFE_ATTRIBUTES,
        clean_content_tags=CLEAN_CONTENT_TAGS,
        url_schemes={'http', 'https', 'mailto'},
        link_rel='noopener noreferrer nofollow',
        strip_comments=True,
    )
    cleaned = _STYLE_TAG_RE.sub(
        lambda m: f'{m.group(1)}{_scrub_css(m.group(2), unescape_entities=False)}{m.group(3)}',
        cleaned,
    )
    cleaned = _STYLE_ATTR_RE.sub(
        lambda m: f'{m.group(1)}{m.group(2)}{html.escape(_scrub_css(m.group(3), unescape_entities=True), quote=True)}{m.group(2)}',
        cleaned,
    )
    return cleaned.strip()
