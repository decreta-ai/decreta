"""Decreta's design, shared by decreta.ai, Decreta Cloud and `decreta graph`: one stylesheet
(decreta.css), one light and dark switch (decreta-theme.js), the two fonts, Host Grotesk
and Martian Mono (SIL Open Font License, licences beside them), and the map itself.

    python -m decreta.design FOLDER [--font-url URL]

writes decreta.css (its fonts loaded from URL, by default "fonts/"), decreta-theme.js and
fonts/ into FOLDER, so a product's build copies them in rather than keeping its own copy.

    python -m decreta.design FOLDER --map-source

writes the map's source (app/: the side column, the map, the decision panel and their
styles) into FOLDER. Decreta Cloud builds its map from it; `decreta graph` uses the same
source built once, in map-build/ (rebuild it with `npm run build` in webui/).
"""

import argparse
import base64
import shutil
from importlib import resources
from pathlib import Path

HERE = resources.files("decreta.design")
FONTS = (
    ("Host Grotesk", "host-grotesk", "300 800"),
    ("Martian Mono", "martian-mono", "100 800"),
)
LATIN = (
    "U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, "
    "U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD"
)
LATIN_EXT = (
    "U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, "
    "U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C4, U+2113, "
    "U+2C60-2C7F, U+A720-A7FF"
)


def font_file(name: str) -> bytes:
    return HERE.joinpath("fonts").joinpath(name).read_bytes()


def font_faces(font_url: str | None) -> str:
    """The @font-face rules: fonts loaded from `font_url`, or written into the page itself
    when it is None, for a file opened from disk with no server."""
    faces = []
    for family, stem, weights in FONTS:
        for subset, ranges in (("latin", LATIN), ("latin-ext", LATIN_EXT)):
            name = f"{stem}-{subset}.woff2"
            if font_url is None:
                source = "data:font/woff2;base64," + base64.b64encode(font_file(name)).decode()
            else:
                source = font_url + name
            faces.append(
                f'@font-face {{ font-family: "{family}"; font-style: normal; '
                f"font-weight: {weights}; font-display: swap; "
                f'src: url("{source}") format("woff2"); unicode-range: {ranges}; }}'
            )
    return "\n".join(faces)


def stylesheet(font_url: str | None = "fonts/") -> str:
    return font_faces(font_url) + "\n\n" + HERE.joinpath("decreta.css").read_text("utf-8")


def theme_script() -> str:
    return HERE.joinpath("decreta-theme.js").read_text("utf-8")


def write_to(folder: Path, font_url: str = "fonts/") -> None:
    (folder / "fonts").mkdir(parents=True, exist_ok=True)
    (folder / "decreta.css").write_text(stylesheet(font_url), encoding="utf-8")
    (folder / "decreta-theme.js").write_text(theme_script(), encoding="utf-8")
    for font in HERE.joinpath("fonts").iterdir():
        if font.name.endswith((".woff2", ".txt")):
            with resources.as_file(font) as path:
                shutil.copyfile(path, folder / "fonts" / font.name)


def write_map_source_to(folder: Path) -> None:
    """The map's own source (React and TypeScript), for an app that builds the same map:
    Decreta Cloud copies it in before it builds, so there is one map to change. Whatever
    was there is replaced, so a file removed here is removed there too."""
    if folder.exists():
        shutil.rmtree(folder)
    # Installed as plain files, so the folder has a real path on disk.
    source = Path(str(HERE.joinpath("app")))
    shutil.copytree(source, folder, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))


def main() -> None:
    options = argparse.ArgumentParser(prog="python -m decreta.design", description=__doc__)
    options.add_argument("folder", type=Path)
    options.add_argument("--font-url", default="fonts/")
    options.add_argument("--map-source", action="store_true", help="write the map's source instead")
    chosen = options.parse_args()
    if chosen.map_source:
        write_map_source_to(chosen.folder)
        print(f"Wrote the map's source into {chosen.folder}")
        return
    write_to(chosen.folder, chosen.font_url)
    print(f"Wrote Decreta's design into {chosen.folder}")
