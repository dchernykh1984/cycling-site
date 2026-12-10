"""Reads a document's text in a process of its own, started by ``assistant.documents``: whatever a file does to its
reader -- minutes of work, gigabytes of memory, a crash -- is done there, with a limit on each, while the site goes on.

Run as ``python -I reader.py <extension>`` with the file as its standard input; prints JSON, the text and whether it was
cut, or why there is none. It knows nothing of the site: only the standard library and the three packages that read.
"""

from __future__ import annotations

import codecs
import datetime
import json
import re
import sys
import time
import zipfile
from collections.abc import Callable, Iterable, Iterator
from pathlib import PurePosixPath
from typing import BinaryIO

from defusedxml import ElementTree

#: How much of a document is given: some 12 thousand tokens of Russian, twenty dense pages.
MAX_CHARS = 40_000
#: What the parts of an office file that hold its text may unpack to: its pictures are not read.
MAX_UNPACKED = 20 * 1024 * 1024
#: What the reader may take of the server's memory, on Linux, where the site runs.
MAX_MEMORY = 150 * 1024 * 1024
#: Links on one page or in one document given beside its words, and the longest of them.
_MAX_LINKS, _MAX_LINK = 100, 2000
#: What a sheet is read of: its first columns, and no further once so many rows hold nothing.
_MAX_COLUMNS, _MAX_EMPTY_ROWS = 100, 1000

_WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_DRAWING = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_SLIDES = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
_COMPAT = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_RELATION = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_ODF_TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
_ODF_TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
_ODF_NOTES = "{urn:oasis:names:tc:opendocument:xmlns:presentation:1.0}notes"
_XLINK = "{http://www.w3.org/1999/xlink}href"
#: Word's "Strict" files name the same things under other addresses: read as the usual ones.
_STRICT = {
    b"http://purl.oclc.org/ooxml/wordprocessingml/main": b"http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    b"http://purl.oclc.org/ooxml/drawingml/main": b"http://schemas.openxmlformats.org/drawingml/2006/main",
    b"http://purl.oclc.org/ooxml/presentationml/main": b"http://schemas.openxmlformats.org/presentationml/2006/main",
    b"http://purl.oclc.org/ooxml/officeDocument/relationships": (
        b"http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    ),
}


class Unread(Exception):  # noqa: N818 -- an answer, not a fault: the code of why there is no text
    """Why there is no text: ``scan``, ``locked``, ``old``, ``too_big``, ``damaged`` or ``empty``."""


def read(ext: str, file: BinaryIO, seconds: float = 60) -> tuple[str, bool]:
    """The document's text, its pages, slides and rows on lines of their own, and whether some of it was left out: past
    ``MAX_CHARS``, or what ``seconds`` did not suffice to read."""
    text, cut = _gathered(_READERS[ext](file), time.monotonic() + seconds)
    if not text:
        raise Unread("empty")
    return text, cut


def _gathered(chunks: Iterable[str], until: float) -> tuple[str, bool]:
    """The chunks tidied and joined as far as ``MAX_CHARS`` and ``until``, and whether anything was left out."""
    out: list[str] = []
    length = 0
    for chunk in chunks:
        chunk = _tidy(chunk)
        if chunk or (out and out[-1]):  # an empty line once is enough
            out.append(chunk)
            length += len(chunk) + 1
        if length > MAX_CHARS + 1 or time.monotonic() > until:
            return "\n".join(out)[:MAX_CHARS].strip(), True
    return "\n".join(out).strip(), False


def _tidy(text: str) -> str:
    """The text with its runs of spaces and of empty lines taken to one."""
    text = re.sub(r"[^\S\n]+", " ", text.replace("\r\n", "\n").replace("\r", "\n").replace("\v", "\n"))
    return re.sub(r"\s*\n\s*\n\s*", "\n\n", re.sub(r" *\n *", "\n", text)).strip()


def _with_links(text: str, urls: Iterable[str], named: str = " ({})") -> str:
    """The text with its links whole: one a page breaks over two lines put back together, one set on words named after
    the text, as ``named`` says."""
    missing = []
    for url in list(dict.fromkeys(url.strip() for url in urls))[:_MAX_LINKS]:
        if not re.match(r"https?://", url) or len(url) > _MAX_LINK or url in text:
            continue
        text, found = re.subn(r"\s*".join(map(re.escape, url)), url.replace("\\", r"\\"), text, count=1)
        if not found:
            missing.append(url)
    return text + named.format(", ".join(missing)) if missing else text


def _pdf(file: BinaryIO) -> Iterator[str]:
    from pypdf import PdfReader

    reader = PdfReader(file, strict=False)
    if reader.is_encrypted and not reader.decrypt(""):
        raise Unread("locked")
    letters, unread, pictures = 0, 0, 0
    for page in reader.pages:
        try:
            words = page.extract_text() or ""
        except MemoryError:
            raise
        except Exception:  # one page -- a map drawn line by line, say -- loses its own words, not the others'
            words, unread = "", unread + 1
        said = len(re.findall(r"\w", _SCANNER.sub("", words)))
        letters += said
        pictures += said < 15 and _has_pictures(page)
        links = list(_page_links(page))
        # the addresses its links name are put whole first: what the page breaks after them, as plain text, is guessed
        yield _with_links(_unwrapped(_with_links(words, links, ""), links), links, "\nLinks on this page: {}")
    if letters < 15:  # a scan's page may carry a number, a stamp, or its scanner's name
        raise Unread("scan")
    if unread:
        yield f"[Pages that could not be read: {unread}.]"
    if pictures:
        yield f"[Pages that are pictures, a scan perhaps, with no text given: {pictures}.]"


#: A line a scanning program signs a page with: "Scanned with CamScanner", in Russian too ("skan").
_SCANNER = re.compile("(?im)^.*(scan|\u0441\u043a\u0430\u043d).*$")


#: What begins a line of its own after an address rather than going on with it: an address of its own, a name, a
#: hashtag, a plain word, or figures -- a date, a time, "5/10".
_OF_ITS_OWN = re.compile(r"https?:|www\.|#|[\w.-]*@|[\w-]+\.[a-z]{2,}(/|$)|[A-Za-z]?[a-z]+\W*$|[\d\W]+$")


def _unwrapped(text: str, whole: Iterable[str]) -> str:
    """A page's text with the addresses it broke over lines, as plain text, put back together. Only after a line as long
    as the page's lines get: one that ends sooner ended of itself. Never after one of the addresses known ``whole``."""
    lines = [line.rstrip() for line in text.split("\n")]
    full = max(60, 0.8 * max(map(len, lines)))
    known = {url.strip().rstrip("/") for url in whole}
    out, before = lines[:1], lines[0]
    for line in lines[1:]:
        address, goes_on = re.search(r"https?://\S+$", out[-1]), re.match(r"[!-~]+", line)
        if (
            address
            and goes_on
            and len(before) >= full
            and address.group().rstrip("/") not in known
            and not _OF_ITS_OWN.match(goes_on.group())
        ):
            out[-1] += line
        else:
            out.append(line)
        before = line
    return "\n".join(out)


def _has_pictures(page) -> bool:
    try:
        return len(page.images) > 0
    except Exception:  # a picture the page lists and cannot give
        return True


def _page_links(page) -> Iterator[str]:
    """The addresses the page's links go to, a broken one left out."""
    for note in page.get("/Annots") or []:
        try:
            action = note.get_object().get("/A")
            url = action.get_object().get("/URI") if action is not None else None
        except Exception:  # noqa: S112 -- one broken link leaves the others
            continue
        if url:
            yield str(url)


#: How the old office formats begin, and a new one locked with a password.
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _xml(archive: zipfile.ZipFile, part: str):
    raw = archive.read(part)
    for strict, usual in _STRICT.items():
        raw = raw.replace(strict, usual)
    return ElementTree.fromstring(raw)


def _archive(file: BinaryIO) -> zipfile.ZipFile:
    """An office file as the archive it is, refused when the parts with its text unpack to over ``MAX_UNPACKED``."""
    if file.read(len(_OLE)) == _OLE:  # an old format under a new one's name, or a new one locked inside it
        head = file.read(4 * 1024 * 1024)
        raise Unread("locked" if "EncryptedPackage".encode("utf-16-le") in head else "old")
    file.seek(0)
    archive = zipfile.ZipFile(file)
    texts = (part.file_size for part in archive.infolist() if part.filename.endswith((".xml", ".rels")))
    if sum(texts) > MAX_UNPACKED:
        raise Unread("too_big")
    return archive


def _relations(archive: zipfile.ZipFile, part: str) -> dict[str, tuple[str, str]]:
    """What the part's links and pieces point to: the kind and the target, by the id it names them with."""
    path = PurePosixPath(part)
    name = str(path.parent / "_rels" / f"{path.name}.rels") if part else "_rels/.rels"
    if name not in archive.namelist():
        return {}
    return {
        relation.get("Id", ""): (relation.get("Type", "").rpartition("/")[2], relation.get("Target", ""))
        for relation in _xml(archive, name)
    }


def _target(part: str, target: str) -> str:
    """Where in the archive a target named in ``part`` is."""
    if target.startswith("/"):
        return target.lstrip("/")
    steps: list[str] = []
    for step in (PurePosixPath(part).parent / target).parts:
        if step == ".." and steps:
            steps.pop()
        elif step not in ("..", "."):
            steps.append(step)
    return "/".join(steps)


def _main_part(archive: zipfile.ZipFile, usual: str) -> str:
    """The part that holds the document, under whatever name its program gave it."""
    targets = [_target("", target) for kind, target in _relations(archive, "").values() if kind == "officeDocument"]
    return targets[0] if targets and targets[0] in archive.namelist() else usual


def _docx(file: BinaryIO) -> Iterator[str]:
    archive = _archive(file)
    part = _main_part(archive, "word/document.xml")
    links = {key: target for key, (kind, target) in _relations(archive, part).items() if kind == "hyperlink"}
    yield from _word_blocks(_xml(archive, part), links)


#: What a Word text does not show: a section's settings, and words its tracked changes took away or moved elsewhere.
_GONE = frozenset(f"{_WORD}{name}" for name in ("sectPr", "del", "moveFrom"))


def _word_blocks(node, links: dict[str, str]) -> Iterator[str]:
    """A Word text's paragraphs, a table's rows with their cells set apart."""
    for child in node:
        if child.tag == f"{_WORD}p":
            yield _with_links(*_word_paragraph(child, links))
        elif child.tag == f"{_WORD}tbl":
            for row in _held(child, f"{_WORD}tr"):
                yield _row(_word_cells(row, links))
        elif child.tag == f"{_COMPAT}AlternateContent":
            # a newer program's drawing with an older one's copy of it: the text once
            for choice in list(child)[:1]:
                yield from _word_blocks(choice, links)
        elif child.tag not in _GONE:
            yield from _word_blocks(child, links)


def _word_cells(row, links: dict[str, str]) -> Iterator[str]:
    """The row's cells, one merged across several columns followed by the empty ones it covers."""
    before = row.find(f"{_WORD}trPr/{_WORD}gridBefore")
    yield from [""] * _count(before)
    for cell in _held(row, f"{_WORD}tc"):
        yield " ".join(_word_blocks(cell, links))
        yield from [""] * (_count(cell.find(f"{_WORD}tcPr/{_WORD}gridSpan"), 1) - 1)


def _count(node, usual: int = 0) -> int:
    """A count of columns a part gives as its value, within reason."""
    value = node.get(f"{_WORD}val", "") if node is not None else ""
    return min(int(value), _MAX_COLUMNS) if value.isdecimal() else usual


def _held(node, tag: str) -> Iterator:
    """A table's rows or a row's cells, those in a content control too, and none of a table inside a cell."""
    for child in node:
        if child.tag == tag:
            yield child
        elif child.tag in (f"{_WORD}sdt", f"{_WORD}sdtContent"):
            yield from _held(child, tag)


def _row(cells: Iterable[str]) -> str:
    """A table's row on one line, its cells set apart: an empty one keeps its place, lest others move under its head."""
    return " | ".join(re.sub(r"\s+", " ", cell).strip() for cell in cells)


def _word_paragraph(paragraph, links: dict[str, str]) -> tuple[str, list[str]]:
    """The paragraph's words and the links it holds, whichever way Word kept them."""
    marks = {f"{_WORD}tab": "\t", f"{_WORD}br": "\n", f"{_WORD}cr": "\n", f"{_WORD}noBreakHyphen": "-"}
    words, urls, fields = [], [], []

    def walk(node):
        for part in node:
            if part.tag == f"{_WORD}t":
                words.append(part.text or "")
            elif part.tag in marks:
                words.append(marks[part.tag])
            elif part.tag == f"{_WORD}instrText":  # a link kept as a field, cut into pieces at will
                fields.append(part.text or "")
            elif part.tag in _GONE:
                continue
            elif part.tag in (f"{_WORD}p", f"{_WORD}tbl"):  # a text box inside the paragraph
                words.append("" if words and words[-1].endswith("\n") else "\n")
                words.append("\n".join(_word_blocks([part], links)) + "\n")
            elif part.tag == f"{_COMPAT}AlternateContent":
                walk(list(part)[:1])
            else:
                if part.tag == f"{_WORD}hyperlink" and part.get(f"{_RELATION}id") in links:
                    urls.append(links[part.get(f"{_RELATION}id")])
                fields.append(part.get(f"{_WORD}instr", ""))  # a field kept in one piece
                walk(part)

    walk(paragraph)
    urls += re.findall(r'HYPERLINK\s+"([^"]+)"', "".join(fields))
    return "".join(words), urls


def _pptx(file: BinaryIO) -> Iterator[str]:
    archive = _archive(file)
    for part in _slides_in_order(archive):
        relations = _relations(archive, part)
        links = {key: target for key, (kind, target) in relations.items() if kind == "hyperlink"}
        said = [*_slide_blocks(_xml(archive, part), links)]
        yield from said
        apart = _with_links(
            "", (url for url in links.values() if url not in "\n".join(said)), "Links on this slide: {}"
        )
        if apart:  # set on a shape, not on words
            yield apart
        yield ""


def _slides_in_order(archive: zipfile.ZipFile) -> list[str]:
    """The slides as they are shown; by their number when the show does not say."""
    found = [name for name in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)]
    part = _main_part(archive, "ppt/presentation.xml")
    if part in archive.namelist():
        relations = _relations(archive, part)
        slides = _xml(archive, part).iter(f"{_SLIDES}sldId")
        ordered = [_target(part, relations[key][1]) for s in slides if (key := s.get(f"{_RELATION}id")) in relations]
        if set(ordered) == set(found):
            return ordered
    return sorted(found, key=lambda slide: int(re.findall(r"\d+", slide)[-1]))


