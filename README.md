# PyPhaseViz — AI-Powered Compiler IDE

![Python](https://img.shields.io/badge/Python-3.12-blue.svg)
![Flask](https://img.shields.io/badge/Flask-3.x-green.svg)
![Tests](https://img.shields.io/badge/tests-72%20passing-brightgreen.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

A complete, educational **six-phase compiler** for a Python subset, wrapped in a
professional web IDE with a **Gemini-powered AI coding assistant**.
Built for university Compiler Construction courses: every phase consumes the
real output of the previous one — nothing is faked.

```
Source code
   │
 1 Lexical Analysis        lexer.py        → tokens (type, value, line, column)
   │
 2 Syntax Analysis         ast_parser.py   → AST (recursive-descent parser)
   │
 3 Semantic Analysis       semantic.py     → symbol table, type checks, diagnostics
   │
 4 Intermediate Code       intermediate.py → three-address code (TAC)
   │
 5 Code Optimization       optimizer.py    → optimized TAC (side-by-side in the IDE)
   │
  6 Code Generation         codegen.py      → assembly-like target code, executed by a VM
```

## Screenshots

| Compiler IDE | Grammar Explorer |
|---|---|
| ![Compiler IDE](docs/screenshots/01-ide-compiled.png) | ![Grammar Explorer](docs/screenshots/02-grammar-explorer.png) |

| Error Detective | AI Professor |
|---|---|
| ![Error Detective](docs/screenshots/03-error-detective.png) | ![AI Professor](docs/screenshots/04-ai-professor.png) |

| Compilation Reports |
|---|
| ![Compilation Reports](docs/screenshots/05-compilation-reports.png) |

## Technology stack

- **Backend/compiler:** Python 3.12 (standard library only for the compiler itself)
- **Web framework:** Flask 3 (`flask-cors` is not required; the app serves same-origin)
- **AI:** official `google-genai` SDK (`google.genai.Client`), called server-side only
- **Editor:** Monaco Editor 0.45.0 via CDN, with an automatic plain-textarea fallback offline
- **Frontend:** single-page HTML/CSS/JS (`templates/index.html`), no build step
- **Config:** `python-dotenv` loads `.env`; tests use stdlib `unittest`

## Features

**Compiler (all 6 phases, real pipeline in `pipeline.py`)**

- Lexer with line/column positions, int/float/string/bool literals, comments,
  Python indentation (`INDENT`/`DEDENT`), and *all* lexical errors collected at once.
- Recursive-descent parser for a documented context-free grammar (`GET /api/grammar`),
  building an AST with correct precedence (`*`/`/` > `+`/`-`, comparisons, `and`/`or`/`not`).
- Semantic analysis with a typed symbol table: undeclared-variable detection,
  type mismatch checks (int→float promotion allowed), operator compatibility,
  `break`/`continue` outside loops, builtin arity/type checks.
- TAC generation with temporaries, labels and jumps for `if/elif/else`, `while`,
  `for ... in range(...)` (incl. negative steps), `break`/`continue`, and
  short-circuit `and`/`or`.
- Optimizer: constant folding, constant/copy propagation, common subexpression
  elimination, dead-code + unreachable-code elimination (liveness over the CFG).
- Target code generation for an accumulator ISA (`LOAD`/`STORE`/`ADD`/`OUT`/`CALL`…),
  each line mapped to its TAC instruction, executed by a VM with a step limit.

**IDE (Monaco-based, `templates/index.html`)**

- VS-Code-style editor: syntax highlighting, line numbers, autocomplete + snippets,
  error squiggles, dark/light themes, multiple tabs, Ctrl+Enter run, Ctrl+S save,
  Ctrl+Shift+F format (falls back to a plain textarea if the CDN is unreachable).
- Left sidebar: open files, example programs, compilation history, settings
  (theme, font size, word wrap, educational mode, `input()` values).
- Bottom panel: Terminal/Output, Problems (click to jump to the line), Tokens,
  interactive Parse Tree/AST, Symbol Table, original vs optimized TAC side by side,
  Target Code (click a line to highlight its TAC), and a **Learn** tab that
  explains each phase step-by-step with facts from your last compilation.

**AI coding assistant (Gemini, server-side only)**

- Floating ✨ button / right sidebar chat backed by `ai_assistant.py` using the
  official `google-genai` SDK. The API key lives only in `.env` on the server.
- Generate code from plain English (“checks whether a number is prime”),
  explain/debug/fix/optimize code, explain compiler errors and individual compiler
  phases (Learn tab → “Ask AI about this phase”), answer compiler-construction
  questions. Quick actions and “attach selection” are built in.
- AI code blocks get **Insert into Editor**, **Replace Existing Code** (with
  confirmation), **Copy**, and **Explain Code** buttons; fix/optimize/debug
  suggestions show a current-vs-suggested preview you approve or reject.
- The assistant is instructed on the exact supported subset and refuses
  unsupported features with a supported alternative. Without a key it reports
  `503` guidance — except “Explain compiler errors”, which falls back to a
  clearly-labelled local explainer. Rate-limit/API errors are humanized.

**Workspace views (top navigation)**

- **Compiler IDE** — the full editor + six-phase visualizations described above.
- **AI Professor** — dedicated chat with three teaching modes (Beginner plain-English,
  University terminology, Expert internals) and suggested questions that attach your
  *actual* tokens/symbols/TAC/target code as ground truth.
- **Visual Error Detective** — every real diagnostic categorized (Lexical / Syntax /
  Semantic / Type / Runtime / Unsupported) with phase, line/column, source snippet and
  related name; Explain / Analyze-with-Professor / Suggest-Fix actions, with fix
  preview → Apply/Reject and Undo. Nothing is overwritten silently.
- **Grammar Explorer** — production rules of the real grammar (click a rule for its
  terminals/non-terminals), FIRST/FOLLOW sets *computed* by fixed-point algorithms
  (`grammar_analysis.py`), parsing-strategy and precedence tables, and an expression
  explorer that shows the parser’s leftmost derivation and an expand/collapse parse tree.
- **Compilation Reports** — one-click PDF (`report_gen.py`, ReportLab) generated from a
  fresh compile of the current editor code: source, tokens, AST, symbol table, TAC,
  optimization stats, target code, output, diagnostics and performance statistics.

## Supported language subset

| Area | Supported |
|---|---|
| Statements | assignment, `+= -= *= /= //= %=`, `print(...)`, `if/elif/else`, `while`, `for x in range(...)`, `break`, `continue`, `pass` |
| Expressions | int/float/string/bool literals, `+ - * / // %`, comparisons, `and/or/not`, unary `-`, parentheses |
| Builtins | `abs`, `min`, `max`, `int`, `float`, `str`, `len`, `input` (returns str; use `int(input())`) |
| Misc | `#` comments, indentation blocks (or same-line suites), `;` or newline terminators (legacy TinyLang programs still run) |

Not supported (clear errors, never silently miscompiled): `def`/classes/imports,
lists/dicts, indexing/slicing, f-strings, lambdas, comprehensions, `try/except`,
chained comparisons, `**`, methods. Variable names `t0, t1, …` are reserved for
compiler temporaries. `/` is true division, `//` floor division, `%` modulo.
Variables are typed by first assignment (single global scope).

## Quick start

```bash
pip install -r requirements.txt
python compiler_gui.py        # http://127.0.0.1:5000
```

CLI demo (prints all six phases):

```bash
python main.py
python test.py                # quick smoke check
python -m unittest discover -s tests -v   # full suite (72 tests, no key needed)
```

### Deploying to Vercel

Vercel uses `pyproject.toml` to load the Flask app from `compiler_gui.py`;
runtime dependencies continue to come from `requirements.txt`. No `vercel.json`
is needed for this entrypoint. To enable Gemini in production, set
`GEMINI_API_KEY` in the Vercel project's Environment Variables instead of
committing a `.env` file.

### Enabling the AI assistant (Gemini)

1. Get a key at <https://aistudio.google.com/apikey>
2. Copy `.env.example` to `.env` (`cp .env.example .env`, or `copy .env.example .env` on Windows)
   and set `GEMINI_API_KEY=...`. Optional: `GEMINI_MODEL=gemini-3.5-flash-lite` (default; note
   `gemini-2.5-flash` was retired for newer keys — if chat reports model-not-found, pick a
   model your key can access) and
   `GEMINI_TIMEOUT_S=30` (per-request timeout in seconds, default 30).
3. Restart the server. The sidebar status dot turns green when connected.

`.env` is git-ignored; the key is never sent to the browser. The backend creates the
client with `google.genai.Client(api_key=..., http_options=HttpOptions(timeout=...))` and
maps failures to friendly statuses: `503` not configured, `502` rejected key / unknown
model / service error, `429` rate limit, `504` request timeout. “Explain compiler errors”
also works without a key via a clearly labelled local explainer. For `generate`/`fix`/
`optimize`/`debug` replies the server additionally compile-checks the extracted code and
returns `code_valid` (with a warning note appended when the suggestion does not compile).
AI suggestions never overwrite the editor silently — fix-style suggestions require
Approve/Reject, and Insert appends rather than replacing.

> Note: a successful live Gemini request requires a valid key in `.env`. Without one,
> the status endpoint reports `configured: false` and chat actions return `503`
> guidance (except the local error explainer).

## API

| Endpoint | Description |
|---|---|
| `GET /` | IDE page |
| `GET /api/health` | `{status, phases, gemini_configured, model}` |
| `POST /api/compile` | `{code, stdin?, run?}` → full six-phase result (tokens, AST, symbols, TAC, optimized TAC + stats, target code, output, memory, diagnostics) |
| `POST /api/run`, `POST /compile` | run/legacy aliases |
| `GET /api/examples` | example programs |
| `GET /api/grammar` | EBNF grammar + computed FIRST/FOLLOW sets, productions, precedence table, parsing-strategy notes (`grammar_analysis.py`) |
| `POST /api/grammar/explore` | `{expression}` → `{ast, derivation, text}` parsed by the real parser, with a leftmost derivation |
| `POST /api/report` | `{code, stdin?}` → PDF compilation report (`application/pdf` attachment) built from actual compile results (`report_gen.py`, ReportLab) |
| `GET /api/ai/status` | Gemini configured/model/SDK (never the key) |
| `POST /api/ai/chat` | `{message, code?, selected_code?, history?, action?, mode?, context?, diagnostics?}` → `{reply, code, code_valid, mode, model, source, configured}`; actions: `professor generate explain explain_selection debug fix optimize explain_error explain_phase ask`; `mode` ∈ `beginner/university/expert`; `context` may carry actual compiler artifacts (`tac`, `optimized_tac`, `target_code`, `tokens`, `symbols`, `ast_text`, `phase`) which the model is instructed to treat as ground truth |

## Architecture & security notes

- `pipeline.compile_program()` is the single source of truth used by the web app and CLI.
- User programs are **never** run with `eval`/`exec` (or filesystem/subprocess access):
  they execute on the phase-6 target VM. Execution is bounded on several axes, because a
  step limit alone cannot stop a few steps that double a string or square an integer:
  3,000,000 target steps, a 10-second wall-clock limit, at most 1,000,000 characters per
  string value or of total output, and integers capped at 13,000 bits (~3,913 decimal
  digits). Violations fail Phase 6 gracefully with partial output preserved. Requests are
  capped at 256 KB, source at 50,000 characters and `stdin` at 10,000; inputs are validated;
  the server binds to `127.0.0.1` with debug off by default.
- Original module APIs are preserved (`Lexer.tokenize`, `Parser.parse`,
  `SemanticAnalyzer.analyze`, `IntermediateCodeGenerator.generate`,
  `Interpreter`) and legacy `;`-terminated programs still compile.
- Tests: `tests/test_compiler.py` (lexer/parser/semantic/pipeline/optimizer/VM,
  incl. nested loops, type mismatches, invalid tokens/syntax, unsupported
  features, div-by-zero, infinite loops), `tests/test_api.py` (Flask endpoints,
  AI status/chat with a mocked Gemini client — no key required), and
  `tests/test_new_features.py` (grammar analysis, report PDF, professor modes).

## Testing

```bash
python -m unittest discover -s tests -v   # unit + API suites (72 tests, no key needed)
python test.py                            # quick end-to-end smoke check (5 checks)
python main.py                            # CLI demo printing all six phases
```

`tests/test_compiler.py` covers the lexer, parser, semantic analysis, TAC, optimizer
(incl. behavior preservation), target VM, examples, and the execution resource limits
(string/int growth caps, output cap, wall-clock timeout). `tests/test_api.py` covers the
Flask endpoints and the AI integration with a mocked Gemini client (including the
no-key `503` and local-explainer paths), so the suite passes without a real API key.
`tests/test_new_features.py` covers grammar analysis (computed FIRST/FOLLOW, derivations),
the grammar/report/professor endpoints, and professor teaching modes with a mocked client.

## Project structure

```
lexer.py            Phase 1 - lexical analysis
ast_parser.py       Phase 2 - syntax analysis + AST (+ JSON export)
semantic.py         Phase 3 - semantic analysis + symbol table
intermediate.py     Phase 4 - TAC generation
optimizer.py        Phase 5 - constant folding/propagation, CSE, DCE
codegen.py          Phase 6 - target code generation + VM execution
interpreter.py      TAC interpreter + shared runtime semantics
pipeline.py         six-phase orchestration (used by app + CLI)
grammar_analysis.py computed FIRST/FOLLOW + derivations for the Grammar Explorer
ai_assistant.py     Gemini integration (server-side)
report_gen.py       PDF compilation reports (ReportLab)
examples.py         built-in example programs
compiler_gui.py     Flask app + API
main.py             CLI driver        test.py   smoke check
templates/index.html  Monaco IDE + AI sidebar
tests/              unittest suites (72 tests)
docs/screenshots/   README screenshots
.env.example        configuration template (copy to .env; never commit .env)
LICENSE             MIT license
```

## Limitations

- Single global scope; no user-defined functions/classes/data structures (by design — the subset is what the six phases implement).
- `range()` step 0 with a non-literal value is caught by the execution step/time limits rather than statically.
- Resource caps (by design, for safe shared hosting): strings and total output ≤ 1,000,000 characters, integers ≤ 13,000 bits (~3,913 digits — e.g. `2000!` is rejected), 3,000,000 steps and 10 s wall clock per run.
- The AI assistant needs a valid `GEMINI_API_KEY` for chat actions (error explanation works locally without one); model availability depends on the key.
- Monaco loads from CDN; offline it gracefully degrades to a plain-text editor with the same compile/run/AI features.

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file
for details.
