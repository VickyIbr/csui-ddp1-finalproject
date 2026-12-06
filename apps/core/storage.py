"""UUID object-key helpers and Pillow image sanitization/compression for RustFS."""

import io
import uuid

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP'}


def avatar_upload_to(instance, filename: str) -> str:
    """Return a UUIDv4 WebP object key under avatars/."""
    return f'avatars/{uuid.uuid4()}.webp'


def portfolio_image_upload_to(instance, filename: str) -> str:
    """Return a UUIDv4 WebP object key under portfolio/."""
    return f'portfolio/{uuid.uuid4()}.webp'


def _to_rgb(img: Image.Image) -> Image.Image:
    if img.mode in {'RGBA', 'LA'} or (img.mode == 'P' and 'transparency' in img.info):
        rgba = img.convert('RGBA')
        bg = Image.new('RGB', rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[3])
        return bg
    if img.mode != 'RGB':
        return img.convert('RGB')
    return img


def process_uploaded_image(
    uploaded_file,
    *,
    target_ratio: tuple[int, int],
    max_dim: int,
    max_input_bytes: int = 8 * 1024 * 1024,
) -> ContentFile:
    """Validate, center-crop to target_ratio, strip EXIF, resize, and encode WebP."""
    if uploaded_file is None:
        raise ValidationError('Berkas gambar wajib dipilih.')
    if getattr(uploaded_file, 'size', 0) > max_input_bytes:
        raise ValidationError(f'Ukuran gambar melebihi batas maksimum {max_input_bytes // (1024 * 1024)} MB.')

    if hasattr(uploaded_file, 'seek'):
        uploaded_file.seek(0)
    raw_bytes = uploaded_file.read()
    if len(raw_bytes) > max_input_bytes:
        raise ValidationError(f'Ukuran gambar melebihi batas maksimum {max_input_bytes // (1024 * 1024)} MB.')

    try:
        with Image.open(io.BytesIO(raw_bytes)) as probe:
            probe.verify()
            if probe.format not in ALLOWED_IMAGE_FORMATS:
                raise ValidationError('Format gambar harus JPG, PNG, atau WebP.')

        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            img = _to_rgb(img)
            rw, rh = target_ratio
            width, height = img.size
            if width <= 0 or height <= 0:
                raise ValidationError('Dimensi gambar tidak valid.')

            target_w = int(round(max_dim))
            target_h = int(round(max_dim * rh / rw))
            # Avoid upscaling tiny images beyond source while keeping exact ratio.
            if width < target_w or height < target_h:
                max_ratio_w = min(width, int(height * rw / rh))
                out_w = max(1, max_ratio_w)
                out_h = max(1, int(round(out_w * rh / rw)))
            else:
                out_w, out_h = target_w, target_h

            fitted = ImageOps.fit(img, (out_w, out_h), method=Image.Resampling.LANCZOS)
            out_buf = io.BytesIO()
            fitted.save(out_buf, format='WEBP', quality=82, method=6)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError) as exc:
        raise ValidationError('Berkas bukan gambar yang valid atau rusak.') from exc

    return ContentFile(out_buf.getvalue(), name=f'{uuid.uuid4()}.webp')


def delete_storage_file_safely(field_file) -> None:
    """Delete an obsolete FileField/ImageField object without failing on missing storage."""
    if not field_file or not getattr(field_file, 'name', ''):
        return
    try:
        field_file.delete(save=False)
    except Exception:
        pass
