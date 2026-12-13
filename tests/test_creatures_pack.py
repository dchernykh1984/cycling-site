"""The desktop app's creatures pack builder (issue #618, T040): a Sketchfab download becomes one GLB and its credit."""

import io
import json
import struct
from pathlib import Path

import pytest
from PIL import Image

from scripts.virtual_ride import creatures_pack

CREDIT = (
    'This work is based on "Egg" (https://sketchfab.com/3d-models/egg) by Someone (https://sketchfab.com/someone) '
    "licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)"
)


def _download(folder, licence="CC-BY-4.0", mode="RGB"):
    (folder / "textures").mkdir(parents=True)
    Image.new(mode, (64, 32), (200, 40, 10, 128) if mode == "RGBA" else (200, 40, 10)).save(
        folder / "textures" / "c.png"
    )
    (folder / "scene.bin").write_bytes(b"\1\2\3\4\5")
    gltf = {
        "asset": {"version": "2.0"},
        "buffers": [{"uri": "scene.bin", "byteLength": 5}],
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": 5}],
        "images": [{"uri": "textures/c.png"}],
        "textures": [{"source": 0}],
        "materials": [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}],
    }
    (folder / "scene.gltf").write_text(json.dumps(gltf), encoding="utf-8")
    (folder / "license.txt").write_text(f"* license type:\t{licence}\n\n{CREDIT.replace('CC-BY-4.0', licence)}\n")
    return folder


def test_a_download_becomes_one_glb_with_its_buffer_and_its_texture_inside(tmp_path):
    data = creatures_pack.glb(_download(tmp_path / "egg"), 32, 16)
    magic, version, total = struct.unpack_from("<4sII", data)
    assert (magic, version, total) == (b"glTF", 2, len(data))
    text_length, text_kind = struct.unpack_from("<I4s", data, 12)
    gltf = json.loads(data[20 : 20 + text_length])
    blob_length, blob_kind = struct.unpack_from("<I4s", data, 20 + text_length)
    blob = data[28 + text_length :]
    assert (text_kind, blob_kind, text_length % 4, blob_length % 4) == (b"JSON", b"BIN\0", 0, 0)
    assert gltf["buffers"] == [{"byteLength": blob_length}] and len(blob) == blob_length
    assert blob[:5] == b"\1\2\3\4\5"  # the model's own buffer first, as it was
    view = gltf["bufferViews"][gltf["images"][0]["bufferView"]]
    assert gltf["images"][0]["mimeType"] == "image/jpeg" and view["byteOffset"] % 4 == 0
    jpeg = blob[view["byteOffset"] : view["byteOffset"] + view["byteLength"]]
    assert jpeg[:2] == b"\xff\xd8" and jpeg[-2:] == b"\xff\xd9"


def test_the_credit_is_the_one_its_licence_file_asks_for(tmp_path):
    assert creatures_pack.credit(_download(tmp_path / "egg")) == CREDIT


@pytest.mark.parametrize("licence", ["CC-BY-NC-4.0", "CC-BY-SA-4.0", "CC-BY-ND-4.0"])
def test_a_model_under_a_licence_the_app_may_not_ship_is_refused(tmp_path, licence):
    with pytest.raises(ValueError):
        creatures_pack.credit(_download(tmp_path / "egg", licence))


def test_a_texture_with_see_through_pixels_is_refused_rather_than_made_opaque(tmp_path):
    with pytest.raises(ValueError):
        creatures_pack.glb(_download(tmp_path / "egg", mode="RGBA"), 32, 16)


BASE = "https://example.test/releases/download/desktop-pack-sources"


def test_a_model_is_pinned_under_its_hash_with_its_licence_and_credit():
    entry = creatures_pack.pin("egg", b"model", CREDIT, BASE)
    assert entry["url"] == f"{BASE}/egg-{entry['sha256'][:12]}.glb"
    assert (entry["name"], entry["licence"], entry["source"]) == (
        "egg.glb",
        "CC-BY-4.0",
        "https://sketchfab.com/3d-models/egg",
    )
    assert entry["credit"] == "Egg, Someone, Sketchfab; textures made smaller, packed into one file"
    with pytest.raises(ValueError):
        creatures_pack.pin("egg", b"model", CREDIT.replace("CC-BY-4.0", "CC-BY-NC-4.0"), BASE)


