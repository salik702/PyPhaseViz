"""
PyPhaseViz web server (Flask).

Run:  python compiler_gui.py        (http://127.0.0.1:5000)

Endpoints:
  GET  /                    IDE page
  GET  /api/health          {status, gemini_configured, model}
  POST /api/compile         {code, stdin?, run?}  -> full 6-phase result
  POST /api/run             alias of compile with run=true
  POST /compile             legacy alias (same payload/response)
  GET  /api/examples        example programs
  GET  /api/grammar         the supported grammar (EBNF)
  GET  /api/ai/status       {configured, model, sdk_available} (never the key)
  POST /api/ai/chat         {message, code?, selected_code?, history?, action?, diagnostics?}
                            -> {reply, code, model, source, configured}

The Gemini key is read from the environment / .env on the server only.
User programs are never executed with eval/exec: they run on the phase-6
target VM with a step limit. Request bodies are size-capped and validated.
"""

import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

from flask import Flask, render_template, request, jsonify, make_response

from pipeline import compile_program, MAX_SOURCE_LENGTH
from ast_parser import GRAMMAR
from examples import EXAMPLES
import ai_assistant
from ai_assistant import AIError
from grammar_analysis import grammar_summary, explore_expression

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 256 * 1024  # 256 KB hard cap on requests


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/health')
def health():
    status = ai_assistant.ai_status()
    return jsonify({
        'status': 'ok',
        'phases': 6,
        'gemini_configured': status['configured'],
        'model': status['model'],
    })


def _json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None
    return data


def _run_compile(data, force_run=None):
    code = data.get('code', '')
    if not isinstance(code, str):
        return jsonify({'success': False,
                        'error': 'Field "code" must be a string'}), 400
    if len(code) > MAX_SOURCE_LENGTH:
        return jsonify({'success': False,
                        'error': f'Source too large (max {MAX_SOURCE_LENGTH} characters)'}), 400
    stdin_text = data.get('stdin', '')
    if not isinstance(stdin_text, str):
        stdin_text = ''
    run_flag = data.get('run', True)
    if force_run is not None:
        run_flag = force_run
    result = compile_program(code, stdin_text=stdin_text[:10000],
                             run=bool(run_flag))
    return jsonify(result)


@app.route('/api/compile', methods=['POST'])
def api_compile():
    data = _json_body()
    if data is None:
        return jsonify({'success': False, 'error': 'JSON body required'}), 400
    return _run_compile(data)


@app.route('/api/run', methods=['POST'])
def api_run():
    data = _json_body()
    if data is None:
        return jsonify({'success': False, 'error': 'JSON body required'}), 400
    return _run_compile(data, force_run=True)


@app.route('/compile', methods=['POST'])
def legacy_compile():
    """Backward-compatible alias used by the original interface."""
    data = _json_body()
    if data is None:
        return jsonify({'success': False, 'error': 'JSON body required'}), 400
    return _run_compile(data)


@app.route('/api/examples')
def api_examples():
    return jsonify({'examples': EXAMPLES})


@app.route('/api/grammar')
def api_grammar():
    payload = {'grammar': GRAMMAR}
    payload.update(grammar_summary())
    return jsonify(payload)


@app.route('/api/grammar/explore', methods=['POST'])
def api_grammar_explore():
    data = _json_body()
    if data is None:
        return jsonify({'error': 'JSON body required'}), 400
    expression = data.get('expression', '')
    if not isinstance(expression, str) or not expression.strip():
        return jsonify({'error': 'Enter an expression to explore.'}), 400
    if len(expression) > 500 or '\n' in expression:
        return jsonify({'error': 'Expression too long or contains a newline.'}), 400
    try:
        return jsonify(explore_expression(expression.strip()))
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400


@app.route('/api/report', methods=['POST'])
def api_report():
    """Generate a PDF compilation report from actual compile results."""
    data = _json_body()
    if data is None:
        return jsonify({'error': 'JSON body required'}), 400
    code = data.get('code', '')
    if not isinstance(code, str) or not code.strip():
        return jsonify({'error': 'Write some code first, then generate the report.'}), 400
    if len(code) > MAX_SOURCE_LENGTH:
        return jsonify({'error': f'Code too long (max {MAX_SOURCE_LENGTH} characters).'}), 400
    stdin_text = data.get('stdin', '')
    if not isinstance(stdin_text, str):
        stdin_text = ''
    try:
        from report_gen import generate_report_pdf
        pdf_bytes = generate_report_pdf(code, stdin_text=stdin_text[:10000])
    except Exception:
        return jsonify({'error': 'Report generation failed on the server. '
                                  'Try a smaller program.'}), 500
    response = make_response(pdf_bytes)
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = (
        'attachment; filename="pyphaseviz-compilation-report.pdf"')
    return response


