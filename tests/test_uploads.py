"""업로드 본문 해석 점검. 조각 경계, 한글 파일명, 잘린 본문처럼 틀리기 쉬운 곳만 본다."""
import io
import unittest

from workroom.web.uploads import CHUNK_BYTES, read_multipart

TYPE = "multipart/form-data; boundary=XyZ"


def body(*parts: tuple[str, bytes]) -> bytes:
    joined = b"".join(b"--XyZ\r\nContent-Disposition: form-data; " + head.encode() + b"\r\n\r\n" + data + b"\r\n" for head, data in parts)
    return joined + b"--XyZ--\r\n"


def read(raw: bytes):
    return read_multipart(io.BytesIO(raw), TYPE, len(raw))


class UploadTest(unittest.TestCase):
    def test_fields_and_korean_filename(self) -> None:
        form = read(body(('name="root"', b"personal"), ('name="path"', "조사".encode()), ('name="file"; filename="보고서 1.txt"', b"\r\n--Xy\r\n")))
        self.assertEqual(form.fields, {"root": "personal", "path": "조사"})
        self.assertEqual(form.files["file"].filename, "보고서 1.txt")
        self.assertEqual(form.files["file"].file.read(), b"\r\n--Xy\r\n")

    def test_boundary_split_across_chunks(self) -> None:
        for extra in range(-120, 10):
            data = b"a" * (CHUNK_BYTES + extra)
            form = read(body(('name="file"; filename="a.bin"', data), ('name="root"', b"x")))
            self.assertEqual(form.files["file"].file.read(), data)
            self.assertEqual(form.fields["root"], "x")

    def test_broken_body_is_rejected(self) -> None:
        raw = body(('name="file"; filename="a.txt"', b"hello"))
        with self.assertRaises(ValueError):
            read(raw[:-20])
        with self.assertRaises(ValueError):
            read_multipart(io.BytesIO(raw), "multipart/form-data", len(raw))


if __name__ == "__main__":
    unittest.main()
