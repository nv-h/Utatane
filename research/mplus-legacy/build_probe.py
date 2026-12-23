# /// script
# requires-python = ">=3.13,<3.14"
# dependencies = ["fonttools==4.68.0", "glyphsLib==6.12.5", "ufo2ft==3.6.8", "ufoLib2==0.18.1"]
# ///

"""Build a test OTF from the archived Regular master to verify its cmap."""

import argparse
from pathlib import Path

import glyphsLib
import ufoLib2
from ufo2ft import compileOTF


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    source = glyphsLib.GSFont(args.source)
    # The original repeats ellipsis.vert/U+FE19. Keep the first as a deliberate
    # tie-break for this coverage probe, without modifying or redistributing the source.
    duplicates = [
        i for i, glyph in enumerate(source.glyphs) if glyph.name == "ellipsis.vert"
    ]
    if len(duplicates) != 2 or any(
        source.glyphs[i].unicodes != ["FE19"] for i in duplicates
    ):
        raise ValueError(
            "Expected two ellipsis.vert definitions for U+FE19 in the archived source"
        )
    source.glyphs = [
        glyph for i, glyph in enumerate(source.glyphs) if i != duplicates[1]
    ]

    # Layout is outside the test. Do not regenerate features or add Unicode values
    # inferred from production names to the source's explicit mappings.
    explicit = {
        glyph.name: [int(cp, 16) for cp in glyph.unicodes]
        for glyph in source.glyphs
        if glyph.export
    }
    ufos = glyphsLib.to_ufos(source, ufo_module=ufoLib2, propagate_anchors=False)
    (regular,) = (ufo for ufo in ufos if ufo.info.styleName.lower() == "regular")
    regular.features.text = ""
    for glyph in regular:
        glyph.unicodes = explicit.get(glyph.name, [])
    font = compileOTF(
        regular, featureWriters=[], useProductionNames=False, optimizeCFF=False
    )
    expected = {cp for values in explicit.values() for cp in values}
    if set(font.getBestCmap()) != expected:
        raise ValueError(
            "Generated cmap differs from Unicode values explicitly declared in the source"
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    font.save(args.output, reorderTables=True)
    print(f"{len(expected)} explicit Unicode values: {args.output}")


if __name__ == "__main__":
    main()
