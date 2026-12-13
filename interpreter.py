"""
TAC INTERPRETER (executes optimized three-address code) + shared runtime
semantics used by the optimizer and the phase-6 target VM, so every phase
interprets values identically:

  - '/' is true division (float), '//' floor division, '%' Python modulo
  - comparisons yield bool; 'and'/'or'/'not' yield bool (truthiness)
  - strings support '+' concatenation and comparisons
  - print() output is collected (never printed) so the web app can return
    it; input() consumes lines from a supplied input queue
  - execution is bounded by a step limit (infinite-loop protection)

The old API is preserved: Interpreter(instructions).run(),
.execute_instruction(instr), .memory, .pc.
"""

import ast as _py_ast
import re
import time

from intermediate import TACInstruction


class InterpreterError(Exception):
    def __init__(self, message, output_text=''):
        self.output_text = output_text
        super().__init__(message)


_TEMP_RE = re.compile(r'^t\d+$')
_INT_RE = re.compile(r'^-?\d+$')
_FLOAT_RE = re.compile(r'^-?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?$')

_NO_LITERAL = object()

# --- Execution resource limits -------------------------------------------------
# The step limit alone does not bound resource use: a handful of steps can
# double a string or square an integer into gigabytes. These caps (checked in
# apply_binary, shared by the TAC interpreter, the phase-6 VM and the
# optimizer's constant folder) stop such values before they are stored.
MAX_STRING_LENGTH = 1_000_000          # characters in any single string value
MAX_INT_BITS = 13_000                  # ~3913 decimal digits; safely printable
MAX_OUTPUT_LENGTH = 1_000_000          # total characters of program output
DEFAULT_TIME_LIMIT = 10.0              # wall-clock seconds per execution


def _check_value_size(value):
    if isinstance(value, str) and len(value) > MAX_STRING_LENGTH:
        raise InterpreterError(
            f'String value exceeds the maximum length '
            f'({MAX_STRING_LENGTH} characters) - execution stopped '
            f'to protect the server')
    if isinstance(value, int) and not isinstance(value, bool) \
            and value.bit_length() > MAX_INT_BITS:
        raise InterpreterError(
            'Integer value is too large - execution stopped '
            'to protect the server')
    return value


def parse_literal(operand):
    """Return the literal value of an operand, or _NO_LITERAL if it names a variable."""
    if not isinstance(operand, str):
        return operand
    if operand == 'True':
        return True
    if operand == 'False':
        return False
    if len(operand) >= 2 and operand[0] in ('"', "'") and operand[-1] == operand[0]:
        try:
            value = _py_ast.literal_eval(operand)
            return value if isinstance(value, str) else _NO_LITERAL
        except Exception:
            return _NO_LITERAL
    if _INT_RE.match(operand):
        try:
            return int(operand)
        except ValueError:
            return _NO_LITERAL
    if ('.' in operand or 'e' in operand or 'E' in operand) and _FLOAT_RE.match(operand):
        try:
            return float(operand)
        except ValueError:
            return _NO_LITERAL
    return _NO_LITERAL


def is_literal(operand):
    return parse_literal(operand) is not _NO_LITERAL


def to_bool(value):
    return bool(value)


def format_value(value):
    if isinstance(value, bool):
        return 'True' if value else 'False'
    if isinstance(value, float):
        return repr(value)
    return str(value)


def _apply_binary_raw(operator, left, right):
    if operator == '+':
        return left + right
    if operator == '-':
        return left - right
    if operator == '*':
        return left * right
    if operator == '/':
        if right == 0:
            raise ZeroDivisionError('Division by zero')
        return left / right
    if operator == '//':
        if right == 0:
            raise ZeroDivisionError('Division by zero')
        return left // right
    if operator == '%':
        if right == 0:
            raise ZeroDivisionError('Division by zero')
        return left % right
    if operator == '==':
        return left == right
    if operator == '!=':
        return left != right
    if operator == '<':
        return left < right
    if operator == '<=':
        return left <= right
    if operator == '>':
        return left > right
    if operator == '>=':
        return left >= right
    if operator == 'and':
        return to_bool(left) and to_bool(right)
    if operator == 'or':
        return to_bool(left) or to_bool(right)
    raise InterpreterError(f"Unknown operator '{operator}'")


