"""Example programs for the PyPhaseViz IDE (all valid in the supported subset,
except the intentionally broken one used to demonstrate diagnostics)."""

EXAMPLES = [
    {
        'name': 'Arithmetic & Print',
        'category': 'Basics',
        'description': 'Variables, arithmetic expressions and print output.',
        'code': (
            "x = 5\n"
            "y = x + 10\n"
            "z = x * y + 2\n"
            "print(z)\n"
            "print(x)\n"
        ),
    },
    {
        'name': 'If / Else Grading',
        'category': 'Conditions',
        'description': 'if/elif/else with comparison and boolean operators.',
        'code': (
            "score = 85\n"
            "if score >= 90:\n"
            "    print(\"Grade A\")\n"
            "elif score >= 75:\n"
            "    print(\"Grade B\")\n"
            "elif score >= 50:\n"
            "    print(\"Grade C\")\n"
            "else:\n"
            "    print(\"Fail\")\n"
        ),
    },
    {
        'name': 'While Loop Sum',
        'category': 'Loops',
        'description': 'Sums 1..10 with a while loop and augmented assignment.',
        'code': (
            "i = 1\n"
            "total = 0\n"
            "while i <= 10:\n"
            "    total += i\n"
            "    i += 1\n"
            "print(total)\n"
        ),
    },
    {
        'name': 'For Loop with range()',
        'category': 'Loops',
        'description': 'for i in range(start, stop, step), including a negative step.',
        'code': (
            "for i in range(5, 0, -1):\n"
            "    print(i)\n"
            "total = 0\n"
            "for j in range(1, 6):\n"
            "    total += j\n"
            "print(total)\n"
        ),
    },
    {
        'name': 'Prime Number Check',
        'category': 'Algorithms',
        'description': 'Loops, break and a boolean flag. Try changing n.',
        'code': (
            "n = 29\n"
            "prime = True\n"
            "for i in range(2, n):\n"
            "    if n % i == 0:\n"
            "        prime = False\n"
            "        break\n"
            "if prime:\n"
            "    print(n, \"is prime\")\n"
            "else:\n"
            "    print(n, \"is not prime\")\n"
        ),
    },
    {
        'name': 'Nested Loops - Multiplication Table',
        'category': 'Loops',
        'description': 'A for loop inside a for loop.',
        'code': (
            "for i in range(1, 4):\n"
            "    for j in range(1, 4):\n"
            "        print(i * j)\n"
        ),
    },
    {
        'name': 'Fibonacci Sequence',
        'category': 'Algorithms',
        'description': 'Generates the first Fibonacci numbers with a for loop.',
        'code': (
            "a = 0\n"
            "b = 1\n"
            "for i in range(8):\n"
            "    print(a)\n"
            "    nxt = a + b\n"
            "    a = b\n"
            "    b = nxt\n"
        ),
    },
    {
        'name': 'Strings, Floats & Builtins',
        'category': 'Basics',
        'description': 'String concatenation, true division and builtin calls.',
        'code': (
            "name = \"PyPhaseViz\"\n"
            "price = 7 / 2\n"
            "print(name + \" costs \" + str(price))\n"
            "print(abs(-9))\n"
            "print(min(4, 2, 8))\n"
            "print(len(name))\n"
        ),
    },
    {
        'name': 'Reading Input',
        'category': 'Basics',
        'description': 'input() reads lines from Settings -> Program input.',
        'code': (
            "age = int(input(\"Enter your age: \"))\n"
            "if age >= 18:\n"
            "    print(\"Adult\")\n"
            "else:\n"
            "    print(\"Minor\")\n"
        ),
    },
    {
        'name': 'Optimization Demo',
        'category': 'Compiler Phases',
        'description': 'Watch Phases 5-6: constant folding, propagation, CSE and '
                       'dead-code elimination rewrite the TAC.',
        'code': (
            "x = 2 + 3 * 4\n"
            "y = x + x\n"
            "z = 10 + 20\n"
            "unused_calc = 5 * 5\n"
            "print(y)\n"
            "print(z)\n"
        ),
    },
    {
        'name': 'Error Demo (undeclared variable)',
        'category': 'Diagnostics',
        'description': 'Intentionally broken: z is never declared. Run it and '
                       'read the Problems panel, then ask the AI to explain.',
        'code': (
            "x = 5\n"
            "y = z + 10\n"
            "print(y)\n"
        ),
    },
]
