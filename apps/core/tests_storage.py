import io
import re
from unittest.mock import MagicMock

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from PIL import Image


class StorageHelperTests(SimpleTestCase):
    def _make_jpeg_bytes(self, width: int, height: int, *, with_exif: bool = False) -> bytes:
        img = Image.new('RGB', (width, height), color=(24, 96, 200))
        buf = io.BytesIO()
        save_kwargs = {'format': 'JPEG', 'quality': 90}
        if with_exif:
            exif = Image.Exif()
            exif[0x010F] = 'TestCameraMaker'  # Make
            exif[0x0110] = 'TestModelGPS'     # Model
            save_kwargs['exif'] = exif.tobytes()
        img.save(buf, **save_kwargs)
        return buf.getvalue()

    def test_process_uploaded_image_1_to_1_compresses_webp_and_strips_exif(self):
        from apps.core.storage import process_uploaded_image

        raw = self._make_jpeg_bytes(900, 600, with_exif=True)
        uploaded = SimpleUploadedFile('avatar.jpg', raw, content_type='image/jpeg')

        processed = process_uploaded_image(uploaded, target_ratio=(1, 1), max_dim=512)
        self.assertTrue(processed.name.endswith('.webp'))

        out_img = Image.open(io.BytesIO(processed.read()))
        self.assertEqual(out_img.format, 'WEBP')
        self.assertEqual(out_img.size, (512, 512))
        self.assertEqual(len(out_img.getexif()), 0)

    def test_process_uploaded_image_4_to_3_enforces_ratio(self):
        from apps.core.storage import process_uploaded_image

        raw = self._make_jpeg_bytes(1600, 900)
        uploaded = SimpleUploadedFile('doc.jpg', raw, content_type='image/jpeg')

        processed = process_uploaded_image(uploaded, target_ratio=(4, 3), max_dim=1200)
        out_img = Image.open(io.BytesIO(processed.read()))
        self.assertEqual(out_img.format, 'WEBP')
        self.assertEqual(out_img.size, (1200, 900))

    def test_process_uploaded_image_rejects_corrupt_or_non_image(self):
        from apps.core.storage import process_uploaded_image

        fake = SimpleUploadedFile('evil.webp', b'not-an-image-payload', content_type='image/webp')
        with self.assertRaises(ValidationError):
            process_uploaded_image(fake, target_ratio=(1, 1), max_dim=512)

    def test_process_uploaded_image_rejects_oversized_input(self):
        from apps.core.storage import process_uploaded_image

        raw = self._make_jpeg_bytes(400, 400)
        uploaded = SimpleUploadedFile('big.jpg', raw, content_type='image/jpeg')
        with self.assertRaises(ValidationError):
            process_uploaded_image(uploaded, target_ratio=(1, 1), max_dim=512, max_input_bytes=100)

    def test_upload_to_generates_uuid_webp_key(self):
        from apps.core.storage import avatar_upload_to, portfolio_image_upload_to

        avatar_key = avatar_upload_to(None, 'photo.png')
        portfolio_key = portfolio_image_upload_to(None, 'shot.jpg')
        uuid_re = r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\.webp$'
        self.assertRegex(avatar_key, rf'^avatars/{uuid_re}')
        self.assertRegex(portfolio_key, rf'^portfolio/{uuid_re}')

    def test_delete_storage_file_safely_ignores_missing(self):
        from apps.core.storage import delete_storage_file_safely

        delete_storage_file_safely(None)
        broken = MagicMock()
        broken.name = 'avatars/missing.webp'
        broken.delete.side_effect = OSError('storage unreachable')
        delete_storage_file_safely(broken)