def test_a_model_taken_as_it_is_is_credited_by_what_its_page_says(tmp_path):
    about = tmp_path / "frog.json"
    said = {"title": "Frog", "author": "Some One", "licence": "CC0 1.0", "source": "https://poly.pizza/m/frog"}
    about.write_text(json.dumps(said), encoding="utf-8")
    line = creatures_pack.ready_credit(about)
    entry = creatures_pack.pin("frog", b"model", line, BASE)
    assert (entry["licence"], entry["source"]) == ("CC0-1.0", "https://poly.pizza/m/frog")
    assert entry["credit"] == "Frog, Some One, Poly Pizza; as it is"
    # a licence the packs do not list is refused where the model is taken in: a non-commercial one, a share-alike one
    for other in ("CC-BY-NC 4.0", "CC-BY-SA 3.0"):
        about.write_text(json.dumps({**said, "licence": other}), encoding="utf-8")
        with pytest.raises(ValueError):
            creatures_pack.ready_credit(about)


def test_the_licences_a_ready_model_may_carry_are_ones_the_packs_list():
    listed = json.loads(creatures_pack.SOURCES.read_text(encoding="utf-8"))["licences"]
    assert set(creatures_pack.READY_LICENCES.values()) <= set(listed)


def test_only_new_and_changed_models_go_up_and_any_change_raises_the_packs_version():
    egg = creatures_pack.pin("egg", b"egg", CREDIT, BASE)
    old = {**egg, "url": "https://example.test/egg.glb"}  # pinned before names carried a hash
    pack = {"version": 3, "files": [old]}
    assert creatures_pack.plan(pack, [egg]) == (pack, [])  # as built: left as it is
    hen = creatures_pack.pin("hen", b"hen", CREDIT, BASE)
    assert creatures_pack.plan(pack, [egg, hen]) == ({"version": 4, "files": [old, hen]}, [hen])  # a new one
    changed = creatures_pack.pin("egg", b"egg 2", CREDIT, BASE)
    assert creatures_pack.plan(pack, [changed]) == ({"version": 4, "files": [changed]}, [changed])
    assert creatures_pack.plan(pack, []) == ({"version": 4, "files": []}, [])  # one taken out
    assert creatures_pack.plan(None, [egg]) == ({"version": 1, "files": [egg]}, [egg])  # the first


def test_publishing_puts_a_changed_model_up_under_its_hash_with_its_credit_and_pins_it(tmp_path, monkeypatch):
    egg = creatures_pack.pin("egg", b"egg", CREDIT, BASE)
    sources = tmp_path / "sources.json"
    listed = {"format": 1, "licences": ["CC0-1.0", "CC-BY-4.0"], "packs": {"creatures": {"version": 1, "files": [egg]}}}
    sources.write_text(json.dumps(listed))
    monkeypatch.setattr(creatures_pack, "SOURCES", sources)
    seen = []

    def gh(*args):  # the release as gh shows it, and what is sent to it
        if args[:2] == ("repo", "view"):
            return "https://example.test"
        if args[-1] == ".assets[].name":
            return Path(egg["url"]).name
        if args[-1] == ".body":
            return "Files.\n- `egg.glb`: the first egg"
        seen.append((args[1], Path(args[-1]).name, Path(args[-1]).read_bytes()))
        return ""

    monkeypatch.setattr(creatures_pack, "_gh", gh)
    (tmp_path / "egg.glb").write_bytes(b"egg 2")
    assert creatures_pack.publish(tmp_path, [("egg", b"egg 2", CREDIT)]) == 2
    changed = creatures_pack.pin("egg", b"egg 2", CREDIT, BASE)
    asset = Path(changed["url"]).name
    assert seen == [
        ("upload", asset, b"egg 2"),
        ("edit", "notes.md", f"Files.\n- `egg.glb`: the first egg\n- `{asset}`: {CREDIT}\n".encode()),
    ]
    assert json.loads(sources.read_text())["packs"]["creatures"] == {"version": 2, "files": [changed]}
    # a licence the packs do not list goes nowhere: nothing up, nothing pinned (it stopped the packs' builder on main)
    seen.clear()
    other = CREDIT.replace("CC-BY-4.0", "CC-BY-3.0")
    with pytest.raises(ValueError, match=r"CC-BY-3\.0"):
        creatures_pack.publish(tmp_path, [("egg", b"egg 3", other)])
    assert seen == []
    assert json.loads(sources.read_text())["packs"]["creatures"] == {"version": 2, "files": [changed]}


