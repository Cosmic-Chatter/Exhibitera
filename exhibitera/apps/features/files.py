"""System Helper functions for managing files"""

# Standard modules
import glob
import hashlib
import logging
import os
import pathlib
import re
import subprocess
import sys
from typing import Any
import urllib.parse
import uuid

# Non-standard modules
import requests

# Exhibitera modules
import exhibitera.common.config as ex_config
import exhibitera.common.files as ex_files
import exhibitera.apps.config as apps_config
import exhibitera.apps.features.tiles as apps_tiles
import exhibitera.apps.features.utilities as apps_utilities

ffmpeg_path: str
try:
    import pyffmpeg

    ffmpeg_path = pyffmpeg.FFmpeg().get_ffmpeg_bin()
except ModuleNotFoundError:
    ffmpeg_path = 'ffmpeg'


def get_available_definitions(app_id: str = "all") -> dict[str, Any]:
    """Return all the *.json definition files that match the given app_id (or all of them).

    Previews saved by the setup pages (__preview_<app>.json) aren't real definitions, so they're skipped.
    """

    all_def = glob.glob(ex_files.get_path(["definitions"], user_file=True) + "/*.json")
    to_return = {}
    for path in all_def:
        if os.path.basename(path).startswith("__preview"):
            continue
        json_def = ex_files.load_json(path)
        if json_def is not None:
            try:
                if app_id == "all" or json_def["app"] == app_id:
                    to_return[json_def["uuid"]] = json_def
            except KeyError as e:
                logging.error("Definition %s is missing the key %s", os.path.basename(path), e)

    return to_return


def find_file_uses(filenames: list[str]) -> dict[str, list[dict[str, str]]]:
    """Return the definitions that use each of the given content files, for the files that are used.

    See _DefinitionReferences for what counts as using a file.
    """

    references = {name: _file_reference(name) for name in filenames}
    uses: dict[str, list[dict[str, str]]] = {}

    for definition in get_available_definitions().values():
        definition_references = _DefinitionReferences(definition)
        for name in filenames:
            if definition_references.uses(name, references[name]):
                uses.setdefault(name, []).append({"uuid": str(definition.get("uuid", "")),
                                                  "name": str(definition.get("name", "")),
                                                  "app": str(definition.get("app", ""))})

    for definitions in uses.values():
        definitions.sort(key=lambda d: d["name"].lower())
    return uses


def get_definition_content(definition: dict[str, Any]) -> list[str]:
    """Return the files in the content directory that the given definition uses.

    See _DefinitionReferences for what counts as using a file.
    """

    definition_references = _DefinitionReferences(definition)
    return [name for name in _content_names()
            if definition_references.uses(name, _file_reference(name))]


def _file_reference(name: str) -> re.Pattern:
    """Return a pattern that finds /content/<name> in text. It ends where the name does, so photo.jpg doesn't
    match photo.jpg.bak.
    """

    return re.compile(re.escape('/content/' + name) + r'(?=$|[\s)"\'?#])')


class _DefinitionReferences:
    """The references a definition makes to content files.

    Every text value in the definition is searched, rather than the fields each app is known to use, so fields
    like attractors, or ones added later, aren't missed. A value uses a file if it's the file's name, or refers to it
    as /content/<name>, as fonts and Markdown text do. Timelapse Viewer chooses its files with a pattern, where *
    matches anything.
    """

    def __init__(self, definition: dict[str, Any]):
        self.values = list(_text_values(definition))
        # Markdown text has addresses, where characters such as spaces and # are encoded
        self.texts = self.values + [urllib.parse.unquote(value) for value in self.values if '%' in value]
        pattern = definition.get("files") if definition.get("app") == "timelapse_viewer" else None
        self.pattern = None
        if isinstance(pattern, str) and pattern != "":
            self.pattern = re.compile(re.escape(pattern).replace(r'\*', '.*'))

    def uses(self, name: str, reference: re.Pattern) -> bool:
        if self.pattern is not None and self.pattern.fullmatch(name):
            return True
        return name in self.values or any(reference.search(text) for text in self.texts)