@app.route('/api/ai/status')
def api_ai_status():
    return jsonify(ai_assistant.ai_status())


@app.route('/api/ai/chat', methods=['POST'])
def api_ai_chat():
    data = _json_body()
    if data is None:
        return jsonify({'error': 'JSON body required', 'configured': False}), 400

    message = data.get('message', '')
    if not isinstance(message, str) or not message.strip():
        return jsonify({'error': 'Please type a message.', 'configured': False}), 400
    if len(message) > 4000:
        return jsonify({'error': 'Message too long (max 4000 characters).',
                        'configured': False}), 400

    code = data.get('code', '') if isinstance(data.get('code', ''), str) else ''
    selected = data.get('selected_code', '')
    selected = selected if isinstance(selected, str) else ''

    history = []
    raw_history = data.get('history') or []
    if isinstance(raw_history, list):
        for turn in raw_history[-20:]:
            if isinstance(turn, dict):
                history.append({
                    'role': 'user' if turn.get('role') == 'user' else 'model',
                    'text': str(turn.get('text', ''))[:2000],
                })

    diagnostics = []
    raw_diags = data.get('diagnostics') or []
    if isinstance(raw_diags, list):
        for d in raw_diags[:20]:
            if isinstance(d, dict):
                diagnostics.append({
                    'text': str(d.get('text') or d.get('message') or '')[:500],
                    'message': str(d.get('message') or '')[:500],
                    'line': d.get('line') if isinstance(d.get('line'), int) else 0,
                })

    action = data.get('action', 'ask')
    if not isinstance(action, str):
        action = 'ask'

    mode = data.get('mode', 'university')
    if not isinstance(mode, str):
        mode = 'university'
    mode = ai_assistant.normalize_mode(mode)

    # Optional compiler-artifact context (actual TAC/tokens/symbols for the
    # AI Professor). Strict allowlist + truncation; never trusted further.
    raw_context = data.get('context')
    context = None
    if isinstance(raw_context, dict):
        context = {}
        phase = raw_context.get('phase')
        if isinstance(phase, (str, int)):
            context['phase'] = str(phase)[:120]
        for key in ('tac', 'optimized_tac', 'target_code', 'tokens', 'ast_text'):
            value = raw_context.get(key)
            if isinstance(value, list):
                context[key] = [str(v)[:300] for v in value[:80]]
            elif isinstance(value, str):
                context[key] = value[:4000]
        symbols = raw_context.get('symbols')
        if isinstance(symbols, list):
            cleaned = []
            for s in symbols[:60]:
                if isinstance(s, dict):
                    cleaned.append({
                        'name': str(s.get('name', ''))[:80],
                        'type': str(s.get('type', ''))[:40],
                        'line': s.get('line') if isinstance(s.get('line'), int) else 0,
                        'kind': str(s.get('kind', ''))[:40],
                    })
            if cleaned:
                context['symbols'] = cleaned
        if not context:
            context = None

    try:
        result = ai_assistant.chat(
            message, code=code[:20000], selected_code=selected[:12000],
            history=history, action=action, diagnostics=diagnostics,
            mode=mode, context=context)
    except AIError as exc:
        return jsonify({'error': exc.message,
                        'configured': ai_assistant.is_configured()}), exc.status
    return jsonify(result)


@app.errorhandler(413)
def request_too_large(_error):
    return jsonify({'success': False, 'error': 'Request too large'}), 413


@app.errorhandler(404)
def not_found(_error):
    if request.path.startswith('/api/'):
        return jsonify({'success': False, 'error': 'Not found'}), 404
    return _error


def main():
    port = int(os.environ.get('PORT', '5000'))
    debug = os.environ.get('FLASK_DEBUG', '') == '1'
    print('PyPhaseViz starting on http://127.0.0.1:%d' % port)
    print('Gemini configured:', ai_assistant.is_configured())
    app.run(host='127.0.0.1', port=port, debug=debug)


if __name__ == '__main__':
    main()
