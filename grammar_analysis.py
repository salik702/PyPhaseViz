"""
GRAMMAR EXPLORER SUPPORT: structured productions + FIRST/FOLLOW + derivation.

The parser in ast_parser.py is a hand-written recursive-descent (LL) parser:
one parse_* method per non-terminal, precedence encoded by stratification
(expression -> or -> and -> not -> comparison -> additive -> term -> factor
-> atom). Because the parser is written directly (not table-generated), there
is no predictive parsing table to display; instead this module exposes the
grammar in plain CFG form so FIRST/FOLLOW sets can be *computed* by the
standard fixed-point algorithms below.

PRODUCTIONS here are the EBNF grammar from ast_parser.GRAMMAR with repetition
(*), optionals ([]) and alternation-of-terminals flattened into ordinary CFG
productions (e.g. `additive -> term (("+"|"-") term)*` becomes
`additive -> term add_tail`, `add_tail -> "+" term add_tail | "-" term
add_tail | eps`). Nothing is hardcoded: FIRST/FOLLOW are derived from these
productions at import time by `compute_first` / `compute_follow`.

Terminal convention: symbols in double quotes are literal terminals
('"+"'); bare uppercase words (NUMBER, ID, NEWLINE, INDENT, DEDENT, STRING,
FLOAT, BOOL) are token-class terminals from lexer.py. An empty alternative
(list) denotes epsilon.
"""

EPSILON = 'ε'

# lhs -> list of alternatives; each alternative is a list of symbols.
PRODUCTIONS = {
    'program': [['statement', 'program'], []],
    'statement': [['if_stmt'], ['while_stmt'], ['for_stmt'], ['simple_stmt']],
    'if_stmt': [['"if"', 'expression', '":"', 'suite', 'if_tail']],
    'if_tail': [['"elif"', 'expression', '":"', 'suite', 'if_tail'],
                ['"else"', '":"', 'suite'], []],
    'while_stmt': [['"while"', 'expression', '":"', 'suite']],
    'for_stmt': [['"for"', 'ID', '"in"', '"range"', '"("', 'call_args', '")"', '":"', 'suite']],
    'suite': [['NEWLINE', 'INDENT', 'statement', 'program', 'DEDENT'],
              ['simple_stmt']],
    'simple_stmt': [['assignment'], ['aug_assignment'], ['print_stmt'],
                    ['call_stmt'], ['"break"'], ['"continue"'], ['"pass"']],
    'assignment': [['ID', '"="', 'expression']],
    'aug_assignment': [['ID', 'aug_op', 'expression']],
    'aug_op': [['"+="'], ['"-="'], ['"*="'], ['"/="'], ['"//="'], ['"%="']],
    'print_stmt': [['"print"', '"("', 'call_args', '")"']],
    'call_stmt': [['ID', '"("', 'call_args', '")"']],
    'call_args': [['expression', 'args_tail'], []],
    'args_tail': [['","', 'expression', 'args_tail'], []],
    'expression': [['or_expr']],
    'or_expr': [['and_expr', 'or_tail']],
    'or_tail': [['"or"', 'and_expr', 'or_tail'], []],
    'and_expr': [['not_expr', 'and_tail']],
    'and_tail': [['"and"', 'not_expr', 'and_tail'], []],
    'not_expr': [['"not"', 'not_expr'], ['comparison']],
    'comparison': [['additive', 'comp_tail']],
    'comp_tail': [['comp_op', 'additive'], []],
    'comp_op': [['"=="'], ['"!="'], ['"<"'], ['"<="'], ['">"'], ['">="']],
    'additive': [['term', 'add_tail']],
    'add_tail': [['"+"', 'term', 'add_tail'], ['"-"', 'term', 'add_tail'], []],
    'term': [['factor', 'mul_tail']],
    'mul_tail': [['"*"', 'factor', 'mul_tail'], ['"/"', 'factor', 'mul_tail'],
                 ['"//"', 'factor', 'mul_tail'], ['"%"', 'factor', 'mul_tail'], []],
    'factor': [['"-"', 'factor'], ['"+"', 'factor'], ['atom']],
    'atom': [['NUMBER'], ['FLOAT'], ['STRING'], ['BOOL'], ['ID', 'atom_tail']],
    'atom_tail': [['"("', 'call_args', '")"'], []],
}