def _content_names() -> list[str]:
    """Return the name of every file in the content directory, including those in subdirectories."""

    content_path = ex_files.get_path(["content"], user_file=True)
    names = [os.path.relpath(os.path.join(dp, f), content_path) for dp, dn, fn in os.walk(content_path) for f in fn]
    return [x for x in names if not any(part.startswith('.') for part in pathlib.PurePath(x).parts if part)]


def _text_values(value: Any):
    """Yield every string in the given JSON value."""

    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _text_values(item)
    elif isinstance(value, list):
        for item in value:
            yield from _text_values(item)


def delete_file(file: str, absolute: bool = False):
    """Delete a file"""

    if absolute:
        file_path = file
    else:
        file_path = ex_files.get_path(["content", file], user_file=True)

    if not os.path.exists(file_path):
        return

    logging.info("Deleting file: %s", file_path)
    if not absolute:
        apps_tiles.cancel(file)
    with ex_config.binary_file_lock:
        os.remove(file_path)

    delete_thumbnails(file)
    if not absolute:
        apps_tiles.delete(file)


def delete_thumbnails(file: str):
    """Delete the thumbnails made from the given content file, so they're made again when next needed."""

    load_thumbnail_archive()
    if file in apps_config.thumbnail_archive:
        for size_key in apps_config.thumbnail_archive[file]:
            for mimetype_key in apps_config.thumbnail_archive[file][size_key]:
                thumb_path_v2 = ex_files.get_path(["thumbnails", "v2", apps_config.thumbnail_archive[file][size_key][mimetype_key]], user_file=True)
                if os.path.exists(thumb_path_v2):
                    os.remove(thumb_path_v2)
        del apps_config.thumbnail_archive[file]

        # Write updated archive to disk
        archive_path = ex_files.get_path(["thumbnails", "v2", "thumbnail_archive.json"], user_file=True)
        with apps_config.thumbnail_lock:
            ex_files.write_json(apps_config.thumbnail_archive, archive_path)


def rename_file(old_name: str, new_name: str, absolute: bool = False):
    """Rename the given file."""

    if absolute:
        old_path = old_name
        new_path = new_name
    else:
        old_path = ex_files.get_path(["content", old_name], user_file=True)
        new_path = ex_files.get_path(["content", new_name], user_file=True)

    # If there is already a file at new_path, fail so that we don't overwrite it.
    if os.path.exists(new_path):
        return {
            "success": False,
            "error": "file_exists",
            "reason": f"File {new_path} already exists."
        }

    if not absolute:
        apps_tiles.cancel(old_name)

    load_thumbnail_archive()
    if old_name in apps_config.thumbnail_archive:
        apps_config.thumbnail_archive[new_name] = {}
        for size_key in apps_config.thumbnail_archive[old_name]:
            apps_config.thumbnail_archive[new_name][size_key] = {}
            for mimetype_key in apps_config.thumbnail_archive[old_name][size_key]:
                old_thumb_path_v2 = ex_files.get_path(
                    ["thumbnails", "v2", apps_config.thumbnail_archive[old_name][size_key][mimetype_key]], user_file=True)
                new_thumb_name = get_thumbnail_name(new_name, force_image=mimetype_key == 'png', width=size_key)
                new_thumb_path_v2 = ex_files.get_path(
                    ["thumbnails", "v2", new_thumb_name], user_file=True)
                try:
                    os.rename(old_thumb_path_v2, new_thumb_path_v2)
                    apps_config.thumbnail_archive[new_name][size_key][mimetype_key] = new_thumb_name
                except FileNotFoundError:
                    # Something went wrong, so we'll just drop this entry
                    pass
        del apps_config.thumbnail_archive[old_name]

        # Write updated archive to disk
        archive_path = ex_files.get_path(["thumbnails", "v2", "thumbnail_archive.json"], user_file=True)
        with apps_config.thumbnail_lock:
            ex_files.write_json(apps_config.thumbnail_archive, archive_path)

    os.rename(old_path, new_path)
    if not absolute:
        apps_tiles.rename(old_name, new_name)
    return {"success": True}


