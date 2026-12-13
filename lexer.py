"""
PHASE 1: LEXICAL ANALYZER (LEXER) for PyPhaseViz (Python subset).

Converts source text into tokens. Features beyond the original TinyLang lexer:
  - line / column positions on every token
  - int + float literals, string literals, True/False
  - comments (# ...) and Python-style indentation (NEWLINE / INDENT / DEDENT)
  - comparison & boolean operators, augmented assignment, //, %, commas, colons
  - all lexical errors are collected (invalid characters, unterminated
    strings, inconsistent indentation) and reported together via LexicalError
Backward compatible: Token(type, value, position), Lexer(code).tokenize(),
TokenType names for the original token kinds are unchanged.
"""

import ast as _ast
from enum import Enum, auto


class TokenType(Enum):
    NUMBER = auto()       # integer literal
    FLOAT = auto()        # floating point literal
    STRING = auto()       # string literal (raw text, incl. quotes)
    BOOL = auto()         # True / False
    ID = auto()           # identifier
    PRINT = auto()        # print
    IF = auto()
    ELIF = auto()
    ELSE = auto()
    WHILE = auto()
    FOR = auto()
    IN = auto()
    BREAK = auto()
    CONTINUE = auto()
    PASS = auto()
    AND = auto()
    OR = auto()
    NOT = auto()
    PLUS = auto()
    MINUS = auto()
    MULTIPLY = auto()
    DIVIDE = auto()
    FLOORDIV = auto()     # //
    MOD = auto()          # %
    ASSIGN = auto()       # =
    EQ = auto()           # ==
    NE = auto()           # !=
    LT = auto()
    GT = auto()
    LTE = auto()
    GTE = auto()
    PLUS_ASSIGN = auto()  # +=
    MINUS_ASSIGN = auto() # -=
    MULT_ASSIGN = auto()  # *=
    DIV_ASSIGN = auto()   # /=
    FLOORDIV_ASSIGN = auto()  # //=
    MOD_ASSIGN = auto()   # %=
    LPAREN = auto()
    RPAREN = auto()
    SEMICOLON = auto()
    COLON = auto()
    COMMA = auto()
    NEWLINE = auto()
    INDENT = auto()
    DEDENT = auto()
    EOF = auto()


KEYWORDS = {
    'print': TokenType.PRINT,
    'if': TokenType.IF,
    'elif': TokenType.ELIF,
    'else': TokenType.ELSE,
    'while': TokenType.WHILE,
    'for': TokenType.FOR,
    'in': TokenType.IN,
    'break': TokenType.BREAK,
    'continue': TokenType.CONTINUE,
    'pass': TokenType.PASS,
    'and': TokenType.AND,
    'or': TokenType.OR,
    'not': TokenType.NOT,
    'True': TokenType.BOOL,
    'False': TokenType.BOOL,
}


class LexicalError(Exception):
    """Raised by tokenize() when one or more lexical errors were found."""

    def __init__(self, errors, tokens=None):
        self.errors = errors          # list of dicts {message,line,column,position}
        self.tokens = tokens or []
        summary = '; '.join(
            f"Line {e['line']}, column {e['column']}: {e['message']}" for e in errors)
        super().__init__(f"Lexical error(s): {summary}")


class Token:
    def __init__(self, token_type, value, position, line=1, column=1):
        self.type = token_type
        self.value = value
        self.position = position
        self.line = line
        self.column = column

    def __repr__(self):
        return (f"Token({self.type.name}, '{self.value}', "
                f"line={self.line}, col={self.column})")


