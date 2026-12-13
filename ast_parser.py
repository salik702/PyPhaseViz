"""
PHASE 2: PARSER (SYNTAX ANALYZER) for PyPhaseViz (Python subset).

Recursive-descent parser producing an AST. Grammar (EBNF):

    program        -> statement*
    statement      -> if_stmt | while_stmt | for_stmt | simple_stmt
    if_stmt        -> "if" expression ":" suite
                      ("elif" expression ":" suite)*
                      ["else" ":" suite]
    while_stmt     -> "while" expression ":" suite
    for_stmt       -> "for" ID "in" "range" "(" [expr ("," expr)*] ")" ":" suite
    suite          -> NEWLINE INDENT statement* DEDENT | simple_stmt
    simple_stmt    -> assignment | aug_assignment | print_stmt | call_stmt
                      | "break" | "continue" | "pass"
    assignment     -> ID "=" expression
    aug_assignment -> ID ("+="|"-="|"*="|"/="|"//="|"%=") expression
    print_stmt     -> "print" "(" [expression ("," expression)*] ")"
    expression     -> or_expr
    or_expr        -> and_expr ("or" and_expr)*
    and_expr       -> not_expr ("and" not_expr)*
    not_expr       -> "not" not_expr | comparison
    comparison     -> additive (("=="|"!="|"<"|"<="|">"|">=") additive)?
    additive       -> term (("+"|"-") term)*
    term           -> factor (("*"|"/"|"//"|"%") factor)*
    factor         -> ("-"|"+") factor | atom
    atom           -> NUMBER | FLOAT | STRING | BOOL | ID ["(" args ")"]
                      | "(" expression ")"

Statements end at NEWLINE, ";" or EOF/DEDENT (the original TinyLang
semicolon programs remain valid). Original node classes and constructor
signatures are preserved; new nodes were added for the extended language.
"""

from lexer import TokenType, decode_string_literal


GRAMMAR = """program        -> statement*
statement      -> if_stmt | while_stmt | for_stmt | simple_stmt
if_stmt        -> "if" expression ":" suite
                  ("elif" expression ":" suite)* ["else" ":" suite]
while_stmt     -> "while" expression ":" suite
for_stmt       -> "for" ID "in" "range" "(" [expr ("," expr)*] ")" ":" suite
suite          -> NEWLINE INDENT statement* DEDENT | simple_stmt
simple_stmt    -> assignment | aug_assignment | print_stmt | call_stmt
                  | "break" | "continue" | "pass"
assignment     -> ID "=" expression
aug_assignment -> ID ("+=" | "-=" | "*=" | "/=" | "//=" | "%=") expression
print_stmt     -> "print" "(" [expression ("," expression)*] ")"
expression     -> or_expr
or_expr        -> and_expr ("or" and_expr)*
and_expr       -> not_expr ("and" not_expr)*
not_expr       -> "not" not_expr | comparison
comparison     -> additive (("=="|"!="|"<"|"<="|">"|">=") additive)?
additive       -> term (("+"|"-") term)*
term           -> factor (("*"|"/"|"//"|"%") factor)*
factor         -> ("-"|"+") factor | atom
atom           -> NUMBER | FLOAT | STRING | BOOL | ID ["(" args ")"]
                  | "(" expression ")"
"""


class ParseError(Exception):
    def __init__(self, message, line=0, column=0, position=0, token=None):
        self.message = message
        self.line = line
        self.column = column
        self.position = position
        self.token = token
        loc = f"Line {line}, column {column}: " if line else ""
        super().__init__(f"Syntax error at {loc}{message}")


ParserError = ParseError


class ASTNode:
    def __init__(self, line=0, column=0):
        self.line = line
        self.column = column


class NumberNode(ASTNode):
    def __init__(self, value, line=0, column=0):
        super().__init__(line, column)
        self.value = int(value)

    def __repr__(self):
        return f"Number({self.value})"


class FloatNode(ASTNode):
    def __init__(self, value, line=0, column=0):
        super().__init__(line, column)
        self.value = float(value)

    def __repr__(self):
        return f"Float({self.value})"