START_SYMBOL = 'program'

PARSING_STRATEGY = (
    'Hand-written recursive-descent (LL) parser: each non-terminal has a '
    'matching parse_* method in ast_parser.py and one token of lookahead '
    'decides most choices (e.g. the parse_id_statement lookahead distinguishes '
    'assignment "=", augmented assignment, and call "(" after an ID). Operator '
    'precedence and left-associativity come from stratification — a chain of '
    'methods from loosest to tightest binding (expression -> or -> and -> not '
    '-> comparison -> additive -> term -> factor -> atom) — not from a '
    'generated predictive table, so no LL(1) table is shown. Indentation is '
    'handled by the lexer, which emits INDENT/DEDENT tokens (suite productions).'
)

PRECEDENCE = [
    {'level': 7, 'construct': 'or', 'symbols': 'or', 'associativity': 'left'},
    {'level': 6, 'construct': 'and', 'symbols': 'and', 'associativity': 'left'},
    {'level': 5, 'construct': 'not (unary)', 'symbols': 'not', 'associativity': 'right'},
    {'level': 4, 'construct': 'comparisons', 'symbols': '==  !=  <  <=  >  >=', 'associativity': 'non-associative (chained comparisons are rejected)'},
    {'level': 3, 'construct': 'additive', 'symbols': '+  -', 'associativity': 'left'},
    {'level': 2, 'construct': 'multiplicative', 'symbols': '*  /  //  %', 'associativity': 'left'},
    {'level': 1, 'construct': 'unary minus/plus', 'symbols': '-  + (prefix)', 'associativity': 'right'},
    {'level': 0, 'construct': 'atoms & calls', 'symbols': 'literals, variables, calls, parentheses', 'associativity': 'n/a'},
]


def nonterminals():
    return sorted(PRODUCTIONS.keys())


def terminals():
    terms = set()
    for alts in PRODUCTIONS.values():
        for alt in alts:
            for sym in alt:
                if sym not in PRODUCTIONS:
                    terms.add(sym)
    return sorted(terms)


def _first_of_sequence(seq, first):
    """FIRST set of a symbol sequence, given current FIRST sets."""
    out = set()
    for sym in seq:
        if sym in PRODUCTIONS:
            out |= (first[sym] - {EPSILON})
            if EPSILON not in first[sym]:
                return out
        else:
            out.add(sym)
            return out
    out.add(EPSILON)
    return out


def compute_first(productions=None):
    productions = productions or PRODUCTIONS
    first = {nt: set() for nt in productions}
    changed = True
    while changed:
        changed = False
        for lhs, alts in productions.items():
            for alt in alts:
                add = _first_of_sequence(alt, first)
                if not add <= first[lhs]:
                    first[lhs] |= add
                    changed = True
    return first


def compute_follow(productions=None, start=START_SYMBOL):
    productions = productions or PRODUCTIONS
    first = compute_first(productions)
    follow = {nt: set() for nt in productions}
    follow[start].add('$')
    changed = True
    while changed:
        changed = False
        for lhs, alts in productions.items():
            for alt in alts:
                for i, sym in enumerate(alt):
                    if sym not in productions:
                        continue
                    tail_first = _first_of_sequence(alt[i + 1:], first)
                    add = tail_first - {EPSILON}
                    if EPSILON in tail_first:
                        add |= follow[lhs]
                    if not add <= follow[sym]:
                        follow[sym] |= add
                        changed = True
    return follow


FIRST_SETS = compute_first()
FOLLOW_SETS = compute_follow()


