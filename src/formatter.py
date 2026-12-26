from bisect import bisect_right
from collections import Counter
from difflib import SequenceMatcher
from itertools import accumulate
import re

from src.main.lexer import Lexer
from src.main.parser.parser import Parser
from src.preprocessor import iter_processed_lines
from src.var.token import (
    TT_AT, TT_COLON, TT_COMMA, TT_COMMENT, TT_DOT, TT_E0F, TT_GT, TT_INT,
    TT_LBRACE, TT_LPAREN, TT_LSQUARE, TT_LT, TT_NEWLINE, TT_QUESTION,
    TT_RBRACE, TT_RPAREN, TT_RSQUARE,
)


OPENERS = {TT_LBRACE, TT_LPAREN, TT_LSQUARE}
CLOSERS = {TT_RBRACE, TT_RPAREN, TT_RSQUARE}
JOINED_OPERATORS = {
    "++", "--", "->", "+=", "-=", "*=", "/=", "%=", "==", "<=", ">=", "!=", "??", "//", "/{",
}
LINE_ENDING = re.compile(r"\r\n|\r|\n")


class FormatError(ValueError):
    pass


def _lex(filename, source):
    comments = []
    tokens, error = Lexer(filename, source, comments=comments).make_tokens()
    if error:
        raise FormatError(error.as_string())
    pieces = sorted([*tokens[:-1], *comments], key=lambda token: token.pos_start.idx)
    return tokens, pieces


def _parse(tokens, layout=None):
    if all(
        token.type == TT_E0F
        or (token.type == TT_NEWLINE and token.pos_start.ftxt[token.pos_start.idx] == "\n")
        for token in tokens
    ):
        return
    result = Parser(tokens, layout=layout).parse()
    if result.error:
        raise FormatError(result.error.as_string())


def _text(source, token):
    return source[token.pos_start.idx:token.pos_end.idx]


def _signature(source, pieces):
    return [(piece.type, _text(source, piece)) for piece in pieces]


def _line_offsets(lines):
    return list(accumulate((len(line) + 1 for line in lines), initial=0))


def _source_roles(roles, raw_lines, processed_lines):
    raw_offsets = _line_offsets(raw_lines)
    processed_offsets = _line_offsets(processed_lines)
    blocks_by_line = {}
    raw_roles = {}
    for offset, role in sorted(roles.items()):
        line = bisect_right(processed_offsets, offset) - 1
        raw, processed = raw_lines[line], processed_lines[line]
        column = offset - processed_offsets[line]
        if raw == processed:
            raw_roles[raw_offsets[line] + column] = role
            continue
        if line not in blocks_by_line:
            blocks_by_line[line] = SequenceMatcher(None, raw, processed).get_matching_blocks()
        for raw_start, processed_start, length in blocks_by_line[line]:
            if processed_start <= column < processed_start + length:
                raw_roles[raw_offsets[line] + raw_start + column - processed_start] = role
                break
    return raw_roles


def _indent_levels(source, pieces, layout, roles):
    changes = Counter()
    for role, start, end in layout:
        if role == "body" and end > start:
            changes[start] += 1
            changes[end] -= 1
    events = iter(sorted(changes.items()))
    change_position, change = next(events, (len(source) + 1, 0))

    levels = {}
    body_level = 0
    open_lines = []
    open_counts = Counter()
    for piece in pieces:
        position, line = piece.pos_start.idx, piece.pos_start.ln
        while change_position <= position:
            body_level += change
            change_position, change = next(events, (len(source) + 1, 0))

        role = roles.get(position)
        closes = piece.type in CLOSERS or (piece.type == TT_GT and role == "generic")
        opens = piece.type in OPENERS or (piece.type == TT_LT and role == "generic")
        delimiter_level = len(open_counts)
        if closes:
            opener_line = open_lines.pop()
            open_counts[opener_line] -= 1
            if not open_counts[opener_line]:
                del open_counts[opener_line]
            delimiter_level -= 1

        if _text(source, piece) != "\n":
            levels.setdefault(line, body_level + delimiter_level)
        if opens:
            open_lines.append(line)
            open_counts[line] += 1
    return levels


