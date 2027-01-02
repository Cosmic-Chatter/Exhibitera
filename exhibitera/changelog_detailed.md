# Detailed changelog

A working log of changes made by Claude, with more detail than [changelog.md](changelog.md). It is source material for that file, which is written by hand. Newest entries come first within each version.

# Exhibitera 6.2

## Apps

### Media Browser: thumbnails for 3D models

_2027-01-02. Tested in Microsoft Edge on a Mac and in Safari on a simulated iPad. Not tested on a real iPad or Raspberry Pi._

**New**

- 3D models have a picture of the model as their thumbnail, in the app and on the setup page. It's made automatically, with a transparent background. A custom thumbnail still replaces it.

**Fixed**

- Parts of a model whose texture is missing were black. Now they have their plain color.
- The "Use original image" option was shown for every item. Now it's only shown for images, and it's turned off if an item's image is replaced by another type of media.

**Good to know**

- Apps can't draw models itself, so the first page that shows a model makes the picture and sends it to Apps. This happens once for each model, usually on the setup page. Until then, and for models that can't be shown, the thumbnail is the icon.
- This also works for models that were added before, or that came with a copied definition.
- Renaming, replacing or deleting a model does the same to its picture.
- If a model's separate textures are added later, its picture doesn't change. Upload the model again to get a new one.
- Other apps and the list of files still show the icon.

**Technical**

- Adds `GET /files/{filename}/hasThumbnail` and `POST /files/{filename}/thumbnail` to the internal API of Apps. The pictures are 800 pixels wide and are stored with the other thumbnails.
- `exhibitera_app_model_thumbnails.js` decides when to make a picture, and `takePicture()` in `exhibitera_app_model_viewer.js` makes it.
- Tests: `apps/tests/unit/model_thumbnails_test.py`

### Media Browser: 3D models

_2027-01-02. Tested in Microsoft Edge on a Mac and in Safari on a simulated iPad. Not tested on a real iPad, touchscreen or Raspberry Pi._

**New**

- Items can be 3D models: `glb`, `gltf`, `obj`, `fbx`, `stl`, `usdz`, `ply`, `3mf`, `dae` and `3ds`. GLB files compressed with Draco work too.
- Guests can drag a model to turn it, pinch to zoom, and tap to close it. Until it's touched, it turns slowly by itself. Tapping twice goes back to the starting view.
- If a model can't be shown, such as when the file is damaged, its thumbnail is shown instead.

**Fixed**

- 3D models couldn't be uploaded by dragging them into a file window that only accepts certain types of files.

**Good to know**

- GLB and USDZ are the best choices, since the colors and textures are part of the file.
- OBJ models are shown in gray for now, because their colors are in a separate file. So are STL and PLY models without colors.
- A glTF model's other files, such as its `bin` file and textures, have to be uploaded too. They aren't included when copying the definition to another computer.
- Dragging turns the model, so swiping can't change items or close the lightbox there. The arrows are always shown for models, even when they're turned off.
- STL, PLY, 3MF and 3DS files don't say which way is up. They're shown with Z as up, which is the most common.
- Animations in a model don't play.
- Media Player still only shows `glb` and `obj`.

**Technical**

- Adds three.js 0.188.0 (MIT license) in `apps/js/three`, about 4 MB. It's bundled, so it works offline, and only loads when a guest opens a model.
- `apps/js/three/README.md` explains how to update three.js. `npm run update-three` copies the files, using `scripts/update_three.mjs`.
- All code that uses three.js is in `apps/js/exhibitera_app_model_viewer.js`. It gives up its memory and the browser's 3D view when the lightbox closes, and doesn't draw while the model is still.
- Models are drawn with at most about 3.7 million pixels, to keep them smooth on large displays.
- Tests: `apps/tests/unit/model_viewer_test.py`, with a sample of each type in `model_samples`

### Media Browser: choosing several filter options

_2027-01-02. Tested in Microsoft Edge and in Safari on a simulated iPad. Not tested on a real iPad or touchscreen._

**New**

