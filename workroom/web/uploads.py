"""multipart/form-data 업로드 본문을 읽고 파일로 저장한다.

표준 라이브러리의 cgi 모듈이 Python 3.13에서 없어져 필요한 부분만 구현했다.
큰 파일을 메모리에 다 올리지 않도록 조각으로 읽고, 1MB를 넘으면 임시 파일에 쓴다.
"""
from dataclasses import dataclass, field
from email import message_from_string
from io import BytesIO
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile, SpooledTemporaryFile
from typing import BinaryIO

CHUNK_BYTES = 64 * 1024
MAX_MEMORY_BYTES = 1024 * 1024
MAX_HEADER_BYTES = 16 * 1024


@dataclass
class UploadedFile:
    filename: str
    file: BinaryIO


@dataclass
class MultipartForm:
    fields: dict[str, str] = field(default_factory=dict)
    files: dict[str, UploadedFile] = field(default_factory=dict)


class _Body:
    def __init__(self, stream: BinaryIO, length: int):
        self.stream = stream
        self.remaining = length
        self.buffer = b"\r\n"  # 첫 구분선도 다른 구분선과 같은 모양으로 찾기 위해 붙인다.

    def fill(self) -> None:
        chunk = self.stream.read(min(CHUNK_BYTES, self.remaining))
        if not chunk:
            raise ValueError("업로드 본문이 중간에 끝났습니다.")
        self.remaining -= len(chunk)
        self.buffer += chunk

    def copy_until(self, marker: bytes, out: BinaryIO) -> None:
        while (index := self.buffer.find(marker)) < 0:
            # 구분선이 두 조각에 걸칠 수 있어 끝부분은 남겨 둔다.
            ready = max(0, len(self.buffer) - len(marker) + 1)
            out.write(self.buffer[:ready])
            self.buffer = self.buffer[ready:]
            self.fill()
        out.write(self.buffer[:index])
        self.buffer = self.buffer[index + len(marker):]

    def take(self, size: int) -> bytes:
        while len(self.buffer) < size:
            self.fill()
        taken, self.buffer = self.buffer[:size], self.buffer[size:]
        return taken

    def headers(self) -> str:
        while (index := self.buffer.find(b"\r\n\r\n")) < 0:
            if len(self.buffer) > MAX_HEADER_BYTES:
                raise ValueError("업로드 항목의 머리글이 너무 깁니다.")
            self.fill()
        return self.take(index + 4).decode("utf-8", "replace")


def read_multipart(stream: BinaryIO, content_type: str, length: int) -> MultipartForm:
    """본문을 읽어 돌려준다. 형식이 잘못됐으면 ValueError 를 낸다."""
    boundary = message_from_string(f"Content-Type: {content_type}\r\n\r\n").get_boundary()
    if not boundary:
        raise ValueError("업로드 구분값이 없습니다.")
    marker = b"\r\n--" + boundary.encode("utf-8")
    body = _Body(stream, length)
    form = MultipartForm()
    body.copy_until(marker, BytesIO())
    while body.take(2) == b"\r\n":
        headers = message_from_string(body.headers())
        name = headers.get_param("name", header="content-disposition")
        filename = headers.get_param("filename", header="content-disposition")
        content = SpooledTemporaryFile(MAX_MEMORY_BYTES)
        body.copy_until(marker, content)
        content.seek(0)
        if not isinstance(name, str):
            continue
        if isinstance(filename, str):
            form.files.setdefault(name, UploadedFile(filename, content))
        else:
            form.fields.setdefault(name, content.read(MAX_MEMORY_BYTES).decode("utf-8", "replace"))
            content.close()
    return form


def save_upload(upload: UploadedFile, destination: Path) -> None:
    """같은 폴더의 임시 파일에 다 쓴 뒤 옮긴다. 쓰다가 실패하면 반쪽 파일을 남기지 않는다."""
    with NamedTemporaryFile(prefix="portal-upload-", dir=destination.parent, delete=False) as tmp:
        tmp_path = Path(tmp.name)
        try:
            shutil.copyfileobj(upload.file, tmp)
        except OSError:
            tmp_path.unlink(missing_ok=True)
            raise
    tmp_path.replace(destination)