def _slide_blocks(node, links: dict[str, str]) -> Iterator[str]:
    """A slide's paragraphs, a table's rows with their cells set apart."""
    for child in node:
        if child.tag == f"{_DRAWING}p":
            yield _slide_paragraph(child, links)
        elif child.tag == f"{_DRAWING}tbl":
            for row in child.findall(f"{_DRAWING}tr"):
                yield _row(" ".join(_slide_blocks(cell, links)) for cell in row.findall(f"{_DRAWING}tc"))
        else:
            yield from _slide_blocks(child, links)


def _slide_paragraph(paragraph, links: dict[str, str]) -> str:
    words, urls = [], []
    for part in paragraph.iter():
        if part.tag == f"{_DRAWING}t":
            words.append(part.text or "")
        elif part.tag == f"{_DRAWING}br":
            words.append("\n")
        elif part.tag == f"{_DRAWING}hlinkClick" and part.get(f"{_RELATION}id") in links:
            urls.append(links[part.get(f"{_RELATION}id")])
    return _with_links("".join(words), urls)


def _odp(file: BinaryIO) -> Iterator[str]:
    yield from _odf_blocks(_xml(_archive(file), "content.xml"))


def _odf_blocks(node) -> Iterator[str]:
    for child in node:
        if child.tag in (f"{_ODF_TEXT}p", f"{_ODF_TEXT}h"):
            yield _with_links(*_odf_words(child))
        elif child.tag == f"{_ODF_TABLE}table-row":
            cells: list[str] = []
            for cell in child:
                if cell.tag in (f"{_ODF_TABLE}table-cell", f"{_ODF_TABLE}covered-table-cell"):
                    times = cell.get(f"{_ODF_TABLE}number-columns-repeated", "1")
                    cells += [" ".join(_odf_blocks(cell))] * min(int(times) if times.isdecimal() else 1, _MAX_COLUMNS)
            yield _row(cells[:_MAX_COLUMNS]).rstrip(" |")
        elif child.tag != _ODF_NOTES:
            yield from _odf_blocks(child)


