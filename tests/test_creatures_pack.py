"""The desktop app's creatures pack builder (issue #618, T040): a Sketchfab download becomes one GLB and its credit."""

import json
import struct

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