class StringNode(ASTNode):
    def __init__(self, value, line=0, column=0):
        super().__init__(line, column)
        self.value = value

    def __repr__(self):
        return f"String({self.value!r})"


class BoolNode(ASTNode):
    def __init__(self, value, line=0, column=0):
        super().__init__(line, column)
        self.value = bool(value)

    def __repr__(self):
        return f"Bool({self.value})"


class VariableNode(ASTNode):
    def __init__(self, name, line=0, column=0):
        super().__init__(line, column)
        self.name = name

    def __repr__(self):
        return f"Var({self.name})"


class BinaryOpNode(ASTNode):
    def __init__(self, operator, left, right, line=0, column=0):
        super().__init__(line, column)
        self.operator = operator
        self.left = left
        self.right = right

    def __repr__(self):
        return f"BinOp({self.operator}, {self.left}, {self.right})"


class UnaryOpNode(ASTNode):
    def __init__(self, operator, operand, line=0, column=0):
        super().__init__(line, column)
        self.operator = operator
        self.operand = operand

    def __repr__(self):
        return f"UnaryOp({self.operator}, {self.operand})"


class CallNode(ASTNode):
    """Builtin call, e.g. abs(x), int(input()), range(...)."""
    def __init__(self, function, arguments, line=0, column=0):
        super().__init__(line, column)
        self.function = function
        self.arguments = list(arguments)

    def __repr__(self):
        args = ', '.join(str(a) for a in self.arguments)
        return f"Call({self.function}({args}))"


class AssignmentNode(ASTNode):
    def __init__(self, variable_name, expression, line=0, column=0):
        super().__init__(line, column)
        self.variable_name = variable_name
        self.expression = expression

    def __repr__(self):
        return f"Assign({self.variable_name} = {self.expression})"


class AugAssignNode(ASTNode):
    def __init__(self, variable_name, operator, expression, line=0, column=0):
        super().__init__(line, column)
        self.variable_name = variable_name
        self.operator = operator      # '+', '-', '*', '/', '//', '%'
        self.expression = expression

    def __repr__(self):
        return f"AugAssign({self.variable_name} {self.operator}= {self.expression})"


class PrintNode(ASTNode):
    """Accepts a single expression (legacy) or a list of expressions."""
    def __init__(self, expression, line=0, column=0):
        super().__init__(line, column)
        if isinstance(expression, (list, tuple)):
            self.expressions = list(expression)
        else:
            self.expressions = [expression]

    @property
    def expression(self):
        return self.expressions[0] if self.expressions else None

    def __repr__(self):
        return f"Print({self.expressions})"


class IfNode(ASTNode):
    def __init__(self, branches, orelse=None, line=0, column=0):
        super().__init__(line, column)
        self.branches = branches      # list of (condition, body list)
        self.orelse = orelse or []
        # convenience for simple if/else consumers
        self.condition = branches[0][0] if branches else None
        self.body = branches[0][1] if branches else []
        self.else_body = self.orelse

    def __repr__(self):
        return f"If({len(self.branches)} branch(es))"


class WhileNode(ASTNode):
    def __init__(self, condition, body, line=0, column=0):
        super().__init__(line, column)
        self.condition = condition
        self.body = body

    def __repr__(self):
        return f"While({self.condition})"


class ForNode(ASTNode):
    def __init__(self, variable_name, iterable, body, line=0, column=0):
        super().__init__(line, column)
        self.variable_name = variable_name
        self.variable = variable_name
        self.iterable = iterable      # CallNode('range', args)
        self.body = body

    def __repr__(self):
        return f"For({self.variable_name} in {self.iterable})"


class BreakNode(ASTNode):
    def __repr__(self):
        return "Break"


class ContinueNode(ASTNode):
    def __repr__(self):
        return "Continue"


class PassNode(ASTNode):
    def __repr__(self):
        return "Pass"


class ProgramNode(ASTNode):
    def __init__(self, statements, line=0, column=0):
        super().__init__(line, column)
        self.statements = statements

    def __repr__(self):
        return f"Program({len(self.statements)} statements)"


