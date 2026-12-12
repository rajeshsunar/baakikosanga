"""Split a multi-statement SQL script into single statements.

asyncpg sends every statement as a prepared statement, which Postgres only
allows one command at a time. Migrations written as one SQL block are split
here first. Semicolons inside quotes, $$…$$ / $tag$…$tag$ function bodies,
and comments do not end a statement.
"""

import re

_DOLLAR_TAG = re.compile(r"\$[A-Za-z_][A-Za-z0-9_]*\$|\$\$")


def split_sql(script: str) -> list[str]:
    statements: list[str] = []
    start = i = 0
    n = len(script)
    while i < n:
        char = script[i]
        if char == "-" and script.startswith("--", i):
            end = script.find("\n", i)
            i = n if end == -1 else end + 1
        elif char == "/" and script.startswith("/*", i):
            end = script.find("*/", i + 2)
            i = n if end == -1 else end + 2
        elif char in ("'", '"'):
            i += 1
            while i < n:
                if script[i] == char:
                    if i + 1 < n and script[i + 1] == char:  # escaped '' or ""
                        i += 2
                        continue
                    break
                i += 1
            i += 1
        elif char == "$" and (match := _DOLLAR_TAG.match(script, i)):
            tag = match.group()
            end = script.find(tag, match.end())
            i = n if end == -1 else end + len(tag)
        elif char == ";":
            statements.append(script[start:i])
            i += 1
            start = i
        else:
            i += 1
    statements.append(script[start:])
    return [s.strip() for s in statements if _has_code(s)]


def _has_code(statement: str) -> bool:
    without_comments = re.sub(r"--[^\n]*|/\*.*?\*/", "", statement, flags=re.S)
    return bool(without_comments.strip())
