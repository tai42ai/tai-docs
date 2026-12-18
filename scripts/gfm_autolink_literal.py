"""A markdown-it inline rule reading GFM autolink literals as MDX's micromark reads them.

GFM links a bare ``http://``, ``https://`` or ``www.`` address: its characters
are the link's own, never decoded, and a code span cannot open inside it. An
email literal holds no character a page escapes; it is read only so that no
address literal opens inside it.

GFM reads ``&lt;`` and ``&gt;`` as trailing punctuation, so escaping can turn an
address that is no link into one; such an address's prefix is read apart.
"""

from __future__ import annotations

import re
import unicodedata

from markdown_it import MarkdownIt
from markdown_it.rules_inline import StateInline

AUTOLINK_LITERAL = "autolink_literal"
UNLINKED_ADDRESS_PREFIX = "unlinked_address_prefix"

_PROTOCOL = re.compile(r"https?://", re.IGNORECASE)
_WWW = re.compile(r"www\.", re.IGNORECASE)
# ECMAScript's ``\s``, which micromark tests for Unicode whitespace.
_WHITESPACE = re.compile("[\t\n\v\f\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]")
_ATEXT = re.compile(r"[A-Za-z0-9+\-._]")
_ASCII_PUNCTUATION = re.compile(r"[!-/:-@\[-`{-~]")
_PATH_PUNCTUATION = frozenset("!\"&')*,.:;<?]_~")
_TRAIL_PUNCTUATION = frozenset("!\"')*,.:;?_~")
_WWW_PREVIOUS = frozenset("(*_[]~ \t\n\r")


def _char(src: str, index: int, end: int) -> str | None:
    return src[index] if index < end else None


def _is_whitespace(char: str | None) -> bool:
    return char is not None and _WHITESPACE.match(char) is not None


def _is_punctuation(char: str) -> bool:
    # micromark tests UTF-16 code units, so a character past the BMP is neither.
    return char <= "\uffff" and unicodedata.category(char)[0] in "PS"


def _is_atext(char: str | None) -> bool:
    return char is not None and _ATEXT.match(char) is not None


def _is_ascii_alpha(char: str | None) -> bool:
    return char is not None and char.isascii() and char.isalpha()


def _trail_end(src: str, index: int, end: int) -> int | None:
    """Return where the trailing punctuation at ``index`` meets the end of the literal, or ``None`` if it does not."""
    while True:
        char = _char(src, index, end)
        if char in _TRAIL_PUNCTUATION:
            index += 1
        elif char == "&":
            name_end = index + 1
            while _is_ascii_alpha(_char(src, name_end, end)):
                name_end += 1
            if name_end == index + 1 or _char(src, name_end, end) != ";":
                return None
            index = name_end + 1
        elif char == "]":
            index += 1
            after = _char(src, index, end)
            if after is None or after in "([" or _is_whitespace(after):
                return index
        elif char is None or char == "<" or _is_whitespace(char):
            return index
        else:
            return None


def _domain_end(src: str, index: int, end: int) -> int | None:
    underscore_in_last = underscore_in_last_but_one = seen = False
    while True:
        char = _char(src, index, end)
        if char in {".", "_"}:
            if _trail_end(src, index, end) is not None:
                break
            if char == "_":
                underscore_in_last = True
            else:
                underscore_in_last_but_one, underscore_in_last = underscore_in_last, False
        elif char is None or _is_whitespace(char) or (char != "-" and _is_punctuation(char)):
            break
        else:
            seen = True
        index += 1
    if underscore_in_last or underscore_in_last_but_one or not seen:
        return None
    return index


def _path_end(src: str, index: int, end: int) -> tuple[int, int]:
    """Return where the path at ``index`` ends and where the trailing punctuation after it stops."""
    opened = closed = 0
    while True:
        char = _char(src, index, end)
        if char == "(":
            opened += 1
        elif char == ")" and closed < opened:
            closed += 1
        elif char in _PATH_PUNCTUATION:
            stop = _trail_end(src, index, end)
            if stop is not None:
                return index, stop
            if char == ")":
                closed += 1
        elif char is None or _is_whitespace(char):
            return index, index
        index += 1


def _email_end(src: str, start: int, end: int) -> int | None:
    index = start
    while _is_atext(_char(src, index, end)):
        index += 1
    if index == start or _char(src, index, end) != "@":
        return None
    index += 1
    label = dot = False
    while True:
        char = _char(src, index, end)
        after = _char(src, index + 1, end)
        if char == "." and after is not None and after.isascii() and after.isalnum():
            dot = True
        elif char is not None and (char in "-_" or (char.isascii() and char.isalnum())):
            label = True
        else:
            break
        index += 1
    return index if label and dot and _is_ascii_alpha(src[index - 1]) else None


