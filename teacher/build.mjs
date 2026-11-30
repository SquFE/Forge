import { stripTypeScriptTypes } from 'node:module';
import { mkdir, readdir, readFile, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const source = fileURLToPath(new URL('./upstream/src/game/', import.meta.url));
const output = fileURLToPath(new URL('./build/', import.meta.url));
for (const name of await readdir(source, { recursive: true })) {
  if (!name.endsWith('.ts')) continue;
  let code = await readFile(join(source, name), 'utf8');
  if (name === 'types.ts') code = code.replace('SIZE = 15;', 'SIZE = 12;');
  if (name === 'lines.ts') code = code.replace('LINE_COUNT = 72;', 'LINE_COUNT = 6 * SIZE - 18;');
  if (name === 'board.ts') code = code.replaceAll('idx(7, 7)', 'idx(SIZE >> 1, SIZE >> 1)');
  if (name === 'eval.ts') code = code.replace('14 - distance', 'SIZE - 1 - distance');
  const js = stripTypeScriptTypes(code, { mode: 'transform' })
    .replace(/(from\s+['"])(\.\.?\/[^'"]+)(['"])/g, '$1$2.mjs$3');
  const dest = join(output, name.replace(/\.ts$/, '.mjs'));
  await mkdir(dirname(dest), { recursive: true });
  await writeFile(dest, js);
}