def _odf_words(node) -> tuple[str, list[str]]:
    """The words of a paragraph, its breaks, tabs and runs of spaces kept, and its links."""
    words, urls = [node.text or ""], [node.get(_XLINK)] if node.get(_XLINK) else []
    for child in node:
        if child.tag == f"{_ODF_TEXT}line-break":
            words.append("\n")
        elif child.tag == f"{_ODF_TEXT}tab":
            words.append("\t")
        elif child.tag == f"{_ODF_TEXT}s":
            words.append(" ")
        else:
            inner, inner_urls = _odf_words(child)
            words.append(inner)
            urls += inner_urls
        words.append(child.tail or "")
    return "".join(words), urls


def _xlsx(file: BinaryIO) -> Iterator[str]:
    from openpyxl import load_workbook

    archive = _archive(file)
    for sheet in load_workbook(file, read_only=True, data_only=True).worksheets:
        if sheet.sheet_state != "visible":
            continue
        sheet.reset_dimensions()  # some programs write them wrong: the first cell alone, or every row there can be
        yield f"{sheet.title}:"
        empty = 0
        for row in sheet.iter_rows(values_only=True):
            cells = ["" if value is None else _cell(value) for value in row[:_MAX_COLUMNS]]
            while cells and not cells[-1]:
                cells.pop()
            empty = 0 if cells else empty + 1
            if cells:
                yield _row(cells)
            elif empty > _MAX_EMPTY_ROWS:
                break  # a format set on every row there can be, and nothing more said
        relations = _relations(archive, getattr(sheet, "_worksheet_path", "").lstrip("/") or "-")
        apart = _with_links(
            "", (url for kind, url in relations.values() if kind == "hyperlink"), "Links in this sheet: {}"
        )
        if apart:
            yield apart
        yield ""


