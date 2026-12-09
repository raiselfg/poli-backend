import warnings
from contextlib import ExitStack
from dataclasses import dataclass
from tempfile import SpooledTemporaryFile
from typing import BinaryIO

from PIL import Image, ImageOps, ImageSequence, UnidentifiedImageError

MAX_IMAGE_PIXELS = 40_000_000
MAX_IMAGE_FRAMES = 100
CATALOG_IMAGE_SIZES = (240, 800, 1600)
CATALOG_IMAGE_MIME = "image/webp"
CATALOG_IMAGE_CACHE_CONTROL = "public, max-age=31536000, immutable"


class InvalidCatalogImageError(Exception):
    pass


@dataclass
class CatalogImageVariant:
    limit: int
    stream: BinaryIO
    size: int
    width: int
    height: int


def encode_catalog_variants(
    stream: BinaryIO,
    sizes: tuple[int, ...] = CATALOG_IMAGE_SIZES,
    *,
    preserve_format: bool = False,
) -> list[CatalogImageVariant]:
    variants = []
    with ExitStack() as outputs:
        try:
            stream.seek(0)
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(stream) as source, ExitStack() as frames_to_close:
                    if (
                        source.width <= 0
                        or source.height <= 0
                        or source.width * source.height > MAX_IMAGE_PIXELS
                        or getattr(source, "n_frames", 1) > MAX_IMAGE_FRAMES
                    ):
                        raise InvalidCatalogImageError
                    output_format = source.format if preserve_format else "WEBP"
                    descending = sorted(sizes, reverse=True)
                    frames = {limit: [] for limit in sizes}
                    loop = source.info.get("loop", 0)
                    durations = []
                    for frame in ImageSequence.Iterator(source):
                        with ImageOps.exif_transpose(frame) as oriented:
                            mode = (
                                "RGBA"
                                if ("A" in oriented.getbands() or "transparency" in oriented.info)
                                else "RGB"
                            )
                            with oriented.convert(mode) as image:
                                current = image
                                for limit in descending:
                                    resized = frames_to_close.enter_context(current.copy())
                                    resized.thumbnail((limit, limit), Image.Resampling.LANCZOS)
                                    resized.info.clear()
                                    frames[limit].append(resized)
                                    current = resized
                        durations.append(frame.info.get("duration", 0))

                    for limit, resized_frames in frames.items():
                        output = outputs.enter_context(SpooledTemporaryFile(max_size=1024 * 1024))
                        first, *rest = resized_frames
                        options = {"optimize": True} if output_format == "PNG" else {"quality": 80}
                        if rest:
                            options.update(
                                save_all=True, append_images=rest, duration=durations, loop=loop
                            )
                        first.save(output, format=output_format, **options)
                        size = output.tell()
                        output.seek(0)
                        variants.append(CatalogImageVariant(limit, output, size, *first.size))
        except (
            OSError,
            ValueError,
            UnidentifiedImageError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
        ):
            raise InvalidCatalogImageError from None
        outputs.pop_all()
    return variants
