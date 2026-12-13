"""
PHASE 5: CODE OPTIMIZER for PyPhaseViz.

Optimizes three-address code (never the AST) with four classic techniques:
  1. Constant folding            2 + 3 * 4  ->  14
  2. Constant / copy propagation replace uses of known constants & copies
  3. Common subexpression elimination (same `a op b` computed twice)
  4. Dead-code elimination       (unused temporaries + unreachable blocks,
                                   via backward liveness over the CFG)

Safety rules: propagation and CSE are cleared at every label (a join point),
assignments invalidate entries that mention the assigned variable, and
input() calls are treated as side-effecting (never removed or folded).
User-variable assignments are kept (they are part of the final memory
state); only compiler temporaries are dead-code eliminated.
"""

import re

from intermediate import TACInstruction, format_literal
from interpreter import apply_binary, apply_unary, apply_builtin, parse_literal, _NO_LITERAL

_TEMP_RE = re.compile(r'^t\d+$')
_COMMUTATIVE = {'+', '*', '==', '!='}
_SIDE_EFFECT_BUILTINS = {'input'}


def _is_temp(name):
    return bool(name) and bool(_TEMP_RE.match(str(name)))


def _used_names(instr):
    used = []
    if instr.op in ('print', 'call') or instr.args:
        used.extend(a for a in (instr.args or [])
                    if a is not None and parse_literal(a) is _NO_LITERAL)
    if instr.op in ('if_false', 'if_true', 'uminus', 'not'):
        if instr.arg1 is not None and parse_literal(instr.arg1) is _NO_LITERAL:
            used.append(instr.arg1)
    elif instr.op == 'goto' or instr.op == 'label':
        pass
    elif instr.op is None:  # copy
        if instr.arg1 is not None and parse_literal(instr.arg1) is _NO_LITERAL:
            used.append(instr.arg1)
    elif instr.op not in ('print', 'call', 'label', 'goto'):
        for a in (instr.arg1, instr.arg2):
            if a is not None and parse_literal(a) is _NO_LITERAL:
                used.append(a)
    return used


def _defined_name(instr):
    if instr.op in ('label', 'goto', 'if_false', 'if_true', 'print'):
        return None
    return instr.result


