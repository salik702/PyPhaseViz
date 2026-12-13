"""
AI CODING ASSISTANT (backend) - Google Gemini via the official google-genai SDK.

The API key is read ONLY from the GEMINI_API_KEY environment variable
(loaded from .env by the app) and is never sent to the browser.
Model: GEMINI_MODEL env var, default 'gemini-3.5-flash-lite' (gemini-2.5-flash
was retired for newer keys; verified live against the API).

Errors are mapped to friendly messages with an HTTP status hint and never
leak keys or stack traces. When no key is configured, the 'explain_error'
action still works with a small local rule-based explainer (clearly labelled
source='local'); every other action reports that Gemini is not configured.
"""

import os
import re

DEFAULT_MODEL = 'gemini-3.5-flash-lite'

SUPPORTED_SUBSET = """SUPPORTED PyPhaseViz Python subset (generate ONLY this):
- Statements: assignment (x = expr), augmented assignment (+= -= *= /= //= %=),
  print(expr, ...) as a statement, if/elif/else blocks, while loops,
  for <var> in range(...) loops (1-3 integer args, negative step allowed),
  break, continue, pass. Indentation blocks with colons. Semicolons/newlines end statements.
- Expressions: int/float/string/bool literals, variables, + - * / // %,
  comparisons == != < <= > >=, and/or/not, unary -, parentheses.
- Builtin calls ONLY: print (statement), abs(x), min(...), max(...), int(x),
  float(x), str(x), len(s), input(prompt) (returns a string; use int(input(...)) for numbers).
- Variables are typed by their first assignment; int promotes to float.
  Variable names t0, t1, t2... are RESERVED for compiler temporaries - never use them.
NOT supported (never generate; if asked, say it is unsupported and offer a subset alternative):
  functions/def, classes, imports, lists/dicts/sets, indexing, slicing, f-strings,
  lambdas, comprehensions, try/except, chained comparisons, ** power operator,
  methods, multiple assignment, user-defined anything."""

SYSTEM_INSTRUCTION = (
    "You are the PyPhaseViz AI coding assistant, embedded in a university "
    "Compiler Construction IDE. You help students write, debug, explain and "
    "optimize programs, and you explain the six compiler phases (lexical "
    "analysis, syntax analysis, semantic analysis, intermediate code, "
    "optimization, code generation).\n\n"
    + SUPPORTED_SUBSET
    + "\n\nFormatting rules:\n"
    "- When you provide code, put it in ONE fenced python code block.\n"
    "- Keep explanations brief and clear; use simple language for compiler errors.\n"
    "- Only use supported constructs in code. If the request needs an unsupported "
    "feature, say so plainly and give the closest supported alternative."
)

ACTION_INSTRUCTIONS = {
    'professor': "Act as a Compiler Construction professor answering the student's "
                 "question. Base every claim about this program on the actual "
                 "compiler artifacts provided (tokens, AST, symbol table, TAC, "
                 "target code); never invent compiler output. If an artifact you "
                 "need was not provided, say so and explain what it would show.",
    'generate': "Write a complete, runnable PyPhaseViz program for the request. "
                "Put the code in one python block, then briefly explain it.",
    'explain': "Explain the provided code step by step in simple language.",
    'explain_selection': "Explain the selected code step by step in simple language.",
    'debug': "Find the bugs in the provided code (syntax, semantic and logic). "
             "Explain each bug, then give a corrected full program in one python block.",
    'fix': "Fix the provided code. Explain the fix briefly, then give the corrected "
           "full program in one python block.",
    'optimize': "Optimize the provided code without changing its output. Explain the "
                "optimization, then give the optimized full program in one python block.",
    'explain_error': "Explain these compiler diagnostics in simple language and say "
                     "how to fix each one. If corrected code is helpful, put it in one python block.",
    'explain_phase': "Explain the compiler phase named in the user request in simple "
                     "language: what it consumes, what it produces, one tiny example, "
                     "and which IDE tab shows its result. Refer to phases by number and "
                     "name (1 Lexical Analysis, 2 Syntax Analysis, 3 Semantic Analysis, "
                     "4 Intermediate Code Generation, 5 Code Optimization, "
                     "6 Code Generation & Execution).",
    'ask': "Answer the user's question. If they ask for code, use one python block.",
}

