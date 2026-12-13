"""
PHASE 6: CODE GENERATION + TARGET EXECUTION for PyPhaseViz.

Translates optimized TAC into an educational accumulator-style assembly:

    LOAD  R0, x        ; R0 <- memory[x] (or a literal)
    LOAD  R1, 10
    ADD   R0, R1       ; R0 <- R0 + R1
    STORE y, R0        ; memory[y] <- R0
    TEST  R0
    JFALSE L1
    OUT   R0
    CALL  abs R0 -> R0

Every target instruction knows the TAC index it came from, so the IDE can
highlight the intermediate instruction for any target line.

The generated instructions are executed by the small VM below (sharing
value semantics with interpreter.py), which produces the program's real
output from the phase-6 code itself.
"""

import re
import time

from intermediate import format_literal
from interpreter import (apply_binary, apply_unary, apply_builtin,
                         InterpreterError, parse_literal, _NO_LITERAL,
                         format_value, to_bool, is_literal,
                         MAX_OUTPUT_LENGTH, DEFAULT_TIME_LIMIT)

_TEMP_RE = re.compile(r'^t\d+$')

BIN_OPCODE = {
    '+': 'ADD', '-': 'SUB', '*': 'MUL', '/': 'DIV', '//': 'IDIV', '%': 'MOD',
    '==': 'CMPEQ', '!=': 'CMPNE', '<': 'CMPLT', '<=': 'CMPLE',
    '>': 'CMPGT', '>=': 'CMPGE',
}
OPCODE_SYMBOL = {v: k for k, v in BIN_OPCODE.items()}


class TargetInstruction:
    def __init__(self, opcode, args, text, tac_index):
        self.opcode = opcode
        self.args = list(args)
        self.text = text
        self.tac_index = tac_index

    def to_dict(self):
        return {'opcode': self.opcode, 'args': list(self.args),
                'text': self.text, 'tac_index': self.tac_index}


def _operand_text(operand):
    return str(operand)


def collect_symbols(tac):
    """Memory cells in first-use order (variables + temporaries)."""
    seen = []
    used = set()

    def add(name):
        if name and parse_literal(name) is _NO_LITERAL and name not in used:
            used.add(name)
            seen.append(name)

    for instr in tac:
        if instr.op == 'label':
            continue
        add(instr.result)
        add(instr.arg1)
        add(instr.arg2)
        for a in (instr.args or []):
            add(a)
    return seen


def generate_target_code(tac):
    """Return (instructions, data_symbols, display_lines)."""
    instructions = []
    symbols = collect_symbols(tac)

    def emit(opcode, args, text, tac_index):
        instructions.append(TargetInstruction(opcode, args, text, tac_index))

    for idx, instr in enumerate(tac):
        op = instr.op
        if op == 'label':
            emit('LABEL', [instr.result], f"{instr.result}:", idx)
        elif op == 'goto':
            emit('JMP', [instr.label], f"JMP {instr.label}", idx)
        elif op in ('if_false', 'if_true'):
            emit('LOAD', ['R0', instr.arg1], f"LOAD R0, {_operand_text(instr.arg1)}", idx)
            emit('TEST', ['R0'], "TEST R0", idx)
            opcode = 'JFALSE' if op == 'if_false' else 'JTRUE'
            emit(opcode, [instr.label], f"{opcode} {instr.label}", idx)
        elif op == 'print':
            values = instr.args if instr.args is not None else [instr.arg1]
            for i, value in enumerate(values):
                emit('LOAD', ['R0', value], f"LOAD R0, {_operand_text(value)}", idx)
                emit('OUT', ['R0'], "OUT R0", idx)
                if i != len(values) - 1:
                    emit('SPACE', [], "OUT ' '", idx)
            emit('NEWLINE', [], "OUT '\\n'", idx)
        elif op == 'call':
            regs = []
            for i, value in enumerate(instr.args or []):
                reg = f"R{i}"
                regs.append(reg)
                emit('LOAD', [reg, value], f"LOAD {reg}, {_operand_text(value)}", idx)
            call_text = f"CALL {instr.arg1}" + (f" {', '.join(regs)}" if regs else "") + " -> R0"
            emit('CALL', [instr.arg1] + regs, call_text, idx)
            if instr.result:
                emit('STORE', [instr.result, 'R0'], f"STORE {instr.result}, R0", idx)
        elif op in ('uminus', 'not'):
            emit('LOAD', ['R0', instr.arg1], f"LOAD R0, {_operand_text(instr.arg1)}", idx)
            opcode = 'NEG' if op == 'uminus' else 'NOT'
            emit(opcode, ['R0'], f"{opcode} R0", idx)
            emit('STORE', [instr.result, 'R0'], f"STORE {instr.result}, R0", idx)
        elif op is None:
            emit('LOAD', ['R0', instr.arg1], f"LOAD R0, {_operand_text(instr.arg1)}", idx)
            emit('STORE', [instr.result, 'R0'], f"STORE {instr.result}, R0", idx)
        else:
            opcode = BIN_OPCODE[op]
            emit('LOAD', ['R1', instr.arg2], f"LOAD R1, {_operand_text(instr.arg2)}", idx)
            emit('LOAD', ['R0', instr.arg1], f"LOAD R0, {_operand_text(instr.arg1)}", idx)
            emit(opcode, ['R0', 'R1'], f"{opcode} R0, R1", idx)
            emit('STORE', [instr.result, 'R0'], f"STORE {instr.result}, R0", idx)

    lines = []
    lines.append({'text': '; PyPhaseViz target code (accumulator ISA)', 'tac_index': None})
    lines.append({'text': '; --- data segment: one memory cell per variable ---', 'tac_index': None})
    for sym in symbols:
        lines.append({'text': f"{sym}: .word 0", 'tac_index': None})
    lines.append({'text': '; --- text segment ---', 'tac_index': None})
    lines.append({'text': 'start:', 'tac_index': None})
    for ti in instructions:
        suffix = f"   ; TAC {ti.tac_index}" if ti.tac_index is not None else ''
        lines.append({'text': ti.text + suffix, 'tac_index': ti.tac_index})
    return instructions, symbols, lines


