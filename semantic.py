"""
PHASE 3: SEMANTIC ANALYZER for PyPhaseViz (Python subset).

Walks the AST with a symbol table that records, per variable:
  name, inferred type (int / float / str / bool / unknown), declaration line,
  kind (variable / loop variable), assignment count and whether it is read.

Checks:
  - use of undeclared variables
  - type mismatches on assignment and in expressions (numeric promotion
    int -> float is allowed; bool is distinct from int)
  - operator/operand compatibility (str + str ok, str - int error, ...)
  - builtin call arity and argument types (abs / min / max / int / float /
    str / len / input; range() only inside a for header)
  - break / continue outside a loop
  - range() step of literal 0
Warnings: division/modulo by a literal zero, variables assigned but never read.

Diagnostics are returned as structured data (self.diagnostics); the legacy
self.errors / self.warnings string lists are kept for compatibility.
Nothing in this module prints.
"""

import re

from ast_parser import (
    ProgramNode, AssignmentNode, AugAssignNode, PrintNode, IfNode,
    WhileNode, ForNode, BreakNode, ContinueNode, PassNode,
    BinaryOpNode, UnaryOpNode, CallNode,
    NumberNode, FloatNode, StringNode, BoolNode, VariableNode,
)

TEMP_NAME_RE = re.compile(r'^t\d+$')

BUILTIN_NAMES = ('abs', 'min', 'max', 'int', 'float', 'str', 'len', 'input')

NUMERIC = ('int', 'float')


def _is_numeric(t):
    return t in NUMERIC


def _result_type(op, lt, rt):
    """Type of `lt op rt`, or None if the combination is a type error."""
    if op in ('and', 'or'):
        if lt in NUMERIC + ('bool', 'unknown') and rt in NUMERIC + ('bool', 'unknown'):
            return 'bool'
        return None
    if op in ('==', '!=', '<', '<=', '>', '>='):
        if 'unknown' in (lt, rt):
            return 'bool'
        if _is_numeric(lt) and _is_numeric(rt):
            return 'bool'
        if lt == rt == 'str':
            return 'bool'
        if lt == rt == 'bool' and op in ('==', '!='):
            return 'bool'
        return None
    if lt == 'unknown' or rt == 'unknown':
        return 'float' if op == '/' else 'numeric?'
    if op == '+' and lt == rt == 'str':
        return 'str'
    if _is_numeric(lt) and _is_numeric(rt):
        if op == '/':
            return 'float'
        if lt == 'float' or rt == 'float':
            return 'float'
        return 'int'
    return None


class SymbolTable:
    """Maps variable name -> entry dict (legacy `symbols` dict API kept)."""

    def __init__(self):
        self.symbols = {}

    def declare(self, name, typ='unknown', line=0, kind='var'):
        if name in self.symbols:
            entry = self.symbols[name]
            entry['assignments'] += 1
            if entry['type'] == 'unknown' and typ != 'unknown':
                entry['type'] = typ
            return entry
        entry = {
            'name': name, 'type': typ, 'line': line, 'kind': kind,
            'assignments': 1, 'used': False,
        }
        self.symbols[name] = entry
        return entry

    def get(self, name):
        return self.symbols.get(name)

    def is_declared(self, name):
        return name in self.symbols

    def entries(self):
        return list(self.symbols.values())

    def __repr__(self):
        if not self.symbols:
            return "Symbol Table: (empty)"
        rows = ['Symbol Table:', f"{'Name':<16}{'Type':<10}{'Line':<6}Kind"]
        for e in self.symbols.values():
            rows.append(f"{e['name']:<16}{e['type']:<10}{e['line']:<6}{e['kind']}")
        return '\n'.join(rows)


