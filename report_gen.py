"""
COMPILATION REPORT GENERATOR: professional PDF from *actual* compile results.

generate_report_pdf() runs the real six-phase pipeline (pipeline.compile_program)
on the submitted source and renders whatever phases produced into a formatted
PDF with ReportLab Platypus: title page, source listing, token table, AST text,
semantic summary, symbol table, original/optimized TAC, optimization stats,
target code, execution output/memory, diagnostics, and performance statistics.

Large inputs are handled gracefully: long listings are truncated with an
explicit note (counts in the Performance section always report true totals).
"""

import io
from datetime import datetime
from xml.sax.saxutils import escape

from pipeline import compile_program

MAX_TOKEN_ROWS = 300
MAX_CODE_LINES = 400
MAX_SOURCE_DISPLAY = 20000
MAX_TEXT_DISPLAY = 8000

_TITLE = 'PyPhaseViz Compilation Report'


def _styles():
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib import colors

    ink = colors.HexColor('#1b2430')
    accent = colors.HexColor('#2451c4')
    styles = {
        'title': ParagraphStyle('title', fontName='Helvetica-Bold', fontSize=22,
                                leading=26, textColor=ink, spaceAfter=4),
        'subtitle': ParagraphStyle('subtitle', fontName='Helvetica', fontSize=11,
                                   leading=15, textColor=colors.HexColor('#5b6575'),
                                   spaceAfter=2),
        'h1': ParagraphStyle('h1', fontName='Helvetica-Bold', fontSize=14,
                             leading=18, textColor=accent, spaceBefore=14,
                             spaceAfter=6),
        'h2': ParagraphStyle('h2', fontName='Helvetica-Bold', fontSize=11.5,
                             leading=15, textColor=ink, spaceBefore=10,
                             spaceAfter=4),
        'body': ParagraphStyle('body', fontName='Helvetica', fontSize=10,
                               leading=14, textColor=ink, alignment=TA_LEFT,
                               spaceAfter=6),
        'code': ParagraphStyle('code', fontName='Courier', fontSize=8.2,
                               leading=11, textColor=ink, leftIndent=6,
                               spaceAfter=6),
        'cell': ParagraphStyle('cell', fontName='Helvetica', fontSize=8.5,
                               leading=11, textColor=ink),
        'cellmono': ParagraphStyle('cellmono', fontName='Courier', fontSize=8.2,
                                   leading=10.5, textColor=ink),
        'cellhead': ParagraphStyle('cellhead', fontName='Helvetica-Bold',
                                   fontSize=8.5, leading=11,
                                   textColor=colors.white),
        'note': ParagraphStyle('note', fontName='Helvetica-Oblique', fontSize=9,
                               leading=12,
                               textColor=colors.HexColor('#5b6575'), spaceAfter=6),
    }
    return styles


def _code_block(text, styles, max_chars=None):
    from reportlab.platypus import Paragraph
    text = text or ''
    note = ''
    if max_chars and len(text) > max_chars:
        text = text[:max_chars]
        note = f'... (truncated at {max_chars} characters for readability)'
    html = escape(text).replace('\n', '<br/>')
    flow = [Paragraph(html or '(empty)', styles['code'])]
    if note:
        flow.append(Paragraph(escape(note), styles['note']))
    return flow


def _table(headers, rows, widths, styles):
    from reportlab.platypus import Table, TableStyle, Paragraph
    from reportlab.lib import colors

    def cell(value, mono=False, head=False):
        style = styles['cellhead'] if head else (styles['cellmono'] if mono else styles['cell'])
        return Paragraph(escape(str(value)), style)

    data = [[cell(h, head=True) for h in headers]]
    for row in rows:
        data.append(row)
    table = Table(data, colWidths=widths, repeatRows=1, hAlign='LEFT')
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2451c4')),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#c8cfdd')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1),
         [colors.white, colors.HexColor('#eef1f7')]),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
    ]))
    return table


