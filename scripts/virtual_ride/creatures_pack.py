"""The desktop app's creatures pack (issue #618, FR-DSK-040, T040): the kids' maps' dragons, textured and animated.

Sketchfab gives its downloads to a signed-in member alone, so the models are made from the maintainer's downloads --
each a folder with scene.gltf, scene.bin, textures/ and the license.txt Sketchfab writes. Each model becomes one .glb:
its textures made smaller (a dragon seen from a saddle needs no 4096 px) and stored in it as JPEG, its geometry,
skeleton and animations as they are. pack.json lists the files with their sizes and SHA-256 and every model's credit,
as license.txt words it (CC BY 4.0: the author named): the pack as the app reads it, to look at before publishing.

    python scripts/virtual_ride/creatures_pack.py <downloads> desktop/packs/build

<downloads> holds the folders named in MODELS (tmp/desctop-virtual-ride/models/ in the maintainer's working tree).
A model is published by uploading its .glb to the GitHub release desktop-pack-sources, its credit added to the
release's notes, and pinning it in desktop/packs/sources.json with the pack's version raised; the Desktop packs workflow
does the rest. A file there is never replaced: a changed model goes up under a new name.
"""

import hashlib
import io
import json
import re
import struct
import sys
from pathlib import Path

from PIL import Image

PACK, VERSION, FORMAT = "creatures", 1, 1
# id: (folder in the downloads, the longest side of its colour texture, of its other maps)
MODELS = {
    "flint-maw": ("dragons/flint_maw", 2048, 1024),  # the volcano's leader, a giant seen from far and near
    "flying-dragon": ("dragons/dragon_flying_cycle", 1024, 1024),
    "european-dragon": ("dragons/european_dragon", 1024, 512),
    "baby-dragon": ("baby-dragon/cute_dragon", 1024, 512),
}
JPEG_QUALITY = 88


def _texture(path: Path, longest: int) -> bytes:
    source = Image.open(path)
    # JPEG keeps no alpha: the models' textures are opaque (a see-through part is its material's), and one that is not
    # is refused rather than made opaque
    if source.mode in ("RGBA", "LA", "PA", "P") and source.convert("RGBA").getchannel("A").getextrema() != (255, 255):
        raise ValueError(f"{path}: a texture with see-through pixels")
    image = source.convert("RGB")
    if max(image.size) > longest:
        image.thumbnail((longest, longest), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=JPEG_QUALITY, optimize=True)
    return out.getvalue()


def _colour_images(gltf: dict) -> set[int]:
    """The images a material uses for its colour or its glow, kept larger than its other maps."""
    found = set()
    for material in gltf.get("materials", []):
        for slot in (material.get("pbrMetallicRoughness", {}).get("baseColorTexture"), material.get("emissiveTexture")):
            if slot:
                found.add(gltf["textures"][slot["index"]]["source"])
    return found


def _pad(blob: bytearray, fill: bytes) -> None:
    blob.extend(fill * (-len(blob) % 4))


def glb(folder: Path, colour_px: int, other_px: int) -> bytes:
    """The model of a Sketchfab download as one GLB: its buffer, then each image as a JPEG in it."""
    gltf = json.loads((folder / "scene.gltf").read_text(encoding="utf-8"))
    if len(gltf.get("buffers", [])) != 1:
        raise ValueError(f"{folder}: one buffer expected")
    blob = bytearray((folder / gltf["buffers"][0]["uri"]).read_bytes())
    colour = _colour_images(gltf)
    for i, image in enumerate(gltf.get("images", [])):
        _pad(blob, b"\0")
        data = _texture(folder / image["uri"], colour_px if i in colour else other_px)
        gltf["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)})
        blob.extend(data)
        gltf["images"][i] = {"bufferView": len(gltf["bufferViews"]) - 1, "mimeType": "image/jpeg"}
    _pad(blob, b"\0")
    gltf["buffers"] = [{"byteLength": len(blob)}]
    text = bytearray(json.dumps(gltf, separators=(",", ":")).encode("utf-8"))
    _pad(text, b" ")
    total = 12 + 8 + len(text) + 8 + len(blob)
    return (
        struct.pack("<4sII", b"glTF", 2, total)
        + struct.pack("<I4s", len(text), b"JSON")
        + bytes(text)
        + struct.pack("<I4s", len(blob), b"BIN\0")
        + bytes(blob)
    )


def credit(folder: Path) -> str:
    """The credit Sketchfab's license.txt asks to be copied wherever the model is shared."""
    text = (folder / "license.txt").read_text(encoding="utf-8")
    line = re.search(r"^This work is based on .+$", text, re.M)
    if not line or ("CC-BY-4.0" not in text and "CC0" not in text):
        raise ValueError(f"{folder}: no CC BY 4.0 or CC0 credit in its license.txt")
    return line.group(0).strip()


def main(downloads: Path, out: Path) -> None:
    folder = out / PACK
    folder.mkdir(parents=True, exist_ok=True)
    files, credits = [], []
    for model_id, (source, colour_px, other_px) in MODELS.items():
        data = glb(downloads / source, colour_px, other_px)
        name = f"{model_id}.glb"
        (folder / name).write_bytes(data)
        files.append({"name": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        credits.append(credit(downloads / source))
        print(f"{name}: {len(data) / 1e6:.1f} MB")
    pack = {"id": PACK, "version": VERSION, "format": FORMAT, "files": files, "credits": credits}
    (folder / "pack.json").write_text(json.dumps(pack, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