def update_thumbnail_archive(filename: str, width: str | int, thumb_name: str, write: bool = True) -> None:
    """ Update the dict listing all filenames

    :param write: Write updated archive to disk.
    :param filename: The original name of the media file
    :param width: The width in pixels of the thumbnail
    :param thumb_name: The filename of the thumbnail (in the thumbnails/v2 directory)
    :return: None
    """

    load_thumbnail_archive()
    width = str(width)

    if filename not in apps_config.thumbnail_archive:
        apps_config.thumbnail_archive[filename] = {}
    if width not in apps_config.thumbnail_archive[filename]:
        apps_config.thumbnail_archive[filename][width] = {}
    if thumb_name.lower().endswith('.png'):
        apps_config.thumbnail_archive[filename][width]['png'] = thumb_name
    elif thumb_name.lower().endswith('.mp4'):
        apps_config.thumbnail_archive[filename][width]['mp4'] = thumb_name

    # Write updated archive to disk
    if write is True:
        archive_path = ex_files.get_path(["thumbnails", "v2", "thumbnail_archive.json"], user_file=True)
        with apps_config.thumbnail_lock:
            ex_files.write_json(apps_config.thumbnail_archive, archive_path)


def write_thumbnail_archive() -> None:
    """Save the thumbnail archive to disk."""

    archive_path = ex_files.get_path(["thumbnails", "v2", "thumbnail_archive.json"], user_file=True)
    with apps_config.thumbnail_lock:
        ex_files.write_json(apps_config.thumbnail_archive, archive_path)


def load_thumbnail_archive() -> None:
    """
    Load the thumbnail archive, if needed.
    :return: None
    """

    if apps_config.thumbnail_archive is not None:
        return

    archive_path = ex_files.get_path(["thumbnails", "v2", "thumbnail_archive.json"], user_file=True)
    with apps_config.thumbnail_lock:
        archive = ex_files.load_json(archive_path)  # Logs an error if the file is malformed
        if archive is None:
            # The archive will be rebuilt as thumbnails are created
            archive = {}
        apps_config.thumbnail_archive = archive


def create_definition_thumbnail(filename: str, width: int = 600) -> tuple[bool, str]:
    """Create a thumbnail for a definition."""

    try:
        file_path = ex_files.get_path(['content', filename], user_file=True)
        if not os.path.exists(file_path):
            return False, "file_does_not_exist"

        thumb_filename = ex_files.with_extension(filename, 'png')
        thumb_path = ex_files.get_path(['thumbnails', 'definitions', thumb_filename], user_file=True)

        proc = subprocess.Popen([ffmpeg_path, "-y", "-i", file_path, "-vf", f"scale={width}:-1", thumb_path],
                                creationflags=apps_utilities.get_subprocess_flags())
        try:
            proc.communicate(timeout=3600)  # 1 hour
        except subprocess.TimeoutExpired:
            proc.kill()
    except OSError as e:
        logging.error("create_definition_thumbnail: error: %s", e)
        return False, 'OSError'
    except ImportError as e:
        logging.error("create_definition_thumbnail: error loading FFmpeg: %s", e)
        return False, 'ImportError'

    return True, ""