def _header_footer(canvas, doc):
    from reportlab.lib.pagesizes import A4
    canvas.saveState()
    width, _height = A4
    canvas.setStrokeColor(_ACCENT)
    canvas.setLineWidth(0.6)
    canvas.line(doc.leftMargin, _height - 42, width - doc.rightMargin, _height - 42)
    canvas.setFont('Helvetica', 8)
    canvas.setFillColor(_MUTED)
    canvas.drawString(doc.leftMargin, _height - 34, _TITLE)
    canvas.drawRightString(width - doc.rightMargin, _height - 34,
                           'Six-phase Python-subset compiler')
    canvas.line(doc.leftMargin, 42, width - doc.rightMargin, 42)
    canvas.drawString(doc.leftMargin, 30, 'Generated by PyPhaseViz from actual compilation results')
    canvas.drawRightString(width - doc.rightMargin, 30, f'Page {doc.page}')
    canvas.restoreState()


from reportlab.lib import colors as _colors
_ACCENT = _colors.HexColor('#2451c4')
_MUTED = _colors.HexColor('#5b6575')


def _lines_text(items, render):
    lines = [render(it) for it in items]
    note = ''
    if len(lines) > MAX_CODE_LINES:
        lines = lines[:MAX_CODE_LINES]
        note = f'... (truncated: showing {MAX_CODE_LINES} of {len(items)} lines; full listing in the IDE)'
    return '\n'.join(lines), note


