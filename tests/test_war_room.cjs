const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const root = path.join(__dirname, '..', 'docs');
const read = f => fs.readFileSync(path.join(root, f), 'utf8');
const source = read('war-room/values.js');
const values = JSON.parse(source.match(/^window\.ADL_PICK_CHARTS = (.+);\s*$/)[1]);
assert.deepEqual(Object.keys(values), ['ADL','NFC','AFC']);
for (const pair of Object.values(values)) {
  assert.deepEqual(Object.keys(pair), ['current','both']);
  for (const points of Object.values(pair)) {
    assert.equal(points.length,96);
    assert.equal(points[0],1000);
    assert(points.every((v,i) => Number.isInteger(v) && v >= 5 && (!i || v <= points[i-1])));
  }
}
for (const mode of ['current','both']) {
  const gap = values.AFC[mode].map((v,i) => v - values.NFC[mode][i]);
  assert(Math.min(...gap) >= -10 && Math.max(...gap) <= 80);
}
assert.match(read('assets/gm-module-directory.js'),/slug: 'war-room', leagues: \['ADL'\]/);
assert.equal(read('war-room/mfl-embed.html'),read('gameday/mfl-embed.html').replaceAll('gameday','war-room').replaceAll('Gameday','War Room'));
console.log('War Room charts, display ranges, ADL directory and MFL embed passed.');