- Guests can choose several options for the same filter, such as two artists. The options are now buttons to tap, in place of the browser's own dropdown menus.
- An item is shown if it has any of the chosen options, for every filter that is set. For example: Monet or Degas, and from the 1870s.
- If the options don't fit, the list scrolls and the last ones fade out to show that there are more.
- The menu shows how many items match out of the total, such as "4/21", since it can cover the items themselves.

**Improved**

- The clear button stays in view while scrolling, and is dimmed when there is nothing to clear.
- Filters that none of the items have a value for aren't shown.
- Scrolling through the filters counts as activity, so the exhibit doesn't reset while a guest is looking through a long list.

**Good to know**

- Every exhibit with filters gets the new menu. There is nothing to set up, and definitions don't change.
- The menu is wider than before, and can take up to 70% of the height of the screen.
- It uses the existing appearance options. "Filter text" is the color of the options, and becomes the background of the chosen ones. The number of matches uses "Filter text" on a white background.

**Technical**

- The menu is in `filter_menu.js`. `matchesFilters()` in `filter_values.js` decides whether an item is shown.
- Choosing several options quickly refreshes the grid once, instead of once for each.

### Media Browser: several values per filter

_2027-01-01. Tested in Microsoft Edge and in Safari on a simulated iPad. Not tested on a real iPad._

**New**

- An item can have several values for the same filter, such as a photo with two artists. Guests find it under each of them, and each value is its own choice in the filter menu.
- On the setup page, each value is shown as a tag. Add one by choosing a suggestion, pressing Enter, or leaving the field. Press a tag to edit it, or its ✕ to remove it. Backspace in the empty field removes the tag before it.
- Suggestions leave out the values that the item already has.

**Fixed**

- The list of suggestions could be partly covered by the keyboard on an iPad, or cover the field itself.

**Good to know**

- Existing definitions work as they are. Items with one value are still saved in the same way as before.
- Exhibitera 6.1 doesn't support several values. It shows them as one combined choice, such as "Claude Monet,Mary Cassatt", that finds nothing. Items with one value work as usual.
- Commas don't separate values, since they can be part of one ("Paris, France").
- Guests still choose one value per filter.
- The preview refreshes after leaving the field, rather than after each value.

**Technical**

- `filter_data[filterUUID].value` is a list of strings for items with several values, and a string for one or none. `filter_values.js` reads and writes both.
- The field is in `tag_field.js`, together with the menu of suggestions, which was in `setup.js`.
- Safari on iPad loses text that is typed while the preview loads, so the preview waits until the field is left.

### Media Browser: suggested filter values
_2027-01-01. Tested in Microsoft Edge on a Mac and in Safari on a simulated iPad._

**New**
- On the setup page, the fields under an item's _Filter data_ suggest the values that other items already use for that filter. Typing narrows down the list, and new values can still be typed in. This helps to avoid small differences in spelling, which show up as separate choices for guests.
- Pressing Tab fills in the first suggestion and moves on to the next field. The arrow keys and Enter choose another one.

**Good to know**
- Tab doesn't fill in a field that you're only passing with the Tab key, or replace a value that was already there. To keep text that matches part of a suggestion, press Enter or Escape first, or click somewhere else.
- Each language has its own filters, so the suggestions only come from the same language.

**Technical**
- Tests: additions to `apps/tests/unit/media_browser_setup_test.py`

### Media Browser: swiping between pages
_2027-01-01. Tested in Microsoft Edge on a Mac and in Safari on a simulated iPad._

**New**
- Swiping the results sideways changes the page, with a finger or the mouse. The results follow the finger, and slide back if they aren't swiped far enough.

**Good to know**
- The _Loop results_ option also applies here. When it's off, swiping past the first or last page only moves the results a little.
- In right-to-left languages, the directions are reversed, like the arrows.

**Technical**
- Tests: additions to `apps/tests/unit/media_browser_grid_test.py`

### Media Browser: page arrows
_2027-01-01. Tested in Microsoft Edge on a Mac. The position was also checked in Safari on a simulated iPad._

**New**
- On the setup page, the Appearance section has colors for the arrow and background of the previous and next buttons (_Previous/next arrow_ and _Previous/next background_). They apply to the page buttons and the lightbox buttons. The background can be see-through.

