"""The desktop app's creatures pack (issue #618, FR-DSK-040, T040): the kids' maps' dragons, animals and things.

Sketchfab gives its downloads to a signed-in member alone, so the models are made from the maintainer's downloads --
each a folder with scene.gltf, scene.bin, textures/ and the license.txt Sketchfab writes. Each model becomes one .glb:
its textures made smaller (a dragon seen from a saddle needs no 4096 px) and stored in it as JPEG, its geometry,
skeleton and animations as they are. pack.json lists the files with their sizes and SHA-256 and every model's credit,
as license.txt words it (CC BY 4.0: the author named): the pack as the app reads it, to look at before publishing.

    python scripts/virtual_ride/creatures_pack.py <downloads> desktop/packs/build [--publish]

<downloads> holds the folders named in MODELS and the files named in READY (tmp/desctop-virtual-ride/models/ in the
maintainer's working tree).
With --publish (run from the repository, gh signed in) each new or changed model goes up to the GitHub release
desktop-pack-sources under a name with its hash -- a file there is never replaced -- its credit into the release's
notes, and desktop/packs/sources.json pins it, the pack's version raised: commit that file, and on the merge the
Desktop packs workflow publishes the pack, which the app fetches for its next ride.
"""

import hashlib
import io
import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

PACK, FORMAT = "creatures", 1
RELEASE = "desktop-pack-sources"  # the models' files, where the packs' workflow fetches them from
SOURCES = Path(__file__).resolve().parents[2] / "desktop" / "packs" / "sources.json"
# id: (folder in the downloads, the longest side of its colour texture, of its other maps)
MODELS = {
    "flint-maw": ("dragons/flint_maw", 2048, 1024),  # the volcano's leader, a giant seen from far and near
    "flying-dragon": ("dragons/dragon_flying_cycle", 1024, 1024),
    "european-dragon": ("dragons/european_dragon", 1024, 512),
    "baby-dragon": ("baby-dragon/cute_dragon", 1024, 512),
}
# Models that are one GLB already, as their makers gave them (Poly Pizza gives its files to anyone): each
# <downloads>/animals/<id>.glb beside <id>.json -- its title, author, licence and address, as its page words them
# (fetched by hand into tmp/desctop-virtual-ride/models/animals/). They go into the pack as they are, but for the
# pictures of the later ones, made smaller (READY_PX).
READY = {
    "frog": "animals/frog",
    "horse": "animals/horse",
    "white-horse": "animals/white-horse",
    "zebra": "animals/zebra",
    # the kids' maps' things (desktop/page/props.js)
    "cupcake": "props/cupcake",
    "donut": "props/donut",
    "icecream": "props/icecream",
    "cactus": "props/cactus",
    "cactus-flowers": "props/cactus2",
    "palm": "props/palm",
    "mushroom": "props/mushroom",
    # the kids' maps' animals that stand still in their files (desktop/page/dragons.js moves them): Poly by Google's
    # (CC BY 3.0) and a bee of Quaternius's
    "elephant": "animals2/elephant",
    "giraffe": "animals2/giraffe",
    "camel": "animals2/camel",
    "penguin": "animals2/penguin",
    "panda": "animals2/panda",
    "bear": "animals2/bear",
    "bear-plain": "animals2/bear-plain",  # of one colour: painted white, the polar bear
    "kangaroo": "animals2/kangaroo",
    "hedgehog": "animals2/hedgehog",
    "ladybug": "animals2/ladybug",
    "butterfly": "animals2/butterfly",
    "butterfly-orange": "animals2/butterfly-orange",
    "bee": "animals2/bee",
    "bumblebee": "animals2/bumblebee",
    "cat": "animals2/cat",
    "kitten": "animals2/kitten",
    "rabbit": "animals2/rabbit",
    "mouse": "animals2/mouse",
    "snail": "animals2/snail",
    "duck": "animals2/duck",
    "mallard": "animals2/mallard",
    "crab": "animals2/crab",
    "parrot-flying": "animals2/parrot-flying",
    "eagle": "animals2/eagle",  # Google Data Arts Team's, flying in its own clip
    "seagull": "animals2/seagull",
    "gummybear": "animals2/gummybear",
    # more of the kids' maps' things (the maintainer, 2026-12-13: a model for each sweet, and for all the rest)
    "tent": "props/tent",
    "lollipop-sprinkles": "props2/lollipop-sprinkles",
    "lollipop-round": "props2/lollipop-round",
    "candycane": "props2/candycane",
    "truffles": "props2/truffles",
    "cottoncandy": "props2/cottoncandy",
    "marshmallows": "props2/marshmallows",
    "teapot": "props2/teapot",
    "teacup": "props2/teacup",
    "milkshake": "props2/milkshake",
    "chocolate-bar": "props2/chocolate-bar",
    "cottage": "props2/cottage",
    "iceberg-white": "props2/iceberg-white",
    "cattail": "props2/cattail",
    "wheat": "props2/wheat",
    "dandelion": "props2/dandelion",
    "daisy": "props2/daisy",
    "clover": "props2/clover",
    "bush": "props2/bush",
    "bush-berries": "props2/bush-berries",
    "rock": "props2/rock",
    "boulder": "props2/boulder",
    "crystal": "props2/crystal",
    "banner": "props2/banner",
    "leaf-plant": "props2/leaf-plant",
    "bamboo": "props2/bamboo",
    "fern": "props2/fern",
    "apple": "props2/apple",
    "igloo": "props2/igloo",
    "snowman": "props2/snowman",
    "pyramid": "props2/pyramid",
    "hut": "props2/hut",
    "fence": "props2/fence",
    "sunflower": "props2/sunflower",
    "egg": "props2/egg",
    "ribs": "props2/ribs",
    "skull": "props2/skull",
    "stump": "props2/stump",
    "stump-moss": "props2/stump-moss",
    "gold-ore": "props2/gold-ore",
    "tower": "props2/tower",  # a ruin on the knights' meadow
}
# A ready model's pictures are kept no larger than this, px: Poly's carry megabytes of PNG for a few hundred triangles.
# Only the models under these folders are looked at -- the first ones went up as they were, and stay so.
READY_PX, LIGHTER = 512, ("animals2/", "props2/")
# Poly Pizza's words for the licences the packs list (desktop/packs/sources.json "licences"): a model under any other
# is refused where it is taken in, before a local build holds it
READY_LICENCES = {"CC0 1.0": "CC0-1.0", "CC-BY 3.0": "CC-BY-3.0"}
JPEG_QUALITY = 88
# Sketchfab's credit line: the model, its address, its author, its licence -- one the app may ship
CREDIT_LINE = re.compile(
    r'"(?P<title>[^"]+)" \((?P<source>https://[^)\s]+)\) by (?P<author>.+?) \(https://[^)\s]+\) '
    r"licensed under (?P<licence>CC-BY-4\.0|CC-BY-3\.0|CC0-1\.0) "
)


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


