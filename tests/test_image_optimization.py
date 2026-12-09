from io import BytesIO

import pytest
from PIL import Image
from starlette.datastructures import UploadFile

from app.api.files import InvalidFileError, check_file
from app.storage.catalog_images import (
    MAX_IMAGE_FRAMES,
    MAX_IMAGE_PIXELS,
    InvalidCatalogImageError,
    encode_catalog_variants,
)


def test_optimization_resizes_rotated_jpeg_and_removes_metadata():
    source = BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    exif[315] = "Photographer"
    Image.new("RGB", (3200, 1600), "red").save(
        source, format="JPEG", exif=exif, icc_profile=b"test profile"
    )
    variants = encode_catalog_variants(source)

    assert [variant.limit for variant in variants] == [240, 800, 1600]
    assert [(variant.width, variant.height) for variant in variants] == [
        (120, 240),
        (400, 800),
        (800, 1600),
    ]
    for variant in variants:
        with variant.stream as stream:
            output = stream.read()
            assert len(output) == variant.size
            with Image.open(BytesIO(output)) as image:
                assert image.format == "WEBP"
                assert image.size == (variant.width, variant.height)
                assert not image.getexif()
                assert "icc_profile" not in image.info
                assert "xmp" not in image.info


@pytest.mark.parametrize("image_format", ["PNG", "WEBP"])
def test_optimization_preserves_small_image_and_transparency(image_format):
    source = BytesIO()
    Image.new("RGBA", (12, 8), (255, 0, 0, 0)).save(source, format=image_format)
    for variant in encode_catalog_variants(source):
        with variant.stream as stream, Image.open(stream) as image:
            assert image.format == "WEBP"
            assert image.size == (12, 8)
            assert image.convert("RGBA").getpixel((0, 0))[3] == 0


def test_optimization_preserves_animation():
    source = BytesIO()
    first = Image.new("RGB", (10, 20), "red")
    second = Image.new("RGB", (10, 20), "blue")
    first.save(
        source, format="WEBP", save_all=True, append_images=[second], duration=[100, 200], loop=2
    )
    for variant in encode_catalog_variants(source):
        with variant.stream as stream, Image.open(stream) as image:
            assert image.n_frames == 2
            assert image.info["loop"] == 2
            image.load()
            assert image.info["duration"] == 100
            image.seek(1)
            image.load()
            assert image.info["duration"] == 200
            assert image.convert("RGB").getpixel((0, 0))[2] > 200


@pytest.mark.parametrize("image_format", ["JPEG", "PNG", "WEBP"])
def test_note_optimization_preserves_format_and_removes_metadata(image_format):
    source = BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    exif[315] = "Photographer"
    Image.new("RGB", (120, 60), "red").save(
        source, format=image_format, exif=exif, icc_profile=b"test profile"
    )

    (variant,) = encode_catalog_variants(source, (80,), preserve_format=True)

    with variant.stream as stream, Image.open(stream) as image:
        assert image.format == image_format
        assert image.size == (40, 80)
        assert not image.getexif()
        assert "icc_profile" not in image.info


async def test_request_attachment_is_not_optimized():
    source = BytesIO()
    Image.new("RGB", (10, 20), "red").save(source, format="PNG")
    contents = source.getvalue()
    upload = UploadFile(filename="drawing.png", file=BytesIO(contents))

    checked = await check_file(upload, images_only=False)

    assert checked.mime_type == "image/png"
    assert checked.stream.read() == contents
    checked.stream.close()
    await upload.close()


def test_optimization_preserves_palette_transparency():
    source = BytesIO()
    image = Image.new("P", (10, 10), 0)
    image.putpalette([255, 0, 0] + [0, 0, 0] * 255)
    image.save(source, format="PNG", transparency=0)
    for variant in encode_catalog_variants(source):
        with variant.stream as stream, Image.open(stream) as result:
            assert result.convert("RGBA").getpixel((0, 0))[3] == 0


async def test_rejects_oversized_pixel_image_and_excessive_frames(monkeypatch):
    source = BytesIO()
    Image.new("RGB", (100, 100), "red").save(source, format="PNG")
    contents = source.getvalue()

    import app.api.files as files_module
    import app.storage.catalog_images as catalog_images_module

    monkeypatch.setattr(files_module, "MAX_IMAGE_PIXELS", 5000)
    monkeypatch.setattr(catalog_images_module, "MAX_IMAGE_PIXELS", 5000)

    upload = UploadFile(filename="huge.png", file=BytesIO(contents))
    try:
        with pytest.raises(InvalidFileError):
            await check_file(upload, images_only=True)
    finally:
        await upload.close()

    with pytest.raises(InvalidCatalogImageError):
        encode_catalog_variants(BytesIO(contents))

    assert MAX_IMAGE_PIXELS == 40_000_000
    animated = BytesIO()
    frames = [Image.new("RGB", (10, 10), color) for color in ("red", "blue", "green")]
    frames[0].save(animated, format="WEBP", save_all=True, append_images=frames[1:])
    monkeypatch.setattr(catalog_images_module, "MAX_IMAGE_PIXELS", 40_000_000)
    monkeypatch.setattr(catalog_images_module, "MAX_IMAGE_FRAMES", 2)
    assert MAX_IMAGE_FRAMES == 100
    with pytest.raises(InvalidCatalogImageError):
        encode_catalog_variants(animated)