# AI Professor teaching modes. The mode only changes explanation style/depth;
# the supported-subset and artifact-truth rules always apply.
MODES = {
    'beginner': ("TEACHING MODE: Beginner. Explain in simple everyday English. "
                 "Avoid jargon; when a technical word is unavoidable, define it in "
                 "one short sentence. Use small concrete examples. Keep answers "
                 "short and encouraging."),
    'university': ("TEACHING MODE: University. Explain using correct Compiler "
                   "Construction terminology (token, parse tree, AST, symbol "
                   "table, three-address code, basic block, liveness, ...), "
                   "define terms precisely, and connect the explanation to "
                   "what this PyPhaseViz pipeline actually does."),
    'expert': ("TEACHING MODE: Expert. Give a detailed technical treatment: "
               "algorithms and data structures (fixed-point FIRST/FOLLOW "
               "computation, recursive-descent LL parsing, precedence "
               "stratification, constant/copy propagation, CSE, liveness-based "
               "DCE, accumulator-machine code generation), invariants, edge "
               "cases, and complexity where relevant. Assume strong background."),
}
DEFAULT_MODE = 'university'


def normalize_mode(mode):
    mode = str(mode or '').strip().lower()
    return mode if mode in MODES else DEFAULT_MODE

_CODE_BLOCK_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.DOTALL)


class AIError(Exception):
    def __init__(self, message, status=502):
        self.message = message
        self.status = status
        super().__init__(message)


def get_model_name():
    return os.environ.get('GEMINI_MODEL', '').strip() or DEFAULT_MODEL


def get_api_key():
    return os.environ.get('GEMINI_API_KEY', '').strip()


def is_configured():
    return bool(get_api_key())


def ai_status():
    return {
        'configured': is_configured(),
        'model': get_model_name() if is_configured() else None,
        'sdk_available': _sdk_available(),
    }


def _sdk_available():
    try:
        import google.genai  # noqa: F401
        return True
    except Exception:
        return False


def get_timeout_ms():
    """Per-request HTTP timeout in milliseconds (SDK HttpOptions units).

    Override with GEMINI_TIMEOUT_S (seconds) in the environment/.env.
    """
    try:
        seconds = float(os.environ.get('GEMINI_TIMEOUT_S', '').strip() or 30)
    except ValueError:
        seconds = 30
    return max(1000, int(seconds * 1000))


def _get_client():
    api_key = get_api_key()
    if not api_key:
        return None
    from google import genai
    try:
        from google.genai import types
        http_options = types.HttpOptions(timeout=get_timeout_ms())
        return genai.Client(api_key=api_key, http_options=http_options)
    except Exception:
        return genai.Client(api_key=api_key)


def extract_code(reply):
    match = _CODE_BLOCK_RE.search(reply or '')
    return match.group(1).rstrip('\n') if match else None


# ---------------------------------------------------------------------------
# Local fallback for explain_error (works without an API key, labelled local)
# ---------------------------------------------------------------------------

