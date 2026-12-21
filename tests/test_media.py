import os
import struct
import tempfile
import unittest
from util.media import (
    PNG_SIGNATURE,
    cleanup_gif_temp,
    is_animated_image,
    is_apng,
    resolve_in_sandbox,
)


def _chunk(chunk_type: bytes, data: bytes = b"") -> bytes:
    return struct.pack(">I4s", len(data), chunk_type) + data + b"\x00\x00\x00\x00"


class TestMediaHelpers(unittest.TestCase):
    def test_resolve_in_sandbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "img")
            sub = os.path.join(root, "cat")
            os.makedirs(sub)
            inside = os.path.join(sub, "a.png")
            outside = os.path.join(tmp, "secret.txt")
            traversal = os.path.join(root, "..", "secret.txt")

            self.assertEqual(resolve_in_sandbox(inside, root=root), os.path.abspath(inside))
            self.assertEqual(resolve_in_sandbox(root, root=root), os.path.abspath(root))
            self.assertIsNone(resolve_in_sandbox(outside, root=root))
            self.assertIsNone(resolve_in_sandbox(traversal, root=root))
            self.assertIsNone(resolve_in_sandbox("", root=root))

    def test_is_apng_and_animated_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            static_png = os.path.join(tmp, "static.png")
            with open(static_png, "wb") as f:
                f.write(PNG_SIGNATURE + _chunk(b"IHDR", b"\x00" * 13) + _chunk(b"IDAT", b"x") + _chunk(b"IEND"))

            apng_png = os.path.join(tmp, "anim.png")
            with open(apng_png, "wb") as f:
                f.write(
                    PNG_SIGNATURE
                    + _chunk(b"IHDR", b"\x00" * 13)
                    + _chunk(b"acTL", b"\x00" * 8)
                    + _chunk(b"IDAT", b"x")
                    + _chunk(b"IEND")
                )

            self.assertFalse(is_apng(static_png))
            self.assertFalse(is_animated_image(static_png))
            self.assertTrue(is_apng(apng_png))
            self.assertTrue(is_animated_image(apng_png))
            self.assertTrue(is_animated_image(os.path.join(tmp, "test.gif")))
            self.assertFalse(is_animated_image(os.path.join(tmp, "test.jpg")))

    def test_cleanup_gif_temp(self):
        with tempfile.TemporaryDirectory() as tmp:
            g1 = os.path.join(tmp, "a.gif")
            keep = os.path.join(tmp, "note.txt")
            open(g1, "wb").close()
            open(keep, "wb").close()
            cleanup_gif_temp(tmp)
            self.assertFalse(os.path.exists(g1))
            self.assertTrue(os.path.exists(keep))


if __name__ == "__main__":
    unittest.main()