def lighter(data: bytes, longest: int) -> bytes:
    """A model's one file with each of its pictures no longer than ``longest`` px a side: a larger one made smaller
    and kept as a JPEG, or as a PNG when it has see-through pixels. A model whose pictures are small already comes
    back as it is, byte for byte."""
    length = struct.unpack("<I", data[12:16])[0]
    gltf = json.loads(data[20 : 20 + length])
    body = data[20 + length + 8 :]
    views = gltf.get("bufferViews", [])
    made: dict[int, bytes] = {}
    for image in gltf.get("images", []):
        if "bufferView" not in image:
            continue
        view = views[image["bufferView"]]
        start = view.get("byteOffset", 0)
        picture = Image.open(io.BytesIO(body[start : start + view["byteLength"]]))
        if max(picture.size) <= longest:
            continue
        clear = picture.mode in ("RGBA", "LA", "PA", "P") and picture.convert("RGBA").getchannel("A").getextrema() != (
            255,
            255,
        )
        small = picture.convert("RGBA" if clear else "RGB")
        small.thumbnail((longest, longest), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        if clear:
            small.save(out, "PNG", optimize=True)
        else:
            small.save(out, "JPEG", quality=JPEG_QUALITY, optimize=True)
        made[image["bufferView"]] = out.getvalue()
        image["mimeType"] = "image/png" if clear else "image/jpeg"
    if not made:
        return data
    blob = bytearray()
    for index, view in enumerate(views):
        start = view.get("byteOffset", 0)
        part = made.get(index) or body[start : start + view["byteLength"]]
        _pad(blob, b"\0")
        view["byteOffset"], view["byteLength"] = len(blob), len(part)
        blob.extend(part)
    _pad(blob, b"\0")
    gltf["buffers"][0]["byteLength"] = len(blob)
    text = bytearray(json.dumps(gltf, separators=(",", ":")).encode())
    _pad(text, b" ")
    return (
        struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(text) + 8 + len(blob))
        + struct.pack("<I4s", len(text), b"JSON")
        + bytes(text)
        + struct.pack("<I4s", len(blob), b"BIN\0")
        + bytes(blob)
    )


