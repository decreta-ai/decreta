"""Decreta's design, shared by decreta.ai, Decreta Cloud and `decreta view`: one stylesheet
(decreta.css), one light and dark switch (decreta-theme.js) and the two fonts, Host Grotesk
and Martian Mono (SIL Open Font License, licences beside them).

    python -m decreta.design FOLDER [--font-url URL]

writes decreta.css (its fonts loaded from URL, by default "fonts/"), decreta-theme.js and
fonts/ into FOLDER, so a product's build copies them in rather than keeping its own copy.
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


def main() -> None:
    options = argparse.ArgumentParser(prog="python -m decreta.design", description=__doc__)
    options.add_argument("folder", type=Path)
    options.add_argument("--font-url", default="fonts/")
    chosen = options.parse_args()
    write_to(chosen.folder, chosen.font_url)
    print(f"Wrote Decreta's design into {chosen.folder}")
