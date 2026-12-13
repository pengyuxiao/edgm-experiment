"""Physical-source policy for the opt-in MR V3 analysis entry."""
import re

from clang.cindex import TokenKind

from ..mr_v2.native import Snapshot, require, require_source_admission

# Match complete comments and quoted tokens so directive-like text in either
# cannot masquerade as a preprocessing token. Never pass masked bytes to Clang.
C_TOKEN = re.compile(rb"""(?P<comment>/\*.*?\*/|//[^\r\n]*)|"(?:(?:\\[^\r\n])|[^"\\\r\n])*"|'(?:(?:\\[^\r\n])|[^'\\\r\n])*'""",
                     re.S)
DIRECTIVE = re.compile(rb'(?m)^[ \t\v\f]*#[ \t\v\f]*include[ \t\v\f]*"csmith\.h"[ \t\v\f]*\r?$')
PP_TOKEN = re.compile(rb"#|%:")
PHASE_CHANGING = re.compile(rb"\?\?|\\(?:\r\n|\n|\r)|\r(?!\n)")
NONSPACE = re.compile(rb"[^\r\n]")


def _mask(match):
    return NONSPACE.sub(b" ", match[0])


def comments_as_space(data):
    return C_TOKEN.sub(lambda match: _mask(match) if match["comment"] else match[0], data)


def source_policy(data):
    """Allow plain C or one explicitly bound runtime include."""
    if not data.isascii() or PHASE_CHANGING.search(data):
        return False, False
    comments_masked = comments_as_space(data)
    # Match directives only after quoted tokens are located on physical lines;
    # an include-looking line within a C string would require a forbidden splice.
    directives = list(DIRECTIVE.finditer(comments_masked))
    plain = not PP_TOKEN.search(C_TOKEN.sub(_mask, comments_masked))
    if len(directives) != 1:
        return plain, False
    lo, hi = directives[0].span()
    remaining = comments_masked[:lo] + b" " * (hi - lo) + comments_masked[hi:]
    return False, not PP_TOKEN.search(C_TOKEN.sub(_mask, remaining))


class PhysicalSnapshot(Snapshot):
    def __init__(self, source, runtime, *, runtime_header_sha256=None):
        super().__init__(source, runtime, runtime_header_sha256=runtime_header_sha256,
                         source_policy=source_policy)

    def verify_admission(self, runtime_header_sha256):
        """Apply the live entry policy to an already parsed legal snapshot."""
        plain = require_source_admission(source_policy(self.data), runtime_header_sha256)
        return None if plain else self.include_evidence(runtime_header_sha256)

    def site_matches(self, node_kind, offset):
        matches = super().site_matches(node_kind, offset)
        if len(matches) == 1:
            self.span(matches[0])
        return matches

    def lexical(self, i):
        self.span(i)
        result = []
        for token in self.ast.nodes[i].get_tokens():
            if token.kind == TokenKind.COMMENT:
                continue
            a, b = token.extent.start, token.extent.end
            require(a.file and b.file and a.file.name == b.file.name == self.path
                    and 0 <= a.offset < b.offset <= len(self.data), "TOKEN_OUTSIDE_MAIN_FILE")
            result.append((token.spelling, a.offset, b.offset))
        return result

    def change(self, start, end, replacement):
        require(not any(start < macro_end and macro_start < end for macro_start, macro_end in self.ast.macros),
                "EDIT_OVERLAPS_MACRO")
        return super().change(start, end, replacement)