**Improved**
- The buttons for changing the page of results now match the ones in the lightbox: a round, see-through button with a small arrow. Existing exhibits get the new style too.

**Good to know**
- The page and lightbox buttons are in the same place and have the same size, so they don't seem to move when the lightbox opens. The exception is a lightbox where the image takes up about half of the height or less. There, the buttons move up to stay clear of the text.
- The buttons are 5% of the screen's longer side, which is smaller than before on most horizontal screens. On a vertical 1080 x 1920 screen, they're slightly larger than before.

**Technical**
- New style property: `lightboxButtonBackgroundColor` under `color`. Definitions without it use see-through black (`#00000073`).
- Tests: an addition to `apps/tests/unit/media_browser_setup_test.py`

### Media Browser: moving between items in the lightbox
_2027-01-01. Tested in Microsoft Edge on a Mac and in Safari on a simulated iPad._

**New**
- The lightbox has buttons for the previous and next items. They float on the left and right sides of the image or video.
- Swiping the image or video sideways also moves between items.
- Swiping the image or video down closes the lightbox.
- On the setup page, the Appearance section has an option to hide the buttons (Lightbox layout > Show buttons).

**Good to know**
- Existing exhibits get the buttons too, unless they're turned off. The size of the image and text doesn't change.
- While the image or video is zoomed in, dragging moves around it instead of swiping.
- Only items that match the filters are included, and the grid moves to the page of the item that was open last.
- The _Loop results_ option also applies here. When it's off, the previous button doesn't show on the first item, or the next button on the last.
- Tapping the image or text still closes the lightbox.

**Technical**
- New style properties: `lightbox_buttons` (true or false) under `layout`, and `lightboxButtonColor` under `color`. Definitions without them show the buttons with off-white arrows.
- Tests: `apps/tests/unit/media_browser_navigation_test.py` and an addition to `media_browser_setup_test.py`

### Media Browser: items and columns on the setup page
_2027-01-01. Checked with automated tests only._

**Fixed**
- If the layout was never changed, the setup page showed 12 items per page and 6 columns, but the app used 6 and 3. The setup page now shows 6 and 3. Exhibits look the same as before.

**Technical**
- Tests: additions to `apps/tests/unit/media_browser_setup_test.py`

### Media Browser: image height in the setup wizard
_2027-01-01. Checked with automated tests only._

**Fixed**
- The setup wizard chose an image height to suit the layout, but the app ignored it and used 70%. New exhibits made with the wizard now use the height it chooses:
  - Horizontal: 70% for 2 items, 75% for 6, and 65% for 8
  - Vertical: 80% for 2 items, 65% for 6, and 70% for 8

**Good to know**
- Existing exhibits stay the same.

**Technical**
- The wizard saved `imageHeight` instead of `image_height`. Older definitions may still contain `imageHeight`, which nothing uses.
- Tests: additions to `apps/tests/unit/media_browser_setup_test.py`

### Media Browser: page arrows
_2026-12-30. Tested in Microsoft Edge on a Mac. Not yet tried on a real exhibit._

**Fixed**
- When _Loop results_ is off, the back arrow no longer shows on the first page, or the forward arrow on the last page. They didn't do anything there.
- The arrows fade in and out instead of appearing and disappearing suddenly.

**Technical**
- Tests: additions to `apps/tests/unit/media_browser_grid_test.py`

### Setup pages: formatted text fields
_2026-12-30. Tested in Microsoft Edge on a Mac._

**Improved**
- Text fields with formatting buttons now have the same blue glow as other fields when they're selected. Before, they had the browser's own outline, which is black in Edge. This affects the setup pages of all apps with these fields.

### Media Browser: filters
_2026-12-30. Tested in Microsoft Edge on a Mac. Not yet tried on an iPad or a real exhibit._

**New**
- A message can show when no items match a visitor's filters, instead of an empty screen.
  - Each language has its own message, under Filters on the setup page. It can have bold and italic text.
  - The Appearance section has its color, font and text size, called "No matches text".

