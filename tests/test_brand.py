"""Brand assets in docs/brand stay self-contained and on-palette."""

import json
import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

BRAND = Path(__file__).resolve().parent.parent / "docs" / "brand"
SOCIAL_PNG = BRAND.parent.parent / "site" / "social-card.png"
SVG_NS = "{http://www.w3.org/2000/svg}"
EXPECTED = {
    "mark.svg",
    "mark-dark.svg",
    "wordmark.svg",
    "lockup.svg",
    "lockup-dark.svg",
    "favicon.svg",
    "social-card.svg",
}
SVGS = sorted(BRAND.glob("*.svg"))
HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")
PAINT_ATTRS = ("fill", "stroke", "stop-color", "color", "flood-color", "lighting-color")


def _palette() -> set[str]:
    data = json.loads((BRAND / "palette.json").read_text())
    return {entry["hex"].lower() for entry in data.values()}


def test_Should_ShipEveryBrandAsset_When_BrandDirExists():
    assert EXPECTED <= {p.name for p in SVGS}
    assert (BRAND / "palette.json").exists()
    assert (BRAND / "README.md").exists()


def test_Should_GiveEveryColourARole_When_PaletteIsRead():
    data = json.loads((BRAND / "palette.json").read_text())
    for name, entry in data.items():
        assert re.fullmatch(r"#[0-9a-f]{6}", entry["hex"]), name
        assert entry["role"].strip(), name


@pytest.mark.parametrize("path", SVGS, ids=lambda p: p.name)
def test_Should_BeValidSelfContainedSvg_When_Parsed(path: Path):
    root = ET.parse(path).getroot()
    assert root.tag == f"{SVG_NS}svg"
    view_box = root.get("viewBox")
    assert view_box, "missing viewBox"
    assert len(view_box.split()) == 4
    for el in root.iter():
        tag = el.tag.removeprefix(SVG_NS)
        assert tag not in {"image", "script", "foreignObject", "style"}, tag
        for attr, value in el.attrib.items():
            if attr.endswith("href"):
                assert value.startswith("#"), f"external href {value}"
            assert not attr.startswith("on"), f"event handler {attr}"
            assert "url(" not in value or value.startswith("url(#"), value


@pytest.mark.parametrize("path", SVGS, ids=lambda p: p.name)
def test_Should_UseOnlyPaletteColours_When_SvgIsPainted(path: Path):
    palette = _palette()
    root = ET.parse(path).getroot()
    for el in root.iter():
        for attr in PAINT_ATTRS:
            value = el.get(attr)
            if value is not None:
                assert value.lower() in palette | {"none"}, f"{attr}={value}"
    for colour in HEX.findall(path.read_text()):
        assert colour.lower() in palette, colour


def test_Should_HaveSquareViewBox_When_SvgIsFavicon():
    _, _, width, height = ET.parse(BRAND / "favicon.svg").getroot().get("viewBox").split()
    assert float(width) == float(height)


def test_Should_BeGithubSocialPreviewSize_When_SvgIsSocialCard():
    view_box = ET.parse(BRAND / "social-card.svg").getroot().get("viewBox")
    assert view_box.split() == ["0", "0", "1280", "640"]


def test_Should_ExportSocialCardAt1280x640_When_SiteUsesItAsOgImage():
    data = SOCIAL_PNG.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
    assert struct.unpack(">II", data[16:24]) == (1280, 640)
    assert len(data) < 300_000