def credit(folder: Path) -> str:
    """The credit Sketchfab's license.txt asks to be copied wherever the model is shared."""
    text = (folder / "license.txt").read_text(encoding="utf-8")
    line = re.search(r"^This work is based on .+$", text, re.M)
    if not line or ("CC-BY-4.0" not in text and "CC0" not in text):  # Sketchfab's own words for the two
        raise ValueError(f"{folder}: no CC BY 4.0 or CC0 credit in its license.txt")
    return line.group(0).strip()


def ready_credit(about: Path) -> str:
    """The credit of a model taken as it is, worded as Sketchfab words its own: by what its page says of it."""
    said = json.loads(about.read_text(encoding="utf-8"))
    licence = READY_LICENCES.get(said["licence"])
    if not licence:
        raise ValueError(f"{about}: {said['licence']} is no licence the app may ship")
    author = said["author"]  # Poly Pizza keeps a maker's page at /u/<their name>, as its models' pages link it
    return (
        f'This work is based on "{said["title"]}" ({said["source"]}) by {author} '
        f"(https://poly.pizza/u/{author.replace(' ', '%20')}) licensed under {licence} (Poly Pizza)"
    )


def pin(model_id: str, data: bytes, line: str, base: str, changed: bool = False) -> dict:
    """A model as packs/sources.json pins it: its file in the release under its hash, its licence, its credit --
    ``changed`` for a ready model whose pictures were made smaller, which its credit says."""
    found = CREDIT_LINE.search(line)
    if not found:
        raise ValueError(f"{model_id}: a credit naming no licence the app may ship: {line}")
    sha = hashlib.sha256(data).hexdigest()
    return {
        "name": f"{model_id}.glb",
        "url": f"{base}/{model_id}-{sha[:12]}.glb",
        "sha256": sha,
        "licence": found["licence"],
        "source": found["source"],
        "credit": f"{found['title']}, {found['author']}, {_host(found['source'], changed)}",
    }


def _host(source: str, changed: bool = False) -> str:
    """Where a model comes from and what was done to it, for its credit."""
    if "sketchfab.com" in source:
        return "Sketchfab; textures made smaller, packed into one file"
    return "Poly Pizza; textures made smaller" if changed else "Poly Pizza; as it is"


def plan(pack: dict | None, built: list[dict]) -> tuple[dict, list[dict]]:
    """The pack sources.json pins once the built models are published, and the files to upload for it: a model pinned
    as it was built keeps its entry, a new or changed one goes up under its hash, and any change raises the version."""
    pinned = {f["name"]: f for f in (pack or {}).get("files", [])}
    files, uploads = [], []
    for f in built:
        kept = pinned.get(f["name"])
        if kept and kept["sha256"] == f["sha256"]:
            files.append(kept)
        else:
            files.append(f)
            uploads.append(f)
    version = (pack or {}).get("version", 0)
    return {"version": version + 1 if files != (pack or {}).get("files") else version, "files": files}, uploads


def credited(notes: str, line: str) -> str:
    """The release's notes with a model's credit added: among the credits folded away there, where the notes fold them
    -- the page's readers come for the app, not for whose model a file is -- else at their end."""
    head, fold, tail = notes.rpartition("</details>")
    return f"{head.rstrip()}\n{line}\n\n{fold}{tail}" if fold else f"{notes}\n{line}"


