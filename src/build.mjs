// Usage: node build.mjs lunyx.html index.html
// Writes a minified copy of the page with the doctype/meta header that static hosts need.
import {minify} from 'html-minifier-terser';
import fs from 'node:fs';
const [,, src='lunyx.html', out='index.html'] = process.argv;
const head = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><style>:root{color-scheme:dark}html,body{margin:0;background:#07070d}[hidden]{display:none!important}img{max-width:100%}</style>';
const html = fs.readFileSync(src, 'utf8');
const min = await minify(html, {
  collapseWhitespace: true, conservativeCollapse: true, removeComments: true,
  minifyCSS: {level: 2}, minifyJS: {compress: {passes: 3, unsafe_math: false}, mangle: {toplevel: false},  format: {comments: false}}
});
fs.writeFileSync(out, head + min);
console.log(src, html.length, '->', out, (head + min).length);
