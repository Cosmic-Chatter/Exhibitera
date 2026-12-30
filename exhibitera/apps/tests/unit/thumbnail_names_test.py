"""Verify the files that FFmpeg makes from media with a % in its name.

FFmpeg replaces patterns such as %06d in the names of the images it saves. A % in the name of the media was taken for
one of these, so its thumbnail was saved under another name and pages showed the icon for a missing file.
"""

# Standard modules
import os
import subprocess
import time

# Third-party modules
from PIL import Image
import pytest

# Exhibitera modules
import exhibitera.apps.config as apps_config
import exhibitera.apps.features.files as apps_files
import exhibitera.common.config as ex_config
import exhibitera.common.files as ex_files


@pytest.fixture
def content(tmp_path, monkeypatch):
    folder = tmp_path / "Apps 100%25"  # Apps may be in a folder with an awkward name, too
    for directory in ["content", "thumbnails/v2", "thumbnails/tiles"]:
        os.makedirs(folder / directory)
    monkeypatch.setattr(ex_config, "application_path", str(folder))
    monkeypatch.setattr(apps_config, "thumbnail_archive", None)
    return folder / "content"


def add_video(path):
    subprocess.run([apps_files.ffmpeg_path, "-f", "lavfi", "-i", "testsrc=duration=2:size=64x48:rate=2", str(path)],
                   check=True, capture_output=True)


@pytest.mark.parametrize("name", ["photo.jpg", "Exhibit #3 50%25 (1).jpg", "%d.jpg", "Dig 50%25.mp4"])
def test_thumbnails(content, name):
    if name.endswith(".mp4"):
        add_video(content / name)
    else:
        Image.new("RGB", (80, 60), "red").save(content / name)

    assert apps_files.create_thumbnail(name, ex_files.get_mimetype(name), block=True, width=40) == (True, "")
    path, _ = apps_files.get_thumbnail(name, force_image=True, width=40)
    assert os.path.dirname(path).endswith("v2")
    with Image.open(path) as thumbnail:
        assert thumbnail.width == 40


def test_converting_a_video_to_frames(content):
    add_video(content / "Dig 50%25.mp4")

    assert apps_files.convert_video_to_frames("Dig 50%25.mp4", "png") is True
    expected = [f"Dig_50%25_{number:06}.png" for number in range(1, 5)]
    deadline = time.monotonic() + 10
    while sorted(os.listdir(content))[1:] != expected and time.monotonic() < deadline:
        time.sleep(0.05)
    assert sorted(os.listdir(content)) == ["Dig 50%25.mp4", *expected]