**Fixed**
- Filters could have an extra blank choice, from items without a value for that filter.
- A filter could list the same choice twice if one had an extra space at the end.
- A filter could list choices from items that don't have a file, which the grid doesn't show.
- On the setup page, the text sizes for filters could be carried over from the last definition that was open.

**Good to know**
- The message starts out blank, which shows nothing. Existing exhibits need one added.
- In existing exhibits, the message uses the color of the item titles until its own color is set.

**Technical**
- New language property in definitions: `no_matches_text`
- Markdown editors on setup pages can have a `placeholder`.
- New style properties: `noMatchesColor` under `color`, and `no_matches` under `font` and `text_size`. Definitions without them use the defaults.
- Tests: `apps/tests/unit/media_browser_filters_test.py`

### Media Browser: long captions
_2026-12-30. Tested in Microsoft Edge on a Mac, with a mouse wheel and simulated touch. Not yet tried on a real exhibit._

**Fixed**
- The lightbox could close while someone was scrolling a long caption. Now, scrolling or touching the caption restarts the inactivity timeout.
- A caption could open partway down, where the last one was left. Now, each one starts at the top.

**Technical**
- Tests: additions to `apps/tests/unit/media_browser_inactivity_test.py`

### Media Browser: bottom of the screen cut off in Safari
_2026-12-30. Tested in Safari on a simulated iPad and in Microsoft Edge on a Mac. Not yet tried on a real iPad._

**Fixed**
- When Safari's toolbar and tabs were showing, the bottom of the grid and the lightbox was cut off, including the credit line.

**Technical**
- The grid and lightbox use `dvh` instead of `vh` for their height. Browsers that don't support it still use `vh`.

### Media Browser: long titles in the grid
_2026-12-30. Tested in Microsoft Edge on a Mac and in Safari on a simulated iPad. Not yet tried on a real exhibit._

**Fixed**
- Long titles could run into the row below. Now, titles shrink to fit in their card, as the setup page says.
- In the default layout, the thumbnails were too high, which could cut off their tops.

**Good to know**
- If _Title height_ was never changed, titles now use all of the space below the image. The setup page shows this as 100% instead of 50%. The app never used the 50%.
- Long titles are smaller than before in that layout.
- The lines of a title are closer together, so that long titles can be larger.

**Technical**
- The app used 50% of the whole card for the title instead of 50% of the space below the image, so the card overflowed.
- Titles were fitted before their font loaded. Now, they're fitted again when it has.
- Each fit now starts over. Otherwise, a title that fit on one line at first could never wrap, which made it smaller than necessary.
- Tests: additions to `apps/tests/unit/media_browser_grid_test.py`

### Media Browser: thumbnail grid
_2026-12-30. Tested in Microsoft Edge on a Mac and in Safari on a simulated iPad. Not yet tried on a real exhibit._

**Fixed**
- Thumbnails could overlap each other and cover the left arrow, most often on vertical screens. Now, each one is as large as possible while fitting both the height and width of its space.
- The page arrows counted items that didn't match the filters or had no file, which led to blank pages.
- When the screen was turned or resized, the grid kept its old size until the page changed.
- On vertical screens, the _Match display_ and _Opposite display_ image shapes were swapped.

**Good to know**
- Thumbnails that overlapped before are now smaller. Using fewer columns makes them larger. Thumbnails that already fit haven't changed.
- Definitions for vertical screens that use _Match display_ or _Opposite display_ will look different. To get the old shape back, choose the other option.

**Technical**
- `getMatchingItems()` returns the items to show, for both the grid and the arrows.
- `sizeGrid()` sets the CSS variables `--card-height` and `--thumbnail-shape`, and runs again when the screen changes size. The style sheet uses them with container units (`cqw` and `cqh`). In browsers without those, such as Safari 15, small images aren't enlarged.
- Tests: `apps/tests/unit/media_browser_grid_test.py`

### Media Browser: missing attractor
_2026-12-29. Tested in Microsoft Edge on a Mac. Not yet tried on an iPad or on a real exhibit._

**Fixed**
- If the attractor image was missing or damaged, an empty attractor covered the grid when the app started and after each visitor. Now, the grid is shown.
- _Check for missing files_ on the setup page now includes the attractor.