def productions_as_text():
    lines = []
    for lhs in sorted(PRODUCTIONS.keys()):
        alts = []
        for alt in PRODUCTIONS[lhs]:
            alts.append(' '.join(alt) if alt else EPSILON)
        lines.append(f"{lhs} -> " + ' | '.join(alts))
    return lines


def grammar_summary():
    return {
        'productions': {k: [(' '.join(a) if a else EPSILON) for a in v]
                        for k, v in PRODUCTIONS.items()},
        'production_lines': productions_as_text(),
        'nonterminals': nonterminals(),
        'terminals': terminals(),
        'first': {k: sorted(v) for k, v in FIRST_SETS.items()},
        'follow': {k: sorted(v) for k, v in FOLLOW_SETS.items()},
        'nullable': sorted(nt for nt, s in FIRST_SETS.items() if EPSILON in s),
        'start': START_SYMBOL,
        'strategy': PARSING_STRATEGY,
        'precedence': PRECEDENCE,
    }


# ---------------------------------------------------------------------------
# Leftmost derivation for a single expression AST (from the real parser)
# ---------------------------------------------------------------------------

_CMP_OPS = {'==', '!=', '<', '<=', '>', '>='}
_ADD_OPS = {'+', '-'}
_MUL_OPS = {'*', '/', '//', '%'}


def _is_binary(node, ops=None):
    return (isinstance(node, dict) and node.get('type') == 'BinaryOpNode'
            and (ops is None or node.get('operator') in ops))


def _literal_text(node):
    t = node.get('type')
    if t == 'StringNode':
        return '"%s"' % node.get('value', '')
    if t == 'BoolNode':
        return 'True' if node.get('value') else 'False'
    return str(node.get('value'))


def node_text(node):
    """Reconstruct the (whitespace-normalized) source text of an expr AST."""
    if not isinstance(node, dict):
        return ''
    t = node.get('type')
    if t == 'VariableNode':
        return str(node.get('name', ''))
    if t in ('NumberNode', 'FloatNode', 'StringNode', 'BoolNode'):
        return _literal_text(node)
    if t == 'BinaryOpNode':
        return f"{node_text(node.get('left'))} {node.get('operator')} {node_text(node.get('right'))}"
    if t == 'UnaryOpNode':
        op = node.get('operator')
        operand = node_text(node.get('operand'))
        if op == 'uminus':
            return f"-{operand}"
        if op == 'uplus':
            return f"+{operand}"
        return f"{op} {operand}"
    if t == 'CallNode':
        args = ', '.join(node_text(a) for a in node.get('arguments', []))
        return f"{node.get('function')}({args})"
    return ''