def test_a_model_s_credit_joins_the_credits_the_release_s_notes_fold_away():
    head = "A service release.\n\n<details>\n<summary>Credits</summary>\n"
    egg, hen = "- `egg.glb`: an egg", "- `hen.glb`: a hen"
    assert creatures_pack.credited(f"{head}\n{egg}\n\n</details>", hen) == f"{head}\n{egg}\n{hen}\n\n</details>"
    assert creatures_pack.credited(f"Files.\n{egg}", hen) == f"Files.\n{egg}\n{hen}"


def _one_file(side: int, alpha: int | None = None) -> bytes:
    """A model in one file whose only picture is ``side`` px a side, after a buffer of twelve bytes; ``alpha``: how
    see-through the picture is, none for one without."""
    out = io.BytesIO()
    colour = (200, 120, 40) if alpha is None else (200, 120, 40, alpha)
    Image.new("RGB" if alpha is None else "RGBA", (side, side), colour).save(out, "PNG")
    picture, points = out.getvalue(), b"\x01" * 12
    gltf = {
        "asset": {"version": "2.0"},
        "buffers": [{"byteLength": len(points) + len(picture)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(points)},
            {"buffer": 0, "byteOffset": len(points), "byteLength": len(picture)},
        ],
        "images": [{"bufferView": 1, "mimeType": "image/png"}],
    }
    text = json.dumps(gltf).encode()
    text += b" " * (-len(text) % 4)
    blob = points + picture
    blob += b"\0" * (-len(blob) % 4)
    head = struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(text) + 8 + len(blob))
    return head + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(blob), b"BIN\0") + blob


def _read(data: bytes) -> tuple[dict, bytes]:
    length = struct.unpack("<I", data[12:16])[0]
    return json.loads(data[20 : 20 + length]), data[20 + length + 8 :]


def test_a_ready_model_s_large_picture_is_made_smaller_and_its_other_bytes_kept():
    light = creatures_pack.lighter(_one_file(1024), 512)
    gltf, body = _read(light)
    points, picture = gltf["bufferViews"]
    assert body[points["byteOffset"] :][: points["byteLength"]] == b"\x01" * 12
    made = Image.open(io.BytesIO(body[picture["byteOffset"] :][: picture["byteLength"]]))
    assert (made.format, made.size, gltf["images"][0]["mimeType"]) == ("JPEG", (512, 512), "image/jpeg")
    assert gltf["buffers"][0]["byteLength"] == len(body) and len(light) == struct.unpack("<I", light[8:12])[0]


def test_a_picture_small_already_leaves_the_model_as_it_is_and_a_see_through_one_stays_a_png():
    small = _one_file(256)
    assert creatures_pack.lighter(small, 512) is small
    # opaque for all its alpha: a JPEG as the others; see-through: a PNG still, made smaller
    assert _read(creatures_pack.lighter(_one_file(1024, alpha=255), 512))[0]["images"][0]["mimeType"] == "image/jpeg"
    gltf, body = _read(creatures_pack.lighter(_one_file(1024, alpha=90), 512))
    picture = gltf["bufferViews"][1]
    made = Image.open(io.BytesIO(body[picture["byteOffset"] :][: picture["byteLength"]]))
    assert (made.format, made.size, made.mode, gltf["images"][0]["mimeType"]) == (
        "PNG",
        (512, 512),
        "RGBA",
        "image/png",
    )


def test_a_ready_model_whose_pictures_were_made_smaller_says_so_in_its_credit(tmp_path):
    about = tmp_path / "elephant.json"
    said = {"title": "Elephant", "author": "Poly by Google", "licence": "CC-BY 3.0", "source": "https://poly.pizza/m/x"}
    about.write_text(json.dumps(said))
    line = creatures_pack.ready_credit(about)
    assert creatures_pack.pin("elephant", b"m", line, BASE, changed=True)["credit"].endswith("textures made smaller")
    assert creatures_pack.pin("elephant", b"m", line, BASE)["credit"].endswith("as it is")
    assert creatures_pack.pin("elephant", b"m", line, BASE)["licence"] == "CC-BY-3.0"