def create_thumbnail(filename: str,
                     mimetype: str,
                     block: bool = False,
                     width: int = 400) -> tuple[bool, str]:
    """Create a thumbnail from the given media file and add it to the thumbnails directory.

    If the input is an image, a png is created. If the input is a video, a short preview mp4 and a
    png are created.

    Set block=True to block the calling thread when creating thumbnails.
    """

    file_path = ex_files.get_path(['content', filename], user_file=True)
    if not os.path.exists(file_path):
        return False, "file_does_not_exist"

    try:
        if mimetype == "image":
            thumb_filename = get_thumbnail_name(filename, width=width)
            thumb_path = ex_files.get_path(['thumbnails', 'v2', thumb_filename], user_file=True)

            # Very large images have a smaller version, which is much faster to use
            preview = apps_tiles.get_preview(filename)
            if preview is None:
                apps_tiles.request(filename)  # In case it was added without going through Apps
            use_preview = preview is not None and str(width).isdigit() and int(width) <= preview[1]
            _create_image_thumbnail(preview[0] if use_preview else file_path, thumb_path, width, block)

            if block and not os.path.exists(thumb_path) and apps_tiles.is_large(filename):
                # FFmpeg can't read the largest images, so use the smaller version once it's ready
                apps_tiles.wait(filename, 60)
                preview = apps_tiles.get_preview(filename)
                if preview is None:
                    return False, "could_not_create"
                _create_image_thumbnail(preview[0], thumb_path, width, block)
            update_thumbnail_archive(filename, width, thumb_filename)
        elif mimetype == "video":
            thumb_filename_image = get_thumbnail_name(filename, width=width, force_image=True)
            thumb_filename_video = get_thumbnail_name(filename, width=width)
            thumb_path_image = ex_files.get_path(['thumbnails', 'v2', thumb_filename_image], user_file=True)
            thumb_path_video = ex_files.get_path(['thumbnails', 'v2', thumb_filename_video], user_file=True)

            # First, find the length of the video
            _, video_details = get_video_file_details(filename)
            duration_sec = round(video_details.get('duration', 0))
            if duration_sec <= 0:
                return False, "video has no duration"

            # Then, create the video thumbnail
            # proc = subprocess.Popen([ffmpeg_path, "-y", "-i", file_path,
            #                          "-filter:v",
            #                          f'fps=1,setpts=({min(duration_sec, 10)}/{duration_sec})*PTS,scale={width}:-2',
            #                          "-an", thumb_path_video],
            #                         creationflags=apps_utilities.get_subprocess_flags())

            # This selects one frame every (duration / 10) seconds
            select_rate = max(1, duration_sec // 10)
            filter_str = f"select='gt(t,2)*not(mod(n,{select_rate}))',scale={width}:-2,setpts=N/1/TB"

            cmd = [
                ffmpeg_path, "-y",
                "-skip_frame", "nokey",  # High-speed keyframe skipping
                "-i", file_path,
                "-vf", filter_str,  # Combined filter
                "-r", "1",  # Output 1 frame per second
                "-vframes", "10",  # Force exactly 10 frames
                "-an",  # No audio
                thumb_path_video
            ]

            # Execute Video Preview Generation
            proc_vid = subprocess.Popen(cmd, creationflags=apps_utilities.get_subprocess_flags())

            if block:
                try:
                    proc_vid.communicate(timeout=3600)  # 1 hour
                except subprocess.TimeoutExpired:
                    proc_vid.kill()

            # Finally, create the image thumbnail from the halfway point
            proc = subprocess.Popen([ffmpeg_path, "-y", '-ss', str(round(duration_sec / 2)), '-i', file_path,
                                     '-vframes', '1', "-vf", f"scale={width}:-1", "-update", "1",
                                     thumb_path_image],
                                    creationflags=apps_utilities.get_subprocess_flags())
            if block:
                try:
                    proc.communicate(timeout=3600)  # 1 hour
                except subprocess.TimeoutExpired:
                    proc.kill()
            update_thumbnail_archive(filename, width, thumb_filename_image, False)
            update_thumbnail_archive(filename, width, thumb_filename_video)
    except OSError as e:
        logging.error("create_thumbnail: error: %s", e)
        return False, 'OSError'
    except ImportError as e:
        logging.error("create_thumbnail: error loading FFmpeg: %s", e)
        return False, 'ImportError'

    return True, ""


def _create_image_thumbnail(image_path: str, thumb_path: str, width: int | str, block: bool) -> None:
    """Use FFmpeg to save a smaller version of an image."""

    # Without -update, FFmpeg treats a % in the output name as the start of a frame number
    proc = subprocess.Popen([ffmpeg_path, "-y", "-i", image_path, "-vf", f"scale={width}:-1", "-update", "1", thumb_path],
                            creationflags=apps_utilities.get_subprocess_flags())
    if block:
        try:
            proc.communicate(timeout=3600)  # 1 hour
        except subprocess.TimeoutExpired:
            proc.kill()


def create_definition_thumbnail_video_from_frames(frames: list, filename: str, duration: float = 5) -> bool:
    """Take a list of image filenames and use FFmpeg to turn it into a video thumbnail."""

    output_path = ex_files.get_path(['thumbnails', 'definitions', ex_files.with_extension(filename, 'mp4')], user_file=True)
    fps = len(frames) / duration

    # First, render each file in a consistent format
    count = 0
    for i, frame in enumerate(frames):
        if not ex_files.is_url(frame):
            thumb_path, _ = get_thumbnail(frame, force_image=True)
            if thumb_path is None or not os.path.exists(thumb_path):
                continue
            command = [ffmpeg_path, '-y', '-i', thumb_path, '-vf',
                       'scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1',
                       '-pix_fmt', 'yuv420p',
                       ex_files.get_path(["thumbnails", '__tempOutput_' + str(i).rjust(4, '0') + '.png'], user_file=True)]
            process = subprocess.Popen(command, creationflags=apps_utilities.get_subprocess_flags())
            process.communicate()
            count += 1

    # Then, stitch them together into a slideshow
    if count > 0:
        command = [ffmpeg_path, '-y', '-r', str(fps),
                   '-i', ex_files.get_path(["thumbnails", '__tempOutput_%04d.png'], user_file=True),
                   '-c:v', 'libx264', '-pix_fmt', 'yuv420p', "-vf", "scale=400:-2", output_path]
        process = subprocess.Popen(command, creationflags=apps_utilities.get_subprocess_flags())
        process.communicate()

        # Finally, delete the temp files
        for i in range(len(frames)):
            frame_path = ex_files.get_path(["thumbnails", '__tempOutput_' + str(i).rjust(4, '0') + '.png'], user_file=True)
            if os.path.exists(frame_path):
                os.remove(frame_path)

    return True


def get_video_file_details(filename: str) -> tuple[bool, dict[str, Any]]:
    """Use FFmpeg to probe the given video file and return useful information."""

    details = {}
    success = True

    try:
        file_path = ex_files.get_path(['content', filename], user_file=True)
        pipe = subprocess.Popen([ffmpeg_path, "-i", file_path],
                                creationflags=apps_utilities.get_subprocess_flags(),
                                stderr=subprocess.PIPE, encoding="UTF-8")
        ffmpeg_text = pipe.stderr.read()

        # Duration
        duration_index = ffmpeg_text.find("Duration")
        duration_str = ffmpeg_text[duration_index + 10: duration_index + 21]  # Format: HH:MM:SS.SS
        duration_split = duration_str.split(":")
        duration_sec = int(duration_split[0]) * 3600 + int(duration_split[1]) * 60 + float(duration_split[2])
        details['duration'] = duration_sec
        details['duration_str'] = duration_str

        # FPS
        fps_index = ffmpeg_text.find("fps")
        # Search backwards for a string of the form ' NN.NN '
        num_space = 0
        search_index = fps_index - 1
        while num_space < 2:
            if ffmpeg_text[search_index] == ' ':
                num_space += 1
            search_index -= 1

        fps_str = ffmpeg_text[search_index + 1: fps_index].strip()
        details['fps'] = float(fps_str)

        # Resolution
        match = re.search(r'Video:.* (\d{2,})x(\d{2,})', ffmpeg_text)
        if match:
            details['width'] = int(match.group(1))
            details['height'] = int(match.group(2))
        else:
            details['width'] = 0
            details['height'] = 0

    except (OSError, ImportError, ValueError) as e:
        logging.error("get_video_file_details: error: %s", e)
        success = False

    return success, details


def convert_video_to_frames(filename: str, file_type: str = 'jpg'):
    """Use FFmpeg to convert the given video file to a set of frames in the specified image format."""

    success = True

    if file_type not in ['jpg', 'png', 'webp']:
        raise ValueError('file_type must be one of "jpg", "png", "webp"')
    try:
        input_path = ex_files.get_path(['content', filename], user_file=True)
        folder, name = os.path.split(os.path.splitext(input_path)[0])
        # FFmpeg replaces %06d with the frame number, and %% with %
        output_path = os.path.join(folder, name.replace(" ", "_")).replace("%", "%%") + '_%06d.' + file_type
        if file_type == 'jpg':
            args = [ffmpeg_path, "-i", input_path, "-qscale:v", "4", output_path]
        elif file_type == 'png':
            args = [ffmpeg_path, "-i", input_path, output_path]
        else:
            args = [ffmpeg_path, "-i", input_path, "-quality", "90", output_path]

        process = subprocess.Popen(args,
                                   stderr=subprocess.PIPE,
                                   encoding="UTF-8",
                                   creationflags=apps_utilities.get_subprocess_flags())

    except OSError as e:
        logging.error("convert_video_to_frame: error: %s", e)
        success = False
    except ImportError as e:
        logging.error("convert_video_to_frame: error loading FFmpeg: %s", e)
        success = False
    except subprocess.TimeoutExpired as e:
        logging.error("convert_video_to_frame: conversion timed out: %s", e)
        success = False

    return success


def get_thumbnail_name(filename: str, force_image: bool = False, width: str | int = "400") -> str:
    """Return the filename converted to the appropriate Exhibitera thumbnail format.

    force_image = True returns a png thumbnail regardless of if the media is an image or video
    """

    width = str(width)
    mimetype = ex_files.get_mimetype(filename)

    if mimetype == "audio":
        return ex_files.get_path(["_static", "icons", "audio_black.png"])
    elif mimetype == "model":
        # One picture is used for every width. See save_model_thumbnail().
        return _thumbnail_stem(filename) + '_model.png'
    elif mimetype == "image" or force_image is True:
        return _thumbnail_stem(filename) + '_' + width + '.png'
    elif mimetype == "video":
        return _thumbnail_stem(filename) + '_' + width + '.mp4'

    return ""


def _thumbnail_stem(filename: str) -> str:
    """Return the start of the names of the given file's thumbnails.

    It's the file's name without its extension, so it can be recognized, then a hash of its full name, so files that
    differ only in their extension, like photo.jpg and photo.png, get thumbnails of their own. The readable part is
    shortened so that long filenames still give names the filesystem allows.
    """

    digest = hashlib.sha256(filename.encode("UTF-8")).hexdigest()[:8]
    return pathlib.Path(filename).stem[:100] + '_' + digest


def get_thumbnail(filename: str,
                  force_image: bool = False,
                  width: int | str = "400") -> (str | None, str):
    """Check the thumbnails directory for a file corresponding to the given filename and return its path and mimetype.

    force_image=True returns a png thumbnail even for videos.
    """

    thumb_name = get_thumbnail_name(filename, force_image=force_image, width=width)
    mimetype = ex_files.get_mimetype(filename)
    if mimetype == "":
        logging.debug("get_thumbnail: unknown file type for %s", filename)
        return None, ''

    if thumb_name == "":
        logging.warning("get_thumbnail: no thumbnail name for %s", filename)
        return None, mimetype

    thumb_path = ex_files.get_path(["thumbnails", "v2", thumb_name], user_file=True)
    if not os.path.exists(thumb_path):
        if mimetype == "model":
            # Only a browser can draw a model, so use an icon until a page sends a picture of it
            return ex_files.get_path(["_static", "icons", "model_black.svg"]), mimetype
        create_thumbnail(filename, mimetype, block=True, width=width)

    return thumb_path, mimetype


def has_model_thumbnail(filename: str) -> bool:
    """Return whether there is a picture of the given 3D model."""

    thumb_path = ex_files.get_path(["thumbnails", "v2", get_thumbnail_name(filename)], user_file=True)
    return os.path.exists(thumb_path)


def save_model_thumbnail(filename: str, picture: bytes) -> tuple[bool, str]:
    """Use the given PNG, which a page made, as the thumbnail of a 3D model."""

    if ex_files.get_mimetype(filename) != "model":
        return False, "not_a_model"
    if not os.path.exists(ex_files.get_path(["content", filename], user_file=True)):
        return False, "file_does_not_exist"
    if not picture.startswith(b"\x89PNG\r\n\x1a\n"):
        return False, "not_a_png"

    thumb_name = get_thumbnail_name(filename)
    thumb_path = ex_files.get_path(["thumbnails", "v2", thumb_name], user_file=True)
    temp_path = f"{thumb_path}.{uuid.uuid4().hex}.tmp"  # Several pages can send a picture at the same time
    try:
        with open(temp_path, "wb") as f:
            f.write(picture)
        os.replace(temp_path, thumb_path)
    except OSError as e:
        logging.error("save_model_thumbnail: error: %s", e)
        if os.path.exists(temp_path):
            os.remove(temp_path)
        return False, "OSError"

    update_thumbnail_archive(filename, "model", thumb_name)
    return True, ""


def find_definition_thumbnail(uuid_str: str) -> str | None:
    """Return the filename of the given definition's own thumbnail in thumbnails/definitions, or None if it has none."""

    thumbs = ex_files.get_directory_contents(['thumbnails', 'definitions'])
    matches = [x for x in thumbs if uuid_str in x]
    return matches[0] if len(matches) > 0 else None


def get_definition_thumbnail(uuid_str: str) -> tuple[str, str]:
    """Retrieve the thumbnail for the given definition or a default one."""

    thumbnail = find_definition_thumbnail(uuid_str)
    if thumbnail is not None:
        thumb_path = ex_files.get_path(['thumbnails', 'definitions', thumbnail], user_file=True)
        return thumb_path, ex_files.get_mimetype(thumb_path)

    # Need to find a default image
    def_path = ex_files.get_path(["definitions", ex_files.with_extension(uuid_str, 'json')], user_file=True)
    definition = ex_files.load_json(def_path)
    if definition is None:
        app = "document_missing_black"
    else:
        app = definition.get("app", "document_missing_black")
    if app == 'other':
        app = 'document_missing_black'
    if app == 'word_cloud_input' or app == 'word_cloud_viewer':
        app = 'word_cloud'

    path = ex_files.get_path(["_static", "icons", ex_files.with_extension(app, "svg")])
    if not os.path.exists(path):
        path = ex_files.get_path(["_static", "icons", 'document_missing_black.svg'])
    return path, 'image'


def create_missing_thumbnails() -> None:
    """Check the content directory for files without thumbnails and create them."""

    content, content_details = get_all_directory_contents("content")

    for file in content:
        file_path, mimetype = get_thumbnail(file)
        if file_path is None:
            create_thumbnail(file, mimetype)


def get_all_directory_contents(directory: str = "content") -> tuple[list, list[dict[str, Any]]]:
    """Recursively search for files in the content directory and its subdirectories"""

    if directory not in ["content", "static"]:
        logging.warning("get_all_directory_contents: invalid directory: " + directory)
        return [], []

    content_path = ex_files.get_path([directory], user_file=True)
    result = [os.path.relpath(os.path.join(dp, f), content_path) for dp, dn, fn in os.walk(content_path) for f in fn]
    content = [x for x in result if not any(part.startswith('.') for part in pathlib.PurePath(x).parts if part)]
    content_details = []

    for file in content:
        file_details = {
            'name': file
        }
        path = ex_files.get_path([directory, file], user_file=True)
        file_size, size_text = ex_files.get_file_size(path)
        file_details['size'] = file_size
        file_details['size_text'] = size_text
        # When the file last changed, in seconds since 1970, for sorting by newest
        try:
            file_details['modified'] = os.path.getmtime(path)
        except OSError:
            file_details['modified'] = None
        content_details.append(file_details)

    return content, content_details


def check_directory_structure():
    """Make sure the appropriate content directories are present and create them if they are not."""

    dir_list = ["configuration", "content", "data", "definitions", "static", "temp", "thumbnails"]

    for directory in dir_list:
        content_path = ex_files.get_path([directory], user_file=True)
        try:
            os.listdir(content_path)
        except FileNotFoundError:
            logging.warning("The %s directory was not found. Creating it.", directory)

            try:
                os.mkdir(content_path)
            except PermissionError:
                logging.error("Unable to create the %s directory. Check that Apps has write permission.", directory)

    sub_dirs = [ex_files.get_path(["thumbnails", "v2"], user_file=True),
                ex_files.get_path(["thumbnails", "definitions"], user_file=True),
                ex_files.get_path(["thumbnails", "tiles"], user_file=True)
                ]
    for sub_dir in sub_dirs:
        try:
            os.listdir(sub_dir)
        except FileNotFoundError:
            os.mkdir(sub_dir)
