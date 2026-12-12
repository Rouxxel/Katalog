"""Shared tokenisation for ranking the public fields of library cards."""

import re

_STOPWORDS = frozenset(
    """
about also been does from have into just like more most much only should some than that their them then there these they
this those very were what when where which while will with would your
""".split()
)
_TERM = re.compile("[a-z0-9]+")


def terms(text: str) -> set[str]:
    return {term for term in _TERM.findall(text.lower()) if len(term) >= 4 and term not in _STOPWORDS}


def escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
