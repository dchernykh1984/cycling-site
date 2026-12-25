"""Makes the desktop app's pictures of the ground (issue #618, FR-DSK-075; #741):
python shoulder_details.py <downloads> <out dir>

Each is a Poly Haven (CC0) diffuse map at 1k (https://api.polyhaven.com/files/<id>), fetched into <downloads> when it
is not there yet, its SHA-256 the one pinned here. The picture written is its brightness alone (ITU-R 601), its
contrast raised by the factor given, its mean DETAIL_MEAN of white: desktop/page/surfaces.js multiplies a shoulder's
own colour by it over that mean, and desktop/page/soil.js a land's, so each keeps the web's colour. The pictures go to
desktop/page/textures/.
"""

import hashlib
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageStat

DETAIL_MEAN = 0.8  # as desktop/page/surfaces.js DETAIL_MEAN
BASE = "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k"
# the app's name for it, Poly Haven's id, the pinned SHA-256 of its 1k diffuse JPEG, the contrast it is raised by
PICTURES = [
    ("shoulder_gravel.jpg", "gravel_road", "bccbb077a825bdd0eb6f607939578a6ee549822824278fb3a828f6eed3d05d45", 2.6),
    (
        "shoulder_pavers.jpg",
        "patterned_concrete_pavers",
        "0738df63d1f4825ee718dd4cc1ee443dd6d7a0015ea8fb9e89304f5447b94027",
        2.2,
    ),
    ("soil_grass.jpg", "withered_grass", "8bebfb639ef74f651bc445526c46c845beee52a86d831848b82eb2bbbf2d98ee", 1.9),
    ("soil_rock.jpg", "rock_face_03", "ea48e0e47ad42c8bd312476178b1248ec66f0eb19156a26a1c222f2a40caaf2d", 1.7),
]


def fetched(downloads: Path, asset: str, sha256: str) -> Path:
    """The asset's diffuse map in downloads, fetched once; refused if its bytes are not the pinned ones."""
    path = downloads / f"{asset}_diff_1k.jpg"
    if not path.exists():
        url = f"{BASE}/{asset}/{asset}_diff_1k.jpg"  # https, pinned: no file: or other scheme reaches it
        request = urllib.request.Request(url, headers={"User-Agent": "cycling-site"})  # noqa: S310
        with urllib.request.urlopen(request, timeout=60) as answer:  # noqa: S310
            path.write_bytes(answer.read())
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha256:
        raise SystemExit(f"{path}: not the pinned file")
    return path


def detail(source: Path, out: Path, contrast: float) -> float:
    """Writes the source's brightness, eased from its mean by the contrast, with the mean DETAIL_MEAN; returns it."""
    lum = Image.open(source).convert("RGB").convert("L")
    mean = ImageStat.Stat(lum).mean[0] / 255
    table = [max(0, min(255, round((1 + (v / 255 / mean - 1) * contrast) * DETAIL_MEAN * 255))) for v in range(256)]
    picture = lum.point(table)
    picture.save(out, quality=88, optimize=True)
    return float(ImageStat.Stat(picture).mean[0] / 255)


def main() -> None:
    downloads, out = Path(sys.argv[1]), Path(sys.argv[2])
    downloads.mkdir(parents=True, exist_ok=True)
    for name, asset, sha256, contrast in PICTURES:
        mean = detail(fetched(downloads, asset, sha256), out / name, contrast)
        print(f"{name}: mean {mean:.3f}")


if __name__ == "__main__":
    main()