def _cell(value) -> str:
    """A cell as a reader sees it: a date without a midnight nobody wrote, a whole number without its ".0"."""
    if isinstance(value, datetime.datetime):
        return value.strftime("%Y-%m-%d" if value.time() == datetime.time() else "%Y-%m-%d %H:%M")
    if isinstance(value, datetime.time):
        return value.strftime("%H:%M")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _plain(file: BinaryIO) -> Iterator[str]:
    raw = file.read(2_000_000)
    if raw[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
        yield raw.decode("utf-16", errors="replace")
        return
    try:
        yield codecs.getincrementaldecoder("utf-8-sig")().decode(raw)  # cut inside a letter, it leaves that one out
    except UnicodeDecodeError:
        yield raw.decode("cp1251", errors="replace")  # Windows's own Cyrillic, as an old Notepad saves it


_READERS: dict[str, Callable[[BinaryIO], Iterator[str]]] = {
    "pdf": _pdf,
    "docx": _docx,
    "xlsx": _xlsx,
    "pptx": _pptx,
    "ppsx": _pptx,
    "odp": _odp,
    "txt": _plain,
    "md": _plain,
}
#: The extensions it reads.
KINDS = frozenset(_READERS)


def _held_in(seconds: int) -> None:
    """The process may take no more than ``seconds`` and ``MAX_MEMORY``: past it, the system refuses or ends it."""
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds))
    if sys.platform == "linux":  # elsewhere the limit is not kept
        resource.setrlimit(resource.RLIMIT_DATA, (MAX_MEMORY, MAX_MEMORY))


def main(ext: str, seconds: int) -> dict:
    """What the process prints: the text read in the first part of ``seconds``, or why there is none."""
    _held_in(seconds)
    try:
        text, cut = read(ext, sys.stdin.buffer, seconds * 0.7)
        return {"text": text, "cut": cut}
    except Unread as why:
        return {"why": str(why)}
    except MemoryError:
        return {"why": "too_big"}
    except Exception:  # a broken file breaks each reader in its own way
        return {"why": "damaged"}


if __name__ == "__main__":
    sys.stdout.write(json.dumps(main(sys.argv[1], int(sys.argv[2]))))
