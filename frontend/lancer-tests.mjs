// Sous Windows, lancé depuis « c:\… », Vitest se charge deux fois (c: et C:) et échoue : on part du chemin réel.
import { realpathSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'

const vitest = fileURLToPath(new URL('node_modules/vitest/vitest.mjs', import.meta.url))
await import(pathToFileURL(realpathSync.native(vitest)).href)
