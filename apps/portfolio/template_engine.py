"""Restricted pure-Python Liquid-style template engine for CampuMatch projects."""

from dataclasses import dataclass
import html
import re

MAX_TEMPLATE_BYTES = 131_072  # 128 KB
MAX_AST_NODES = 1_500
MAX_NESTING_DEPTH = 6
MAX_LOOP_ITERATIONS = 500
MAX_RENDERED_BYTES = 262_144  # 256 KB

_TOKEN_RE = re.compile(r'(\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\})', re.DOTALL)
_FOR_RE = re.compile(r'^for\s+([A-Za-z][A-Za-z0-9_]*)\s+in\s+([A-Za-z0-9_.]+)$')
_IDENT_RE = re.compile(r'^[A-Za-z][A-Za-z0-9_]*(?:\.(?:[A-Za-z0-9_]+))*$')
_COND_TOKEN_RE = re.compile(
    r'\s*('
    r'==|!=|\(|\)|'
    r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|'
    r'-?\d+|'
    r'[A-Za-z_][A-Za-z0-9_.]*'
    r')'
)


class _TemplateEngineError(Exception):
    """Base error carrying 1-based line and column diagnostics."""

    def __init__(self, message: str, line: int = 1, column: int = 1) -> None:
        super().__init__(message)
        self.message = message
        self.line = line
        self.column = column

    def to_dict(self) -> dict:
        return {'message': self.message, 'line': self.line, 'column': self.column}


class TemplateSyntaxError(_TemplateEngineError):
    """Raised when template source violates syntax, tag, or AST limits."""


class TemplateRenderError(_TemplateEngineError):
    """Raised when template evaluation exceeds runtime safety limits."""


@dataclass(frozen=True)
class _TextNode:
    text: str
    line: int
    column: int


@dataclass(frozen=True)
class _VarNode:
    path: str
    line: int
    column: int


@dataclass(frozen=True)
class _ForNode:
    var_name: str
    iterable_path: str
    body: list
    empty_body: list
    line: int
    column: int


@dataclass(frozen=True)
class _IfBranch:
    condition_tokens: list
    body: list
    line: int
    column: int


@dataclass(frozen=True)
class _IfNode:
    branches: list[_IfBranch]
    else_body: list
    line: int
    column: int


def _line_col(source: str, offset: int) -> tuple[int, int]:
    line = source.count('\n', 0, offset) + 1
    last_nl = source.rfind('\n', 0, offset)
    column = offset - last_nl if last_nl != -1 else offset + 1
    return line, column


def _tokenize_source(source: str) -> list[tuple[str, str, int, int]]:
    tokens: list[tuple[str, str, int, int]] = []
    pos = 0
    for match in _TOKEN_RE.finditer(source):
        if match.start() > pos:
            line, col = _line_col(source, pos)
            tokens.append(('TEXT', source[pos:match.start()], line, col))
        raw = match.group(0)
        line, col = _line_col(source, match.start())
        if raw.startswith('{{'):
            tokens.append(('VAR', raw[2:-2].strip(), line, col))
        elif raw.startswith('{%'):
            tokens.append(('TAG', raw[2:-2].strip(), line, col))
        # {# comments #} are intentionally omitted from AST
        pos = match.end()
    if pos < len(source):
        line, col = _line_col(source, pos)
        tokens.append(('TEXT', source[pos:], line, col))

    # Detect unclosed delimiters after the last matched token
    tail = source[pos:]
    for opener in ('{{', '{%', '{#'):
        idx = tail.find(opener)
        if idx != -1:
            line, col = _line_col(source, pos + idx)
            raise TemplateSyntaxError(f'Tag "{opener}" belum ditutup.', line, col)
    return tokens


def _unescape_string_literal(raw: str, line: int, column: int) -> str:
    escape_map = {'\\': '\\', '"': '"', "'": "'", 'n': '\n', 'r': '\r', 't': '\t'}
    out: list[str] = []
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch != '\\':
            out.append(ch)
            i += 1
            continue
        if i + 1 >= n or raw[i + 1] not in escape_map:
            raise TemplateSyntaxError('Escape string tidak valid dalam ekspresi kondisi.', line, column)
        out.append(escape_map[raw[i + 1]])
        i += 2
    return ''.join(out)


