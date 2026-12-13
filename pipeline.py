"""
Compiler pipeline orchestration shared by the Flask app and the CLI.

compile_program() runs the real six phases, each consuming the previous
phase's output:
  1 Lexical Analysis      source      -> tokens
  2 Syntax Analysis       tokens      -> AST
  3 Semantic Analysis     AST         -> validated AST + symbol table
  4 Intermediate Code     AST         -> TAC (original)
  5 Code Optimization     TAC         -> optimized TAC
  6 Code Generation       optimized TAC -> target code -> executed by the VM

Returns a JSON-serializable dict; it never raises for user-program errors.
"""

import sys
from io import StringIO

from lexer import Lexer, LexicalError, TokenType
from ast_parser import Parser, ParseError, print_ast, ast_to_dict
from semantic import SemanticAnalyzer
from intermediate import IntermediateCodeGenerator
from optimizer import optimize
from codegen import generate_target_code, run_target
from interpreter import InterpreterError, DEFAULT_TIME_LIMIT

MAX_SOURCE_LENGTH = 50_000
MAX_STDIN_LENGTH = 10_000
DEFAULT_STEP_LIMIT = 3_000_000  # target instructions; also bounded by DEFAULT_TIME_LIMIT

# Recursive-descent parsing and AST walks recurse with nesting depth; allow
# generous (but bounded) headroom. The parser itself rejects absurd nesting
# with a clear message well before this limit matters.
if sys.getrecursionlimit() < 4000:
    sys.setrecursionlimit(4000)


def _friendly_error(exc):
    if isinstance(exc, RecursionError):
        return ('Program is too deeply nested or complex '
                '(reduce nesting / expression length)')
    return str(exc)
PHASE_NAMES = [
    'Lexical Analysis', 'Syntax Analysis', 'Semantic Analysis',
    'Intermediate Code Generation', 'Code Optimization',
    'Code Generation & Execution',
]


def _serialize_tokens(tokens):
    out = []
    for i, t in enumerate(tokens):
        if t.type == TokenType.EOF:
            continue
        value = '\\n' if t.type == TokenType.NEWLINE else ('' if t.value is None else str(t.value))
        out.append({
            'index': i, 'type': t.type.name, 'value': value,
            'line': t.line, 'column': t.column, 'position': t.position,
        })
    return out


def _serialize_tac(instructions):
    return [{
        'index': i, 'instruction': str(instr), 'op': instr.op,
        'result': instr.result, 'arg1': instr.arg1, 'arg2': instr.arg2,
        'args': instr.args, 'label': instr.label, 'line': instr.line,
    } for i, instr in enumerate(instructions)]


def _ast_text(ast):
    buffer = StringIO()
    old = sys.stdout
    try:
        sys.stdout = buffer
        print_ast(ast)
    finally:
        sys.stdout = old
    return buffer.getvalue()


