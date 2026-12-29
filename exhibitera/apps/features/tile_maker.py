"""Cut a very large image into tiles, so that pages only need to load the part that is on the screen.

This runs in its own process, since it needs a lot of memory and shouldn't slow down the server. See tiles.py for how
it's started. It doesn't import the rest of Apps, so that it starts quickly.

The tiles are laid out as a Deep Zoom image: level 0 is the whole image at 1 x 1 pixel, each level is twice the size
of the one before it, and the last level is the full size. Each tile is saved as tiles/<level>/<column>_<row>.<format>.
"""

# Standard modules
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
import sys
import threading
from typing import Callable

# Third-party modules
from PIL import Image, ImageCms, ImageOps

Image.MAX_IMAGE_PIXELS = None
OVERLAP = 1  # Pixels that tiles share with their neighbors, so that no seams show between them
TILE_SIZE = 510  # Not counting the overlap
PREVIEW_SIZE = 4096  # The most pixels on a side of the preview, which shows the whole image


def memory_needed(image: Image.Image) -> int:
    """Return roughly how many bytes of memory are needed to cut up an image that has been opened, but not loaded."""

    pixels = image.width * image.height
    # Turning an image or changing its mode makes a second copy
    copied = image.mode not in ("RGB", "L", "CMYK") or "exif" in image.info
    return int(pixels * 4 * (2.25 if copied else 1.25)) + 200_000_000


def make_tiles(source: str, output: str) -> dict:
    """Save the tiles and a preview of the source image in the output directory, and return a description of them."""

    with Image.open(source) as opened:
        is_photo = opened.format in ("JPEG", "MPO")
        image, finish = _prepare(opened)

    has_alpha = finish(image.crop((0, 0, 1, 1))).mode == "RGBA"
    extension = "webp" if has_alpha else "jpg"
    options = {"quality": 90}
    if not is_photo and not has_alpha:
        options["subsampling"] = 0  # Keep the edges of colored text and lines sharp

    info = {"width": image.width, "height": image.height, "tile_size": TILE_SIZE, "overlap": OVERLAP,
            "format": extension}
    level = (max(image.size) - 1).bit_length()  # The number of times to halve the image to get to 1 x 1

    with ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 1) // 2))) as executor:
        while True:
            directory = os.path.join(output, "tiles", str(level))
            os.makedirs(directory)

            def save_tile(position: tuple[int, int]) -> None:
                column, row = position
                box = (max(0, column * TILE_SIZE - OVERLAP),
                       max(0, row * TILE_SIZE - OVERLAP),
                       min(image.width, (column + 1) * TILE_SIZE + OVERLAP),
                       min(image.height, (row + 1) * TILE_SIZE + OVERLAP))
                finish(image.crop(box)).save(os.path.join(directory, f"{column}_{row}.{extension}"), **options)

            columns = -(-image.width // TILE_SIZE)
            rows = -(-image.height // TILE_SIZE)
            # Going through the results raises any errors
            list(executor.map(save_tile, [(column, row) for column in range(columns) for row in range(rows)]))

            if "preview" not in info and max(image.size) <= PREVIEW_SIZE:
                info["preview"] = f"preview.{extension}"
                info["preview_width"], info["preview_height"] = image.size
                finish(image.crop((0, 0, *image.size))).save(os.path.join(output, info["preview"]), **options)

            if level == 0:
                return info
            image = image.reduce(2)
            level -= 1


def _prepare(image: Image.Image) -> tuple[Image.Image, Callable[[Image.Image], Image.Image]]:
    """Load an image and return it upright, along with a function that gives a piece of it its final colors.

    Colors are converted piece by piece, since converting the whole image at once would need more memory.
    """

    image.load()
    ImageOps.exif_transpose(image, in_place=True)
    profile = image.info.get("icc_profile")

    if image.mode.startswith("I;16"):
        image = image.point(lambda value: value * (1 / 256)).convert("L")
    elif image.mode == "1":
        image = image.convert("L")
    elif image.has_transparency_data:
        image = image.convert("RGBA")
        if image.getchannel("A").getextrema()[0] == 255:
            image = image.convert("RGB")  # Nothing is actually transparent
    elif image.mode not in ("RGB", "L", "CMYK"):
        image = image.convert("RGB")

    has_alpha = image.mode == "RGBA"
    transform = _color_transform(profile, image.mode, "RGBA" if has_alpha else "RGB")
    if has_alpha:
        # Otherwise, shrinking the image mixes in the hidden colors of transparent pixels
        image = image.convert("RGBa")
    image.info = {}  # Don't copy the original's metadata into every tile

    def finish(piece: Image.Image) -> Image.Image:
        if has_alpha:
            piece = piece.convert("RGBA")
        if transform is not None:
            return ImageCms.applyTransform(piece, transform)
        return piece.convert("RGB") if piece.mode == "CMYK" else piece

    return image, finish


def _color_transform(profile: bytes | None, mode: str, output_mode: str) -> ImageCms.ImageCmsTransform | None:
    """Return a conversion from the image's color profile to sRGB, or None if it isn't needed or possible."""

    if not profile:
        return None
    try:
        return ImageCms.buildTransform(ImageCms.ImageCmsProfile(io.BytesIO(profile)), ImageCms.createProfile("sRGB"),
                                       mode, output_mode)
    except ImportError:
        return None  # Pillow can be built without support for color profiles
    except (ImageCms.PyCMSError, OSError, ValueError):
        return None  # Browsers ignore a bad profile, too


def _exit_with_parent() -> None:
    """Stop if Apps closes, which closes the pipe it gave us as standard input."""

    try:
        while os.read(0, 1):
            pass
    except OSError:
        return  # There's no pipe to watch
    os._exit(1)


def main(arguments: list[str]) -> int:
    """Make tiles for the image at the first path in the directory at the second."""

    source, output = arguments
    if hasattr(os, "nice"):
        os.nice(10)  # On Windows, tiles.py sets the priority
    threading.Thread(target=_exit_with_parent, daemon=True).start()

    try:
        info = make_tiles(source, output)
    except Exception as e:  # Whatever is wrong with the image, report it so that it isn't tried forever
        with open(os.path.join(output, "error.txt"), "w", encoding="UTF-8") as f:
            f.write(f"{type(e).__name__}: {e}")
        return 1

    with open(os.path.join(output, "info.json"), "w", encoding="UTF-8") as f:
        json.dump(info, f)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