class TargetVM:
    """Executes TargetInstruction lists produced by generate_target_code."""

    def __init__(self, instructions, input_values=None, step_limit=1_000_000,
                 time_limit=DEFAULT_TIME_LIMIT):
        self.instructions = list(instructions)
        self.registers = {f"R{i}": 0 for i in range(16)}
        self.memory = {}
        self.flag = False
        self.pc = 0
        self.steps = 0
        self.step_limit = step_limit
        self.time_limit = time_limit
        self.output_parts = []
        self._output_length = 0
        self._input_queue = [str(v).rstrip('\n') for v in (input_values or [])]
        self._labels = {}
        self._lit_cache = {}
        for i, ti in enumerate(self.instructions):
            if ti.opcode == 'LABEL':
                self._labels[ti.args[0]] = i

    @property
    def output_text(self):
        return ''.join(self.output_parts)

    def _value(self, operand, ti):
        try:
            return self._lit_cache[operand]
        except KeyError:
            pass
        literal = parse_literal(operand)
        if literal is not _NO_LITERAL:
            self._lit_cache[operand] = literal
            return literal
        if operand not in self.memory:
            raise InterpreterError(
                f"Undefined variable '{operand}' in target code "
                f"'{ti.text}' (from TAC {ti.tac_index})",
                output_text=self.output_text)
        return self.memory[operand]

    def _error(self, message, ti):
        return InterpreterError(
            f"{message} (target instruction '{ti.text}', TAC {ti.tac_index})",
            output_text=self.output_text)

    def _emit(self, text, ti):
        self._output_length += len(text)
        if self._output_length > MAX_OUTPUT_LENGTH:
            raise InterpreterError(
                f'Program output exceeds the maximum length '
                f'({MAX_OUTPUT_LENGTH} characters) - execution stopped '
                f'to protect the server',
                output_text=''.join(self.output_parts))
        self.output_parts.append(text)

    def run(self):
        n = len(self.instructions)
        deadline = time.monotonic() + self.time_limit if self.time_limit else None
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
            ti = self.instructions[self.pc]
            self.steps += 1
            try:
                self.pc = self._execute(ti)
            except InterpreterError as exc:
                if not exc.output_text:
                    exc.output_text = self.output_text
                raise
            except ZeroDivisionError:
                raise self._error('Division by zero', ti)
            except (TypeError, ValueError) as exc:
                raise self._error(str(exc), ti)
        return self.output_text

    def _execute(self, ti):
        op = ti.opcode
        nxt = self.pc + 1
        if op == 'LABEL':
            return nxt
        if op == 'LOAD':
            self.registers[ti.args[0]] = self._value(ti.args[1], ti)
            return nxt
        if op == 'STORE':
            self.memory[ti.args[0]] = self.registers[ti.args[1]]
            return nxt
        if op in OPCODE_SYMBOL:
            result = apply_binary(OPCODE_SYMBOL[op],
                                  self.registers[ti.args[0]],
                                  self.registers[ti.args[1]])
            self.registers[ti.args[0]] = result
            return nxt
        if op == 'NEG':
            self.registers[ti.args[0]] = apply_unary('uminus', self.registers[ti.args[0]])
            return nxt
        if op == 'NOT':
            self.registers[ti.args[0]] = apply_unary('not', self.registers[ti.args[0]])
            return nxt
        if op == 'TEST':
            self.flag = to_bool(self.registers[ti.args[0]])
            return nxt
        if op == 'JMP':
            return self._labels[ti.args[0]]
        if op == 'JFALSE':
            return self._labels[ti.args[0]] if not self.flag else nxt
        if op == 'JTRUE':
            return self._labels[ti.args[0]] if self.flag else nxt
        if op == 'OUT':
            self._emit(format_value(self.registers[ti.args[0]]), ti)
            return nxt
        if op == 'SPACE':
            self._emit(' ', ti)
            return nxt
        if op == 'NEWLINE':
            self._emit('\n', ti)
            return nxt
        if op == 'CALL':
            func = ti.args[0]
            values = [self.registers[r] for r in ti.args[1:]]
            result = apply_builtin(func, values,
                                   input_queue=self._input_queue,
                                   prompt_sink=lambda text: self._emit(text, ti))
            self.registers['R0'] = result
            return nxt
        raise self._error(f"Unknown target opcode '{op}'", ti)

    def user_memory(self):
        return {k: v for k, v in self.memory.items() if not _TEMP_RE.match(k)}


def run_target(instructions, input_values=None, step_limit=1_000_000,
               time_limit=DEFAULT_TIME_LIMIT):
    vm = TargetVM(instructions, input_values=input_values, step_limit=step_limit,
                  time_limit=time_limit)
    try:
        vm.run()
    except InterpreterError as exc:
        exc.steps = vm.steps
        raise
    return vm