def ast_to_dict(node):
    """JSON-serializable AST for visualization."""
    if node is None:
        return None
    base = {'type': type(node).__name__, 'line': getattr(node, 'line', 0)}
    if isinstance(node, ProgramNode):
        base['children'] = [ast_to_dict(s) for s in node.statements]
    elif isinstance(node, AssignmentNode):
        base.update(name=node.variable_name, value=ast_to_dict(node.expression))
    elif isinstance(node, AugAssignNode):
        base.update(name=node.variable_name, operator=node.operator,
                    value=ast_to_dict(node.expression))
    elif isinstance(node, PrintNode):
        base['arguments'] = [ast_to_dict(e) for e in node.expressions]
    elif isinstance(node, IfNode):
        base['branches'] = [{'condition': ast_to_dict(c),
                             'body': [ast_to_dict(s) for s in b]}
                            for c, b in node.branches]
        base['orelse'] = [ast_to_dict(s) for s in node.orelse]
    elif isinstance(node, WhileNode):
        base.update(condition=ast_to_dict(node.condition),
                    body=[ast_to_dict(s) for s in node.body])
    elif isinstance(node, ForNode):
        base.update(variable=node.variable_name,
                    iterable=ast_to_dict(node.iterable),
                    body=[ast_to_dict(s) for s in node.body])
    elif isinstance(node, CallNode):
        base.update(function=node.function,
                    arguments=[ast_to_dict(a) for a in node.arguments])
    elif isinstance(node, BinaryOpNode):
        base.update(operator=node.operator, left=ast_to_dict(node.left),
                    right=ast_to_dict(node.right))
    elif isinstance(node, UnaryOpNode):
        base.update(operator=node.operator, operand=ast_to_dict(node.operand))
    elif isinstance(node, NumberNode):
        base['value'] = node.value
    elif isinstance(node, FloatNode):
        base['value'] = node.value
    elif isinstance(node, StringNode):
        base['value'] = node.value
    elif isinstance(node, BoolNode):
        base['value'] = node.value
    elif isinstance(node, VariableNode):
        base['name'] = node.name
    return base


AUG_ASSIGN_OPS = {
    TokenType.PLUS_ASSIGN: '+',
    TokenType.MINUS_ASSIGN: '-',
    TokenType.MULT_ASSIGN: '*',
    TokenType.DIV_ASSIGN: '/',
    TokenType.FLOORDIV_ASSIGN: '//',
    TokenType.MOD_ASSIGN: '%',
}

COMPARISON_OPS = {
    TokenType.EQ: '==', TokenType.NE: '!=', TokenType.LT: '<',
    TokenType.GT: '>', TokenType.LTE: '<=', TokenType.GTE: '>=',
}

TERMINATORS = (TokenType.NEWLINE, TokenType.SEMICOLON, TokenType.EOF,
               TokenType.DEDENT, TokenType.ELIF, TokenType.ELSE)


