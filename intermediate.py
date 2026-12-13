"""
PHASE 4: INTERMEDIATE CODE GENERATION (Three-Address Code) for PyPhaseViz.

Every AST node is lowered to flat TAC instructions. Supported forms:
  t1 = a + b            (binary ops incl. comparisons, //, %)
  t2 = -a | not a       (unary)
  x = t1                (copy / assignment)
  t3 = call abs(t1)     (builtin calls)
  print a, b            (print with 0+ arguments)
  L1:                   (label)
  goto L1
  if_false t1 goto L2   (conditional jump, used for if/while/for and
  if_true  t1 goto L2    short-circuit and/or via labels)

Structured fields (result/arg1/op/arg2/label/args) are kept alongside the
readable text so the optimizer, code generator and interpreter never have
to re-parse strings. Variable names matching t<digits> are reserved for
temporaries (enforced in semantic analysis), so temps cannot collide.
"""

from ast_parser import (
    ProgramNode, AssignmentNode, AugAssignNode, PrintNode, IfNode,
    WhileNode, ForNode, BreakNode, ContinueNode, PassNode,
    BinaryOpNode, UnaryOpNode, CallNode,
    NumberNode, FloatNode, StringNode, BoolNode, VariableNode,
)


def format_literal(value):
    if isinstance(value, bool):
        return 'True' if value else 'False'
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return repr(value)
    return str(value)


class TACInstruction:
    def __init__(self, result, arg1, op, arg2, label=None, args=None, line=0):
        self.result = result
        self.arg1 = arg1
        self.op = op
        self.arg2 = arg2
        self.label = label
        self.args = list(args) if args is not None else None
        self.line = line

    def copy(self):
        return TACInstruction(self.result, self.arg1, self.op, self.arg2,
                              label=self.label,
                              args=list(self.args) if self.args is not None else None,
                              line=self.line)

    def __repr__(self):
        if self.op == 'label':
            return f"{self.result}:"
        if self.op == 'goto':
            return f"goto {self.label}"
        if self.op in ('if_false', 'if_true'):
            return f"{self.op} {self.arg1} goto {self.label}"
        if self.op == 'print':
            vals = self.args if self.args is not None else [self.arg1]
            return "print" + (" " + ", ".join(str(v) for v in vals) if vals else "")
        if self.op == 'call':
            vals = self.args if self.args is not None else []
            call = f"call {self.arg1}({', '.join(str(v) for v in vals)})"
            return f"{self.result} = {call}" if self.result else call
        if self.op == 'uminus':
            return f"{self.result} = -{self.arg1}"
        if self.op == 'not':
            return f"{self.result} = not {self.arg1}"
        if self.op is None:
            return f"{self.result} = {self.arg1}"
        return f"{self.result} = {self.arg1} {self.op} {self.arg2}"


