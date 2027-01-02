import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
const read = (file) => JSON.parse(readFileSync(file, "utf8"));
const manifest = read("package.json");
const lock = read("package-lock.json");
assert.equal(lock.lockfileVersion, 3);
for (const group of ["dependencies", "devDependencies"]) {
  assert.deepEqual(lock.packages[""][group], manifest[group]);
  for (const [name, version] of Object.entries(manifest[group])) {
    assert.match(version, /^\d+\.\d+\.\d+$/);
    assert.equal(lock.packages["node_modules/" + name].version, version);
  }
}
for (const [path, item] of Object.entries(lock.packages)) {
  if (!path) continue;
  assert.equal(new URL(item.resolved).origin, "https://registry.npmjs.org");
  assert.match(item.integrity, /^sha512-[a-zA-Z0-9+/]{86}==$/);
}
