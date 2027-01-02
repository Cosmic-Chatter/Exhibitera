// Copy the parts of three.js that Exhibitera uses from node_modules to exhibitera/apps/js/three, so that 3D models work
// without the internet. Run it with `npm run update-three`. The README.md that it writes there explains how to change to
// another version and what to check afterwards.

import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const REPO_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const SOURCE_DIR = path.join(REPO_DIR, 'node_modules', 'three')
const TARGET_DIR = path.join(REPO_DIR, 'exhibitera', 'apps', 'js', 'three')

// The modules used by exhibitera_app_model_viewer.js. Anything that they import is copied too.
const THREE = 'build/three.module.js'
const MODULES = [
  THREE,
  'examples/jsm/controls/OrbitControls.js',
  'examples/jsm/environments/RoomEnvironment.js',
  'examples/jsm/libs/meshopt_decoder.module.js',
  'examples/jsm/loaders/3MFLoader.js',
  'examples/jsm/loaders/ColladaLoader.js',
  'examples/jsm/loaders/DRACOLoader.js',
  'examples/jsm/loaders/FBXLoader.js',
  'examples/jsm/loaders/GLTFLoader.js',
  'examples/jsm/loaders/KTX2Loader.js',
  'examples/jsm/loaders/OBJLoader.js',
  'examples/jsm/loaders/PLYLoader.js',
  'examples/jsm/loaders/STLLoader.js',
  'examples/jsm/loaders/TDSLoader.js',
  'examples/jsm/loaders/USDLoader.js'
]

// Files that the modules load by themselves, without importing them
const OTHER_FILES = [
  'LICENSE',
  'examples/jsm/libs/basis', // Textures in KTX2 files
  'examples/jsm/libs/draco/README.md',
  'examples/jsm/libs/draco/gltf/draco_decoder.wasm', // Models compressed with Draco
  'examples/jsm/libs/draco/gltf/draco_wasm_wrapper.js'
]

// The address in `import … from '…'`, `export … from '…'` and `import '…'`
const IMPORT = /^(\s*(?:import\s+(?:[^'"\n]*?from\s*)?|export[^'"\n]*?\sfrom\s*|\}\s*from\s*))(['"])([^'"\n]+)\2/gm

function copyModule (name, copied) {
  // Copy a module and everything it imports. Browsers can't find a module called 'three', so use its path instead.

  if (copied.has(name)) return
  copied.add(name)

  const source = readFileSync(path.join(SOURCE_DIR, name), 'utf-8')
  const folder = path.posix.dirname(name)
  const result = source.replace(IMPORT, (match, start, quote, address) => {
    let imported
    if (address === 'three') {
      imported = THREE
    } else if (address.startsWith('.')) {
      imported = path.posix.join(folder, address)
    } else {
      throw new Error(`${name} imports '${address}', which this script doesn't know how to copy`)
    }
    copyModule(imported, copied)

    const relative = path.posix.relative(folder, imported)
    return start + quote + (relative.startsWith('.') ? relative : './' + relative) + quote
  })

  const target = path.join(TARGET_DIR, name)
  mkdirSync(path.dirname(target), { recursive: true })
  writeFileSync(target, result)
}

if (!existsSync(SOURCE_DIR)) throw new Error('three.js is missing. Run `npm install` first.')

rmSync(TARGET_DIR, { recursive: true, force: true })
const copied = new Set()
for (const name of MODULES) copyModule(name, copied)
for (const name of OTHER_FILES) cpSync(path.join(SOURCE_DIR, name), path.join(TARGET_DIR, name), { recursive: true })

const { version } = JSON.parse(readFileSync(path.join(SOURCE_DIR, 'package.json'), 'utf-8'))
writeFileSync(path.join(TARGET_DIR, 'README.md'), `# three.js ${version}

[three.js](https://threejs.org) shows 3D models in Media Browser. This folder has the parts that Exhibitera uses, so that they work without the internet.

**Don't edit anything in this folder, including this file.** \`scripts/update_three.mjs\` replaces all of it.

## Updating

There is no need to follow every release. Good reasons to update are a model that doesn't load correctly, a problem with a new browser, or a security fix. It's best done early in the work on a new version of Exhibitera, so there is time to notice differences.

Run these commands in the main folder of the repository. They need [Node.js](https://nodejs.org).

1. Download the new version. To choose one, replace \`latest\` with its number, such as \`0.188.0\`.

   \`\`\`bash
   npm install --save-dev --save-exact three@latest
   \`\`\`

2. Copy the files that Exhibitera uses to this folder.

   \`\`\`bash
   npm run update-three
   \`\`\`

3. Read the [migration guide](https://github.com/mrdoob/three.js/wiki/Migration-Guide) for every release since the old version. If something has to change, it's in \`exhibitera/apps/js/exhibitera_app_model_viewer.js\`, which has all of the code that uses three.js.

4. Check that each type of model can still be read.

   \`\`\`bash
   python -m pytest exhibitera/apps/tests/unit/model_viewer_test.py
   \`\`\`

5. Look at some models in Media Browser, since the tests can't tell how they look. Changes to lights and colors don't cause errors. There is a sample of each type in \`exhibitera/apps/tests/unit/model_samples\`. Try turning and zooming them too, preferably also on an iPad.

6. Commit this folder together with \`package.json\` and \`package-lock.json\`.

To go back, follow the same steps with the number of the old version.

## Adding another part of three.js

Add it to \`MODULES\` in \`scripts/update_three.mjs\`, and then run \`npm run update-three\`. Anything that it imports is copied too. Files that it loads in another way, such as \`.wasm\` files, have to be added to \`OTHER_FILES\`.

## What's in here

- \`build\`: three.js itself
- \`examples/jsm\`: the official add-ons, which read each type of file, handle touch, and provide the lighting. Despite its name, it isn't example code.
`)
console.log(`Copied three.js ${version}: ${copied.size} modules`)