class SemanticAnalyzer:
    def __init__(self):
        self.symbol_table = SymbolTable()
        self.errors = []
        self.warnings = []
        self.diagnostics = []
        self._loop_depth = 0

    # -- diagnostic helpers ----------------------------------------------------
    def _diag(self, level, message, node=None, line=None, column=0):
        line = line if line is not None else (getattr(node, 'line', 0) or 0)
        column = column or getattr(node, 'column', 0) or 0
        text = f"Line {line}: {message}" if line else message
        self.diagnostics.append({
            'level': level, 'message': message, 'text': text,
            'line': line, 'column': column, 'phase': 'Semantic Analysis',
        })
        if level == 'error':
            self.errors.append(text)
        else:
            self.warnings.append(text)

    def error(self, message, node=None, line=None):
        self._diag('error', message, node, line)
        return 'unknown'

    def warning(self, message, node=None, line=None):
        self._diag('warning', message, node, line)

    # -- entry point -------------------------------------------------------------
    def analyze(self, ast):
        self.visit(ast)
        for entry in self.symbol_table.entries():
            if entry['kind'] == 'var' and not entry['used'] and entry['assignments']:
                self.warning(
                    f"Variable '{entry['name']}' is assigned but never used",
                    line=entry['line'])
        return not self.errors

    def visit(self, node):
        method = getattr(self, f'visit_{type(node).__name__}', None)
        if method is None:
            self.error(f"Unsupported AST node '{type(node).__name__}'", node)
            return 'unknown'
        return method(node)

    def _visit_all(self, statements):
        for stmt in statements or []:
            self.visit(stmt)

    # -- statements ---------------------------------------------------------------
    def visit_ProgramNode(self, node):
        self._visit_all(node.statements)

    def _check_reserved(self, name, node):
        if TEMP_NAME_RE.match(name):
            self.error(
                f"Variable name '{name}' is reserved for compiler temporaries "
                f"(names like t0, t1, ... cannot be used)", node)

    def visit_AssignmentNode(self, node):
        rhs_type = self.visit(node.expression)
        self._check_reserved(node.variable_name, node)
        existing = self.symbol_table.get(node.variable_name)
        if existing is None:
            self.symbol_table.declare(node.variable_name, rhs_type,
                                      node.line, 'var')
        else:
            existing['assignments'] += 1
            cur = existing['type']
            if cur == 'unknown':
                existing['type'] = rhs_type
            elif rhs_type == 'unknown':
                pass
            elif cur == rhs_type:
                pass
            elif cur == 'int' and rhs_type == 'float':
                existing['type'] = 'float'
            else:
                self.error(
                    f"Type mismatch: cannot assign {rhs_type} value to "
                    f"variable '{node.variable_name}' of type {cur}", node)

    def visit_AugAssignNode(self, node):
        entry = self.symbol_table.get(node.variable_name)
        if entry is None:
            self.error(f"Variable '{node.variable_name}' used before declaration",
                       node)
            self.visit(node.expression)
            return
        entry['used'] = True
        rhs_type = self.visit(node.expression)
        result = _result_type(node.operator, entry['type'], rhs_type)
        if result is None:
            self.error(
                f"Operator '{node.operator}' cannot be applied to "
                f"{entry['type']} and {rhs_type}", node)
        elif result != 'numeric?' and result != entry['type']:
            if entry['type'] == 'int' and result == 'float':
                entry['type'] = 'float'

    def visit_PrintNode(self, node):
        for expr in node.expressions:
            self.visit(expr)

    def visit_IfNode(self, node):
        for cond, body in node.branches:
            self.visit(cond)
            self._visit_all(body)
        self._visit_all(node.orelse)

    def visit_WhileNode(self, node):
        self.visit(node.condition)
        self._loop_depth += 1
        self._visit_all(node.body)
        self._loop_depth -= 1

    def visit_ForNode(self, node):
        iterable = node.iterable
        if not (isinstance(iterable, CallNode) and iterable.function == 'range'):
            self.error("Only 'for <var> in range(...)' loops are supported", node)
            self._loop_depth += 1
            self._visit_all(node.body)
            self._loop_depth -= 1
            return
        args = iterable.arguments
        if not (1 <= len(args) <= 3):
            self.error(f"range() takes 1 to 3 arguments, got {len(args)}",
                       iterable)
        for a in args:
            t = self.visit(a)
            if t in ('float', 'str', 'bool'):
                self.error(f"range() arguments must be integers, got {t}", a)
        if len(args) == 3 and isinstance(args[2], NumberNode) and args[2].value == 0:
            self.error("range() step cannot be zero", args[2])
        self._check_reserved(node.variable_name, node)
        entry = self.symbol_table.get(node.variable_name)
        if entry is None:
            self.symbol_table.declare(node.variable_name, 'int', node.line,
                                      'loop_var')
        else:
            entry['assignments'] += 1
            entry['kind'] = 'loop_var'
            if entry['type'] not in ('int', 'unknown'):
                self.error(
                    f"Loop variable '{node.variable_name}' must be int, "
                    f"but it is declared as {entry['type']}", node)
            entry['type'] = 'int'
        self._loop_depth += 1
        self._visit_all(node.body)
        self._loop_depth -= 1

    def visit_BreakNode(self, node):
        if self._loop_depth == 0:
            self.error("'break' outside a loop", node)

    def visit_ContinueNode(self, node):
        if self._loop_depth == 0:
            self.error("'continue' outside a loop", node)

    def visit_PassNode(self, node):
        pass

    # -- expressions ---------------------------------------------------------------
    def visit_BinaryOpNode(self, node):
        lt = self.visit(node.left)
        rt = self.visit(node.right)
        if node.operator in ('/', '//', '%'):
            if isinstance(node.right, NumberNode) and node.right.value == 0:
                self.warning("Division by zero (literal)", node.right)
            if isinstance(node.right, FloatNode) and node.right.value == 0:
                self.warning("Division by zero (literal)", node.right)
        result = _result_type(node.operator, lt, rt)
        if result is None:
            self.error(
                f"Operator '{node.operator}' cannot be applied to "
                f"types {lt} and {rt}", node)
            return 'unknown'
        if result == 'numeric?':
            return 'int'
        return result

    def visit_UnaryOpNode(self, node):
        t = self.visit(node.operand)
        if node.operator == 'not':
            return 'bool'
        if t in NUMERIC + ('unknown',):
            return t
        self.error(f"Unary '{node.operator}' cannot be applied to type {t}", node)
        return 'unknown'

    def _check_call(self, node, name, arg_types):
        """Returns the result type of a builtin call, or 'unknown' on error."""
        n = len(arg_types)
        if name == 'abs':
            if n != 1:
                self.error(f"abs() takes exactly 1 argument, got {n}", node)
            elif arg_types[0] in ('str', 'bool'):
                self.error(f"abs() argument must be numeric, got {arg_types[0]}", node)
            return arg_types[0] if n == 1 and arg_types[0] in NUMERIC else 'unknown'
        if name in ('min', 'max'):
            if n < 1:
                self.error(f"{name}() needs at least 1 argument", node)
                return 'unknown'
            cats = {'num' if t in NUMERIC else t for t in arg_types if t != 'unknown'}
            if len(cats) > 1:
                self.error(f"{name}() arguments must all be the same kind "
                           f"(all numeric or all strings), got {arg_types}", node)
                return 'unknown'
            if cats == {'num'}:
                return 'float' if 'float' in arg_types else 'int'
            return 'str' if cats == {'str'} else 'unknown'
        if name == 'int':
            if n != 1:
                self.error(f"int() takes exactly 1 argument, got {n}", node)
                return 'unknown'
            if arg_types[0] == 'bool':
                self.error("int() cannot convert a bool (use int(True) is not "
                           "allowed in PyPhaseViz)", node)
            return 'int'
        if name == 'float':
            if n != 1:
                self.error(f"float() takes exactly 1 argument, got {n}", node)
                return 'unknown'
            return 'float'
        if name == 'str':
            if n != 1:
                self.error(f"str() takes exactly 1 argument, got {n}", node)
                return 'unknown'
            return 'str'
        if name == 'len':
            if n != 1:
                self.error(f"len() takes exactly 1 argument, got {n}", node)
                return 'unknown'
            if arg_types[0] not in ('str', 'unknown'):
                self.error(f"len() argument must be a string, got {arg_types[0]}",
                           node)
            return 'int'
        if name == 'input':
            if n > 1:
                self.error(f"input() takes 0 or 1 arguments, got {n}", node)
            if n == 1 and arg_types[0] not in ('str', 'unknown'):
                self.error("input() prompt must be a string", node)
            return 'str'
        return 'unknown'

    def visit_CallNode(self, node):
        arg_types = [self.visit(a) for a in node.arguments]
        if node.function == 'range':
            self.error("range() may only be used as 'for <var> in range(...)'",
                       node)
            return 'unknown'
        if node.function not in BUILTIN_NAMES:
            self.error(
                f"Call to '{node.function}()' is not supported: only the "
                f"builtin functions {', '.join(BUILTIN_NAMES)} are available "
                f"(user-defined functions are not part of the PyPhaseViz subset)",
                node)
            return 'unknown'
        return self._check_call(node, node.function, arg_types)

    def visit_NumberNode(self, node):
        return 'int'

    def visit_FloatNode(self, node):
        return 'float'

    def visit_StringNode(self, node):
        return 'str'

    def visit_BoolNode(self, node):
        return 'bool'

    def visit_VariableNode(self, node):
        entry = self.symbol_table.get(node.name)
        if entry is None:
            self.error(f"Variable '{node.name}' used before declaration", node)
            return 'unknown'
        entry['used'] = True
        return entry['type']


def demo_semantic_analyzer():
    from lexer import Lexer
    from ast_parser import Parser
    source = "x = 5\ny = x + 10\nprint(y)\n"
    ast = Parser(Lexer(source).tokenize()).parse()
    analyzer = SemanticAnalyzer()
    print("Valid:", analyzer.analyze(ast))
    print(analyzer.symbol_table)