class Parser:
    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.position = 0
        self.current_token = self.tokens[0] if self.tokens else None
        self._last_suite_was_block = False
        self._expr_depth = 0     # parentheses / unary nesting guard
        self._block_depth = 0    # if/while/for nesting guard

    # -- token plumbing ------------------------------------------------------
    def error(self, message):
        tok = self.current_token
        line = tok.line if tok else 0
        col = tok.column if tok else 0
        pos = tok.position if tok else 0
        raise ParseError(message, line, col, pos, tok)

    def advance(self):
        self.position += 1
        if self.position < len(self.tokens):
            self.current_token = self.tokens[self.position]
        else:
            self.current_token = self.tokens[-1] if self.tokens else None

    def _peek(self, offset=1):
        p = self.position + offset
        return self.tokens[p] if p < len(self.tokens) else None

    def _at(self, ttype):
        return self.current_token is not None and self.current_token.type == ttype

    def expect(self, token_type):
        if self.current_token is None or self.current_token.type == TokenType.EOF:
            if token_type == TokenType.EOF:
                return self.current_token
            self.error(f"Expected {token_type.name}, but reached end of file")
        if self.current_token.type != token_type:
            got = self.current_token
            self.error(f"Expected {token_type.name}, got {got.type.name} "
                       f"('{got.value}')")
        token = self.current_token
        self.advance()
        return token

    def _skip_separators(self):
        while self.current_token is not None and self.current_token.type in (
                TokenType.NEWLINE, TokenType.SEMICOLON):
            self.advance()

    # -- program / statements --------------------------------------------------
    def parse_program(self):
        statements = self.parse_statements()
        self.expect(TokenType.EOF)
        return ProgramNode(statements)

    def parse_statements(self):
        statements = []
        while True:
            self._skip_separators()
            tok = self.current_token
            if tok is None or tok.type in (TokenType.EOF, TokenType.DEDENT,
                                           TokenType.ELIF, TokenType.ELSE):
                break
            self._last_suite_was_block = False
            stmt = self.parse_statement()
            was_block_compound = self._last_suite_was_block
            statements.append(stmt)
            tok = self.current_token
            if was_block_compound:
                continue  # the closing DEDENT already terminated the statement
            if tok is not None and tok.type not in TERMINATORS:
                self.error(f"Expected end of statement (newline or ';'), "
                           f"got {tok.type.name} ('{tok.value}')")
        return statements

    def parse_statement(self):
        tok = self.current_token
        t = tok.type
        if t == TokenType.IF:
            return self.parse_if_statement()
        if t == TokenType.WHILE:
            return self.parse_while_statement()
        if t == TokenType.FOR:
            return self.parse_for_statement()
        if t == TokenType.PRINT:
            return self.parse_print_statement()
        if t == TokenType.BREAK:
            self.advance()
            return BreakNode(tok.line, tok.column)
        if t == TokenType.CONTINUE:
            self.advance()
            return ContinueNode(tok.line, tok.column)
        if t == TokenType.PASS:
            self.advance()
            return PassNode(tok.line, tok.column)
        if t == TokenType.ID:
            return self.parse_id_statement()
        self.error(
            f"Unsupported or unexpected statement starting with "
            f"{t.name} ('{tok.value}'). Supported statements: assignment, "
            f"print(...), if/elif/else, while, for ... in range(...), "
            f"break, continue, pass")

    def parse_id_statement(self):
        id_tok = self.expect(TokenType.ID)
        name = id_tok.value
        tok = self.current_token
        if tok is not None and tok.type == TokenType.ASSIGN:
            self.advance()
            expr = self.parse_expression()
            return AssignmentNode(name, expr, id_tok.line, id_tok.column)
        if tok is not None and tok.type in AUG_ASSIGN_OPS:
            op = AUG_ASSIGN_OPS[tok.type]
            self.advance()
            expr = self.parse_expression()
            return AugAssignNode(name, op, expr, id_tok.line, id_tok.column)
        if tok is not None and tok.type == TokenType.LPAREN:
            args = self.parse_call_arguments()
            return CallNode(name, args, id_tok.line, id_tok.column)
        self.error(
            f"Expected '=', augmented assignment or '(' after '{name}'. "
            f"Unsupported statement (function definitions, classes, imports "
            f"and other Python features are not part of the PyPhaseViz subset)")

    def parse_call_arguments(self):
        self.expect(TokenType.LPAREN)
        args = []
        if not self._at(TokenType.RPAREN):
            args.append(self.parse_expression())
            while self._at(TokenType.COMMA):
                self.advance()
                args.append(self.parse_expression())
        self.expect(TokenType.RPAREN)
        return args

    def parse_print_statement(self):
        tok = self.expect(TokenType.PRINT)
        args = self.parse_call_arguments()
        return PrintNode(args, tok.line, tok.column)

    def parse_suite(self):
        self.expect(TokenType.COLON)
        if self._at(TokenType.NEWLINE):
            self._last_suite_was_block = True
            self._block_depth += 1
            if self._block_depth > 100:
                self.error("Blocks are nested too deeply (maximum 100 levels)")
            self.advance()
            self._skip_separators_after_newline()
            if not self._at(TokenType.INDENT):
                self.error("Expected an indented block after ':'")
            self.advance()
            body = self.parse_statements()
            self.expect(TokenType.DEDENT)
            self._block_depth -= 1
            self._last_suite_was_block = True
            return body
        # inline suite on the same line, e.g.  if x > 0: print(x)
        self._last_suite_was_block = False
        return [self.parse_statement()]

    def _skip_separators_after_newline(self):
        while self.current_token is not None and self.current_token.type == TokenType.NEWLINE:
            self.advance()

    def parse_if_statement(self):
        tok = self.expect(TokenType.IF)
        branches = []
        cond = self.parse_expression()
        body = self.parse_suite()
        branches.append((cond, body))
        while self._at(TokenType.ELIF):
            self.advance()
            c = self.parse_expression()
            b = self.parse_suite()
            branches.append((c, b))
        orelse = []
        if self._at(TokenType.ELSE):
            self.advance()
            orelse = self.parse_suite()
        return IfNode(branches, orelse, tok.line, tok.column)

    def parse_while_statement(self):
        tok = self.expect(TokenType.WHILE)
        cond = self.parse_expression()
        body = self.parse_suite()
        return WhileNode(cond, body, tok.line, tok.column)

    def parse_for_statement(self):
        tok = self.expect(TokenType.FOR)
        var_tok = self.expect(TokenType.ID)
        self.expect(TokenType.IN)
        if not (self._at(TokenType.ID) and self.current_token.value == 'range'):
            self.error("Only 'for <var> in range(...)' loops are supported "
                       "in PyPhaseViz")
        self.advance()
        args = self.parse_call_arguments()
        body = self.parse_suite()
        iterable = CallNode('range', args, tok.line, tok.column)
        return ForNode(var_tok.value, iterable, body, tok.line, tok.column)

    # -- expressions (precedence climbing) ------------------------------------
    def parse_expression(self):
        return self.parse_or()

    def parse_or(self):
        node = self.parse_and()
        while self._at(TokenType.OR):
            tok = self.current_token
            self.advance()
            right = self.parse_and()
            node = BinaryOpNode('or', node, right, tok.line, tok.column)
        return node

    def parse_and(self):
        node = self.parse_not()
        while self._at(TokenType.AND):
            tok = self.current_token
            self.advance()
            right = self.parse_not()
            node = BinaryOpNode('and', node, right, tok.line, tok.column)
        return node

    def parse_not(self):
        if self._at(TokenType.NOT):
            tok = self.current_token
            self.advance()
            operand = self.parse_not()
            return UnaryOpNode('not', operand, tok.line, tok.column)
        return self.parse_comparison()

    def parse_comparison(self):
        node = self.parse_additive()
        tok = self.current_token
        if tok is not None and tok.type in COMPARISON_OPS:
            op = COMPARISON_OPS[tok.type]
            self.advance()
            right = self.parse_additive()
            node = BinaryOpNode(op, node, right, tok.line, tok.column)
            tok2 = self.current_token
            if tok2 is not None and tok2.type in COMPARISON_OPS:
                self.error("Chained comparisons are not supported "
                           "(write 'a < b and b < c' instead)")
        return node

    def parse_additive(self):
        node = self.parse_term()
        while self.current_token is not None and self.current_token.type in (
                TokenType.PLUS, TokenType.MINUS):
            tok = self.current_token
            self.advance()
            right = self.parse_term()
            node = BinaryOpNode(tok.value, node, right, tok.line, tok.column)
        return node

    def parse_term(self):
        node = self.parse_factor()
        while self.current_token is not None and self.current_token.type in (
                TokenType.MULTIPLY, TokenType.DIVIDE,
                TokenType.FLOORDIV, TokenType.MOD):
            tok = self.current_token
            self.advance()
            right = self.parse_factor()
            node = BinaryOpNode(tok.value, node, right, tok.line, tok.column)
        return node

    def parse_factor(self):
        tok = self.current_token
        if tok is not None and tok.type in (TokenType.MINUS, TokenType.PLUS):
            self._expr_depth += 1
            if self._expr_depth > 100:
                self.error("Expression is nested too deeply "
                           "(maximum 100 levels of parentheses/unary operators)")
            self.advance()
            operand = self.parse_factor()
            self._expr_depth -= 1
            op = 'uminus' if tok.type == TokenType.MINUS else 'uplus'
            return UnaryOpNode(op, operand, tok.line, tok.column)
        return self.parse_atom()

    def parse_atom(self):
        tok = self.current_token
        if tok is None:
            self.error("Expected an expression, but reached end of file")
        t = tok.type
        if t == TokenType.NUMBER:
            self.advance()
            return NumberNode(tok.value, tok.line, tok.column)
        if t == TokenType.FLOAT:
            self.advance()
            return FloatNode(tok.value, tok.line, tok.column)
        if t == TokenType.STRING:
            self.advance()
            return StringNode(decode_string_literal(tok.value), tok.line, tok.column)
        if t == TokenType.BOOL:
            self.advance()
            return BoolNode(tok.value == 'True', tok.line, tok.column)
        if t == TokenType.ID:
            self.advance()
            if self._at(TokenType.LPAREN):
                args = self.parse_call_arguments()
                return CallNode(tok.value, args, tok.line, tok.column)
            return VariableNode(tok.value, tok.line, tok.column)
        if t == TokenType.LPAREN:
            self._expr_depth += 1
            if self._expr_depth > 100:
                self.error("Expression is nested too deeply "
                           "(maximum 100 levels of parentheses/unary operators)")
            self.advance()
            node = self.parse_expression()
            self._expr_depth -= 1
            self.expect(TokenType.RPAREN)
            return node
        self.error(f"Expected a number, string, variable or '(', "
                   f"got {t.name} ('{tok.value}')")

    def parse(self):
        return self.parse_program()