def local_explain_error(message, diagnostics, code):
    lines = []
    lines.append("Gemini is not configured, so here is a local explanation of "
                 "the compiler diagnostics (set GEMINI_API_KEY in .env for the "
                 "full AI assistant):")
    if not diagnostics:
        lines.append("- No diagnostics were provided. Run Compile first, then ask again.")
    for diag in diagnostics:
        text = diag.get('text') or diag.get('message') or str(diag)
        where = f" (line {diag['line']})" if diag.get('line') else ""
        lines.append(f"\n- {text}{where}")
        lowered = text.lower()
        if 'used before declaration' in lowered or 'undeclared' in lowered:
            m = re.search(r"'(\w+)'", text)
            var = m.group(1) if m else 'the variable'
            lines.append(f"  Fix: assign a value to '{var}' before using it, "
                         f"for example: {var} = 0")
        elif 'type mismatch' in lowered or 'cannot be applied' in lowered:
            lines.append("  Fix: both sides of an operation/assignment must have "
                         "compatible types (numbers with numbers, strings with "
                         "strings). Convert with int(...), float(...) or str(...).")
        elif 'division by zero' in lowered:
            lines.append("  Fix: make sure the divisor is never zero - check the "
                         "condition before dividing.")
        elif 'syntax' in lowered or 'expected' in lowered:
            lines.append("  Fix: check the highlighted line for a missing ')' , "
                         "':' after if/while/for, or wrong indentation.")
        elif 'break' in lowered or 'continue' in lowered:
            lines.append("  Fix: break/continue can only be used inside a loop body.")
        elif 'range()' in lowered:
            lines.append("  Fix: PyPhaseViz supports loops like "
                         "'for i in range(10):' - range() cannot be used elsewhere.")
        elif 'not supported' in lowered or 'only the builtin' in lowered:
            lines.append("  Fix: PyPhaseViz supports only builtins abs, min, max, "
                         "int, float, str, len, input and the constructs listed "
                         "in the supported subset.")
    return '\n'.join(lines)


# ---------------------------------------------------------------------------
# Main chat entry point
# ---------------------------------------------------------------------------

def _validate_generated_code(code):
    """True if the suggested code compiles through all six phases (not run).

    Best-effort only: any internal failure returns True so the assistant
    never blocks a reply because of the validator itself.
    """
    try:
        from pipeline import compile_program
        result = compile_program(code, run=False)
        return bool(result.get('success'))
    except Exception:
        return True

def _context_section(context):
    """Render actual compiler artifacts (sent by the IDE) for the prompt.

    These are the ground truth for questions like 'why did my compiler
    generate this TAC?' - the model must explain them, not invent its own.
    """
    if not isinstance(context, dict) or not context:
        return ''
    parts = []

    def render_lines(value, limit=60):
        if isinstance(value, list):
            lines = [str(v) for v in value[:limit]]
        else:
            lines = str(value).splitlines()[:limit]
        return '\n'.join(lines)[:4000]

    phase = context.get('phase')
    if phase:
        parts.append(f"[Compiler phase being discussed: {phase}]")
    for key, label in (('tac', 'Original three-address code (Phase 4)'),
                       ('optimized_tac', 'Optimized three-address code (Phase 5)'),
                       ('target_code', 'Target code (Phase 6)'),
                       ('ast_text', 'AST (Phase 2, text form)')):
        if context.get(key):
            parts.append(f"[{label}]\n{render_lines(context[key])}")
    symbols = context.get('symbols')
    if isinstance(symbols, list) and symbols:
        rows = []
        for s in symbols[:60]:
            if isinstance(s, dict):
                rows.append(f"{s.get('name')}: {s.get('type')} "
                            f"(declared line {s.get('line')}, kind {s.get('kind')})")
            else:
                rows.append(str(s))
        parts.append('[Symbol table (Phase 3)]\n' + '\n'.join(rows)[:4000])
    tokens = context.get('tokens')
    if isinstance(tokens, list) and tokens:
        parts.append('[Token stream (Phase 1, truncated)]\n'
                     + render_lines(tokens))
    if not parts:
        return ''
    return ('\n\nActual compiler output for the current program - this is the '
            'source of truth; explain THIS output and never invent different '
            'tokens, TAC, symbols or target code:\n' + '\n\n'.join(parts))


