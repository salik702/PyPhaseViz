<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:0f0c29,50:302b63,100:24243e&height=220&section=header&text=PYPHASEVIZ&fontSize=60&fontColor=ffffff&animation=fadeIn&fontAlignY=35&desc=AI-Powered%20Compiler%20IDE%20%E2%80%A2%206%20Real%20Phases%20%2B%20Gemini%20Assistant%20%2B%20Grammar%20Analysis&descAlignY=55&descSize=18&descColor=93c5fd" width="100%"/>

<a href="https://git.io/typing-svg">
  <img src="https://readme-typing-svg.demolab.com?font=JetBrains+Mono&weight=700&size=24&duration=2600&pause=700&color=818CF8&center=true&vCenter=true&repeat=true&width=800&height=60&lines=Six-Phase+Python+Subset+Compiler;Lexer+%E2%86%92+Parser+%E2%86%92+TAC+%E2%86%92+VM;Gemini-Powered+AI+Professor;Nothing+Is+Faked.+Every+Phase+Is+Real." alt="Typing SVG" />
</a>

<br/>

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.x-000000?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![Gemini](https://img.shields.io/badge/Gemini-google--genai-4285F4?style=for-the-badge&logo=googlegemini&logoColor=white)](https://ai.google.dev/)
[![Monaco](https://img.shields.io/badge/Monaco%20Editor-0.45.0-007ACC?style=for-the-badge&logo=visualstudiocode&logoColor=white)](https://microsoft.github.io/monaco-editor/)
[![JavaScript](https://img.shields.io/badge/JavaScript-Vanilla-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)](https://developer.mozilla.org/en-US/docs/Web/JavaScript)
[![Tests](https://img.shields.io/badge/Tests-72%20Passing-brightgreen?style=for-the-badge&logo=pytest&logoColor=white)](#-testing)

<br/>

**A complete, educational six-phase compiler for a Python subset, wrapped in a professional web IDE with a Gemini-powered AI coding assistant.**

<br/>

<a href="#-system-architecture">
  <img src="https://img.shields.io/badge/🏗️-Explore%20Architecture-818CF8?style=for-the-badge&logo=mermaid&logoColor=white" />
</a>
<a href="#-quick-start">
  <img src="https://img.shields.io/badge/⚙️-Quick%20Start-009688?style=for-the-badge&logo=ubuntu&logoColor=white" />
</a>
<a href="#-core-features">
  <img src="https://img.shields.io/badge/🚀-Core%20Features-F55036?style=for-the-badge&logo=rocket&logoColor=white" />
</a>

</div>

---

## 📌 Overview

**PyPhaseViz** is an educational compiler suite built for university Compiler Construction courses. It implements a **six-phase compiler** for a documented Python subset and exposes every phase through a VS-Code-style web IDE, so students can see exactly what each stage consumes and produces.

Unlike toy demos, **every phase consumes the real output of the previous one — nothing is faked.** The IDE adds a **Gemini-powered AI assistant** that can generate, explain, debug and optimize code, and an **AI Professor** that explains compiler theory using your *actual* tokens, symbols and intermediate code as ground truth.

## ✨ Core Features

### ⚙️ Compiler (All 6 Phases, Real Pipeline in `pipeline.py`)
- **Lexer**: Line/column positions, int/float/string/bool literals, comments, Python indentation (`INDENT`/`DEDENT`), and *all* lexical errors collected at once.
- **Parser**: Recursive-descent parser for a documented context-free grammar (`GET /api/grammar`), building an AST with correct precedence (`*`/`/` > `+`/`-`, comparisons, `and`/`or`/`not`).
- **Semantic Analysis**: Typed symbol table, undeclared-variable detection, type mismatch checks (int→float promotion allowed), operator compatibility, `break`/`continue` outside loops, builtin arity/type checks.
- **Intermediate Code**: TAC generation with temporaries, labels and jumps for `if/elif/else`, `while`, `for ... in range(...)` (incl. negative steps), `break`/`continue`, and short-circuit `and`/`or`.
- **Optimizer**: Constant folding, constant/copy propagation, common subexpression elimination, dead-code and unreachable-code elimination (liveness over the CFG).
- **Code Generation**: Accumulator ISA target code (`LOAD`/`STORE`/`ADD`/`OUT`/`CALL`…), each line mapped to its TAC instruction, executed by a VM with a step limit.

### 🖥️ Monaco-Based IDE (`templates/index.html`)
- **VS-Code-Style Editor**: Syntax highlighting, line numbers, autocomplete + snippets, error squiggles, dark/light themes, multiple tabs, `Ctrl+Enter` run, `Ctrl+S` save, `Ctrl+Shift+F` format (falls back to a plain textarea if the CDN is unreachable).
- **Left Sidebar**: Open files, example programs, compilation history, and settings (theme, font size, word wrap, educational mode, `input()` values).
- **Bottom Panel**: Terminal/Output, Problems (click to jump to the line), Tokens, interactive Parse Tree/AST, Symbol Table, original vs optimized TAC side by side, Target Code (click a line to highlight its TAC), and a **Learn** tab that explains each phase step-by-step with facts from your last compilation.

### 🧠 AI Coding Assistant (Gemini, Server-Side Only)
- **Chat Interface**: Floating ✨ button / right sidebar chat backed by `ai_assistant.py` using the official `google-genai` SDK. The API key lives only in `.env` on the server.
- **Capabilities**: Generate code from plain English ("checks whether a number is prime"), explain/debug/fix/optimize code, explain compiler errors and individual compiler phases (Learn tab → "Ask AI about this phase"), and answer compiler-construction questions.
- **Safe Code Actions**: AI code blocks get **Insert into Editor**, **Replace Existing Code** (with confirmation), **Copy**, and **Explain Code** buttons. Fix/optimize/debug suggestions show a current-vs-suggested preview you approve or reject.
- **Subset-Aware**: The assistant is instructed on the exact supported subset and refuses unsupported features with a supported alternative.
- **Graceful Degradation**: Without a key it reports `503` guidance, except "Explain compiler errors", which falls back to a clearly labelled local explainer. Rate-limit and API errors are humanized.

### 🧭 Workspace Views (Top Navigation)
- **Compiler IDE**: The full editor plus six-phase visualizations described above.
- **AI Professor**: Dedicated chat with three teaching modes (Beginner plain-English, University terminology, Expert internals) and suggested questions that attach your *actual* tokens/symbols/TAC/target code as ground truth.
- **Visual Error Detective**: Every real diagnostic categorized (Lexical / Syntax / Semantic / Type / Runtime / Unsupported) with phase, line/column, source snippet and related name. Explain / Analyze-with-Professor / Suggest-Fix actions, with fix preview → Apply/Reject and Undo. Nothing is overwritten silently.
- **Grammar Explorer**: Production rules of the real grammar (click a rule for its terminals/non-terminals), FIRST/FOLLOW sets *computed* by fixed-point algorithms (`grammar_analysis.py`), parsing-strategy and precedence tables, and an expression explorer that shows the parser's leftmost derivation and an expand/collapse parse tree.
- **Compilation Reports**: One-click PDF (`report_gen.py`, ReportLab) generated from a fresh compile of the current editor code: source, tokens, AST, symbol table, TAC, optimization stats, target code, output, diagnostics and performance statistics.

---

## 🧱 System Architecture

```mermaid
flowchart TD
    subgraph Input [Input Layer]
        A1[Source Code]
    end

    subgraph Pipeline [Six-Phase Compiler Pipeline]
        P1["1 · Lexical Analysis<br/>lexer.py"] --> P2["2 · Syntax Analysis<br/>ast_parser.py"]
        P2 --> P3["3 · Semantic Analysis<br/>semantic.py"]
        P3 --> P4["4 · Intermediate Code<br/>intermediate.py"]
        P4 --> P5["5 · Code Optimization<br/>optimizer.py"]
        P5 --> P6["6 · Code Generation<br/>codegen.py"]
    end

    subgraph Outputs [Artifacts and Execution]
        O1[Tokens]
        O2[AST]
        O3[Symbol Table and Diagnostics]
        O4[Three-Address Code]
        O5[Optimized TAC]
        O6[Target Code executed by VM]
    end

    A1 --> P1
    P1 -.-> O1
    P2 -.-> O2
    P3 -.-> O3
    P4 -.-> O4
    P5 -.-> O5
    P6 -.-> O6

    subgraph AI [AI Layer]
        G1[Gemini Assistant]
        G2[AI Professor]
    end

    O1 & O2 & O3 & O4 & O6 -->|ground truth context| G2
    O3 -->|diagnostics| G1

    style Input fill:#f9f9f9,stroke:#333,stroke-width:2px
    style Pipeline fill:#e1f5fe,stroke:#01579b,stroke-width:2px
    style Outputs fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px
    style AI fill:#fff3e0,stroke:#e65100,stroke-width:2px
```

| Phase | Module | Output |
| :--- | :--- | :--- |
| **1 · Lexical Analysis** | `lexer.py` | Tokens (type, value, line, column) |
| **2 · Syntax Analysis** | `ast_parser.py` | AST (recursive-descent parser) |
| **3 · Semantic Analysis** | `semantic.py` | Symbol table, type checks, diagnostics |
| **4 · Intermediate Code** | `intermediate.py` | Three-address code (TAC) |
| **5 · Code Optimization** | `optimizer.py` | Optimized TAC (side-by-side in the IDE) |
| **6 · Code Generation** | `codegen.py` | Assembly-like target code, executed by a VM |

---

## 🚀 Technology Stack

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| **Compiler** | `Python 3.12` (stdlib only) | Six-phase compiler implementation |
| **Web Framework** | `Flask 3` | Same-origin app and REST API (`flask-cors` not required) |
| **AI** | `google-genai` SDK (`google.genai.Client`) | Server-side Gemini assistant and AI Professor |
| **Editor** | `Monaco Editor 0.45.0` (CDN) | VS-Code-style editing, with automatic plain-textarea fallback offline |
| **Frontend** | `HTML / CSS / JavaScript` | Single-page IDE (`templates/index.html`), no build step |
| **Reports** | `ReportLab` | One-click PDF compilation reports |
| **Config** | `python-dotenv` | Loads `.env` |
| **Testing** | `unittest` (stdlib) | 72 tests, no API key needed |

---

## 🔧 Quick Start

### 📋 Prerequisites
- **Python**: 3.12
- **Browser**: Any modern browser (Monaco loads from CDN; works offline in plain-text mode)
- **Optional**: A Gemini API key for the AI assistant

### 🛠️ Run the IDE
```bash
pip install -r requirements.txt
python compiler_gui.py        # http://127.0.0.1:5000
```

### 💻 CLI Demo
```bash
python main.py                # prints all six phases
python test.py                # quick smoke check
python -m unittest discover -s tests -v   # full suite (72 tests, no key needed)
```

<<<<<<< HEAD
### Deploying to Vercel

Vercel uses `pyproject.toml` to load the Flask app from `compiler_gui.py`;
runtime dependencies are declared there as well (and mirrored in
`requirements.txt` for local installs). No `vercel.json` is needed for this
entrypoint. To enable Gemini in production, set
`GEMINI_API_KEY` in the Vercel project's Environment Variables instead of
committing a `.env` file.

### Enabling the AI assistant (Gemini)
=======
### 🤖 Enabling the AI Assistant (Gemini)
>>>>>>> 151c648f098f93c13869d13e3de8746bfd5b3fa2

1. Get a key at <https://aistudio.google.com/apikey>
2. Copy `.env.example` to `.env` (`cp .env.example .env`, or `copy .env.example .env` on Windows) and set:

```env
GEMINI_API_KEY=your_gemini_api_key_here
# Optional
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_TIMEOUT_S=30
```

3. Restart the server. The sidebar status dot turns green when connected.

> `gemini-2.5-flash` was retired for newer keys. If chat reports model-not-found, pick a model your key can access. `GEMINI_TIMEOUT_S` is the per-request timeout in seconds (default 30).

`.env` is git-ignored; the key is never sent to the browser. The backend creates the client with `google.genai.Client(api_key=..., http_options=HttpOptions(timeout=...))` and maps failures to friendly statuses:

| Status | Meaning |
| :--- | :--- |
| `503` | AI not configured |
| `502` | Rejected key / unknown model / service error |
| `429` | Rate limit |
| `504` | Request timeout |

"Explain compiler errors" also works without a key via a clearly labelled local explainer. For `generate`/`fix`/`optimize`/`debug` replies the server additionally compile-checks the extracted code and returns `code_valid` (with a warning note appended when the suggestion does not compile). AI suggestions never overwrite the editor silently: fix-style suggestions require Approve/Reject, and Insert appends rather than replacing.

> A successful live Gemini request requires a valid key in `.env`. Without one, the status endpoint reports `configured: false` and chat actions return `503` guidance (except the local error explainer).

---

## 📖 Supported Language Subset

| Area | Supported |
| :--- | :--- |
| **Statements** | assignment, `+= -= *= /= //= %=`, `print(...)`, `if/elif/else`, `while`, `for x in range(...)`, `break`, `continue`, `pass` |
| **Expressions** | int/float/string/bool literals, `+ - * / // %`, comparisons, `and/or/not`, unary `-`, parentheses |
| **Builtins** | `abs`, `min`, `max`, `int`, `float`, `str`, `len`, `input` (returns str; use `int(input())`) |
| **Misc** | `#` comments, indentation blocks (or same-line suites), `;` or newline terminators (legacy TinyLang programs still run) |

**Not supported** (clear errors, never silently miscompiled): `def`/classes/imports, lists/dicts, indexing/slicing, f-strings, lambdas, comprehensions, `try/except`, chained comparisons, `**`, methods.

Variable names `t0, t1, …` are reserved for compiler temporaries. `/` is true division, `//` floor division, `%` modulo. Variables are typed by first assignment (single global scope).

---

## 🔌 API Reference

| Endpoint | Description |
| :--- | :--- |
| `GET /` | IDE page |
| `GET /api/health` | `{status, phases, gemini_configured, model}` |
| `POST /api/compile` | `{code, stdin?, run?}` → full six-phase result (tokens, AST, symbols, TAC, optimized TAC + stats, target code, output, memory, diagnostics) |
| `POST /api/run`, `POST /compile` | Run / legacy aliases |
| `GET /api/examples` | Example programs |
| `GET /api/grammar` | EBNF grammar + computed FIRST/FOLLOW sets, productions, precedence table, parsing-strategy notes (`grammar_analysis.py`) |
| `POST /api/grammar/explore` | `{expression}` → `{ast, derivation, text}` parsed by the real parser, with a leftmost derivation |
| `POST /api/report` | `{code, stdin?}` → PDF compilation report (`application/pdf` attachment) built from actual compile results (`report_gen.py`, ReportLab) |
| `GET /api/ai/status` | Gemini configured / model / SDK (never the key) |
| `POST /api/ai/chat` | `{message, code?, selected_code?, history?, action?, mode?, context?, diagnostics?}` → `{reply, code, code_valid, mode, model, source, configured}` |

<details>
<summary><b>Click to view <code>/api/ai/chat</code> details</b></summary>

- **Actions**: `professor`, `generate`, `explain`, `explain_selection`, `debug`, `fix`, `optimize`, `explain_error`, `explain_phase`, `ask`
- **Modes**: `beginner` / `university` / `expert`
- **Context**: May carry actual compiler artifacts (`tac`, `optimized_tac`, `target_code`, `tokens`, `symbols`, `ast_text`, `phase`) which the model is instructed to treat as ground truth.
</details>

---

## 🔒 Architecture & Security Notes

- `pipeline.compile_program()` is the single source of truth used by the web app and CLI.
- User programs are **never** run with `eval`/`exec` (or filesystem/subprocess access): they execute on the phase-6 target VM.
- Execution is bounded on several axes, because a step limit alone cannot stop a few steps that double a string or square an integer:

| Limit | Value |
| :--- | :--- |
| **Target steps** | 3,000,000 |
| **Wall-clock time** | 10 seconds |
| **String value / total output** | 1,000,000 characters max |
| **Integer size** | 13,000 bits (~3,913 decimal digits) |
| **Request size** | 256 KB |
| **Source code** | 50,000 characters |
| **`stdin`** | 10,000 characters |

- Violations fail Phase 6 gracefully with partial output preserved. Inputs are validated, and the server binds to `127.0.0.1` with debug off by default.
- Original module APIs are preserved (`Lexer.tokenize`, `Parser.parse`, `SemanticAnalyzer.analyze`, `IntermediateCodeGenerator.generate`, `Interpreter`) and legacy `;`-terminated programs still compile.

---

## 🧪 Testing

```bash
python -m unittest discover -s tests -v   # unit + API suites (72 tests, no key needed)
python test.py                            # quick end-to-end smoke check (5 checks)
python main.py                            # CLI demo printing all six phases
```

| Test Suite | Coverage |
| :--- | :--- |
| `tests/test_compiler.py` | Lexer, parser, semantic analysis, TAC, optimizer (incl. behavior preservation), target VM, examples, nested loops, type mismatches, invalid tokens/syntax, unsupported features, div-by-zero, infinite loops, and execution resource limits (string/int growth caps, output cap, wall-clock timeout) |
| `tests/test_api.py` | Flask endpoints and AI integration with a mocked Gemini client (including the no-key `503` and local-explainer paths) |
| `tests/test_new_features.py` | Grammar analysis (computed FIRST/FOLLOW, derivations), grammar/report/professor endpoints, and professor teaching modes with a mocked client |

The suite passes without a real API key.

---

## 📁 Project Directory Structure

```text
PyPhaseViz/
├── lexer.py              # Phase 1 - lexical analysis
├── ast_parser.py         # Phase 2 - syntax analysis + AST (+ JSON export)
├── semantic.py           # Phase 3 - semantic analysis + symbol table
├── intermediate.py       # Phase 4 - TAC generation
├── optimizer.py          # Phase 5 - constant folding/propagation, CSE, DCE
├── codegen.py            # Phase 6 - target code generation + VM execution
├── interpreter.py        # TAC interpreter + shared runtime semantics
├── pipeline.py           # Six-phase orchestration (used by app + CLI)
├── grammar_analysis.py   # Computed FIRST/FOLLOW + derivations for the Grammar Explorer
├── ai_assistant.py       # Gemini integration (server-side)
├── report_gen.py         # PDF compilation reports (ReportLab)
├── examples.py           # Built-in example programs
├── compiler_gui.py       # Flask app + API
├── main.py               # CLI driver
├── test.py               # Smoke check
├── templates/
│   └── index.html        # Monaco IDE + AI sidebar
├── tests/                # unittest suites (72 tests)
└── .env.example          # Configuration template (copy to .env; never commit .env)
```

---

## ⚠️ Limitations

<details>
<summary><b>Click to view Limitations & Considerations</b></summary>

- **Scope**: Single global scope; no user-defined functions/classes/data structures (by design: the subset is what the six phases implement).
- **`range()` Step 0**: A non-literal step of 0 is caught by the execution step/time limits rather than statically.
- **Resource Caps** (by design, for safe shared hosting): strings and total output ≤ 1,000,000 characters, integers ≤ 13,000 bits (~3,913 digits, e.g. `2000!` is rejected), 3,000,000 steps and 10 s wall clock per run.
- **AI Availability**: The AI assistant needs a valid `GEMINI_API_KEY` for chat actions (error explanation works locally without one); model availability depends on the key.
- **Offline Editor**: Monaco loads from CDN; offline it gracefully degrades to a plain-text editor with the same compile/run/AI features.
</details>

---

## 🤝 Contributing

Contributions to improve the compiler phases, grammar coverage or AI teaching modes are welcome.

1. Fork the Project
2. Create your Feature Branch (`git checkout -b feature/AmazingFeature`)
3. Commit your Changes (`git commit -m 'feat: Add some AmazingFeature'`)
4. Push to the Branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

---

<div align="center">

### Built with obsession by **Salik Ahmad** 🤖

<p>
  <a href="https://salikahmad.vercel.app/" target="_blank">
    <img src="https://img.shields.io/badge/Website-salikahmad.vercel.app-818CF8?style=for-the-badge&logo=vercel&logoColor=white&labelColor=0d0d0d" alt="Website" />
  </a>
  <a href="https://www.linkedin.com/in/salik-ahmad-programmer/" target="_blank">
    <img src="https://img.shields.io/badge/LinkedIn-Salik%20Ahmad-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white&labelColor=0d0d0d" alt="LinkedIn" />
  </a>
  <a href="https://github.com/SalikAhmad702" target="_blank">
    <img src="https://img.shields.io/badge/GitHub-SalikAhmad702-181717?style=for-the-badge&logo=github&logoColor=white&labelColor=0d0d0d" alt="GitHub" />
  </a>
</p>

<br/>

<a href="https://salikahmad.vercel.app/">
  <img src="https://readme-typing-svg.herokuapp.com?font=JetBrains+Mono&size=16&duration=4000&pause=1000&color=818CF8&center=true&vCenter=true&width=700&lines=AI%2FML+Engineer;Compiler+Construction+Enthusiast;Multimodal+RAG+Architect;Copyright+©+2026+Salik+Ahmad." alt="Footer Typing" />
</a>

<br/>

<img src="https://capsule-render.vercel.app/api?type=shark&color=0:0f0c29,50:302b63,100:24243e&height=140&section=footer" width="100%"/>

</div>
