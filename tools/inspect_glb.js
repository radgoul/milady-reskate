// Usage: node inspect_glb.js <file.glb>
// Runs the Khronos validator and prints skeleton/mesh/material facts.
const fs = require('fs');
const path = require('path');
const validator = require('gltf-validator');

const file = process.argv[2];
const buf = fs.readFileSync(file);

function parseGlb(b) {
  const jsonLen = b.readUInt32LE(12);
  const json = JSON.parse(b.slice(20, 20 + jsonLen).toString('utf8'));
  let bin = null;
  const off = 20 + jsonLen;
  if (off < b.length) { const binLen = b.readUInt32LE(off); bin = b.slice(off + 8, off + 8 + binLen); }
  return { json, bin };
}

function readAccessor(g, bin, idx) {
  const a = g.accessors[idx];
  const bv = g.bufferViews[a.bufferView];
  const comps = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 }[a.type];
  const out = [];
  const base = (bv.byteOffset || 0) + (a.byteOffset || 0);
  const size = { 5126: 4, 5123: 2, 5121: 1, 5125: 4 }[a.componentType];
  const stride = bv.byteStride || comps * size;
  for (let i = 0; i < a.count; i++) {
    const row = [];
    for (let c = 0; c < comps; c++) {
      const o = base + i * stride + c * size;
      row.push(a.componentType === 5126 ? bin.readFloatLE(o) : a.componentType === 5123 ? bin.readUInt16LE(o) : a.componentType === 5121 ? bin.readUInt8(o) : bin.readUInt32LE(o));
    }
    out.push(row);
  }
  return out;
}

(async () => {
  const report = await validator.validateBytes(new Uint8Array(buf), {
    uri: path.basename(file),
    externalResourceFunction: () => Promise.reject('no external'),
  });
  const s = report.issues;
  console.log(`VALIDATOR: errors=${s.numErrors} warnings=${s.numWarnings} infos=${s.numInfos} hints=${s.numHints}`);
  s.messages.filter(m => m.severity <= 1).slice(0, 15).forEach(m => console.log(`  [${m.severity === 0 ? 'ERR' : 'WARN'}] ${m.code} ${m.pointer || ''} ${m.message}`));
  console.log('generator:', report.info && report.info.generator, '| extensions:', JSON.stringify(report.info && report.info.extensionsUsed));

  const { json: g, bin } = parseGlb(buf);
  console.log(`\nnodes=${g.nodes.length} meshes=${(g.meshes||[]).length} skins=${(g.skins||[]).length} materials=${(g.materials||[]).length} textures=${(g.textures||[]).length} images=${(g.images||[]).length} animations=${(g.animations||[]).length}`);

  (g.materials || []).forEach((m, i) => console.log(`material[${i}] ${m.name} alphaMode=${m.alphaMode || 'OPAQUE'} doubleSided=${!!m.doubleSided} baseTex=${m.pbrMetallicRoughness && m.pbrMetallicRoughness.baseColorTexture ? 'yes' : 'no'} ext=${Object.keys(m.extensions || {}).join(',')}`));
  (g.images || []).forEach((im, i) => console.log(`image[${i}] ${im.name || ''} ${im.mimeType || im.uri}`));

  (g.meshes || []).forEach((m, i) => {
    m.primitives.forEach((p, j) => {
      const pos = g.accessors[p.attributes.POSITION];
      const idx = p.indices != null ? g.accessors[p.indices].count / 3 : '?';
      console.log(`mesh[${i}] ${m.name} prim${j}: verts=${pos.count} tris=${idx} attrs=${Object.keys(p.attributes).join(',')} targets=${(p.targets||[]).length} min=${pos.min.map(v=>v.toFixed(3))} max=${pos.max.map(v=>v.toFixed(3))}`);
    });
  });

  // node tree
  const parent = {};
  g.nodes.forEach((n, i) => (n.children || []).forEach(c => (parent[c] = i)));
  const roots = (g.scenes[g.scene || 0].nodes);
  const lines = [];
  function walk(i, d) {
    const n = g.nodes[i];
    const tags = [];
    if (n.mesh != null) tags.push(`mesh${n.mesh}`);
    if (n.skin != null) tags.push(`skin${n.skin}`);
    if (n.scale) tags.push(`s=${n.scale.map(v=>+v.toFixed(3))}`);
    if (n.rotation) tags.push(`r=${n.rotation.map(v=>+v.toFixed(3))}`);
    if (n.translation) tags.push(`t=${n.translation.map(v=>+v.toFixed(3))}`);
    lines.push(`${'  '.repeat(d)}${i}:${n.name || ''} ${tags.join(' ')}`);
    (n.children || []).forEach(c => walk(c, d + 1));
  }
  roots.forEach(r => walk(r, 0));
  console.log('\nNODE TREE:\n' + lines.join('\n'));

  (g.skins || []).forEach((sk, i) => {
    console.log(`\nskin[${i}] joints=${sk.joints.length} skeleton=${sk.skeleton} ibm=${sk.inverseBindMatrices != null}`);
    console.log('  joints:', sk.joints.map(j => g.nodes[j].name).join(', '));
  });

  // weight usage per joint
  if (bin && g.skins && g.skins.length) {
    const used = new Map();
    g.meshes.forEach(m => m.primitives.forEach(p => {
      if (p.attributes.JOINTS_0 == null) return;
      const J = readAccessor(g, bin, p.attributes.JOINTS_0), W = readAccessor(g, bin, p.attributes.WEIGHTS_0);
      J.forEach((row, v) => row.forEach((j, k) => { if (W[v][k] > 0.001) used.set(j, (used.get(j) || 0) + 1); }));
    }));
    const sk = g.skins[0];
    console.log('\nVERTS INFLUENCED PER JOINT:');
    [...used.entries()].sort((a, b) => a[0] - b[0]).forEach(([j, c]) => console.log(`  ${g.nodes[sk.joints[j]].name}: ${c}`));
    const unused = sk.joints.map((n, j) => j).filter(j => !used.has(j)).map(j => g.nodes[sk.joints[j]].name);
    console.log('  unused joints:', unused.join(', ') || 'none');
  }
})();
