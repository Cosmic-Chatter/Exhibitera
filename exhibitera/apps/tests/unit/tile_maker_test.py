"""Verify that very large images are cut into tiles that show the same picture as the original."""

# Standard modules
import math
import os

# Third-party modules
from PIL import Image, ImageCms, ImageDraw
import pytest

# Exhibitera modules
import exhibitera.apps.features.tile_maker as tile_maker


def picture(size=(1300, 700), mode="RGB") -> Image.Image:
    """Return an image with a different color in each quarter."""

    image = Image.new("RGB", size, (200, 30, 30))
    draw = ImageDraw.Draw(image)
    middle = (size[0] // 2, size[1] // 2)
    draw.rectangle((middle[0], 0, size[0], middle[1]), fill=(30, 180, 30))
    draw.rectangle((0, middle[1], middle[0], size[1]), fill=(30, 30, 200))
    draw.rectangle((*middle, *size), fill=(230, 220, 40))
    return image.convert(mode)


def make(tmp_path, image, name="source.png", **options):
    source = tmp_path / name
    image.save(source, **options)
    output = tmp_path / "output"
    output.mkdir()
    return tile_maker.make_tiles(str(source), str(output)), output


def assemble(info, output, level) -> Image.Image:
    """Put the tiles of one level back together, the way a page does."""

    scale = 2 ** (max(int(x) for x in os.listdir(output / "tiles")) - level)
    size = (math.ceil(info["width"] / scale), math.ceil(info["height"] / scale))
    result = Image.new("RGBA", size)
    for name in os.listdir(output / "tiles" / str(level)):
        column, row = map(int, name.split(".")[0].split("_"))
        with Image.open(output / "tiles" / str(level) / name) as tile:
            left = column * info["tile_size"] - (info["overlap"] if column else 0)
            top = row * info["tile_size"] - (info["overlap"] if row else 0)
            assert left + tile.width <= size[0] and top + tile.height <= size[1]
            result.paste(tile.convert("RGBA"), (left, top))
    return result


def assert_close(color, expected, tolerance=12):
    assert all(abs(a - b) <= tolerance for a, b in zip(color, expected, strict=True)), f"{color} isn't {expected}"


def assert_same_picture(image, expected, tolerance=12):
    """Compare the middle of each quarter."""

    for x in (0.25, 0.75):
        for y in (0.25, 0.75):
            assert_close(image.convert("RGB").getpixel((int(image.width * x), int(image.height * y))),
                         expected.getpixel((int(expected.width * x), int(expected.height * y))), tolerance)


def test_every_level_shows_the_whole_picture(tmp_path):
    info, output = make(tmp_path, picture())

    assert (info["width"], info["height"], info["format"]) == (1300, 700, "jpg")
    # From 1 x 1 to 2048, the first power of 2 that the image fits in
    assert sorted(int(x) for x in os.listdir(output / "tiles")) == list(range(12))
    assert sorted(os.listdir(output / "tiles" / "11")) == ["0_0.jpg", "0_1.jpg", "1_0.jpg", "1_1.jpg", "2_0.jpg", "2_1.jpg"]
    assert os.listdir(output / "tiles" / "0") == ["0_0.jpg"]
    for level in range(4, 12):
        image = assemble(info, output, level)
        assert image.getchannel("A").getextrema() == (255, 255), "The tiles leave gaps"
        assert_same_picture(image, picture())


def test_preview_is_the_largest_level_that_fits(tmp_path, monkeypatch):
    monkeypatch.setattr(tile_maker, "PREVIEW_SIZE", 700)

    info, output = make(tmp_path, picture())

    assert (info["preview"], info["preview_width"], info["preview_height"]) == ("preview.jpg", 650, 350)
    with Image.open(output / "preview.jpg") as preview:
        assert preview.size == (650, 350)
        assert_same_picture(preview, picture())


def test_photos_are_turned_upright(tmp_path):
    # Browsers follow the orientation that cameras save, but tiles don't have one
    exif = Image.Exif()
    exif[0x0112] = 6  # Turn 90 degrees clockwise

    info, output = make(tmp_path, picture(), "photo.jpg", exif=exif)

    assert (info["width"], info["height"]) == (700, 1300)
    assert_same_picture(assemble(info, output, 11), picture().transpose(Image.Transpose.ROTATE_270))


def test_transparent_images_stay_transparent(tmp_path):
    image = picture(mode="RGBA")
    # Transparent pixels have a hidden color, which mustn't bleed into the rest as the image shrinks
    image.paste((255, 255, 255, 0), (0, 0, 1300, 351))

    info, output = make(tmp_path, image)

    assert info["format"] == "webp"
    for level in (7, 11):
        result = assemble(info, output, level)
        assert result.getpixel((result.width // 4, result.height // 4))[3] == 0
        assert_close(result.getpixel((result.width // 4, result.height * 3 // 4)), (30, 30, 200, 255))


def test_opaque_images_with_an_alpha_channel_use_jpegs(tmp_path):
    info, output = make(tmp_path, picture(mode="RGBA"))

    assert info["format"] == "jpg"
    assert_same_picture(assemble(info, output, 11), picture())


@pytest.mark.parametrize("mode", ["L", "1", "P", "LA"])
def test_other_color_modes(tmp_path, mode):
    image = picture().quantize(8) if mode == "P" else picture(mode=mode)

    info, output = make(tmp_path, image)

    assert info["format"] == "jpg"
    if mode != "1":  # Black and white dots don't have an even color to compare
        assert_same_picture(assemble(info, output, 11), image.convert("RGB"))


def test_16_bit_images(tmp_path):
    image = Image.new("I;16", (1300, 700), 32768)

    info, output = make(tmp_path, image)

    assert_close(assemble(info, output, 11).getpixel((600, 300)), (128, 128, 128, 255), 2)


def test_print_colors(tmp_path):
    info, output = make(tmp_path, picture(mode="CMYK"), "print.jpg", quality=95)

    assert_same_picture(assemble(info, output, 11), picture(), 20)


def test_color_profiles():
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("LAB"))
    assert tile_maker._color_transform(None, "RGB", "RGB") is None
    # A profile for a different kind of color, or a damaged one, is ignored
    assert tile_maker._color_transform(profile.tobytes(), "RGB", "RGB") is None
    assert tile_maker._color_transform(b"not a profile", "RGB", "RGB") is None
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    for mode, output_mode in (("RGB", "RGB"), ("RGBA", "RGBA")):
        assert tile_maker._color_transform(srgb, mode, output_mode) is not None

    piece = Image.new("RGBA", (4, 4), (200, 30, 30, 90))
    converted = ImageCms.applyTransform(piece, tile_maker._color_transform(srgb, "RGBA", "RGBA"))
    assert_close(converted.getpixel((0, 0)), (200, 30, 30, 90), 2)


def test_an_image_with_a_profile(tmp_path):
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()

    info, output = make(tmp_path, picture(), icc_profile=srgb)

    assert_same_picture(assemble(info, output, 11), picture())


def test_errors_are_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(tile_maker, "_exit_with_parent", lambda: None)
    monkeypatch.setattr(os, "nice", lambda _: None, raising=False)
    picture().save(tmp_path / "damaged.jpg")
    contents = (tmp_path / "damaged.jpg").read_bytes()
    (tmp_path / "damaged.jpg").write_bytes(contents[:len(contents) // 3])

    assert tile_maker.main([str(tmp_path / "damaged.jpg"), str(tmp_path)]) == 1
    assert "truncated" in (tmp_path / "error.txt").read_text()