def _tokenize_condition(expr: str, line: int, column: int) -> list[tuple[str, object]]:
    tokens: list[tuple[str, object]] = []
    pos = 0
    n = len(expr)
    while pos < n:
        if expr[pos].isspace():
            pos += 1
            continue
        match = _COND_TOKEN_RE.match(expr, pos)
        if not match:
            raise TemplateSyntaxError(f'Ekspresi kondisi tidak valid di "{expr[pos:]}".', line, column)
        tok = match.group(1)
        pos = match.end()
        if tok in {'==', '!=', '(', ')'}:
            tokens.append((tok, tok))
        elif tok in {'and', 'or', 'not'}:
            tokens.append((tok.upper(), tok))
        elif tok in {'true', 'True'}:
            tokens.append(('LIT', True))
        elif tok in {'false', 'False'}:
            tokens.append(('LIT', False))
        elif (tok.startswith('"') and tok.endswith('"')) or (tok.startswith("'") and tok.endswith("'")):
            tokens.append(('LIT', _unescape_string_literal(tok[1:-1], line, column)))
        elif tok.lstrip('-').isdigit():
            digits = tok.lstrip('-')
            if len(digits) > 12:
                raise TemplateSyntaxError('Angka pada kondisi melebihi batas panjang yang didukung.', line, column)
            tokens.append(('LIT', int(tok)))
        elif _IDENT_RE.match(tok):
            tokens.append(('PATH', tok))
        else:
            raise TemplateSyntaxError(f'Token ekspresi "{tok}" tidak dikenali.', line, column)
    if not tokens:
        raise TemplateSyntaxError('Ekspresi kondisi tidak boleh kosong.', line, column)
    return tokens


class _Parser:
    def __init__(self, tokens: list[tuple[str, str, int, int]]) -> None:
        self.tokens = tokens
        self.index = 0
        self.node_count = 0

    def _bump_nodes(self, line: int, col: int) -> None:
        self.node_count += 1
        if self.node_count > MAX_AST_NODES:
            raise TemplateSyntaxError(
                f'Template terlalu kompleks (melebihi {MAX_AST_NODES} node).',
                line,
                col,
            )

    def parse(self, stop_tags: set[str] | None = None, depth: int = 0) -> tuple[list, tuple[str, int, int] | None]:
        if depth > MAX_NESTING_DEPTH:
            line, col = (self.tokens[self.index][2], self.tokens[self.index][3]) if self.index < len(self.tokens) else (1, 1)
            raise TemplateSyntaxError(f'Kedalaman blok melebihi batas maksimum ({MAX_NESTING_DEPTH}).', line, col)

        nodes: list = []
        stop_tags = stop_tags or set()

        while self.index < len(self.tokens):
            kind, value, line, col = self.tokens[self.index]
            if kind == 'TEXT':
                self.index += 1
                self._bump_nodes(line, col)
                nodes.append(_TextNode(value, line, col))
                continue
            if kind == 'VAR':
                self.index += 1
                if not value or not _IDENT_RE.match(value):
                    raise TemplateSyntaxError(f'Variabel "{value}" tidak valid.', line, col)
                self._bump_nodes(line, col)
                nodes.append(_VarNode(value, line, col))
                continue

            # TAG
            keyword = value.split(None, 1)[0] if value else ''
            if keyword in stop_tags:
                self.index += 1
                return nodes, (value, line, col)

            self.index += 1
            if keyword == 'for':
                nodes.append(self._parse_for(value, line, col, depth))
            elif keyword == 'if':
                nodes.append(self._parse_if(value, line, col, depth))
            elif keyword in {'empty', 'else', 'elif', 'endfor', 'endif'}:
                raise TemplateSyntaxError(f'Tag "{{% {keyword} %}}" tidak terduga.', line, col)
            else:
                raise TemplateSyntaxError(f'Tag "{{% {keyword} %}}" tidak didukung.', line, col)

        if stop_tags:
            expected = ', '.join(sorted(stop_tags))
            raise TemplateSyntaxError(f'Blok belum ditutup (mengharapkan {expected}).', 1, 1)
        return nodes, None

    def _parse_for(self, tag_text: str, line: int, col: int, depth: int) -> _ForNode:
        match = _FOR_RE.match(tag_text)
        if not match:
            raise TemplateSyntaxError('Sintaks loop harus berbentuk "{% for item in projects %}".', line, col)
        var_name, iterable_path = match.group(1), match.group(2)
        if var_name.startswith('_'):
            raise TemplateSyntaxError('Nama variabel loop tidak boleh diawali "_".', line, col)
        self._bump_nodes(line, col)
        body, end_tag = self.parse({'empty', 'else', 'endfor'}, depth + 1)
        empty_body: list = []
        if end_tag and end_tag[0].split(None, 1)[0] in {'empty', 'else'}:
            if end_tag[0].strip() not in {'empty', 'else'}:
                raise TemplateSyntaxError('Tag "{% empty %}" tidak menerima argumen.', end_tag[1], end_tag[2])
            empty_body, end_tag = self.parse({'endfor'}, depth + 1)
        if not end_tag or end_tag[0].strip() != 'endfor':
            raise TemplateSyntaxError('Blok "{% for %}" harus ditutup dengan "{% endfor %}".', line, col)
        return _ForNode(var_name, iterable_path, body, empty_body, line, col)

    def _parse_if(self, tag_text: str, line: int, col: int, depth: int) -> _IfNode:
        cond_expr = tag_text[2:].strip()
        cond_tokens = _tokenize_condition(cond_expr, line, col)
        self._bump_nodes(line, col)
        branches: list[_IfBranch] = []
        body, next_tag = self.parse({'elif', 'else', 'endif'}, depth + 1)
        branches.append(_IfBranch(cond_tokens, body, line, col))

        else_body: list = []
        while next_tag and next_tag[0].split(None, 1)[0] == 'elif':
            elif_text, elif_line, elif_col = next_tag
            elif_tokens = _tokenize_condition(elif_text[4:].strip(), elif_line, elif_col)
            elif_body, next_tag = self.parse({'elif', 'else', 'endif'}, depth + 1)
            branches.append(_IfBranch(elif_tokens, elif_body, elif_line, elif_col))

        if next_tag and next_tag[0].split(None, 1)[0] == 'else':
            if next_tag[0].strip() != 'else':
                raise TemplateSyntaxError('Tag "{% else %}" tidak menerima argumen.', next_tag[1], next_tag[2])
            else_body, next_tag = self.parse({'endif'}, depth + 1)

        if not next_tag or next_tag[0].strip() != 'endif':
            raise TemplateSyntaxError('Blok "{% if %}" harus ditutup dengan "{% endif %}".', line, col)
        return _IfNode(branches, else_body, line, col)