def _expand(sym, node):
    """One leftmost-derivation step for non-terminal `sym` over AST `node`.

    Returns a list of form elements: ('nt', name, node) or ('t', text).
    Tail symbols (or_tail, and_tail, ...) carry the not-yet-expanded rest of
    a left-associative chain as their node.
    """
    def nt(name, nd):
        return ('nt', name, nd)

    def t(text):
        return ('t', text, None)

    if sym == 'expression':
        return [nt('or_expr', node)]
    if sym == 'or_expr':
        if _is_binary(node, {'or'}):
            return [nt('and_expr', node['left']), t('or'), nt('or_tail', node)]
        return [nt('and_expr', node)]
    if sym == 'or_tail':
        if _is_binary(node, {'or'}):
            return [nt('and_expr', node['right']), nt('or_tail', None)]
        return []
    if sym == 'and_expr':
        if _is_binary(node, {'and'}):
            return [nt('not_expr', node['left']), t('and'), nt('and_tail', node)]
        return [nt('not_expr', node)]
    if sym == 'and_tail':
        if _is_binary(node, {'and'}):
            return [nt('not_expr', node['right']), nt('and_tail', None)]
        return []
    if sym == 'not_expr':
        if isinstance(node, dict) and node.get('type') == 'UnaryOpNode' \
                and node.get('operator') == 'not':
            return [t('not'), nt('not_expr', node.get('operand'))]
        return [nt('comparison', node)]
    if sym == 'comparison':
        if _is_binary(node, _CMP_OPS):
            return [nt('additive', node['left']), t(node['operator']),
                    nt('additive', node['right'])]
        return [nt('additive', node)]
    if sym == 'additive':
        if _is_binary(node, _ADD_OPS):
            return [nt('term', node['left']), nt('add_tail', node)]
        return [nt('term', node)]
    if sym == 'add_tail':
        if _is_binary(node, _ADD_OPS):
            return [t(node['operator']), nt('term', node['right']),
                    nt('add_tail', None)]
        return []
    if sym == 'term':
        if _is_binary(node, _MUL_OPS):
            return [nt('factor', node['left']), nt('mul_tail', node)]
        return [nt('factor', node)]
    if sym == 'mul_tail':
        if _is_binary(node, _MUL_OPS):
            return [t(node['operator']), nt('factor', node['right']),
                    nt('mul_tail', None)]
        return []
    if sym == 'factor':
        if isinstance(node, dict) and node.get('type') == 'UnaryOpNode' \
                and node.get('operator') in ('uminus', 'uplus'):
            sign = '-' if node['operator'] == 'uminus' else '+'
            return [t(sign), nt('factor', node.get('operand'))]
        return [nt('atom', node)]
    if sym == 'atom':
        tname = node.get('type') if isinstance(node, dict) else ''
        if tname == 'VariableNode':
            return [t(str(node.get('name', ''))), nt('atom_tail', node)]
        if tname == 'CallNode':
            elems = [t(str(node.get('function', ''))), nt('atom_tail', node)]
            return elems
        if tname in ('NumberNode', 'FloatNode', 'StringNode', 'BoolNode'):
            return [t(_literal_text(node))]
        return [t(node_text(node))]
    if sym == 'atom_tail':
        if isinstance(node, dict) and node.get('type') == 'CallNode':
            elems = [t('(')]
            for i, arg in enumerate(node.get('arguments', [])):
                if i:
                    elems.append(t(','))
                elems.append(nt('expression', arg))
            elems.append(t(')'))
            return elems
        return []
    return [t(sym)]


def _form_text(form):
    parts = []
    for kind, payload, _node in form:
        parts.append(payload)
    text = ' '.join(parts)
    return text.replace(' ( ', '(').replace(' , ', ', ').replace(' )', ')')


def derivation_steps(expr_ast):
    """Leftmost derivation of an expression AST dict, step by step."""
    form = [('nt', 'expression', expr_ast)]
    steps = [_form_text(form)]
    for _ in range(1000):
        idx = next((i for i, e in enumerate(form) if e[0] == 'nt'), None)
        if idx is None:
            break
        _kind, sym, node = form[idx]
        form = form[:idx] + _expand(sym, node) + form[idx + 1:]
        steps.append(_form_text(form))
    return steps


def explore_expression(expression):
    """Parse `expression` with the real parser; return AST + derivation.

    The expression is wrapped as the RHS of an assignment so the existing
    program parser handles it (the Grammar Explorer works on expressions).
    Raises ValueError with a friendly message on lexical/syntax errors.
    """
    from lexer import Lexer, LexicalError
    from ast_parser import Parser, ParseError, ast_to_dict

    source = f"__result = {expression}\n"
    try:
        tokens = Lexer(source).tokenize()
    except LexicalError as exc:
        msgs = '; '.join(e['message'] for e in exc.errors) or 'Lexical error'
        raise ValueError(msgs)
    try:
        ast = Parser(tokens).parse()
    except ParseError as exc:
        raise ValueError(exc.message)
    program = ast_to_dict(ast)
    expr = program['children'][0]['value']
    return {
        'expression': expression,
        'ast': expr,
        'derivation': derivation_steps(expr),
        'text': node_text(expr),
    }