**Good to know**
- The app tries the image again after each visitor, as it does for an attractor video.

**Technical**
- `startAttractor()` replaces `playAttractorVideo()` and handles both kinds of attractor.
- Tests: additions to `apps/tests/unit/media_browser_inactivity_test.py` and `media_browser_setup_test.py`

### Media Browser: inactivity timeout when a video can't play
_2026-12-29. Tested in Microsoft Edge on a Mac. Not yet tried on an iPad or on a real exhibit._

**Fixed**
- If a video or audio file in the lightbox was missing, damaged, or stopped loading, the inactivity timeout never closed it. The exhibit stayed on that item until someone touched it.
- If the attractor video was missing or damaged, the inactivity timeout did nothing, so the last visitor's item stayed on the screen. The empty attractor also covered the grid when the app started.

**Good to know**
- Videos and audio that are playing still keep the lightbox open until they end.
- If the attractor video can't play, the grid is shown instead. The app tries the video again after each visitor.

**Technical**
- `isMediaPlaying()` replaces the `videoPlaying` variable. It checks whether the media has progressed since the last timeout, so a file that gets stuck partway through closes within two timeouts.
- `showAttractor()` now resets the app before it starts the attractor video, instead of after.
- Tests: `apps/tests/unit/media_browser_inactivity_test.py`

### Apps: file names with special characters
_2026-12-29. Every app and setup page was tested in Microsoft Edge on a Mac. Not yet tried on Windows or on a real exhibit._

**Fixed**
- Files with `#` in their names didn't load in the apps, or with `%` followed by two hexadecimal digits. This affected images, videos, audio, subtitles, attractors, backgrounds, fonts, and watermarks.
- Thumbnails couldn't be made for files with some uses of `%` in their names, and converting a video to frames failed for them.

These also affected files with ordinary names:
- Media Browser: an image chosen as the attractor didn't load.
- Word Cloud Input and Viewer: an image chosen as the background didn't load.
- All apps: an image background didn't load if its name had spaces or parentheses.
- InfoStation and other Markdown text: videos had no poster image before they were played. If the name had a space, the video's size wasn't known until it loaded.
- Files with spaces in their names that were added to text with the media button weren't recognized as being used. They were left out when copying the definition to another computer, and there was no warning before deleting them.

**Technical**
- `common/files.js` has two new functions. Use `contentURL(filename)` for the address of a content file, and `encodePath(path)` for other paths. For the `/files/` endpoints, use `encodeURIComponent(filename)`. A test fails if a script adds a file name to an address without them.
- Definitions still store plain file names. Only Markdown text has encoded addresses, as it already did for spaces.
- Tests: `apps/tests/unit/content_address_test.py`, `thumbnail_names_test.py`, and an addition to `definition_content_list_test.py`

### Hub: copying a definition to other computers
_2026-12-29. Covered by automated tests only._

**Fixed**
- The copy window showed a file as copied when the other computer couldn't download it. The file now gets a ⚠️ and the computer gets an "Error" badge.
- After a file failed, the window could say "Complete" while other files were still copying.
- If there were any errors, the progress bar says "Finished with errors" in red, instead of "Complete" in green.
- Files with `#` in their names couldn't be copied, or with `%` followed by two hexadecimal digits.
- If a computer couldn't save the definition, the files kept their loading spinners. They now get a ⚠️.

**Technical**
- Tests: `hub/tests/unit/copy_definition_test.py`

### Setup pages: font weight and width
_2026-12-29. Covered by automated tests only. Affects the 10 apps with font options._

**Fixed**
- New definitions didn't save the default weight and width of their fonts, so text such as titles could show at normal weight while the setup page's slider showed bold. The same happened after choosing one of the built-in fonts, until a slider was moved.

**Good to know**
- Definitions that were already saved without a weight and width keep looking the way they do, and their sliders can still show a different value. To fix one, choose the font again on its setup page and save.

**Technical**
- The fix is in `_onAdvancedFontPickerChange` in `apps/js/exhibitera_setup_common.js`.
- Tests: `apps/tests/unit/setup_fonts_test.py`