def _inline_gap(source, left, right, gap, roles, preserve_dots):
    if left.type == TT_COMMENT or right.type == TT_COMMENT:
        return " "
    if _text(source, right) == ";":
        return ""

    left_role = roles.get(left.pos_start.idx)
    right_role = roles.get(right.pos_start.idx)
    if preserve_dots and TT_DOT in (left.type, right.type):
        return gap
    compact = (
        right.type in CLOSERS
        or right.type in (TT_COLON, TT_COMMA, TT_DOT, TT_QUESTION)
        or right_role in ("attached", "generic", "postfix")
        or left.type in OPENERS
        or left.type == TT_DOT
        or left_role in ("slice", "prefix")
        or (left.type == TT_LT and left_role == "generic")
    )
    if not compact:
        return " "

    pair = source[left.pos_end.idx - 1] + source[right.pos_start.idx]
    if pair in JOINED_OPERATORS or (left.type == TT_INT and right.type == TT_DOT):
        return " "
    return ""


def _rewrite(source, pieces, levels, roles, *, preserve_dots=False, indent_only=False):
    chunks = []
    end = 0
    previous = None
    directive_line = None
    for piece in pieces:
        start, line = piece.pos_start.idx, piece.pos_start.ln
        raw = _text(source, piece)
        gap = source[end:start]
        if line != directive_line:
            if raw == "\n":
                gap = ""
            elif previous is None or _text(source, previous) == "\n":
                gap = " " * (4 * levels.get(line, 0))
            elif not indent_only:
                gap = _inline_gap(source, previous, piece, gap, roles, preserve_dots)

        if piece.type == TT_AT:
            directive_line = line
        chunks.extend((gap, raw))
        previous = piece
        end = piece.pos_end.idx

    if previous is not None and previous.pos_end.ln == directive_line:
        chunks.append(source[end:])
    return "".join(chunks)


def _validated_candidate(filename, candidate, raw_signature, processed_signature):
    processed = "\n".join(iter_processed_lines(candidate))
    try:
        tokens, pieces = _lex(filename, processed)
        if _signature(processed, pieces) != processed_signature:
            return False
        if raw_signature is not None:
            _, raw_pieces = _lex(filename, candidate) if candidate != processed else (tokens, pieces)
            if _signature(candidate, raw_pieces) != raw_signature:
                return False
        _parse(tokens)
    except FormatError:
        return False
    return True


def _rewrite_unexpanded_lines(source, processed_lines, formatted):
    formatted_lines = formatted.split("\n")
    result = []
    line_index = 0
    for raw, processed in zip(source.split("\n"), processed_lines):
        result.append(formatted_lines[line_index] if raw == processed else raw)
        line_index += 1 + processed.count("\n")
    return "\n".join(result)


def format_source(filename, original):
    endings = iter(LINE_ENDING.findall(original))
    source = LINE_ENDING.sub("\n", original)
    processed_lines = list(iter_processed_lines(source))
    processed = "\n".join(processed_lines)

    tokens, processed_pieces = _lex(filename, processed)
    layout = []
    _parse(tokens, layout)
    roles = {start: role for role, start, _ in layout if role != "body"}
    processed_levels = _indent_levels(processed, processed_pieces, layout, roles)
    processed_signature = _signature(processed, processed_pieces)

    try:
        _, pieces = _lex(filename, source) if processed != source else (tokens, processed_pieces)
    except FormatError:
        formatted = _rewrite(processed, processed_pieces, processed_levels, roles, preserve_dots=True)
        candidate = _rewrite_unexpanded_lines(source, processed_lines, formatted)
        if _validated_candidate(filename, candidate, None, processed_signature):
            return re.sub("\n", lambda _: next(endings), candidate)
        return original

    levels = {}
    processed_line = 0
    for line, text in enumerate(processed_lines):
        levels[line] = processed_levels.get(processed_line, 0)
        processed_line += 1 + text.count("\n")
    raw_roles = _source_roles(roles, source.split("\n"), processed_lines) if processed != source else roles

    raw_signature = _signature(source, pieces)
    for options in ({}, {"preserve_dots": True}, {"indent_only": True}):
        candidate = _rewrite(source, pieces, levels, raw_roles, **options)
        if candidate == source:
            return original
        if _validated_candidate(filename, candidate, raw_signature, processed_signature):
            return re.sub("\n", lambda _: next(endings), candidate)
    raise FormatError("Formatting would change the source tokens")