class Lexer:
    def __init__(self, source_code):
        self.source = source_code if isinstance(source_code, str) else ''
        self.position = 0
        self.line = 1
        self.line_start = 0             # index of first char of current line
        self.current_char = self.source[0] if self.source else None
        self.keywords = dict(KEYWORDS)
        self.errors = []
        self._indent_stack = [0]
        self._pending = []              # queued tokens (extra DEDENTs / EOF dedents)
        self._at_line_start = True
        self._paren_depth = 0
        self._line_had_token = False

    # -- low level helpers -------------------------------------------------
    @property
    def _column(self):
        return self.position - self.line_start + 1

    def _record_error(self, message, line=None, column=None, position=None):
        self.errors.append({
            'message': message,
            'line': self.line if line is None else line,
            'column': self._column if column is None else column,
            'position': self.position if position is None else position,
        })

    def error(self, message):
        """Backward-compatible entry point: record an error at the cursor."""
        self._record_error(message)
        self.advance()

    def advance(self):
        self.position += 1
        if self.position >= len(self.source):
            self.current_char = None
        else:
            self.current_char = self.source[self.position]

    def peek(self, offset=1):
        p = self.position + offset
        return self.source[p] if p < len(self.source) else None

    def _make(self, ttype, value, pos=None, line=None, col=None):
        return Token(ttype, value,
                     self.position if pos is None else pos,
                     self.line if line is None else line,
                     self._column if col is None else col)

    # -- indentation handling ---------------------------------------------
    def _handle_line_start(self):
        """At a fresh line (paren_depth == 0): measure indentation and queue
        INDENT/DEDENT tokens. Returns True if a token was queued or the line
        was blank/comment-only (caller should retry get_next_token)."""
        start_pos, start_line = self.position, self.line
        width = 0
        i = self.position
        src = self.source
        while i < len(src) and src[i] in ' \t':
            if src[i] == '\t':
                width += 8 - (width % 8)
            else:
                width += 1
            i += 1
        # Blank or comment-only line: skip the whole line and retry.
        if i >= len(src) or src[i] in '\r\n#':
            if i >= len(src):
                self.position = i
                self.current_char = None
                return False  # EOF path below handles dedents
            # Consume up to and including the newline.
            while self.position < len(src) and src[self.position] != '\n':
                self.position += 1
            if self.position < len(src):
                self.position += 1  # consume '\n'
                self.line += 1
                self.line_start = self.position
            self.current_char = (src[self.position]
                                   if self.position < len(src) else None)
            self._at_line_start = True
            return True
        # Move cursor over the indentation.
        while self.position < i:
            self.advance()
        top = self._indent_stack[-1]
        if width > top:
            self._indent_stack.append(width)
            self._pending.append(Token(TokenType.INDENT, width, start_pos, start_line, 1))
            self._at_line_start = False
            return True
        if width < top:
            seen = width in self._indent_stack
            while self._indent_stack[-1] > width:
                self._indent_stack.pop()
                self._pending.append(
                    Token(TokenType.DEDENT, '', start_pos, start_line, 1))
            if not seen:
                self._record_error(
                    f"Inconsistent indentation (dedent to column {width + 1} "
                    f"does not match any outer level)",
                    line=start_line, column=1, position=start_pos)
            self._at_line_start = False
            return True
        self._at_line_start = False
        return False

    def _queue_eof_dedents(self):
        while len(self._indent_stack) > 1:
            self._indent_stack.pop()
            self._pending.append(
                Token(TokenType.DEDENT, '', self.position, self.line, self._column))

    # -- token readers ------------------------------------------------------
    def read_number(self):
        start_pos, start_line, start_col = self.position, self.line, self._column
        text = ''
        is_float = False
        while self.current_char is not None and self.current_char.isdigit():
            text += self.current_char
            self.advance()
        if self.current_char == '.' and (self.peek() or '').isdigit():
            is_float = True
            text += '.'
            self.advance()
            while self.current_char is not None and self.current_char.isdigit():
                text += self.current_char
                self.advance()
        if self.current_char in 'eE':
            nxt = self.peek()
            nxt2 = self.peek(2)
            if (nxt or '').isdigit() or (nxt in '+-' and (nxt2 or '').isdigit()):
                is_float = True
                text += self.current_char
                self.advance()
                if self.current_char in '+-':
                    text += self.current_char
                    self.advance()
                while self.current_char is not None and self.current_char.isdigit():
                    text += self.current_char
                    self.advance()
        if self.current_char is not None and (self.current_char.isalpha()
                                              or self.current_char == '_'):
            self._record_error(
                f"Invalid number literal '{text}{self.current_char}...'",
                line=start_line, column=start_col, position=start_pos)
        ttype = TokenType.FLOAT if is_float else TokenType.NUMBER
        return Token(ttype, text, start_pos, start_line, start_col)

    def read_string(self):
        start_pos, start_line, start_col = self.position, self.line, self._column
        quote = self.current_char
        raw = quote
        self.advance()
        closed = False
        while self.current_char is not None and self.current_char != '\n':
            ch = self.current_char
            raw += ch
            self.advance()
            if ch == '\\' and self.current_char is not None and self.current_char != '\n':
                raw += self.current_char
                self.advance()
                continue
            if ch == quote:
                closed = True
                break
        if not closed:
            self._record_error('Unterminated string literal',
                               line=start_line, column=start_col, position=start_pos)
        return Token(TokenType.STRING, raw, start_pos, start_line, start_col)

    def read_identifier(self):
        start_pos, start_line, start_col = self.position, self.line, self._column
        text = ''
        while self.current_char is not None and (
                self.current_char.isalnum() or self.current_char == '_'):
            text += self.current_char
            self.advance()
        ttype = self.keywords.get(text, TokenType.ID)
        return Token(ttype, text, start_pos, start_line, start_col)

    # -- main driver ---------------------------------------------------------
    def get_next_token(self):
        while True:
            if self._pending:
                return self._pending.pop(0)

            if self.current_char is None:
                self._queue_eof_dedents()
                if self._pending:
                    continue
                return Token(TokenType.EOF, None, self.position, self.line, self._column)

            if self._at_line_start and self._paren_depth == 0:
                if self._handle_line_start():
                    continue
                if self.current_char is None:
                    self._queue_eof_dedents()
                    if self._pending:
                        continue
                    return Token(TokenType.EOF, None, self.position,
                                 self.line, self._column)

            ch = self.current_char

            if ch in ' \t':
                self.advance()
                continue

            if ch == '#':
                while self.current_char is not None and self.current_char != '\n':
                    self.advance()
                continue

            if ch == '\r':
                self.advance()
                continue

            if ch == '\n':
                tok = Token(TokenType.NEWLINE, '\n', self.position,
                            self.line, self._column)
                self.advance()
                self.line += 1
                self.line_start = self.position
                self._at_line_start = True
                self._line_had_token = False
                if self._paren_depth > 0:
                    continue
                return tok

            self._at_line_start = False

            start_pos, start_line, start_col = self.position, self.line, self._column

            if ch.isdigit():
                self._line_had_token = True
                return self.read_number()

            if ch.isalpha() or ch == '_':
                self._line_had_token = True
                return self.read_identifier()

            if ch in '\'"':
                self._line_had_token = True
                return self.read_string()

            two = ch + (self.peek() or '')
            two_map = {
                '==': TokenType.EQ, '!=': TokenType.NE,
                '<=': TokenType.LTE, '>=': TokenType.GTE,
                '//': TokenType.FLOORDIV,
                '+=': TokenType.PLUS_ASSIGN, '-=': TokenType.MINUS_ASSIGN,
                '*=': TokenType.MULT_ASSIGN, '/=': TokenType.DIV_ASSIGN,
                '%=': TokenType.MOD_ASSIGN,
            }
            if two in two_map:
                nxt = self.peek(2)
                if two == '//' and nxt == '=':
                    self.advance(); self.advance(); self.advance()
                    self._line_had_token = True
                    return Token(TokenType.FLOORDIV_ASSIGN, '//=', start_pos, start_line, start_col)
                if two == '//' and nxt == '/':
                    self._record_error("Invalid operator '///' (did you mean '//'?)",
                                       line=start_line, column=start_col, position=start_pos)
                self.advance(); self.advance()
                self._line_had_token = True
                return Token(two_map[two], two, start_pos, start_line, start_col)

            single = {
                '+': TokenType.PLUS, '-': TokenType.MINUS,
                '*': TokenType.MULTIPLY, '/': TokenType.DIVIDE,
                '%': TokenType.MOD, '=': TokenType.ASSIGN,
                '<': TokenType.LT, '>': TokenType.GT,
                '(': TokenType.LPAREN, ')': TokenType.RPAREN,
                ';': TokenType.SEMICOLON, ':': TokenType.COLON,
                ',': TokenType.COMMA,
            }
            if ch in single:
                ttype = single[ch]
                if ttype == TokenType.LPAREN:
                    self._paren_depth += 1
                elif ttype == TokenType.RPAREN:
                    self._paren_depth = max(0, self._paren_depth - 1)
                self.advance()
                self._line_had_token = True
                return Token(ttype, ch, start_pos, start_line, start_col)

            if ch == '!':
                self._record_error("Invalid character '!' (did you mean '!='?)",
                                   line=start_line, column=start_col, position=start_pos)
                self.advance()
                continue

            self._record_error(f"Invalid character '{ch}'",
                               line=start_line, column=start_col, position=start_pos)
            self.advance()

    def tokenize(self):
        tokens = []
        while True:
            token = self.get_next_token()
            tokens.append(token)
            if token.type == TokenType.EOF:
                break
        if self.errors:
            raise LexicalError(list(self.errors), tokens)
        return tokens


# Kept for programmatic use: decode a STRING token's raw text to its value.
def decode_string_literal(raw):
    try:
        value = _ast.literal_eval(raw)
        return value if isinstance(value, str) else raw[1:-1]
    except Exception:
        return raw[1:-1]


def demo_lexer():
    source_code = "x = 5;\ny = x + 10.5;\nprint(y);\n"
    lexer = Lexer(source_code)
    for token in lexer.tokenize():
        print(f"  {token}")