def _resolve_path(path: str, ctx: dict):
    parts = path.split('.')
    root = parts[0]
    if root.startswith('_') or root not in ctx:
        return None
    current = ctx[root]
    for seg in parts[1:]:
        if seg.startswith('_'):
            return None
        if isinstance(current, dict):
            if seg == 'length' and 'length' not in current:
                current = len(current)
            else:
                current = current.get(seg)
        elif isinstance(current, (list, tuple)):
            if seg == 'length':
                current = len(current)
            elif seg.isdigit() and len(seg) <= 9:
                idx = int(seg)
                current = current[idx] if 0 <= idx < len(current) else None
            else:
                return None
        else:
            return None
    return current


class _CondEvaluator:
    def __init__(self, tokens: list[tuple[str, object]], ctx: dict, line: int, col: int) -> None:
        self.tokens = tokens
        self.ctx = ctx
        self.line = line
        self.col = col
        self.pos = 0

    def evaluate(self) -> bool:
        val = self._parse_or()
        if self.pos < len(self.tokens):
            raise TemplateSyntaxError('Sintaks kondisi tidak lengkap.', self.line, self.col)
        return bool(val)

    def _peek(self) -> tuple[str, object] | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _parse_or(self):
        left = self._parse_and()
        while self._peek() and self._peek()[0] == 'OR':
            self.pos += 1
            right = self._parse_and()
            left = bool(left) or bool(right)
        return left

    def _parse_and(self):
        left = self._parse_not()
        while self._peek() and self._peek()[0] == 'AND':
            self.pos += 1
            right = self._parse_not()
            left = bool(left) and bool(right)
        return left

    def _parse_not(self):
        if self._peek() and self._peek()[0] == 'NOT':
            self.pos += 1
            return not bool(self._parse_not())
        return self._parse_cmp()

    def _parse_cmp(self):
        left = self._parse_primary()
        tok = self._peek()
        if tok and tok[0] in {'==', '!='}:
            op = tok[0]
            self.pos += 1
            right = self._parse_primary()
            return (left == right) if op == '==' else (left != right)
        return left

    def _parse_primary(self):
        tok = self._peek()
        if not tok:
            raise TemplateSyntaxError('Kondisi berakhir tiba-tiba.', self.line, self.col)
        kind, val = tok
        if kind == '(':
            self.pos += 1
            inner = self._parse_or()
            close = self._peek()
            if not close or close[0] != ')':
                raise TemplateSyntaxError('Tanda kurung kondisi belum ditutup.', self.line, self.col)
            self.pos += 1
            return inner
        if kind == 'LIT':
            self.pos += 1
            return val
        if kind == 'PATH':
            self.pos += 1
            return _resolve_path(str(val), self.ctx)
        raise TemplateSyntaxError(f'Token kondisi "{val}" tidak valid.', self.line, self.col)


