"""The site's search over PostgreSQL's index: a word is found by its beginning, and "e" finds "yo" as well, the letter
people type without its dots. By whole words alone "novogod" found nothing, nor did "elochnyi" the "Yolochnyi" race
(audit, 2026-12-24). The index itself is the backend's own."""

import re

from django.contrib.postgres.search import SearchQuery
from modelsearch.backends.database.postgres.postgres import PostgresSearchBackend, PostgresSearchQueryCompiler
from modelsearch.backends.database.postgres.query import Lexeme
from modelsearch.query import PlainText
from modelsearch.utils import AND, MAX_QUERY_STRING_LENGTH, OR

YO, YE = "\u0451", "\u0435"

#: A shorter word is matched whole, as a number is: "km" would find every word on it, "10" every hundred.
BEGINNING_FROM = 3

#: No word is longer: two hundred letters "e" in a row, spelt every way, kept the database busy for half a minute.
LONGEST_WORD = 30


def spellings(word: str) -> list[str]:
    """The word as it was typed, and as "yo" in place of an "e", or "e" in place of it, spells it."""
    word = word.lower()
    if len(word) > LONGEST_WORD:
        return [word]
    if YO in word:
        return [word, word.replace(YO, YE)]
    # A word has one "yo" at most
    return [word, *(word[:at] + YO + word[at + 1 :] for at, letter in enumerate(word) if letter == YE)]


class SiteSearchQueryCompiler(PostgresSearchQueryCompiler):
    def build_tsquery_content(self, query, config=None, invert=False):
        if invert or not isinstance(query, PlainText):
            return super().build_tsquery_content(query, config=config, invert=invert)
        words = [word for word in re.split(r"[\s\-]+", query.query_string[:MAX_QUERY_STRING_LENGTH]) if word]
        if not words:
            return None
        found = [
            OR([Lexeme(spelt, prefix=len(word) >= BEGINNING_FROM and not word.isdigit()) for spelt in spellings(word)])
            for word in words
        ]
        joined = AND(found) if query.operator == "and" else OR(found)
        return SearchQuery(joined, search_type="raw", config=config)


class SearchBackend(PostgresSearchBackend):
    query_compiler_class = SiteSearchQueryCompiler