def generate_report_pdf(code, stdin_text=''):
    """Compile `code` and return PDF bytes for a professional report."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                    PageBreak, KeepTogether)

    result = compile_program(code, stdin_text=stdin_text)
    styles = _styles()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=20 * mm, bottomMargin=18 * mm,
        title=_TITLE, author='PyPhaseViz')
    page_width = A4[0] - 36 * mm
    story = []
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    failed = result.get('failed_phase')
    outcome = ('Compilation FAILED at Phase %d (%s)' % (failed, _phase_name(result, failed))
               if failed else 'Compilation succeeded; program executed')
    total_lines = len((code or '').splitlines()) or 1

    # 1. Title / report information -------------------------------------------
    story.append(Paragraph(_TITLE, styles['title']))
    story.append(Paragraph(
        'A six-phase compiler report for a Python-subset program: lexical '
        'analysis, syntax analysis, semantic analysis, intermediate code '
        'generation (three-address code), code optimization, and target code '
        'generation with VM execution.', styles['subtitle']))
    info_rows = [
        ['Generated', now],
        ['Outcome', outcome],
        ['Source size', f'{len(code)} characters, {total_lines} line(s)'],
        ['Target steps executed', str(result.get('steps', 0))],
        ['Tokens', str(len(result.get('tokens', [])))],
        ['TAC instructions (original / optimized)',
         f"{len(result.get('tac', []))} / {len(result.get('optimized_tac', []))}"],
        ['Target instructions', str(len(result.get('target_code', [])))],
        ['Diagnostics', str(len(result.get('diagnostics', [])))],
    ]
    story.append(Spacer(1, 4 * mm))
    story.append(_table(['Report information', 'Value'],
                        [[Paragraph(escape(k), styles['cell']),
                          Paragraph(escape(v), styles['cell'])] for k, v in info_rows],
                        [page_width * 0.42, page_width * 0.58], styles))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(
        'Phase outcomes: ' + '; '.join(
            f"{p['phase']}. {p['name']} — {p['status']}" for p in result.get('phases', [])),
        styles['body']))

    # 2. Source code ------------------------------------------------------------
    story.append(Paragraph('1. Original source code', styles['h1']))
    story.extend(_code_block(code, styles, MAX_SOURCE_DISPLAY))

    # 3. Lexical analysis ---------------------------------------------------------
    story.append(PageBreak())
    story.append(Paragraph('2. Lexical analysis (Phase 1)', styles['h1']))
    toks = result.get('tokens', [])
    story.append(Paragraph(
        f"The lexer produced {len(toks)} token(s). Each token records its type, "
        'exact text, and line/column position.', styles['body']))
    if toks:
        rows = []
        for tok in toks[:MAX_TOKEN_ROWS]:
            rows.append([Paragraph(escape(str(tok['index'])), styles['cellmono']),
                         Paragraph(escape(str(tok['type'])), styles['cellmono']),
                         Paragraph(escape(str(tok['value'])), styles['cellmono']),
                         Paragraph(escape(str(tok['line'])), styles['cellmono']),
                         Paragraph(escape(str(tok['column'])), styles['cellmono'])])
        story.append(_table(['#', 'Token type', 'Value', 'Line', 'Column'],
                            rows,
                            [page_width * 0.08, page_width * 0.28,
                             page_width * 0.36, page_width * 0.14,
                             page_width * 0.14], styles))
        if len(toks) > MAX_TOKEN_ROWS:
            story.append(Paragraph(
                f'... (truncated: showing {MAX_TOKEN_ROWS} of {len(toks)} tokens)',
                styles['note']))
    else:
        story.append(Paragraph('No tokens (compilation stopped before lexical output).',
                               styles['body']))

    # 4. Syntax analysis ----------------------------------------------------------
    story.append(Paragraph('3. Syntax analysis (Phase 2)', styles['h1']))
    story.append(Paragraph(_phase_message(result, 2), styles['body']))
    story.append(Paragraph('Abstract syntax tree (text form)', styles['h2']))
    story.extend(_code_block(result.get('ast_text', ''), styles, MAX_TEXT_DISPLAY))

    # 5/6. Semantic analysis + symbol table ---------------------------------------
    story.append(Paragraph('4. Semantic analysis (Phase 3)', styles['h1']))
    story.append(Paragraph(_phase_message(result, 3), styles['body']))
    story.append(Paragraph('Symbol table', styles['h2']))
    syms = result.get('symbols', [])
    if syms:
        rows = [[Paragraph(escape(str(s['name'])), styles['cellmono']),
                 Paragraph(escape(str(s['type'])), styles['cellmono']),
                 Paragraph(escape(str(s['line'])), styles['cell']),
                 Paragraph(escape(str(s.get('kind', ''))), styles['cell']),
                 Paragraph(escape(str(s.get('assignments', ''))), styles['cellmono']),
                 Paragraph(escape('yes' if s.get('used') else 'no'), styles['cell'])]
                for s in syms]
        story.append(_table(['Name', 'Type', 'Declared (line)', 'Kind',
                             'Assignments', 'Read?'], rows,
                            [page_width * 0.2, page_width * 0.14, page_width * 0.2,
                             page_width * 0.16, page_width * 0.16, page_width * 0.14],
                            styles))
    else:
        story.append(Paragraph('Symbol table is empty (compilation stopped before Phase 3).',
                               styles['body']))

    # 7/8. Intermediate representation --------------------------------------------
    story.append(PageBreak())
    story.append(Paragraph('5. Intermediate representation — three-address code (Phase 4)',
                           styles['h1']))
    story.append(Paragraph('Original TAC', styles['h2']))
    text, note = _lines_text(result.get('tac', []),
                             lambda ins: f"{ins['index']:>4}: {ins['instruction']}")
    story.extend(_code_block(text, styles))
    if note:
        story.append(Paragraph(escape(note), styles['note']))

    # 9-11. Optimization ------------------------------------------------------------
    story.append(Paragraph('6. Code optimization (Phase 5)', styles['h1']))
    opt = result.get('optimization')
    if opt:
        story.append(_table(
            ['Metric', 'Value'],
            [[Paragraph(escape('Original instructions'), styles['cell']),
              Paragraph(escape(str(opt['original_count'])), styles['cellmono'])],
             [Paragraph(escape('Optimized instructions'), styles['cell']),
              Paragraph(escape(str(opt['optimized_count'])), styles['cellmono'])],
             [Paragraph(escape('Removed'), styles['cell']),
              Paragraph(escape(str(opt['original_count'] - opt['optimized_count'])),
                        styles['cellmono'])]] +
            [[Paragraph(escape(str(k)), styles['cellmono']),
              Paragraph(escape(str(v)), styles['cellmono'])]
             for k, v in sorted((opt.get('stats') or {}).items())],
            [page_width * 0.55, page_width * 0.45], styles))
        notes = opt.get('notes') or []
        if notes:
            story.append(Paragraph('Techniques applied / notes', styles['h2']))
            for n in notes:
                story.append(Paragraph('• ' + escape(str(n)), styles['body']))
        story.append(Paragraph('Optimized TAC', styles['h2']))
        text, note = _lines_text(result.get('optimized_tac', []),
                                 lambda ins: f"{ins['index']:>4}: {ins['instruction']}")
        story.extend(_code_block(text, styles))
        if note:
            story.append(Paragraph(escape(note), styles['note']))
    else:
        story.append(Paragraph('Optimization did not run (compilation stopped earlier).',
                               styles['body']))

    # 12. Target code ---------------------------------------------------------------
    story.append(Paragraph('7. Generated target code (Phase 6)', styles['h1']))
    target = result.get('target_code', [])
    if target:
        text, note = _lines_text(target, lambda ln: str(ln.get('text', '')))
        story.extend(_code_block(text, styles))
        if note:
            story.append(Paragraph(escape(note), styles['note']))
    else:
        story.append(Paragraph('No target code (compilation stopped before Phase 6).',
                               styles['body']))

    # 13. Execution output ------------------------------------------------------------
    story.append(Paragraph('8. Program execution output', styles['h1']))
    output = (result.get('output') or '').strip('\n')
    story.extend(_code_block(output if output else '(no output)', styles,
                             MAX_TEXT_DISPLAY))
    memory = result.get('memory') or {}
    story.append(Paragraph('Final variable values', styles['h2']))
    if memory:
        rows = [[Paragraph(escape(str(k)), styles['cellmono']),
                 Paragraph(escape(_fmt_value(memory[k])), styles['cellmono'])]
                for k in sorted(memory.keys())]
        story.append(_table(['Variable', 'Value'], rows,
                            [page_width * 0.4, page_width * 0.6], styles))
    else:
        story.append(Paragraph('—', styles['body']))

    # 14. Diagnostics -------------------------------------------------------------------
    story.append(Paragraph('9. Errors and warnings', styles['h1']))
    diags = result.get('diagnostics', [])
    if diags:
        rows = [[Paragraph(escape(str(d.get('level', ''))), styles['cell']),
                 Paragraph(escape(str(d.get('phase', ''))), styles['cell']),
                 Paragraph(escape(str(d.get('line') or '—')), styles['cellmono']),
                 Paragraph(escape(str(d.get('column') or '—')), styles['cellmono']),
                 Paragraph(escape(str(d.get('text') or d.get('message', ''))),
                           styles['cell'])]
                for d in diags]
        story.append(_table(['Level', 'Phase', 'Line', 'Column', 'Diagnostic'], rows,
                            [page_width * 0.11, page_width * 0.2, page_width * 0.09,
                             page_width * 0.1, page_width * 0.5], styles))
    else:
        story.append(Paragraph('No errors or warnings.', styles['body']))

    # 15. Performance statistics ----------------------------------------------------------
    story.append(Paragraph('10. Compilation performance statistics', styles['h1']))
    perf_rows = [
        ['Source characters', str(len(code))],
        ['Source lines', str(total_lines)],
        ['Tokens generated', str(len(toks))],
        ['TAC instructions (original)', str(len(result.get('tac', [])))],
        ['TAC instructions (optimized)', str(len(result.get('optimized_tac', [])))],
        ['Optimization reduction',
         (f"{(1 - opt['optimized_count'] / opt['original_count']) * 100:.1f}%"
          if opt and opt['original_count'] else '—')],
        ['Target instructions', str(len(target))],
        ['VM steps executed', str(result.get('steps', 0))],
        ['Output lines', str(len(result.get('output_lines', [])))],
        ['Diagnostics', str(len(diags))],
    ]
    phase_rows = [[Paragraph(escape(f"Phase {p['phase']}: {p['name']}"), styles['cell']),
                   Paragraph(escape(str(p['status'])), styles['cell']),
                   Paragraph(escape(str(p.get('message', ''))), styles['cell'])]
                  for p in result.get('phases', [])]
    story.append(_table(['Metric', 'Value'],
                        [[Paragraph(escape(k), styles['cell']),
                          Paragraph(escape(v), styles['cellmono'])] for k, v in perf_rows],
                        [page_width * 0.5, page_width * 0.5], styles))
    if phase_rows:
        story.append(Paragraph('Phase-by-phase outcomes', styles['h2']))
        story.append(_table(['Phase', 'Status', 'Message'], phase_rows,
                            [page_width * 0.34, page_width * 0.12, page_width * 0.54],
                            styles))

    doc.build(story, onFirstPage=_header_footer, onLaterPages=_header_footer)
    return buffer.getvalue()


def _phase_name(result, number):
    for p in result.get('phases', []):
        if p.get('phase') == number:
            return p.get('name', '')
    return ''


def _phase_message(result, number):
    for p in result.get('phases', []):
        if p.get('phase') == number:
            return f"Phase {number} ({p.get('name', '')}): {p.get('status', '')} — {p.get('message', '')}"
    return f'Phase {number} did not run (compilation stopped earlier).'


def _fmt_value(value):
    if isinstance(value, bool):
        return 'True' if value else 'False'
    return str(value)
