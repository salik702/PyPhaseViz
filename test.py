"""
Quick smoke check (also see tests/ for the full unittest suite):
    python test.py
"""

from pipeline import compile_program


def test_case(title, code, expected_output=None, stdin_text=''):
    result = compile_program(code, stdin_text=stdin_text)
    ok = result['success']
    if expected_output is not None:
        ok = ok and result['output_lines'] == expected_output
    status = 'PASS' if ok else 'FAIL'
    print(f"[{status}] {title}: output={result['output_lines']}")
    if not ok:
        for diag in result['diagnostics']:
            print(f"       {diag['level']} ({diag['phase']}): {diag['text']}")
    return ok


def main():
    cases = [
        ('arithmetic', "x = 5\ny = x + 10\nz = x * y + 2\nprint(z)\nprint(x)\n",
         ['77', '5'], ''),
        ('if/else + while',
         "i = 1\ns = 0\nwhile i <= 5:\n    s += i\n    i += 1\nprint(s)\n",
         ['15'], ''),
        ('for + break (prime)',
         "n = 29\nprime = True\nfor i in range(2, n):\n"
         "    if n % i == 0:\n        prime = False\n        break\nprint(prime)\n",
         ['True'], ''),
        ('input', "n = int(input())\nprint(n + 1)\n", ['42'], '41\n'),
    ]
    results = [test_case(t, c, exp, stdin) for t, c, exp, stdin in cases]
    error_result = compile_program("print(undeclared_name)\n")
    error_ok = (not error_result['success']
                and error_result['failed_phase'] == 3)
    print(f"[{'PASS' if error_ok else 'FAIL'}] error case: "
          f"undeclared variable reported at phase 3")
    results.append(error_ok)
    print(f"\n{sum(results)}/{len(results)} checks passed")
    return all(results)


if __name__ == '__main__':
    raise SystemExit(0 if main() else 1)
