import { mkdir, writeFile } from 'node:fs/promises'
import { dirname, isAbsolute } from 'node:path'
import type { Plugin } from 'rolldown'

/**
 * Writes the files the bundle was built from, one absolute path per line, so a
 * build system can rerun the bundle when any of them changes. This includes
 * sources outside the app's directory, such as a monorepo's shared packages.
 */
export function dependencyFile(file: string): Plugin {
  return {
    name: 'nitro-ui-dependency-file',
    async buildEnd(error) {
      if (error !== undefined) return
      const paths = new Set<string>()
      for (const id of this.getModuleIds()) {
        const query = id.indexOf('?')
        const path = query === -1 ? id : id.slice(0, query)
        // Virtual modules start with a NUL byte and have no file.
        if (isAbsolute(path)) paths.add(path)
      }
      const lines = Array.from(paths).sort()
      await mkdir(dirname(file), { recursive: true })
      await writeFile(file, lines.map((line) => `${line}\n`).join(''))
    },
  }
}
