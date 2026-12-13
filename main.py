"""
PyPhaseViz command-line driver.

Runs the six-phase pipeline (lexer -> parser -> semantic -> TAC ->
optimizer -> target code + VM execution) and prints each phase.
The web IDE (compiler_gui.py) uses the same pipeline via pipeline.py.
"""

from pipeline import compile_program


class Compiler:
    """Backward-compatible wrapper around pipeline.compile_program."""

    def __init__(self, source_code, verbose=True):
        self.source_code = source_code
        self.verbose = verbose
        self.result = None
        self.tokens = None
        self.ast = None
        self.tac = None

    def compile_and_run(self):
        r = compile_program(self.source_code, run=True)
        self.result = r
        if r['tokens']:
            self.tokens = r['tokens']
        if r['ast_text']:
            self.ast = r['ast_text']
        if r['tac']:
            self.tac = r['tac']

        def header(title):
            print('\n' + '=' * 70)
            print(f'  {title}')
            print('=' * 70)

        header('SOURCE CODE')
        print(self.source_code)
        for phase in r['phases']:
            header(f"PHASE {phase['phase']}: {phase['name'].upper()}")
            if phase['status'] == 'error':
                print(f"  ERROR: {phase['message']}")
                break
            d = phase['data']
            if phase['phase'] == 1 and self.verbose:
                for tok in d.get('tokens', []):
                    print(f"  {tok['index']:3d}: Token({tok['type']}, '{tok['value']}', "
                          f"line={tok['line']}, col={tok['column']})")
            elif phase['phase'] == 2 and self.verbose:
                print(r['ast_text'])
            elif phase['phase'] == 3:
                for sym in d.get('symbols', []):
                    print(f"  {sym['name']}: {sym['type']} (line {sym['line']})")
            elif phase['phase'] == 4 and self.verbose:
                for ins in d.get('tac', []):
                    print(f"  {ins['index']:3d}: {ins['instruction']}")
            elif phase['phase'] == 5:
                print(f"  {d.get('original_count')} -> {d.get('optimized_count')} "
                      f"instructions; stats: {d.get('stats')}")
                for note in d.get('notes', []):
                    print(f"  * {note}")
            elif phase['phase'] == 6:
                if self.verbose:
                    for line in d.get('target_code', []):
                        print(f"  {line['text']}")
                if r['output']:
                    print('\n  PROGRAM OUTPUT:')
                    print(r['output'], end='')
                if r['memory']:
                    print('  FINAL MEMORY:', r['memory'])
            print(f"  OK: {phase['message']}")
        for diag in r['diagnostics']:
            if diag['level'] == 'warning':
                print(f"  WARNING ({diag['phase']}): {diag['text']}")
        header('COMPILATION SUCCESSFUL' if r['success'] else 'COMPILATION FAILED')
        return r['success']


EXAMPLES = [
    ('Basic arithmetic',
     "x = 5\ny = x + 10\nz = x * y + 2\nprint(z)\nprint(x)\n"),
    ('Conditions and loops',
     "total = 0\n"
     "for i in range(1, 11):\n"
     "    if i % 2 == 0:\n"
     "        total += i\n"
     "    else:\n"
     "        total += 1\n"
     "print(total)\n"),
    ('Prime check with break',
     "n = 29\nprime = True\nfor i in range(2, n):\n"
     "    if n % i == 0:\n"
     "        prime = False\n"
     "        break\n"
     "print(prime)\n"),
    ('Error handling (undeclared variable)',
     "x = 5\ny = z + 10\nprint(y)\n"),
]


def main():
    print('PyPhaseViz - six-phase educational compiler (Python subset)')
    for title, code in EXAMPLES:
        print('\n\n' + '#' * 70)
        print(f'  EXAMPLE: {title}')
        print('#' * 70)
        Compiler(code, verbose=True).compile_and_run()
    print('\nDone. Run the web IDE with: python compiler_gui.py')


if __name__ == '__main__':
    main()
