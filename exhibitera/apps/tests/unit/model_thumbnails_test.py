"""Verify the thumbnails of 3D models, which pages make because Apps can't draw models itself.

Until a page has sent a picture of a model, its thumbnail is an icon. jsdom can't draw models either, so the pictures
themselves aren't tested.
"""

# Standard modules
import io
import json
import os

# Third-party modules
from fastapi import FastAPI, UploadFile
from fastapi.testclient import TestClient
import pytest

# Exhibitera modules
import exhibitera.apps.api.internal.files.files as files_api
import exhibitera.apps.config as apps_config
import exhibitera.apps.features.files as apps_files
import exhibitera.common.config as ex_config
from exhibitera.common.tests import page_scripts

PICTURE = b"\x89PNG\r\n\x1a\n and the rest"


@pytest.fixture
def apps_dir(tmp_path, monkeypatch):
    """Point user files at a temporary directory that has a model and a photo."""

    os.makedirs(tmp_path / "content")
    os.makedirs(tmp_path / "thumbnails" / "v2")
    os.makedirs(tmp_path / "_static" / "icons")
    for path in ["content/skull.glb", "content/photo.jpg", "_static/icons/model_black.svg"]:
        (tmp_path / path).write_bytes(b"<svg/>")
    monkeypatch.setattr(ex_config, "application_path", str(tmp_path))
    monkeypatch.setattr(apps_config, "thumbnail_archive", None)
    return tmp_path


def thumbnails(apps_dir) -> list[str]:
    return [name for name in os.listdir(apps_dir / "thumbnails" / "v2") if name != "thumbnail_archive.json"]


def test_a_picture_replaces_the_icon(apps_dir):
    app = FastAPI()
    app.include_router(files_api.router)
    client = TestClient(app)

    def get():
        # The cards always ask for an image, and the setup page doesn't
        replies = [client.get("/files/skull.glb/thumbnail"), client.get("/files/skull.glb/thumbnail/300?force_image=true")]
        # Otherwise, browsers could keep showing the icon
        assert [reply.headers["cache-control"] for reply in replies] == ["no-cache"] * 2
        assert replies[0].content == replies[1].content
        return replies[0]

    assert client.get("/files/skull.glb/hasThumbnail").json() == {"success": True, "has_thumbnail": False}
    assert get().headers["content-type"].startswith("image/svg+xml")

    reply = client.post("/files/skull.glb/thumbnail", files={"file": ("thumbnail.png", PICTURE)})
    assert reply.json() == {"success": True, "reason": ""}

    assert client.get("/files/skull.glb/hasThumbnail").json() == {"success": True, "has_thumbnail": True}
    assert get().headers["content-type"] == "image/png"
    assert get().content == PICTURE
    unchanged = client.get("/files/skull.glb/thumbnail", headers={"if-none-match": get().headers["etag"]})
    assert unchanged.status_code == 304


@pytest.mark.parametrize("filename, picture, reason", [
    ("photo.jpg", PICTURE, "not_a_model"),
    ("missing.glb", PICTURE, "file_does_not_exist"),
    ("skull.glb", b"<script>", "not_a_png"),
    ("../skull.glb", PICTURE, "unsafe_filename")
])
def test_pictures_that_are_refused(apps_dir, filename, picture, reason):
    result = files_api.save_model_thumbnail(filename, UploadFile(file=io.BytesIO(picture)))
    assert result == {"success": False, "reason": reason}
    assert thumbnails(apps_dir) == []


def test_the_picture_follows_its_model(apps_dir):
    assert apps_files.save_model_thumbnail("skull.glb", PICTURE) == (True, "")

    apps_files.rename_file("skull.glb", "head.glb")
    assert apps_files.has_model_thumbnail("head.glb")
    assert not apps_files.has_model_thumbnail("skull.glb")

    # A new model with the same name needs a new picture
    files_api.upload_files(files=[UploadFile(file=io.BytesIO(b"new"), filename="head.glb")], path=["content"], config=None)
    assert thumbnails(apps_dir) == []

    apps_files.save_model_thumbnail("head.glb", PICTURE)
    apps_files.delete_file("head.glb")
    assert thumbnails(apps_dir) == []


@page_scripts.needs_jsdom
@pytest.mark.parametrize("has_thumbnail, downloads", [(True, 0), (False, 1)])
def test_a_page_only_makes_thumbnails_that_are_missing(has_thumbnail, downloads):
    # Here, the model is missing. The page shouldn't send anything, or try again each time a card is shown.
    result = page_scripts.run(f"""
        const requests = []
        globalThis.server = (method, url) => {{
          const path = new URL(url).pathname
          if (path.endsWith('/hasThumbnail')) return {{ body: {{ success: true, has_thumbnail: {json.dumps(has_thumbnail)} }} }}
          return {{ body: {{ app: {{}}, system: {{ standalone: true }} }} }}
        }}
        for (const name of ['log', 'warn', 'error']) console[name] = () => {{}}
        const window = await browser.openPage('apps', 'media_browser/index.html')
        const viewer = await import({page_scripts.module_url('apps/js/exhibitera_app_model_viewer.js')})
        // Each picture starts by asking for a canvas that can show 3D
        let drawn = 0
        window.HTMLCanvasElement.prototype.getContext = (type) => {{ if (type === 'webgl2') drawn++; return null }}
        globalThis.fetch = async (url) => {{ requests.push(url) }}
        const thumbnails = await import({page_scripts.module_url('apps/js/exhibitera_app_model_thumbnails.js')})
        const results = await Promise.all([thumbnails.prepare('skull.glb'), thumbnails.prepare('skull.glb')])
        results.push(await thumbnails.prepare('skull.glb'))
        report({{ results, drawn: drawn > 0 ? 1 : 0, sent: requests.length, urls: ['skull.glb', 'photo.jpg'].map((name) => thumbnails.addVersion('/a?b', name)) }})
    """, browser="page")
    # Browsers may have kept an icon from the address without a version, so models always need one
    assert result == {"results": [has_thumbnail] * 3, "drawn": downloads, "sent": 0, "urls": ["/a?b&v=1", "/a?b"]}