### Media Player: subtitles window
_2026-12-29. Covered by automated tests only._

**Fixed**
- Pressing Save in the subtitles window without choosing a file could give the video the subtitles that were last chosen for another video, or remove the ones it already had.
- The button on the setup page still said "Add subtitles" after subtitles were added.

**Technical**
- Tests: `apps/tests/unit/media_player_setup_test.py`

### Media Browser: subtitles for videos
_2026-12-29. Tested in Microsoft Edge on a Mac and in Safari on a simulated iPad. Not yet tried on a real iPad or an exhibit PC._

**New**
- Videos can have subtitles, which show in the lightbox. To add them, open the video's ⚙ menu on the setup page and choose "Add subtitles". Like in Media Player, the file must be in the VTT format.
- The Appearance section has a color, font and text size for subtitles, like in Media Player.
  - Safari (iPads) ignores the font's weight and width for subtitles.
  - The light color scheme in the setup wizard keeps light subtitles, because their background is dark.
- The "Check content" tool also looks for missing subtitle files.

**Good to know**
- Copying a definition to another computer includes its subtitle files.
- Replacing a video with an image or audio file removes its subtitles.
- Bulk import doesn't have a column for subtitles.

**Technical**
- New item property in definitions: `subtitles`, with a `filename`. This is the same as in Media Player.
- New style properties: `subtitleColor` under `color`, and `subtitle` under `font` and `text_size`. These are also the same. Definitions without them use the defaults.
- Tests: `apps/tests/unit/media_browser_setup_test.py` and an addition to `definition_content_list_test.py`

### Media Browser: very large images in the lightbox
_2026-12-28. Tested with a 20,000 x 20,000 image in Microsoft Edge on a Mac and in Safari on a simulated iPad, and with another large image on a real iPad. Not yet tried on an exhibit PC._

**New**
- The lightbox shows images with more than 4,096 pixels on a side by loading only the tiles that are on the screen.
- Large images can be zoomed in until each of their pixels fills one CSS pixel, instead of stopping at 5x. A 20,000-pixel image reaches about 20x to 37x, depending on the screen. Images that aren't as large still stop at 5x, unless they have more detail than that.
- A mouse wheel or trackpad pinch zooms into the place under the pointer, and dragging with the mouse moves the image. This also works for videos.
- If an image's tiles are still being made, the lightbox shows its thumbnail and switches to the tiles when they're ready. If tiles can't be made, it shows a version with up to 4,096 pixels on a side. It never loads a very large original, unless the item is set to use it.
- Items have a "Use original image" checkbox on the setup page, below the custom thumbnail. The lightbox then loads the original file instead of its tiles. It's off by default, and meant for images whose colors look wrong.

**Fixed**
- Turning or resizing the screen while zoomed in moved a different part of the media into view.
- Opening an image within half a second of closing another made the lightbox disappear.
- Touching the media while the lightbox faded out stopped it from zooming out, so the next media opened partly zoomed in.
- The lightbox sometimes appeared at once instead of fading in. This affected all media.
- The lightbox faded in before the image was ready, so the page darkened and then the image popped in. Now it waits for the image. If that takes more than 0.4 seconds, it fades in with the card's thumbnail, which is replaced once the image is ready.
- If an image's file is missing or damaged, the lightbox still shows its title, caption and credit.

**Good to know**
- Pinch, pan, double tap and tap to close work as before, for all media.
- A large image and its title, caption and credit appear together, once there's enough of the image to fill the view.
- Large photos with very vivid colors can look slightly less vivid on wide-color screens, since tiles use sRGB. "Use original image" avoids this, but a very large original can load slowly or fail to appear, especially on iPads.

**Technical**
- Adds OpenSeadragon 6.1.1 (BSD license) in `apps/js/openseadragon.min.js`. It's bundled, so it works offline.
- `apps/media_browser/tile_viewer.js` uses it only to load and draw tiles. It copies the position of the lightbox's `<img>`, so the gesture code in `media_browser.js` and `zoom.js` controls every kind of media.
- New internal request: `GET /internal/files/{filename}/tiles`. No API functions were added for Hub.
- New item property in definitions: `use_original_image`. Definitions without it use tiles.
- Tests: `apps/tests/unit/media_browser_tiles_test.py`, `media_browser_setup_test.py` and additions to `tiles_test.py`

