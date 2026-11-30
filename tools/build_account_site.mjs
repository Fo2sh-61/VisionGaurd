// Bundles @supabase/supabase-js into website/account/vendor/supabase.js (spec 035, T004).
//
//   node tools/build_account_site.mjs <folder that has node_modules with @supabase/supabase-js and esbuild>
//
// Keep that folder OUTSIDE the repository: nothing is installed here. The result is one
// IIFE file exposing window.supabase, so the page needs no CDN at run time. The version is
// written to website/account/vendor/README.txt.
import { createRequire } from 'node:module';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const scratch = resolve(process.argv[2] || '');
if (!process.argv[2]) { console.error('usage: node tools/build_account_site.mjs <scratch folder with node_modules>'); process.exit(1); }
const req = createRequire(join(scratch, 'x.js'));
const esbuild = req('esbuild');
const version = JSON.parse(readFileSync(req.resolve('@supabase/supabase-js/package.json'), 'utf8')).version;
const outDir = join(root, 'website', 'account', 'vendor');
mkdirSync(outDir, { recursive: true });
await esbuild.build({
  stdin: { contents: "import * as s from '@supabase/supabase-js'; globalThis.supabase = s;", resolveDir: scratch },
  bundle: true, minify: true, format: 'iife', platform: 'browser', target: 'es2020',
  banner: { js: `/* @supabase/supabase-js ${version} (MIT), bundled by tools/build_account_site.mjs. Do not edit. */` },
  outfile: join(outDir, 'supabase.js'),
});
writeFileSync(join(outDir, 'README.txt'),
  `supabase.js is @supabase/supabase-js ${version} (MIT licence), bundled by tools/build_account_site.mjs\n` +
  `with esbuild ${req('esbuild/package.json').version} as one IIFE that sets window.supabase. It is served from this site; nothing is loaded from a CDN.\n` +
  `To update: install the new version in a folder outside the repository and run the tool again.\n`);
console.log('supabase-js', version);
