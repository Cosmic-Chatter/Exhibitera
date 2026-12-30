"""Verify copying a definition from one Apps computer to others through Hub's console.

Each destination downloads the definition's supporting files from the source. The definition's own
thumbnail is copied too, under the copy's new UUID, so it shows in the destination's definition list.
Media files' thumbnails aren't copied, since each computer makes them as needed.
"""

# Standard modules
import json
from urllib.parse import unquote, urlsplit

# Third-party modules
import pytest

# Exhibitera modules
from exhibitera.common.tests import page_scripts

pytestmark = page_scripts.needs_jsdom

ADMIN = {"uuid": "u1", "username": "admin", "display_name": "Admin", "preferences": {},
         "permissions": {"analytics": "edit", "components": {"edit": ["__all"], "edit_content": ["__all"], "view": ["__all"]},
                         "exhibits": "edit", "maintenance": "edit", "programs": "edit", "schedule": "edit",
                         "settings": "edit", "users": "edit"}}


def component(uuid: str, name: str, api_level: float = 6.1) -> dict:
    return {"class": "exhibitComponent", "uuid": uuid, "id": name, "groups": ["Default"],
            "helperAddress": f"http://{uuid}.test", "api_level": api_level, "ip_address": "10.0.0.5", "latency": 0,
            "platform_details": {}, "maintenance_status": "On floor, working", "status": "ONLINE",
            "content": [], "definition": "", "notifications": {}, "permissions": {}, "description": ""}


def copy_definition(thumbnail: str | None, thumbnail_reply: str = "{ body: { success: true } }",
                    click_copy: bool = False, levels: tuple[float, float] = (6.1, 6.1),
                    file_replies: dict[str, str] | None = None,
                    write_reply: str = "{ body: { success: true } }") -> dict:
    """Copy the source's "lobby" definition to the destination and report what the destination was asked to do.

    Set click_copy to start the copy with the dialog's Copy button, as a user does. `levels` are the protocol
    versions of the source and destination. `file_replies` has the definition's files and what the destination replies
    when it's asked to download each one.
    """

    if file_replies is None:
        file_replies = {"fossil.jpg": "{ body: { success: true } }"}

    content_list = {"success": True, "total_size": "1 KB", "thumbnail": thumbnail,
                    "content": [{"name": name, "size": 1000, "size_text": "1 KB"} for name in file_replies]}
    if thumbnail == "not reported":
        del content_list["thumbnail"]  # As from Apps before this change
    definition = {"uuid": "lobby", "name": "Lobby loop", "app": "media_player",
                  "content": {"i1": {"type": "file", "filename": "fossil.jpg"}}}
    gallery = {"current_exhibit": "e1", "available_exhibits": [{"uuid": "e1", "name": "Main gallery"}],
               "exhibit_modified": False, "name": "Test gallery", "notifications": {}}

    return page_scripts.run(f"""
        const fileReplies = {{ {", ".join(f"{json.dumps(name)}: {reply}" for name, reply in file_replies.items())} }}
        globalThis.server = (method, url, body) => {{
          const {{ host, pathname }} = new URL(url)
          if (host === 'source.test') {{
            if (pathname.endsWith('/definitions/lobby/getContentList')) return {{ body: {json.dumps(content_list)} }}
            if (pathname.endsWith('/definitions/lobby/load')) return {{ body: {{ success: true, definition: {json.dumps(definition)} }} }}
          }}
          if (host === 'destination.test') {{
            if (pathname.endsWith('/files/availableContent')) {{
              return {{ body: {{ content: [], content_details: [], static: [], static_details: [] }} }}
            }}
            if (pathname.endsWith('/definitions/write')) return {write_reply}
            if (pathname.endsWith('/files/retrieve')) {{
              const [folder, name] = JSON.parse(body).path_list
              return folder === 'thumbnails' ? {thumbnail_reply} : fileReplies[name]
            }}
          }}
          if (pathname === '/internal/user/login') return {{ body: {{ success: true, user: {json.dumps(ADMIN)} }} }}
          if (pathname === '/internal/tracker/templates/list') return {{ body: [] }}
          return {{ body: {{ success: false }} }}
        }}
        console.log = () => {{}}
        console.warn = () => {{}}
        console.error = () => {{}}
        const window = await browser.openPage('hub', 'index.html')
        await browser.wait(1000)
        browser.sendUpdate({{
          gallery: {json.dumps(gallery)},
          components: [{json.dumps(component("source", "Lobby kiosk", levels[0]))},
                       {json.dumps(component("destination", "Atrium kiosk", levels[1]))}]
        }})
        await browser.wait(300)

        const copyModal = await import({page_scripts.module_url("hub/js/features/copy_definition_modal.js")})
        await copyModal.showCopyDefinitionModal('source', 'lobby', 'Lobby loop')
        await browser.wait(500)
        const destination = window.document.querySelector('input.copyDest[data-uuid="destination"]')
        const badgeShown = (name) => destination.parentElement.querySelector(name).style.display === 'inline'
        const fileStatus = () => Object.fromEntries([...window.document.querySelectorAll('.file-status')]
          .map((el) => [el.dataset.filename, el.textContent]))
        destination.checked = true
        destination.dispatchEvent(new window.Event('change'))
        if ({'true' if click_copy else 'false'}) {{
          window.document.getElementById('copyDefinitionModalSubmitButton').click()
        }} else {{
          await copyModal.copyDefinitionModalPerformCopy()
        }}
        const statusWhenDone = fileStatus()
        await browser.wait(500)

        const toDestination = browser.requests.filter((r) => new URL(r.url).host === 'destination.test')
        const written = toDestination.find((r) => r.url.endsWith('/definitions/write'))
        report({{
          errors: browser.errors,
          copied: badgeShown('.copy-success'),
          failed: badgeShown('.copy-fail'),
          files: fileStatus(),
          statusWhenDone,
          progress: window.document.getElementById('copyProgressBar').textContent,
          newUUID: written ? JSON.parse(written.body).definition.uuid : null,
          writtenTo: written ? new URL(written.url).pathname : null,
          retrieved: toDestination.filter((r) => r.url.endsWith('/files/retrieve')).map((r) => JSON.parse(r.body))
            .sort((a, b) => a.file_url.localeCompare(b.file_url))
        }})
    """, browser="page")


