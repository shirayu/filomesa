"""Comment parsing helpers for backend semantic type scanning."""

import io
import tokenize


def comment_lines(source_lines: list[str]) -> dict[int, str]:
    comments: dict[int, str] = {}
    try:
        tokens = tokenize.generate_tokens(io.StringIO("\n".join(source_lines)).readline)
        for token in tokens:
            if token.type == tokenize.COMMENT:
                comments[token.start[0]] = token.string
    except tokenize.TokenError:
        return {}
    return comments
