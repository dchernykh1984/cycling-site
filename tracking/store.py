"""A track's file (issue #447, research R3): append-only, a framed record a piece, never rewritten.

``<TRACKS_DIR>/<event id>/<track id>.log``, under MEDIA_ROOT's private part unless TRACKS_DIR moves it -- a part
serve_media never hands out. A record: ``TRK1``, the header's length and the header (source, seq, the piece's length
and checksum as sent), the body's length and the body -- the piece, gzipped. A record is synced to the disk before its
row is saved: one the rows do not name is read by nobody.
"""

import gzip
import json
import os
import struct
from pathlib import Path

from django.conf import settings

from . import pieces

MAGIC = b"TRK1"
_SIZE = struct.Struct(">I")


def root() -> Path:
    return Path(settings.TRACKS_DIR or Path(settings.MEDIA_ROOT) / settings.PRIVATE_MEDIA_PREFIX / "tracks")


def path_of(track) -> Path:
    return root() / str(track.tracking.competition_id) / f"{track.pk}.log"


def record(source: str, seq: int, piece: dict) -> bytes:
    body = pieces.canonical(piece)
    header = json.dumps(
        {"source": source, "seq": seq, "length": len(body), "checksum": pieces.checksum(piece)},
        separators=(",", ":"),
    ).encode()
    packed = gzip.compress(body, mtime=0)
    return MAGIC + _SIZE.pack(len(header)) + header + _SIZE.pack(len(packed)) + packed


def append(track, data: bytes) -> int:
    """Write one record at the file's end and sync it; returns where it begins."""
    path = path_of(track)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as file:
        offset = file.tell()
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    return offset


def read(track, offset: int) -> dict:
    """The piece whose record begins at ``offset``."""
    with path_of(track).open("rb") as file:
        file.seek(offset)
        if file.read(len(MAGIC)) != MAGIC:
            raise ValueError(f"no record at {offset}")
        (header_len,) = _SIZE.unpack(file.read(_SIZE.size))
        file.read(header_len)
        (body_len,) = _SIZE.unpack(file.read(_SIZE.size))
        return json.loads(gzip.decompress(file.read(body_len)))