### Very large images: tiles made in the background
_2026-12-27. Not yet tried on Windows, Linux or a Raspberry Pi._

**New**
- Apps cuts images with more than 4,096 pixels on a side into small tiles, so that pages can show them without loading the whole image.
- Images that are already present get tiles the next time Apps starts. Images that are uploaded, replaced or copied from Hub get them right away.
- Images added to the content folder by hand get them when Apps first makes a thumbnail for them, or the next time it starts.

**Fixed**
- Thumbnails for extremely large images (such as 20,000 x 20,000) couldn't be made, so they showed a placeholder. If the tiles aren't ready yet, the thumbnail can take up to a minute to appear.

**Good to know**
- Tiles use disk space: 206 MB for a 143 MB test photo. Apps always leaves at least 1 GB free.
- A 20,000 x 20,000 image takes about 2 GB of memory while its tiles are made. If there isn't enough memory or disk space, Apps logs it and tries again the next time it starts.
- A damaged image is logged and not tried again until the file changes.
- Animated images and SVGs don't get tiles.

**Technical**
- `apps/features/tiles.py` manages the queue. `apps/features/tile_maker.py` makes the tiles in a separate, low-priority process. A packaged Apps runs itself with `--make-tiles` for this (see `Exhibitera_Apps.py`).
- Tiles use the Deep Zoom layout, in `thumbnails/tiles`. They're upright and converted to sRGB. Images with transparency use WebP; the rest use JPEG.
- No API functions were added, and there are no new dependencies.
- Tests: `apps/tests/unit/tiles_test.py` and `tile_maker_test.py`

### Media Browser: pinch-to-zoom follows your fingers
_2026-12-23, updated 2026-12-27. Tried on a real iPad._

**New**
- Pinching in the lightbox zooms into the place being pinched. It used to always zoom around the center of the media.
- Media can be panned with two fingers while pinching.
- The media stays exactly under the fingers for the whole gesture. If that leaves uneven blank space around it, it glides into place when the fingers are lifted.

**Fixed**
- Quickly pinching all the way out could leave the media off-center until the zoom was reset.
- Media with a different shape than the lightbox, such as a panorama, could be left panned into the blank bars around it.
- The zoom indicator showed the wrong area for that media.
- In Safari, zooming out could leave thin lines from the edges of the media behind. The fix was confirmed on a real iPad.
- A finger or palm resting on the title, caption or credit affected the zoom.

**Unchanged**
- Applies to both images and videos.
- Zoom is still limited to 5x. A single tap still closes the lightbox, and a double tap still zooms out.

**Technical**
- While touched, the media is limited by `limitGesture()`; when released, it settles to `limitPan()`. Gestures are measured from the first movement rather than from touch-down, since fingers shift as they land.
- `setZoom()` makes Safari redraw all of `#zoomContainer` by switching its background between two transparent colors. `will-change: transform` also removes the lines but blurs zoomed images.
- The zoom math moved to a new module, `apps/media_browser/zoom.js`. Touch handling remains in `apps/media_browser/media_browser.js`.
- Tests: `apps/tests/unit/media_browser_zoom_test.py`

## Hub and Apps

### Version 6.2 and API level 6.2
_2026-12-23. Commit 6de3917._

**Compatibility**
- Hub 6.2 works with Apps 6.0 and 6.1.
- Apps 6.2 needs Hub 6.2, so Hub should be upgraded first or at the same time.

**Technical**
- Hub and Apps now call each other at `/external/v6.2`. Versions 6 and 6.1 are still served unchanged.
- No functions have been added to API 6.2 yet. New ones are marked with `since="6.2"`.
- Hub's `checkConnection` endpoints, including the Core API's, now list 6.2 as supported.

**To do before release**
- Hub's What's New window is titled 6.2, but still describes the features of 6.1.