def _build_prompt(message, code, selected_code, history, action, diagnostics,
                  context=None):
    parts = []
    instruction = ACTION_INSTRUCTIONS.get(action, ACTION_INSTRUCTIONS['ask'])
    parts.append(f"Task: {instruction}\n")
    if selected_code:
        parts.append("Selected code from the editor:\n```python\n"
                     + selected_code[:8000] + "\n```\n")
    if code and code != selected_code:
        parts.append("Full current editor code:\n```python\n"
                     + code[:12000] + "\n```\n")
    if diagnostics:
        diag_text = '\n'.join(
            f"- {d.get('text') or d.get('message')}" for d in diagnostics[:20])
        parts.append(f"Current compiler diagnostics:\n{diag_text}\n")
    if history:
        transcript = []
        for turn in history[-10:]:
            role = 'User' if turn.get('role') in ('user', 'User') else 'Assistant'
            transcript.append(f"{role}: {str(turn.get('text', ''))[:2000]}")
        parts.append("Conversation so far:\n" + '\n'.join(transcript) + '\n')
    context_text = _context_section(context)
    if context_text:
        parts.append(context_text + '\n')
    parts.append(f"User request:\n{message}")
    return '\n'.join(parts)


def chat(message, code='', selected_code='', history=None, action='ask',
         diagnostics=None, mode='university', context=None):
    """Returns dict(reply, code, code_valid, mode, model, source, configured)
    or raises AIError."""
    message = (message or '').strip()
    if not message:
        raise AIError('Please type a message for the AI assistant.', 400)
    action = action if action in ACTION_INSTRUCTIONS else 'ask'
    mode = normalize_mode(mode)

    client = _get_client()
    if client is None:
        if action == 'explain_error':
            return {
                'reply': local_explain_error(message, diagnostics or [], code),
                'code': None, 'code_valid': None, 'mode': mode, 'model': None,
                'source': 'local', 'configured': False,
            }
        raise AIError(
            'Gemini API is not configured. Create a .env file with '
            'GEMINI_API_KEY=<your key> (see .env.example), then restart the server.',
            503)

    prompt = _build_prompt(message, code or '', selected_code or '',
                           history or [], action, diagnostics or [],
                           context=context)
    try:
        from google.genai import types
        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION + '\n\n' + MODES[mode],
            temperature=0.4,
            max_output_tokens=2048,
        )
        response = client.models.generate_content(
            model=get_model_name(), contents=prompt, config=config)
        reply = (response.text or '').strip()
    except Exception as exc:  # never leak the key or stack trace
        text = str(exc)
        lowered = text.lower()
        exc_name = type(exc).__name__.lower()
        if 'timeout' in lowered or 'timed out' in lowered or 'timeout' in exc_name \
                or '504' in text:
            raise AIError('The AI service took too long to respond (request '
                          'timed out). Please try again.', 504)
        if '429' in text or 'resource_exhausted' in lowered or 'rate' in lowered:
            raise AIError('Gemini rate limit reached - wait a moment and try again.',
                          429)
        if 'api key' in lowered or 'permission' in lowered or '401' in text \
                or '403' in text or ('invalid' in lowered and 'key' in lowered):
            raise AIError('Gemini rejected the API key. Check GEMINI_API_KEY in .env.',
                          502)
        if 'not found' in lowered or '404' in text:
            raise AIError(
                f"Gemini model '{get_model_name()}' was not found for this key. "
                f"Set GEMINI_MODEL in .env to a model available to your key "
                f"(for example gemini-3.5-flash-lite).", 502)
        raise AIError('The AI service could not be reached. Please try again.', 502)

    if not reply:
        raise AIError('The AI returned an empty reply. Please try again.', 502)

    extracted = extract_code(reply)
    code_valid = None
    if extracted is not None and action in ('generate', 'fix', 'optimize', 'debug'):
        code_valid = _validate_generated_code(extracted)
        if code_valid is False:
            reply += ("\n\nNote: this suggested code does not currently compile "
                      "in PyPhaseViz (it may use an unsupported construct). You can "
                      "still insert and edit it, or ask me to fix it.")
    return {
        'reply': reply,
        'code': extracted,
        'code_valid': code_valid,
        'mode': mode,
        'model': get_model_name(),
        'source': 'gemini',
        'configured': True,
    }