def _compile_template(source: str) -> list:
    raw = source or ''
    if len(raw.encode('utf-8')) > MAX_TEMPLATE_BYTES:
        raise TemplateSyntaxError(
            f'Ukuran template HTML melebihi batas maksimum {MAX_TEMPLATE_BYTES // 1024} KB.',
            1,
            1,
        )
    tokens = _tokenize_source(raw)
    nodes, trailing = _Parser(tokens).parse()
    if trailing is not None:
        raise TemplateSyntaxError(f'Tag "{{% {trailing[0]} %}}" tidak terduga.', trailing[1], trailing[2])
    return nodes


def validate_project_template(source: str) -> list[dict]:
    """Validate template syntax and return a list of {message, line, column} error dicts."""
    try:
        _compile_template(source)
        return []
    except TemplateSyntaxError as exc:
        return [exc.to_dict()]


def _render_nodes(nodes: list, ctx: dict, state: dict, parts: list[str]) -> None:
    for node in nodes:
        if isinstance(node, _TextNode):
            _append_chunk(parts, state, node.text, node.line, node.column)
        elif isinstance(node, _VarNode):
            val = _resolve_path(node.path, ctx)
            if val is not None and not isinstance(val, (dict, list, tuple)):
                _append_chunk(parts, state, html.escape(str(val), quote=True), node.line, node.column)
        elif isinstance(node, _ForNode):
            seq = _resolve_path(node.iterable_path, ctx)
            items = list(seq) if isinstance(seq, (list, tuple)) else []
            if not items:
                _render_nodes(node.empty_body, ctx, state, parts)
                continue
            total = len(items)
            prev_had_var = node.var_name in ctx
            prev_var = ctx.get(node.var_name)
            prev_had_loop = 'forloop' in ctx
            prev_loop = ctx.get('forloop')
            try:
                for idx, item in enumerate(items):
                    state['iterations'] += 1
                    if state['iterations'] > MAX_LOOP_ITERATIONS:
                        raise TemplateRenderError(
                            f'Jumlah iterasi loop melebihi batas maksimum ({MAX_LOOP_ITERATIONS}).',
                            node.line,
                            node.column,
                        )
                    ctx[node.var_name] = item
                    ctx['forloop'] = {
                        'index': idx + 1,
                        'index0': idx,
                        'first': idx == 0,
                        'last': idx == total - 1,
                        'length': total,
                    }
                    _render_nodes(node.body, ctx, state, parts)
            finally:
                if prev_had_var:
                    ctx[node.var_name] = prev_var
                else:
                    ctx.pop(node.var_name, None)
                if prev_had_loop:
                    ctx['forloop'] = prev_loop
                else:
                    ctx.pop('forloop', None)
        elif isinstance(node, _IfNode):
            matched = False
            for branch in node.branches:
                if _CondEvaluator(branch.condition_tokens, ctx, branch.line, branch.column).evaluate():
                    _render_nodes(branch.body, ctx, state, parts)
                    matched = True
                    break
            if not matched:
                _render_nodes(node.else_body, ctx, state, parts)


def _append_chunk(parts: list[str], state: dict, chunk: str, line: int, column: int) -> None:
    if not chunk:
        return
    state['bytes'] += len(chunk.encode('utf-8'))
    if state['bytes'] > MAX_RENDERED_BYTES:
        raise TemplateRenderError(
            f'Hasil render HTML melebihi batas maksimum {MAX_RENDERED_BYTES // 1024} KB.',
            line,
            column,
        )
    parts.append(chunk)


def render_project_template(source: str, projects: list[dict]) -> str:
    """Compile and evaluate a projects-only template against allowlisted project dicts."""
    nodes = _compile_template(source)
    ctx = {'projects': list(projects or [])}
    state = {'iterations': 0, 'bytes': 0}
    parts: list[str] = []
    _render_nodes(nodes, ctx, state, parts)
    return ''.join(parts)