def test_definition_thumbnail_is_copied_under_the_new_uuid():
    result = copy_definition("lobby.png")

    assert result["errors"] == []
    assert result["newUUID"] != "lobby"
    assert result["retrieved"] == [
        {"file_url": "http://source.test/content/fossil.jpg", "path_list": ["content", "fossil.jpg"]},
        {"file_url": "http://source.test/thumbnails/definitions/lobby.png",
         "path_list": ["thumbnails", "definitions", result["newUUID"] + ".png"]},
    ]


@pytest.mark.parametrize("thumbnail", [None, "not reported"])
def test_definition_without_a_thumbnail_copies_only_its_files(thumbnail):
    result = copy_definition(thumbnail)

    assert result["errors"] == []
    assert result["retrieved"] == [{"file_url": "http://source.test/content/fossil.jpg",
                                    "path_list": ["content", "fossil.jpg"]}]


def test_failed_thumbnail_copy_does_not_fail_the_copy():
    # The thumbnail only affects how the definition appears in lists
    result = copy_definition("lobby.png", thumbnail_reply="'error'")

    assert result["errors"] == []
    assert result["copied"] is True


@pytest.mark.parametrize("levels, prefix", [((6.1, 6.1), "/external/v6.1"), ((6.1, 6), "/v6"), ((6, 6.1), "/external/v6.1"),
                                            ((6, 6), "/v6"), ((6.2, 6.2), "/external/v6.2"), ((6.2, 6.1), "/external/v6.1")])
def test_the_copy_button_starts_the_copy(levels, prefix):
    # The button was wired to a function that had moved to another file, so clicking it did nothing
    result = copy_definition("lobby.png", click_copy=True, levels=levels)

    assert result["errors"] == []
    assert result["copied"] is True
    assert result["writtenTo"] == prefix + "/definitions/write"


def test_a_finished_copy_is_reported():
    result = copy_definition(None)

    assert result["errors"] == []
    assert (result["copied"], result["failed"], result["progress"]) == (True, False, "Complete")
    assert result["files"] == {"fossil.jpg": "✅"}


@pytest.mark.parametrize("reply", [
    "{ body: { success: false } }",  # The destination couldn't download it. This used to be shown as copied.
    "'error'"])
def test_a_file_that_cannot_be_copied_is_reported(reply):
    # The slower file must still be waited for after the other one fails
    result = copy_definition(None, file_replies={"missing.vtt": reply,
                                                 "slow.mp4": "{ body: { success: true }, delay: 200 }"})

    assert result["errors"] == []
    assert (result["copied"], result["failed"], result["progress"]) == (False, True, "Finished with errors")
    assert result["statusWhenDone"] == result["files"] == {"missing.vtt": "⚠️", "slow.mp4": "✅"}


@pytest.mark.parametrize("reply", ["{ body: { success: false, reason: 'unsafe_filename' } }", "'error'"])
def test_a_definition_that_cannot_be_copied_is_reported(reply):
    result = copy_definition(None, write_reply=reply)

    assert result["errors"] == []
    assert (result["copied"], result["failed"], result["progress"]) == (False, True, "Finished with errors")
    assert result["files"] == {"fossil.jpg": "⚠️"}
    assert result["retrieved"] == []


def test_file_names_are_encoded_in_the_download_address():
    # Everything after a # was dropped from the address, so the file couldn't be found
    names = ["100%25 iron.jpg", "Exhibit #3.jpg", "Müll & co.jpg"]
    result = copy_definition(None, file_replies={name: "{ body: { success: true } }" for name in names})

    assert result["errors"] == []
    assert {unquote(urlsplit(file["file_url"]).path): file["path_list"] for file in result["retrieved"]} == \
        {f"/content/{name}": ["content", name] for name in names}