def _gh(*args: str) -> str:
    # GitHub's own CLI, signed in on the maintainer's computer; a fixed argv, no shell
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout.strip()  # noqa: S603, S607


def publish(folder: Path, models: list[tuple[str, bytes, str]], changed: frozenset[str] = frozenset()) -> int:
    """Puts the new and changed models up with their credits and pins them; returns the pack's version. ``changed``:
    the ready models whose pictures were made smaller."""
    base = f"{_gh('repo', 'view', '--json', 'url', '--jq', '.url')}/releases/download/{RELEASE}"
    sources = json.loads(SOURCES.read_text(encoding="utf-8"))
    pinned = [pin(m, data, line, base, m in changed) for m, data, line in models]
    # the licences the packs' builder ships (packs/build.mjs refuses any other): one not among them stops here, before
    # anything goes up -- pinned, it stopped the packs' workflow on main
    refused = [f"{f['name']} ({f['licence']})" for f in pinned if f["licence"] not in sources["licences"]]
    if refused:
        raise ValueError(f"not a licence {SOURCES.name} lists: {', '.join(refused)}")
    pack, uploads = plan(sources["packs"].get(PACK), pinned)
    if pack == sources["packs"].get(PACK):
        print(f"{PACK}: version {pack['version']} is these models already, nothing to publish")
        return pack["version"]
    have = set(_gh("release", "view", RELEASE, "--json", "assets", "--jq", ".assets[].name").split())
    notes = _gh("release", "view", RELEASE, "--json", "body", "--jq", ".body")
    lines = {f"{m}.glb": line for m, _, line in models}
    with tempfile.TemporaryDirectory() as tmp:
        for f in uploads:
            asset = Path(tmp) / f["url"].rsplit("/", 1)[1]
            if asset.name not in have:  # gone up in a run that stopped before pinning it
                asset.write_bytes((folder / f["name"]).read_bytes())
                _gh("release", "upload", RELEASE, str(asset))
            if f"`{asset.name}`" not in notes:
                notes = credited(notes, f"- `{asset.name}`: {lines[f['name']]}")
            print(f"{asset.name}: in {RELEASE}")
        (Path(tmp) / "notes.md").write_text(notes + "\n", encoding="utf-8")
        _gh("release", "edit", RELEASE, "--notes-file", str(Path(tmp) / "notes.md"))
    sources["packs"][PACK] = pack
    SOURCES.write_text(json.dumps(sources, indent=2) + "\n", encoding="utf-8")
    print(f"{PACK}: version {pack['version']} pinned in {SOURCES} -- commit it")
    return pack["version"]


def main(downloads: Path, out: Path, publishing: bool = False) -> None:
    folder = out / PACK
    folder.mkdir(parents=True, exist_ok=True)
    models, files, credits = [], [], []
    for model_id, (source, colour_px, other_px) in MODELS.items():
        data = glb(downloads / source, colour_px, other_px)
        name = f"{model_id}.glb"
        (folder / name).write_bytes(data)
        files.append({"name": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        credits.append(credit(downloads / source))
        models.append((model_id, data, credits[-1]))
        print(f"{name}: {len(data) / 1e6:.1f} MB")
    changed = set()
    for model_id, source in READY.items():
        given = (downloads / f"{source}.glb").read_bytes()
        data = lighter(given, READY_PX) if source.startswith(LIGHTER) else given
        if data != given:
            changed.add(model_id)
        name = f"{model_id}.glb"
        (folder / name).write_bytes(data)
        files.append({"name": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        credits.append(ready_credit(downloads / f"{source}.json"))
        models.append((model_id, data, credits[-1]))
        print(f"{name}: {len(data) / 1e6:.1f} MB")
    pinned = json.loads(SOURCES.read_text(encoding="utf-8"))["packs"].get(PACK, {}).get("version", 0)
    version = publish(folder, models, frozenset(changed)) if publishing else pinned
    pack = {"id": PACK, "version": version, "format": FORMAT, "files": files, "credits": credits}
    (folder / "pack.json").write_text(json.dumps(pack, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    paths = [arg for arg in sys.argv[1:] if arg != "--publish"]
    main(Path(paths[0]), Path(paths[1]), "--publish" in sys.argv[1:])