def _inside_open_label(state: StateInline) -> bool:
    """Whether a ``[`` before ``state.pos`` waits for its ``]``, where GFM opens no literal."""
    texts = [token.content for token in state.tokens if token.type == "text" and token.level == state.level]
    depth = 0
    for char in "".join([*texts, state.pending]):
        if char == "[":
            depth += 1
        elif char == "]" and depth:
            depth -= 1
    return depth > 0


def _plain_text_before(state: StateInline) -> str:
    """Return the source text before ``state.pos`` that no inline construct but emphasis took."""
    parts = [state.pending]
    for token in reversed(state.tokens):
        if token.type != "text" or token.level != state.level:
            break
        parts.append(token.content)
    text = "".join(reversed(parts))
    if not state.src.endswith(text, 0, state.pos):
        raise ValueError(f"the inline parser's text {text!r} is not the source before {state.pos}")
    return text


def _email_through(state: StateInline) -> tuple[int, int] | None:
    """Return where an email literal reaching ``state.pos`` opens and ends, or ``None``.

    GFM tries an email before emphasis, so one may open at an underscore that
    markdown-it reads as an emphasis marker.
    """
    src, position = state.src, state.pos
    start = position
    floor = position - len(_plain_text_before(state))
    while start > floor and _is_atext(src[start - 1]):
        start -= 1
    previous = src[start - 1] if start else None
    if previous == "/" or _is_atext(previous):
        return None
    email_end = _email_end(src, start, state.posMax)
    return None if email_end is None else (start, email_end)


def _address_start(src: str, start: int, end: int) -> tuple[int, int] | None:
    """Return where the prefix of an address opening at ``start`` ends and where its host opens, or ``None``."""
    previous = src[start - 1] if start else None
    protocol = _PROTOCOL.match(src, start, end)
    if protocol:
        host = _char(src, protocol.end(), end)
        if _is_ascii_alpha(previous) or host is None or host < " " or host == "\x7f":
            return None
        if _is_whitespace(host) or _is_punctuation(host):
            return None
        return protocol.end(), protocol.end()
    www = _WWW.match(src, start, end)
    if www and www.end() < end and (previous is None or previous in _WWW_PREVIOUS):
        return www.end(), start
    return None


def _skip_literal_backslash(state: StateInline) -> bool:
    """Take a backslash before a character it does not escape as text, as GFM does.

    CommonMark escapes only ASCII punctuation, but markdown-it takes any next
    character with the backslash, where GFM can open a literal.
    """
    escaped = _char(state.src, state.pos + 1, state.posMax)
    if escaped is None or escaped == "\n" or _ASCII_PUNCTUATION.match(escaped):
        return False
    state.pending += "\\"
    state.pos += 1
    return True


def _skip_email_literal(state: StateInline) -> bool:
    """Take the rest of an email literal at its ``@`` as text, so no address opens inside it."""
    email = _email_through(state)
    if email is None or _inside_open_label(state):
        return False
    _, email_end = email
    state.pending += state.src[state.pos : email_end]
    state.pos = email_end
    return True


def _read_address(state: StateInline) -> bool:
    src, start, end = state.src, state.pos, state.posMax
    address = _address_start(src, start, end)
    if address is None or _inside_open_label(state) or _email_through(state) is not None:
        return False
    prefix_end, host = address
    domain_end = _domain_end(src, host, end)
    if domain_end is None:
        token = state.push(UNLINKED_ADDRESS_PREFIX, "", 0)
        token.content = src[start:prefix_end]
        token.meta["source"] = (start, prefix_end)
        state.pos = prefix_end
        return True
    literal_end, stop = _path_end(src, domain_end, end)
    token = state.push(AUTOLINK_LITERAL, "", 0)
    token.content = src[start:literal_end]
    token.meta["source"] = (start, literal_end)
    token.meta["trail_end"] = stop
    state.pos = literal_end
    return True


def _autolink_literal(state: StateInline, silent: bool) -> bool:
    # markdown-it runs a rule silently only to scan a link label, where GFM opens no literal.
    if silent or state.linkLevel > 0:
        return False
    char = state.src[state.pos]
    if char == "\\":
        return _skip_literal_backslash(state)
    if char == "@":
        return _skip_email_literal(state)
    return _read_address(state)


def gfm_autolink_literal_plugin(md: MarkdownIt) -> None:
    """Read GFM autolink literals into ``autolink_literal`` tokens.

    Each token's meta holds its ``source`` span and its ``trail_end``, where
    the trailing punctuation after it meets the white space, ``<`` or end that
    ends it. The prefix of an address whose host GFM does not link is an
    ``unlinked_address_prefix`` token with its ``source`` span.
    """
    for char in "hHwW":
        md.inline.add_terminator_char(char)
    md.inline.ruler.before("text", AUTOLINK_LITERAL, _autolink_literal)