def apply_binary(operator, left, right):
    """Binary operation with resource guards on the produced value."""
    return _check_value_size(_apply_binary_raw(operator, left, right))


def apply_unary(operator, value):
    if operator == 'uminus':
        return -value
    if operator == 'uplus':
        return +value
    if operator == 'not':
        return not to_bool(value)
    raise InterpreterError(f"Unknown unary operator '{operator}'")


def apply_builtin(name, arg_values, input_queue=None, prompt_sink=None):
    """Evaluate a builtin. input_queue is a list popped from the front;
    prompt_sink(text) receives input() prompts without a newline."""
    if name == 'abs':
        return abs(arg_values[0])
    if name == 'min':
        return min(arg_values)
    if name == 'max':
        return max(arg_values)
    if name == 'int':
        value = arg_values[0]
        if isinstance(value, bool):
            raise InterpreterError('int() cannot convert a bool in PyPhaseViz')
        try:
            return int(value) if not isinstance(value, str) else int(value.strip())
        except (ValueError, TypeError):
            raise InterpreterError(f"int() cannot convert {value!r} to an integer")
    if name == 'float':
        value = arg_values[0]
        if isinstance(value, bool):
            raise InterpreterError('float() cannot convert a bool in PyPhaseViz')
        try:
            return float(value) if not isinstance(value, str) else float(value.strip())
        except (ValueError, TypeError):
            raise InterpreterError(f"float() cannot convert {value!r} to a number")
    if name == 'str':
        return format_value(arg_values[0])
    if name == 'len':
        return len(arg_values[0])
    if name == 'input':
        if arg_values and prompt_sink is not None:
            prompt_sink(format_value(arg_values[0]))
        if not input_queue:
            raise InterpreterError(
                'input() called but no input values remain '
                '(add lines in Settings -> Program input)')
        return input_queue.pop(0)
    raise InterpreterError(f"Unknown builtin '{name}'")


