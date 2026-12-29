// Usage: node src/check.mjs            checks the source
//        node src/check.mjs --built    also checks index.html and zynthra.html against it
// Exits non-zero so a broken or stale build is never published.
import fs from 'node:fs';
import vm from 'node:vm';

const problems = [];
const read = f => fs.existsSync(f) ? fs.readFileSync(f, 'utf8') : '';
const SCRIPT = /<script\b([^>]*)>([\s\S]*?)<\/script>/gi;
const isData = attrs => /type\s*=\s*["']?(application\/json|text\/plain)/i.test(attrs);

function checkScripts(file, html) {
  for (const m of html.matchAll(SCRIPT)) {
    if (isData(m[1])) continue;
    try { new vm.Script(m[2]); }
    catch (e) {
      const line = html.slice(0, m.index).split('\n').length;
      problems.push(`${file}: JavaScript error in the <script> starting on line ${line}: ${e.message}`);
    }
  }
}

const source = read('src/zynthra.html');
if (!source) problems.push('src/zynthra.html is missing or empty');
checkScripts('src/zynthra.html', source);

if (process.argv.includes('--built')) {
  // Every element id in the source page must be present in both builds.
  const markup = source.replace(SCRIPT, '').replace(/<style\b[\s\S]*?<\/style>/gi, '');
  const ids = [...new Set([...markup.matchAll(/\sid="([^"]+)"/g)].map(m => m[1]))];
  if (!ids.length) problems.push('no element ids found in the source, so the builds cannot be compared');
  for (const file of ['index.html', 'zynthra.html']) {
    const html = read(file);
    if (!html) { problems.push(`${file} is missing or empty`); continue; }
    checkScripts(file, html);
    const missing = ids.filter(id => !html.includes(`id="${id}"`));
    if (missing.length) problems.push(`${file} is out of date, missing: ${missing.slice(0, 10).join(', ')}`);
  }
}

if (problems.length) {
  for (const p of problems) console.error(`::error::${p}`);
  process.exit(1);
}
console.log('Checks passed');
