// node glb_images.js <file.glb> <out_dir>  -- writes every embedded image and lists which material slot uses it
const fs = require('fs'), path = require('path');
const [file, out] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
const b = fs.readFileSync(file);
const jl = b.readUInt32LE(12);
const g = JSON.parse(b.slice(20, 20 + jl).toString());
const binOff = 20 + jl + 8;
(g.images || []).forEach((im, i) => {
  const bv = g.bufferViews[im.bufferView];
  const data = b.slice(binOff + (bv.byteOffset || 0), binOff + (bv.byteOffset || 0) + bv.byteLength);
  const name = (im.name || 'image' + i).replace(/[^\w.-]/g, '_') + (im.mimeType === 'image/jpeg' ? '.jpg' : '.png');
  fs.writeFileSync(path.join(out, name), data);
  console.log('image', i, name, data.length);
});
(g.materials || []).forEach((m, i) => {
  const t = (o) => o ? `tex${o.index}->img${g.textures[o.index].source}` : '-';
  const p = m.pbrMetallicRoughness || {};
  console.log(`material ${i} ${m.name}: base=${t(p.baseColorTexture)} mr=${t(p.metallicRoughnessTexture)} normal=${t(m.normalTexture)} occl=${t(m.occlusionTexture)} emissive=${t(m.emissiveTexture)} extras=${JSON.stringify(m.extras||{})}`);
});