def print_ast(node, indent=0):
    prefix = "  " * indent
    if isinstance(node, ProgramNode):
        print(f"{prefix}Program:")
        for stmt in node.statements:
            print_ast(stmt, indent + 1)
    elif isinstance(node, AssignmentNode):
        print(f"{prefix}Assignment: {node.variable_name} =")
        print_ast(node.expression, indent + 1)
    elif isinstance(node, AugAssignNode):
        print(f"{prefix}AugAssign: {node.variable_name} {node.operator}=")
        print_ast(node.expression, indent + 1)
    elif isinstance(node, PrintNode):
        print(f"{prefix}Print:")
        for e in node.expressions:
            print_ast(e, indent + 1)
    elif isinstance(node, IfNode):
        for i, (cond, body) in enumerate(node.branches):
            label = "If" if i == 0 else "Elif"
            print(f"{prefix}{label}:")
            print_ast(cond, indent + 1)
            for s in body:
                print_ast(s, indent + 1)
        if node.orelse:
            print(f"{prefix}Else:")
            for s in node.orelse:
                print_ast(s, indent + 1)
    elif isinstance(node, WhileNode):
        print(f"{prefix}While:")
        print_ast(node.condition, indent + 1)
        for s in node.body:
            print_ast(s, indent + 1)
    elif isinstance(node, ForNode):
        print(f"{prefix}For: {node.variable_name} in range(...)")
        for s in node.body:
            print_ast(s, indent + 1)
    elif isinstance(node, BinaryOpNode):
        print(f"{prefix}BinaryOp: {node.operator}")
        print_ast(node.left, indent + 1)
        print_ast(node.right, indent + 1)
    elif isinstance(node, UnaryOpNode):
        print(f"{prefix}UnaryOp: {node.operator}")
        print_ast(node.operand, indent + 1)
    elif isinstance(node, CallNode):
        print(f"{prefix}Call: {node.function}")
        for a in node.arguments:
            print_ast(a, indent + 1)
    elif isinstance(node, NumberNode):
        print(f"{prefix}Number: {node.value}")
    elif isinstance(node, FloatNode):
        print(f"{prefix}Float: {node.value}")
    elif isinstance(node, StringNode):
        print(f"{prefix}String: {node.value!r}")
    elif isinstance(node, BoolNode):
        print(f"{prefix}Bool: {node.value}")
    elif isinstance(node, VariableNode):
        print(f"{prefix}Variable: {node.name}")
    elif isinstance(node, BreakNode):
        print(f"{prefix}Break")
    elif isinstance(node, ContinueNode):
        print(f"{prefix}Continue")
    elif isinstance(node, PassNode):
        print(f"{prefix}Pass")
    else:
        print(f"{prefix}{node!r}")


def demo_parser():
    from lexer import Lexer
    source_code = "x = 5\nif x > 3:\n    print(x)\n"
    tokens = Lexer(source_code).tokenize()
    ast = Parser(tokens).parse()
    print_ast(ast)
