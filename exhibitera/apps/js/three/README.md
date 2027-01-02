# three.js 0.188.0

[three.js](https://threejs.org) shows 3D models in Media Browser. This folder has the parts that Exhibitera uses, so that they work without the internet.

**Don't edit anything in this folder, including this file.** `scripts/update_three.mjs` replaces all of it.

## Updating

There is no need to follow every release. Good reasons to update are a model that doesn't load correctly, a problem with a new browser, or a security fix. It's best done early in the work on a new version of Exhibitera, so there is time to notice differences.

Run these commands in the main folder of the repository. They need [Node.js](https://nodejs.org).

1. Download the new version. To choose one, replace `latest` with its number, such as `0.188.0`.

   ```bash
   npm install --save-dev --save-exact three@latest
   ```

2. Copy the files that Exhibitera uses to this folder.

   ```bash
   npm run update-three
   ```

3. Read the [migration guide](https://github.com/mrdoob/three.js/wiki/Migration-Guide) for every release since the old version. If something has to change, it's in `exhibitera/apps/js/exhibitera_app_model_viewer.js`, which has all of the code that uses three.js.

4. Check that each type of model can still be read.

   ```bash
   python -m pytest exhibitera/apps/tests/unit/model_viewer_test.py
   ```

5. Look at some models in Media Browser, since the tests can't tell how they look. Changes to lights and colors don't cause errors. There is a sample of each type in `exhibitera/apps/tests/unit/model_samples`. Try turning and zooming them too, preferably also on an iPad.

6. Commit this folder together with `package.json` and `package-lock.json`.

To go back, follow the same steps with the number of the old version.

## Adding another part of three.js

Add it to `MODULES` in `scripts/update_three.mjs`, and then run `npm run update-three`. Anything that it imports is copied too. Files that it loads in another way, such as `.wasm` files, have to be added to `OTHER_FILES`.

## What's in here

- `build`: three.js itself
- `examples/jsm`: the official add-ons, which read each type of file, handle touch, and provide the lighting. Despite its name, it isn't example code.