class Optimizer:
    def __init__(self):
        self.stats = {
            'constant_folding': 0,
            'constant_propagation': 0,
            'copy_propagation': 0,
            'common_subexpression': 0,
            'dead_code': 0,
            'unreachable_code': 0,
        }
        self.notes = []

    def optimize(self, instructions):
        """Return (optimized_instructions, stats, notes). Input not mutated."""
        work = [instr.copy() for instr in instructions]
        for _ in range(4):
            before = len(work)
            work = self._forward_pass(work)
            work = self._remove_unreachable(work)
            work = self._dead_code(work)
            if len(work) == before:
                break
        self._build_notes()
        return work, dict(self.stats), list(self.notes)

    def _note(self, text):
        if text not in self.notes:
            self.notes.append(text)

    def _build_notes(self):
        s = self.stats
        if s['constant_folding']:
            self._note(f"Constant folding evaluated {s['constant_folding']} "
                       f"compile-time constant expression(s).")
        if s['constant_propagation'] or s['copy_propagation']:
            self._note(f"Propagation replaced {s['constant_propagation']} "
                       f"constant use(s) and {s['copy_propagation']} copied "
                       f"value(s) with their source operands.")
        if s['common_subexpression']:
            self._note(f"Common subexpression elimination removed "
                       f"{s['common_subexpression']} redundant computation(s).")
        if s['dead_code']:
            self._note(f"Dead-code elimination removed {s['dead_code']} "
                       f"unused temporary assignment(s).")
        if s['unreachable_code']:
            self._note(f"Removed {s['unreachable_code']} unreachable "
                       f"instruction(s) (code after a jump with no label).")

    # -- forward pass: folding + propagation + CSE -----------------------------
    def _forward_pass(self, instructions):
        const_env = {}    # name -> literal string
        copy_env = {}     # name -> operand string (non-literal)
        avail = {}        # (a, op, b) -> result temp
        out = []

        def substitute(operand):
            if operand is None or parse_literal(operand) is not _NO_LITERAL:
                return operand
            seen = set()
            cur = operand
            while cur in const_env and cur not in seen:
                seen.add(cur)
                self.stats['constant_propagation'] += 1
                return const_env[cur]
            while cur in copy_env and cur not in seen:
                seen.add(cur)
                self.stats['copy_propagation'] += 1
                cur = copy_env[cur]
                if parse_literal(cur) is not _NO_LITERAL:
                    return cur
            return cur

        def invalidate(name):
            if name is None:
                return
            const_env.pop(name, None)
            copy_env.pop(name, None)
            for key in [k for k in avail
                        if k[0] == name or k[2] == name or avail[k] == name]:
                del avail[key]
            for key in [k for k, v in copy_env.items() if v == name]:
                del copy_env[key]

        for instr in instructions:
            if instr.op == 'label':
                const_env.clear(); copy_env.clear(); avail.clear()
                out.append(instr)
                continue

            # substitute operands
            if instr.op == 'print':
                instr.args = [substitute(a) for a in (instr.args or [])]
                out.append(instr)
                continue
            if instr.op in ('goto',):
                out.append(instr)
                continue
            if instr.op in ('if_false', 'if_true'):
                instr.arg1 = substitute(instr.arg1)
                out.append(instr)
                continue

            defined = instr.result
            if defined:
                invalidate(defined)

            if instr.op == 'call':
                instr.args = [substitute(a) for a in (instr.args or [])]
                folded = self._try_fold_call(instr)
                if folded is not None:
                    instr = folded
                    const_env[instr.result] = instr.arg1
                elif instr.arg1 in _SIDE_EFFECT_BUILTINS:
                    avail.clear()
                out.append(instr)
                continue

            if instr.op in ('uminus', 'not'):
                instr.arg1 = substitute(instr.arg1)
                literal = parse_literal(instr.arg1)
                if literal is not _NO_LITERAL:
                    try:
                        value = apply_unary(instr.op, literal)
                    except Exception:
                        out.append(instr)
                        continue
                    self.stats['constant_folding'] += 1
                    folded = TACInstruction(instr.result, format_literal(value),
                                            None, None, line=instr.line)
                    const_env[instr.result] = folded.arg1
                    out.append(folded)
                    continue
                copy_env.pop(instr.result, None)
                out.append(instr)
                continue

            if instr.op is None:  # copy
                instr.arg1 = substitute(instr.arg1)
                if parse_literal(instr.arg1) is not _NO_LITERAL:
                    const_env[instr.result] = instr.arg1
                    copy_env.pop(instr.result, None)
                else:
                    const_env.pop(instr.result, None)
                    if instr.arg1 != instr.result:
                        copy_env[instr.result] = instr.arg1
                out.append(instr)
                continue

            # binary operation
            instr.arg1 = substitute(instr.arg1)
            instr.arg2 = substitute(instr.arg2)
            left = parse_literal(instr.arg1)
            right = parse_literal(instr.arg2)
            if left is not _NO_LITERAL and right is not _NO_LITERAL:
                try:
                    value = apply_binary(instr.op, left, right)
                except Exception:
                    out.append(instr)   # let the runtime report it (e.g. /0)
                    continue
                self.stats['constant_folding'] += 1
                folded = TACInstruction(instr.result, format_literal(value),
                                       None, None, line=instr.line)
                const_env[instr.result] = folded.arg1
                out.append(folded)
                continue
            a, b = instr.arg1, instr.arg2
            if instr.op in _COMMUTATIVE and str(b) < str(a):
                a, b = b, a
            key = (a, instr.op, b)
            if key in avail and avail[key] != instr.result:
                self.stats['common_subexpression'] += 1
                repl = TACInstruction(instr.result, avail[key], None, None,
                                      line=instr.line)
                copy_env[instr.result] = avail[key]
                out.append(repl)
                continue
            avail[key] = instr.result
            out.append(instr)
        return out

    def _try_fold_call(self, instr):
        if instr.arg1 in _SIDE_EFFECT_BUILTINS:
            return None
        values = []
        for a in instr.args or []:
            lit = parse_literal(a)
            if lit is _NO_LITERAL:
                return None
            values.append(lit)
        try:
            value = apply_builtin(instr.arg1, values)
        except Exception:
            return None
        self.stats['constant_folding'] += 1
        return TACInstruction(instr.result, format_literal(value), None, None,
                              line=instr.line)

    # -- unreachable removal -------------------------------------------------------
    def _remove_unreachable(self, instructions):
        if not instructions:
            return instructions
        reachable = set()
        stack = [0]
        labels = {instr.result: i for i, instr in enumerate(instructions)
                  if instr.op == 'label'}
        while stack:
            i = stack.pop()
            if i in reachable or not (0 <= i < len(instructions)):
                continue
            reachable.add(i)
            instr = instructions[i]
            if instr.op == 'goto':
                if instr.label in labels:
                    stack.append(labels[instr.label])
            else:
                stack.append(i + 1)
                if instr.op in ('if_false', 'if_true') and instr.label in labels:
                    stack.append(labels[instr.label])
        removed = len(instructions) - len(reachable)
        if removed:
            self.stats['unreachable_code'] += removed
            instructions = [instr for i, instr in enumerate(instructions)
                            if i in reachable]
        return instructions

    # -- dead-code elimination (liveness) -------------------------------------------
    def _dead_code(self, instructions):
        changed = True
        while changed:
            changed = False
            live = self._liveness(instructions)
            kept = []
            for instr in instructions:
                defined = _defined_name(instr)
                if (defined and _is_temp(defined) and defined not in live.get(id(instr), set())
                        and not (instr.op == 'call'
                                 and instr.arg1 in _SIDE_EFFECT_BUILTINS)):
                    self.stats['dead_code'] += 1
                    changed = True
                    continue
                kept.append(instr)
            instructions = kept
        return instructions

    def _liveness(self, instructions):
        """live_out per instruction id, computed to a fixed point."""
        n = len(instructions)
        labels = {instr.result: i for i, instr in enumerate(instructions)
                  if instr.op == 'label'}
        succ = []
        for i, instr in enumerate(instructions):
            s = []
            if instr.op == 'goto':
                if instr.label in labels:
                    s.append(labels[instr.label])
            else:
                if i + 1 < n:
                    s.append(i + 1)
                if instr.op in ('if_false', 'if_true') and instr.label in labels:
                    s.append(labels[instr.label])
            succ.append(s)
        live_in = [set() for _ in instructions]
        live_out = [set() for _ in instructions]
        changed = True
        while changed:
            changed = False
            for i in range(n - 1, -1, -1):
                new_out = set()
                for s in succ[i]:
                    new_out |= live_in[s]
                defined = _defined_name(instructions[i])
                new_in = set(_used_names(instructions[i]))
                if defined:
                    new_in -= {defined}
                new_in |= (new_out - ({defined} if defined else set()))
                if new_out != live_out[i] or new_in != live_in[i]:
                    live_out[i] = new_out
                    live_in[i] = new_in
                    changed = True
        return {id(instructions[i]): live_out[i] for i in range(n)}


def optimize(instructions):
    return Optimizer().optimize(instructions)