class IntermediateCodeGenerator:
    def __init__(self):
        self.instructions = []
        self.temp_counter = 0
        self.label_counter = 0
        self._loop_stack = []   # [{'break': label, 'continue': label}]

    def new_temp(self):
        name = f"t{self.temp_counter}"
        self.temp_counter += 1
        return name

    def new_label(self):
        name = f"L{self.label_counter}"
        self.label_counter += 1
        return name

    def emit(self, result, arg1, op, arg2, label=None, args=None, line=0):
        instr = TACInstruction(result, arg1, op, arg2, label=label,
                               args=args, line=line)
        self.instructions.append(instr)
        return instr

    def generate(self, ast):
        self.visit(ast)
        return self.instructions

    def visit(self, node):
        method = getattr(self, f'visit_{type(node).__name__}', None)
        if method is None:
            raise Exception(f"No TAC generation for {type(node).__name__}")
        return method(node)

    def _visit_all(self, statements):
        for stmt in statements or []:
            self.visit(stmt)

    def _coerce_bool(self, value, line=0):
        if value in ('True', 'False'):
            return value
        if value is None:
            return 'False'
        # numeric/string literal -> known truthiness
        try:
            parsed = _parse_literal(value)
        except Exception:
            parsed = None
        if parsed is not _NO_LITERAL:
            return 'True' if _truthy(parsed) else 'False'
        t = self.new_temp()
        inner = self.new_temp()
        self.emit(inner, value, 'not', None, line=line)
        self.emit(t, inner, 'not', None, line=line)
        return t

    # -- statements -------------------------------------------------------------
    def visit_ProgramNode(self, node):
        self._visit_all(node.statements)

    def visit_AssignmentNode(self, node):
        value = self.visit(node.expression)
        self.emit(node.variable_name, value, None, None, line=node.line)

    def visit_AugAssignNode(self, node):
        rhs = self.visit(node.expression)
        t = self.new_temp()
        self.emit(t, node.variable_name, node.operator, rhs, line=node.line)
        self.emit(node.variable_name, t, None, None, line=node.line)

    def visit_PrintNode(self, node):
        values = [self.visit(e) for e in node.expressions]
        self.emit(None, None, 'print', None, args=values, line=node.line)

    def visit_IfNode(self, node):
        end_label = self.new_label()
        branches = node.branches
        for i, (cond, body) in enumerate(branches):
            is_last_branch = (i == len(branches) - 1)
            if is_last_branch and not node.orelse:
                false_label = end_label
                need_goto_end = False
            else:
                false_label = self.new_label()
                need_goto_end = True
            cond_val = self.visit(cond)
            self.emit(None, cond_val, 'if_false', None, label=false_label,
                      line=getattr(cond, 'line', node.line))
            self._visit_all(body)
            if need_goto_end:
                self.emit(None, None, 'goto', None, label=end_label,
                          line=node.line)
            self.emit(false_label, None, 'label', None, line=node.line)
        self._visit_all(node.orelse)
        self.emit(end_label, None, 'label', None, line=node.line)

    def visit_WhileNode(self, node):
        test_label = self.new_label()
        end_label = self.new_label()
        self.emit(test_label, None, 'label', None, line=node.line)
        cond_val = self.visit(node.condition)
        self.emit(None, cond_val, 'if_false', None, label=end_label,
                  line=node.line)
        self._loop_stack.append({'break': end_label, 'continue': test_label})
        self._visit_all(node.body)
        self._loop_stack.pop()
        self.emit(None, None, 'goto', None, label=test_label, line=node.line)
        self.emit(end_label, None, 'label', None, line=node.line)

    def visit_ForNode(self, node):
        args_nodes = node.iterable.arguments
        arg_vals = [self.visit(a) for a in args_nodes]
        if len(arg_vals) == 1:
            start_val, stop_val, step_val = '0', arg_vals[0], '1'
        elif len(arg_vals) == 2:
            start_val, stop_val, step_val = arg_vals[0], arg_vals[1], '1'
        else:
            start_val, stop_val, step_val = arg_vals[0], arg_vals[1], arg_vals[2]

        test_label = self.new_label()
        neg_label = self.new_label()
        done_label = self.new_label()
        end_label = self.new_label()
        incr_label = self.new_label()

        self.emit(node.variable_name, start_val, None, None, line=node.line)
        self.emit(test_label, None, 'label', None, line=node.line)
        dir_temp = self.new_temp()
        self.emit(dir_temp, step_val, '>', '0', line=node.line)
        self.emit(None, dir_temp, 'if_false', None, label=neg_label,
                  line=node.line)
        cond_temp = self.new_temp()
        self.emit(cond_temp, node.variable_name, '<', stop_val, line=node.line)
        self.emit(None, None, 'goto', None, label=done_label, line=node.line)
        self.emit(neg_label, None, 'label', None, line=node.line)
        self.emit(cond_temp, node.variable_name, '>', stop_val, line=node.line)
        self.emit(done_label, None, 'label', None, line=node.line)
        self.emit(None, cond_temp, 'if_false', None, label=end_label,
                  line=node.line)

        self._loop_stack.append({'break': end_label, 'continue': incr_label})
        self._visit_all(node.body)
        self._loop_stack.pop()

        self.emit(incr_label, None, 'label', None, line=node.line)
        incr_temp = self.new_temp()
        self.emit(incr_temp, node.variable_name, '+', step_val, line=node.line)
        self.emit(node.variable_name, incr_temp, None, None, line=node.line)
        self.emit(None, None, 'goto', None, label=test_label, line=node.line)
        self.emit(end_label, None, 'label', None, line=node.line)

    def visit_BreakNode(self, node):
        if not self._loop_stack:
            raise Exception("'break' outside a loop")
        self.emit(None, None, 'goto', None,
                  label=self._loop_stack[-1]['break'], line=node.line)

    def visit_ContinueNode(self, node):
        if not self._loop_stack:
            raise Exception("'continue' outside a loop")
        self.emit(None, None, 'goto', None,
                  label=self._loop_stack[-1]['continue'], line=node.line)

    def visit_PassNode(self, node):
        pass

    # -- expressions ---------------------------------------------------------------
    def visit_BinaryOpNode(self, node):
        if node.operator == 'and':
            return self._gen_and(node)
        if node.operator == 'or':
            return self._gen_or(node)
        left = self.visit(node.left)
        right = self.visit(node.right)
        result = self.new_temp()
        self.emit(result, left, node.operator, right, line=node.line)
        return result

    def _gen_and(self, node):
        result = self.new_temp()
        false_label = self.new_label()
        end_label = self.new_label()
        left = self.visit(node.left)
        self.emit(None, left, 'if_false', None, label=false_label,
                  line=node.line)
        right = self.visit(node.right)
        right_bool = self._coerce_bool(right, node.line)
        self.emit(result, right_bool, None, None, line=node.line)
        self.emit(None, None, 'goto', None, label=end_label, line=node.line)
        self.emit(false_label, None, 'label', None, line=node.line)
        self.emit(result, 'False', None, None, line=node.line)
        self.emit(end_label, None, 'label', None, line=node.line)
        return result

    def _gen_or(self, node):
        result = self.new_temp()
        true_label = self.new_label()
        end_label = self.new_label()
        left = self.visit(node.left)
        self.emit(None, left, 'if_true', None, label=true_label, line=node.line)
        right = self.visit(node.right)
        right_bool = self._coerce_bool(right, node.line)
        self.emit(result, right_bool, None, None, line=node.line)
        self.emit(None, None, 'goto', None, label=end_label, line=node.line)
        self.emit(true_label, None, 'label', None, line=node.line)
        self.emit(result, 'True', None, None, line=node.line)
        self.emit(end_label, None, 'label', None, line=node.line)
        return result

    def visit_UnaryOpNode(self, node):
        value = self.visit(node.operand)
        if node.operator == 'uplus':
            return value
        result = self.new_temp()
        op = 'uminus' if node.operator == 'uminus' else 'not'
        self.emit(result, value, op, None, line=node.line)
        return result

    def visit_CallNode(self, node):
        if node.function == 'range':
            raise Exception("range() is only supported in a for-loop header")
        arg_vals = [self.visit(a) for a in node.arguments]
        result = self.new_temp()
        self.emit(result, node.function, 'call', None, args=arg_vals,
                  line=node.line)
        return result

    def visit_NumberNode(self, node):
        return str(node.value)

    def visit_FloatNode(self, node):
        return format_literal(node.value)

    def visit_StringNode(self, node):
        return format_literal(node.value)

    def visit_BoolNode(self, node):
        return 'True' if node.value else 'False'

    def visit_VariableNode(self, node):
        return node.name


class _NoLiteral:
    pass


_NO_LITERAL = _NoLiteral()


def _parse_literal(operand):
    import ast as _py_ast
    if operand in ('True', 'False'):
        return operand == 'True'
    if isinstance(operand, str) and operand[:1] in ('"', "'"):
        try:
            return _py_ast.literal_eval(operand)
        except Exception:
            return _NO_LITERAL
    try:
        return int(operand)
    except (TypeError, ValueError):
        pass
    try:
        return float(operand)
    except (TypeError, ValueError):
        return _NO_LITERAL


def _truthy(value):
    return bool(value)


def print_tac(instructions):
    print("\nThree Address Code (TAC):")
    if not instructions:
        print("(no instructions)")
        return
    for i, instr in enumerate(instructions):
        print(f"{i:3d}: {instr}")


def demo_intermediate_code():
    from lexer import Lexer
    from ast_parser import Parser
    source = "x = 5\ny = x + 10\nprint(y)\n"
    ast = Parser(Lexer(source).tokenize()).parse()
    tac = IntermediateCodeGenerator().generate(ast)
    print_tac(tac)