def compile_program(code, stdin_text='', run=True, step_limit=DEFAULT_STEP_LIMIT,
                    time_limit=DEFAULT_TIME_LIMIT):
    result = {
        'success': False, 'failed_phase': None, 'phases': [],
        'diagnostics': [], 'tokens': [], 'ast': None, 'ast_text': '',
        'symbols': [], 'tac': [], 'optimized_tac': [], 'optimization': None,
        'target_code': [], 'output': '', 'output_lines': [], 'memory': {},
        'steps': 0,
    }

    def add_phase(number, status, message, data=None):
        result['phases'].append({
            'phase': number, 'name': PHASE_NAMES[number - 1],
            'status': status, 'message': message, 'data': data or {},
        })

    def fail(number, message, line=0, column=0, phase_name=None):
        result['success'] = False
        result['failed_phase'] = number
        result['diagnostics'].append({
            'level': 'error', 'phase': phase_name or PHASE_NAMES[number - 1],
            'message': message, 'text': f"Line {line}: {message}" if line else message,
            'line': line, 'column': column,
        })
        add_phase(number, 'error', message)

    if not isinstance(code, str):
        fail(1, 'Source code must be text')
        return result
    if len(code) > MAX_SOURCE_LENGTH:
        fail(1, f'Source code is too large (max {MAX_SOURCE_LENGTH} characters)')
        return result
    if not code.strip():
        fail(1, 'Source code is empty - write a program first')
        return result

    # ---- Phase 1: Lexical Analysis -------------------------------------------
    tokens = []
    try:
        tokens = Lexer(code).tokenize()
    except LexicalError as exc:
        tokens = exc.tokens
        result['tokens'] = _serialize_tokens(tokens)
        for e in exc.errors:
            result['diagnostics'].append({
                'level': 'error', 'phase': 'Lexical Analysis',
                'message': e['message'],
                'text': f"Line {e['line']}: {e['message']}",
                'line': e['line'], 'column': e['column'],
            })
        first = exc.errors[0] if exc.errors else {'message': 'Lexical error'}
        result['failed_phase'] = 1
        add_phase(1, 'error',
                  '; '.join(e['message'] for e in exc.errors) or first['message'],
                  {'tokens': result['tokens']})
        return result
    except Exception as exc:  # pragma: no cover - defensive
        fail(1, f'Lexical analysis failed: {_friendly_error(exc)}')
        return result
    if all(t.type == TokenType.EOF for t in tokens):
        result['tokens'] = _serialize_tokens(tokens)
        fail(1, 'Source code is empty - write at least one statement '
                '(comments alone are not a program)')
        return result
    result['tokens'] = _serialize_tokens(tokens)
    add_phase(1, 'success', f'{len(result["tokens"])} tokens generated',
              {'tokens': result['tokens'], 'count': len(result['tokens'])})

    # ---- Phase 2: Syntax Analysis ----------------------------------------------
    try:
        ast = Parser(tokens).parse()
    except ParseError as exc:
        result['diagnostics'].append({
            'level': 'error', 'phase': 'Syntax Analysis',
            'message': exc.message,
            'text': f"Line {exc.line}: {exc.message}" if exc.line else exc.message,
            'line': exc.line, 'column': exc.column,
        })
        result['failed_phase'] = 2
        add_phase(2, 'error', exc.message)
        return result
    except Exception as exc:  # pragma: no cover - defensive
        fail(2, f'Syntax analysis failed: {_friendly_error(exc)}')
        return result
    result['ast'] = ast_to_dict(ast)
    result['ast_text'] = _ast_text(ast)
    add_phase(2, 'success', 'AST constructed',
              {'ast': result['ast'], 'ast_text': result['ast_text']})

    # ---- Phase 3: Semantic Analysis ----------------------------------------------
    analyzer = SemanticAnalyzer()
    try:
        valid = analyzer.analyze(ast)
    except Exception as exc:  # pragma: no cover - defensive
        fail(3, f'Semantic analysis failed: {_friendly_error(exc)}')
        return result
    result['diagnostics'].extend(analyzer.diagnostics)
    result['symbols'] = analyzer.symbol_table.entries()
    if not valid:
        messages = [d['message'] for d in analyzer.diagnostics if d['level'] == 'error']
        result['failed_phase'] = 3
        add_phase(3, 'error', '; '.join(messages),
                  {'symbols': result['symbols']})
        return result
    add_phase(3, 'success', 'No semantic errors',
              {'symbols': result['symbols'], 'warnings': analyzer.warnings})

    # ---- Phase 4: Intermediate Code Generation ------------------------------------
    try:
        tac = IntermediateCodeGenerator().generate(ast)
    except Exception as exc:
        fail(4, f'Intermediate code generation failed: {_friendly_error(exc)}')
        return result
    result['tac'] = _serialize_tac(tac)
    add_phase(4, 'success', f'{len(tac)} TAC instructions',
              {'tac': result['tac'], 'count': len(tac)})

    # ---- Phase 5: Code Optimization -------------------------------------------------
    try:
        optimized_tac, stats, notes = optimize(tac)
    except Exception as exc:
        fail(5, f'Code optimization failed: {_friendly_error(exc)}')
        return result
    result['optimized_tac'] = _serialize_tac(optimized_tac)
    result['optimization'] = {
        'stats': stats, 'notes': notes,
        'original_count': len(tac), 'optimized_count': len(optimized_tac),
    }
    add_phase(5, 'success',
              f'{len(tac)} -> {len(optimized_tac)} instructions',
              {'tac': result['optimized_tac'], 'stats': stats, 'notes': notes,
               'original_count': len(tac), 'optimized_count': len(optimized_tac)})

    # ---- Phase 6: Code Generation (+ execution) ---------------------------------------
    try:
        target_instructions, symbols, target_lines = generate_target_code(optimized_tac)
    except Exception as exc:
        fail(6, f'Code generation failed: {_friendly_error(exc)}')
        return result
    result['target_code'] = target_lines
    result['target_symbols'] = symbols

    if not run:
        result['success'] = True
        add_phase(6, 'success', 'Target code generated (not executed)',
                  {'target_code': target_lines, 'symbols': symbols})
        return result

    input_values = (stdin_text or '')[:MAX_STDIN_LENGTH].splitlines()
    try:
        vm = run_target(target_instructions, input_values=input_values,
                        step_limit=step_limit, time_limit=time_limit)
    except InterpreterError as exc:
        result['steps'] = getattr(exc, 'steps', 0)
        result['output'] = exc.output_text or ''
        result['output_lines'] = result['output'].splitlines()
        result['diagnostics'].append({
            'level': 'error', 'phase': 'Code Generation & Execution',
            'message': str(exc), 'text': str(exc), 'line': 0, 'column': 0,
        })
        result['failed_phase'] = 6
        add_phase(6, 'error', str(exc),
                  {'target_code': target_lines, 'symbols': symbols,
                   'output': result['output']})
        return result
    except Exception as exc:  # pragma: no cover - defensive
        fail(6, f'Execution failed: {_friendly_error(exc)}')
        return result

    result['output'] = vm.output_text
    result['output_lines'] = vm.output_text.splitlines()
    result['memory'] = vm.user_memory()  # values are int/float/str/bool (JSON-safe)
    result['steps'] = vm.steps
    result['success'] = True
    add_phase(6, 'success',
              f'Executed in {vm.steps} target steps'
              + (f' - output: {len(result["output_lines"])} line(s)'
                 if result['output_lines'] else ' - no output'),
              {'target_code': target_lines, 'symbols': symbols,
               'output': result['output'], 'memory': result['memory']})
    return result
