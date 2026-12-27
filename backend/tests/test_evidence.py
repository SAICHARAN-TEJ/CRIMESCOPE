"""Files are untrusted. Their content decides what they are, and nothing is faked."""

from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path

import pytest
from PIL import Image

import app.engine.extract as ex
from app.engine import llm, tasks
from app.engine.extract import UnsupportedEvidence, extract, sniff
from app.engine.text import source_of
from app.storage.minio_client import MinIOClient, StorageError


def make_pdf(pages: list[str]) -> bytes:
    """A minimal real PDF with one line of text per page."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for text in pages:
        stream = f"BT /F1 12 Tf 72 700 Td ({text}) Tj ET".encode()
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents %d 0 R "
            b"/Resources << /Font << /F1 3 0 R >> >> >>" % len(objects))
        kids.append(b"%d 0 R" % len(objects))
    objects[1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(kids), len(kids))
    out, offsets = b"%PDF-1.4\n", []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i, obj)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, xref)


def make_docx() -> bytes:
    from docx import Document
    doc = Document()
    doc.add_paragraph("Statement of Ann Lee")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "22:15", "Pier 4"
    doc.add_paragraph("End")
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def make_photo() -> bytes:
    exif = Image.Exif()
    exif[0x010F] = "Canon"
    exif.get_ifd(0x8769)[0x9003] = "2026:03:09 22:15:00"
    exif.get_ifd(0x8825)[1] = "N"
    buffer = io.BytesIO()
    Image.new("RGB", (3000, 2000), "red").save(buffer, "JPEG", exif=exif)
    return buffer.getvalue()


@pytest.fixture
def read(tmp_path):
    steps = []

    def _read(data: bytes, name: str):
        path = tmp_path / "evidence"
        path.write_bytes(data)
        return extract(path, name, lambda *a: steps.append(a))
    _read.steps = steps
    return _read


@pytest.mark.parametrize("data,kind", [
    (b"%PDF-1.7 ...", "pdf"), (b"\xff\xd8\xff\xe0", "image"), (b"\x89PNG\r\n\x1a\n", "image"),
    (b"RIFF\0\0\0\0WEBPVP8 ", "image"), (b"\0\0\0\x18ftypisom", "video"), (b"\x1aE\xdf\xa3", "video"),
    (b"RIFF\0\0\0\0AVI LIST", "video"), (b"plain words", "text"), ("é".encode("utf-16"), "text"),
])
def test_type_comes_from_content(tmp_path, data, kind):
    path = tmp_path / "x.exe"
    path.write_bytes(data)
    assert sniff(path) == kind


@pytest.mark.parametrize("data", [b"", b"MZ\x90\0\x03", b"PK\x03\x04junk", b"\0\0\0\x18ftypheic"])
def test_other_files_are_refused(tmp_path, data):
    path = tmp_path / "statement.pdf"
    path.write_bytes(data)
    with pytest.raises(UnsupportedEvidence):
        sniff(path)


def test_a_playlist_is_never_opened_as_video(tmp_path):
    path = tmp_path / "clip.mp4"
    path.write_bytes(b"#EXTM3U\n#EXTINF:1,\nfile:///etc/passwd")
    assert sniff(path) == "text"
    assert "hls" not in ex._FFMPEG_SAFE[3]


def test_pdf_text_is_read_page_by_page(read):
    data = make_pdf(["Ann Lee was seen at Pier 4 at 22:15", "The second page has more to say"])
    out = read(data, "report.pdf")
    assert "Ann Lee was seen at Pier 4 at 22:15" in out.chunks[0]
    assert [source_of(c) for c in out.chunks] == ["report.pdf, page 1", "report.pdf, page 2"]
    assert out.sha256 == hashlib.sha256(data).hexdigest()
    assert not out.incomplete
    assert read.steps[-1][:2] == ("text", "done")


def test_word_text_and_tables_keep_their_order(read):
    out = read(make_docx(), "statement.docx")
    text = out.chunks[0]
    assert text.index("Statement of Ann Lee") < text.index("22:15 | Pier 4") < text.index("End")


def test_word_bomb_is_refused(read, monkeypatch):
    monkeypatch.setattr(ex, "MAX_UNZIPPED_BYTES", 100)
    with pytest.raises(UnsupportedEvidence, match="unsafe size"):
        read(make_docx(), "bomb.docx")


def test_damaged_files_are_named_as_damaged(read):
    with pytest.raises(UnsupportedEvidence, match="PDF is damaged"):
        read(b"%PDF-1.4 rubbish", "a.pdf")
    with pytest.raises(UnsupportedEvidence, match="image is damaged"):
        read(b"\xff\xd8\xff rubbish", "a.jpg")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("word/document.xml", "<broken")
    with pytest.raises(UnsupportedEvidence, match="Word document is damaged"):
        read(buffer.getvalue(), "a.docx")


def test_photo_is_described_and_hidden_data_is_not_sent(read, model):
    model.reply = lambda s, u: "Scene: a red wall."
    out = read(make_photo(), "wall.jpg")
    assert "Camera clock: 2026:03:09 22:15:00" in out.chunks[0]
    assert "Scene: a red wall." in out.chunks[0]
    import base64
    url = model.calls[0][1][1]["image_url"]["url"]
    with Image.open(io.BytesIO(base64.b64decode(url.split(",")[1]))) as sent:
        assert max(sent.size) <= ex.IMAGE_EDGE
        assert not sent.getexif()


def test_photo_without_ai_is_an_error_not_an_empty_success(read):
    with pytest.raises(UnsupportedEvidence, match="photo was not read"):
        read(make_photo(), "wall.jpg")


def test_huge_image_is_refused(read, monkeypatch):
    monkeypatch.setattr(ex, "MAX_IMAGE_PIXELS", 1000)
    with pytest.raises(UnsupportedEvidence, match="too large"):
        read(make_photo(), "bomb.jpg")


def test_video_reports_what_was_not_transcribed(read, model, monkeypatch):
    model.reply = lambda s, u: "Scene: a car."
    monkeypatch.setattr(ex, "_probe", lambda p: (12.0, True, "640 x 480"))

    def run(args):
        if args[-1].endswith(".jpg"):
            Path(args[-1]).write_bytes(make_photo())
    monkeypatch.setattr(ex, "_run", run)

    def no_speech(_audio):
        raise RuntimeError("model missing")
    monkeypatch.setattr(ex, "_transcribe", no_speech)
    out = read(b"\0\0\0\x18ftypisom", "clip.mp4")
    assert out.incomplete
    assert out.notes == ["Speech in the video was not transcribed"]
    assert source_of(out.chunks[0]) == "clip.mp4, frame at 00:02"
    assert ("speech", "failed", "Speech was not transcribed") in read.steps


# ── Worker task ───────────────────────────────────────────────────────────


@pytest.fixture
def worker(monkeypatch, redis):
    monkeypatch.setattr(tasks, "_get_sync_redis", lambda: redis)
    monkeypatch.setattr(MinIOClient, "connect", lambda self, ensure_bucket=True: None)

    def run(data, name="notes.txt"):
        def download(self, key, path):
            if isinstance(data, Exception):
                raise data
            path.write_bytes(data)
        monkeypatch.setattr(MinIOClient, "download", download)
        return tasks.process_evidence.apply(
            args=["case-1", {"filename": name, "object_key": "uploads/a/b"}, 0]).get()
    return run


def test_task_returns_text_and_fingerprint(worker, redis):
    result = worker(b"Ann Lee was here.")
    assert result["chunks"] == ["[Source: notes.txt]\nAnn Lee was here."]
    assert result["sha256"] == hashlib.sha256(b"Ann Lee was here.").hexdigest()
    assert redis.xlen("crimescope:events:case-1") >= 5
    assert redis.ttl("crimescope:events:case-1") > 0


def test_task_explains_unreadable_files(worker):
    assert worker(b"MZ\x90\0") == {"filename": "notes.txt", "error": "This file type is not supported"}


def test_task_hides_internal_errors(worker):
    result = worker(RuntimeError("minio://key:secret@host"))
    assert result["error"] == "The file could not be processed"


@pytest.mark.parametrize("name,shown", [
    ("../../etc/passwd", "passwd"), ("C:\\x\\Report 1.pdf", "Report 1.pdf"), ("a\0b.txt", "ab.txt"),
    ("", "unknown"), (None, "unknown"), ("<img src=x>.png", "_img src_x_.png"), ("x" * 300, "x" * 120),
])
def test_display_names_are_harmless(name, shown):
    assert tasks._display_name(name) == shown


# ── Storage ───────────────────────────────────────────────────────────────


def test_upload_form_is_signed_offline_and_limits_size():
    import base64
    import json

    storage = MinIOClient()
    storage.connect(ensure_bucket=False)  # no server exists in this test
    form = storage.upload_form("uploads/ann/1", "text/plain", 1234)
    policy = json.loads(base64.b64decode(form["fields"]["policy"]))
    assert ["content-length-range", 1, 1234] in policy["conditions"]
    assert ["eq", "$key", "uploads/ann/1"] in policy["conditions"]
    assert form["upload_url"] == "http://localhost:9000/crimescope-evidence"


def test_download_stops_at_the_limit(tmp_path, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "max_download_mb", 1)
    closed = []

    class Response:
        def stream(self, _size):
            yield from [b"x" * 1024 * 1024] * 3

        def close(self):
            closed.append(1)

        release_conn = close

    class Client:
        def get_object(self, *_):
            return Response()
    storage = MinIOClient()
    storage.client = Client()
    with pytest.raises(StorageError, match="larger than 1 MB"):
        storage.download("k", tmp_path / "f")
    assert closed == [1, 1]


def test_vision_error_type_is_shared():
    assert issubclass(llm.LLMUnavailable, llm.LLMError)