class Interpreter:
    def __init__(self, instructions, input_values=None, step_limit=1_000_000,
                 verbose=False, time_limit=DEFAULT_TIME_LIMIT):
        self.instructions = list(instructions)
        self.memory = {}
        self.pc = 0
        self.step_limit = step_limit
        self.time_limit = time_limit
        self.verbose = verbose
        self.steps = 0
        self.output_parts = []
        self._output_length = 0
        self._input_queue = [str(v).rstrip('\n') for v in (input_values or [])]
        self._labels = {}
        for i, instr in enumerate(self.instructions):
            if instr.op == 'label':
                self._labels[instr.result] = i

    # -- output ---------------------------------------------------------------
    @property
    def output_text(self):
        return ''.join(self.output_parts)

    @property
    def output_lines(self):
        return self.output_text.splitlines()

    def _emit_output(self, text):
        self._output_length += len(text)
        if self._output_length > MAX_OUTPUT_LENGTH:
            raise InterpreterError(
                f'Program output exceeds the maximum length '
                f'({MAX_OUTPUT_LENGTH} characters) - execution stopped '
                f'to protect the server',
                output_text=''.join(self.output_parts))
        self.output_parts.append(text)

    # -- values -------------------------------------------------------------------
    def get_value(self, operand):
        literal = parse_literal(operand)
        if literal is not _NO_LITERAL:
            return literal
        if operand not in self.memory:
            raise InterpreterError(
                f"Undefined variable '{operand}' at instruction {self.pc}: "
                f"{self.instructions[self.pc] if self.pc < len(self.instructions) else ''}",
                output_text=self.output_text)
        return self.memory[operand]

    # -- execution ------------------------------------------------------------------
    def _execute(self, instr):
        """Execute one instruction; return the next pc."""
        op = instr.op
        if op == 'label':
            return self.pc + 1
        if op == 'goto':
            return self._labels[instr.label]
        if op == 'if_false':
            return (self._labels[instr.label]
                    if not to_bool(self.get_value(instr.arg1)) else self.pc + 1)
        if op == 'if_true':
            return (self._labels[instr.label]
                    if to_bool(self.get_value(instr.arg1)) else self.pc + 1)
        if op == 'print':
            values = instr.args if instr.args is not None else [instr.arg1]
            text = ' '.join(format_value(self.get_value(v)) for v in values)
            self._emit_output(text + '\n')
            return self.pc + 1
        if op == 'call':
            arg_values = [self.get_value(a) for a in (instr.args or [])]
            result = apply_builtin(instr.arg1, arg_values,
                                   input_queue=self._input_queue,
                                   prompt_sink=self._emit_output)
            if instr.result:
                self.memory[instr.result] = result
            return self.pc + 1
        if op == 'uminus' or op == 'not':
            result = apply_unary(op, self.get_value(instr.arg1))
            self.memory[instr.result] = result
            return self.pc + 1
        if op is None:
            self.memory[instr.result] = self.get_value(instr.arg1)
            return self.pc + 1
        # binary operation
        left = self.get_value(instr.arg1)
        right = self.get_value(instr.arg2)
        self.memory[instr.result] = apply_binary(op, left, right)
        return self.pc + 1

    def execute_instruction(self, instruction):
        """Legacy API: execute a single instruction at the current pc
        (label jumps are honoured via the label map)."""
        try:
            next_pc = self._execute(instruction)
        except KeyError as exc:
            raise InterpreterError(f"Undefined label {exc}",
                                   output_text=self.output_text)
        except (ZeroDivisionError, TypeError, ValueError) as exc:
            raise InterpreterError(
                f"{exc} (instruction {self.pc}: {instruction})",
                output_text=self.output_text)
        self.pc = next_pc
        if self.verbose:
            print(f"[{self.pc}] {instruction}")

    def run(self):
        self.pc = 0
        n = len(self.instructions)
        deadline = time.monotonic() + self.time_limit if self.time_limit else None
        try:
            while 0 <= self.pc < n:
                if self.steps >= self.step_limit:
                    raise InterpreterError(
                        f"Execution step limit ({self.step_limit}) exceeded - "
                        f"the program is probably stuck in an infinite loop",
                        output_text=self.output_text)
                if deadline is not None and self.steps % 4096 == 0 \
                        and time.monotonic() > deadline:
                    raise InterpreterError(
                        f"Execution time limit ({self.time_limit:g} seconds) "
                        f"exceeded - execution stopped to protect the server",
                        output_text=self.output_text)
                instr = self.instructions[self.pc]
                if self.verbose:
                    print(f"\n[{self.pc}] {instr}")
                self.execute_instruction(instr)
                self.steps += 1
        except InterpreterError:
            raise
        except KeyError as exc:
            raise InterpreterError(f"Undefined label {exc}",
                                   output_text=self.output_text)
        return self.output_text

    def user_memory(self):
        return {k: v for k, v in self.memory.items() if not _TEMP_RE.match(k)}

    def print_memory(self):
        print("\nFinal Memory State:")
        for name, value in sorted(self.user_memory().items()):
            print(f"  {name} = {format_value(value)}")


def demo_interpreter():
    from lexer import Lexer
    from ast_parser import Parser
    from intermediate import IntermediateCodeGenerator
    source = "x = 5\ny = x + 10\nprint(y)\n"
    ast = Parser(Lexer(source).tokenize()).parse()
    tac = IntermediateCodeGenerator().generate(ast)
    interp = Interpreter(tac)
    interp.run()
    print(interp.output_text, end='')
