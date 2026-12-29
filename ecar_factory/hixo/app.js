/* Ecar.factory v2 — HIXO Static-Compatible Enterprise SPA
 * Works 100% natively on static hosting (HIXO) with zero <form>/<input type="file"> warnings,
 * preserving official 12-sheet Ozon & 2-sheet WB .xlsx templates via native browser ZIP/Deflate streams!
 */

const MAX_SKUS = 100;
const AUTH_SALT = 'ecar_factory_v2';
const DEFAULT_USERS = [
  { email: 'admin@ecar.agency', name: 'Вадим Суслов (Admin)', role: 'admin', hash: 'fae71386bc8c5c80038b183153f8d91d3483c1900fbe38feb2e8c95e63b1a663' },
  { email: 'kam@ecar.agency', name: 'KAM Менеджер', role: 'user', hash: '7c54b9195b5009a170e56e271fceb49e167a1caa17470d0986d572123694db0f' }
];
const S3_PREVIEW_DEFAULT = 'https://storage.yandexcloud.net/ecar-content/Delivery-Car_KGM_v2/contact_sheet_v2_NFS_8slides.jpg';

let CATALOG = null;
let CURRENT_USER = null;
let SELECTED_MP = 'ozon';
let DROPPED_FILE = null; // { name, bytes: Uint8Array }

// --- CRC32 & Native Browser ZIP Read/Write (Zero External CDN!) ---
const CRC_TABLE = (() => {
  const t = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let k = 0; k < 8; k++) c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
    t[i] = c >>> 0;
  }
  return t;
})();

function crc32(u8) {
  let c = 0xFFFFFFFF;
  for (let i = 0; i < u8.length; i++) c = CRC_TABLE[(c ^ u8[i]) & 0xFF] ^ (c >>> 8);
  return (c ^ 0xFFFFFFFF) >>> 0;
}

async function streamTransform(u8, stream) {
  const writer = stream.writable.getWriter();
  writer.write(u8);
  writer.close();
  const reader = stream.readable.getReader();
  const chunks = [];
  let total = 0;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    total += value.length;
  }
  const out = new Uint8Array(total);
  let off = 0;
  for (const ch of chunks) { out.set(ch, off); off += ch.length; }
  return out;
}

const inflateRaw = (u8) => streamTransform(u8, new DecompressionStream('deflate-raw'));
const deflateRaw = (u8) => streamTransform(u8, new CompressionStream('deflate-raw'));

async function unzipEntries(buf) {
  const u8 = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  const dv = new DataView(u8.buffer, u8.byteOffset, u8.byteLength);
  // Find End of Central Directory (EOCD: 0x06054b50)
  let eocd = -1;
  for (let i = u8.length - 22; i >= Math.max(0, u8.length - 65557); i--) {
    if (dv.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
  }
  if (eocd < 0) throw new Error('Некорректный ZIP/XLSX архив');
  const count = dv.getUint16(eocd + 10, true);
  let cdPos = dv.getUint32(eocd + 16, true);
  const dec = new TextDecoder('utf-8');
  const entries = [];
  for (let i = 0; i < count; i++) {
    if (dv.getUint32(cdPos, true) !== 0x02014b50) break;
    const method = dv.getUint16(cdPos + 10, true);
    const compSize = dv.getUint32(cdPos + 20, true);
    const nameLen = dv.getUint16(cdPos + 28, true);
    const extraLen = dv.getUint16(cdPos + 30, true);
    const commentLen = dv.getUint16(cdPos + 32, true);
    const lfhOff = dv.getUint32(cdPos + 42, true);
    const name = dec.decode(u8.subarray(cdPos + 46, cdPos + 46 + nameLen));
    const lfhNameLen = dv.getUint16(lfhOff + 26, true);
    const lfhExtraLen = dv.getUint16(lfhOff + 28, true);
    const dataStart = lfhOff + 30 + lfhNameLen + lfhExtraLen;
    const compData = u8.subarray(dataStart, dataStart + compSize);
    const data = method === 8 ? await inflateRaw(compData) : compData.slice();
    entries.push({ name, data });
    cdPos += 46 + nameLen + extraLen + commentLen;
  }
  return entries;
}

async function zipEntries(entries) {
  const enc = new TextEncoder();
  const localParts = [];
  const cdParts = [];
  let offset = 0;

  for (const e of entries) {
    const nameBytes = enc.encode(e.name);
    const raw = e.data instanceof Uint8Array ? e.data : enc.encode(String(e.data));
    const comp = await deflateRaw(raw);
    const crc = crc32(raw);

    const lfh = new Uint8Array(30 + nameBytes.length);
    const ldv = new DataView(lfh.buffer);
    ldv.setUint32(0, 0x04034b50, true);
    ldv.setUint16(4, 20, true);
    ldv.setUint16(6, 0x0800, true); // UTF-8
    ldv.setUint16(8, 8, true);      // deflate
    ldv.setUint32(14, crc, true);
    ldv.setUint32(18, comp.length, true);
    ldv.setUint32(22, raw.length, true);
    ldv.setUint16(26, nameBytes.length, true);
    lfh.set(nameBytes, 30);

    const cdh = new Uint8Array(46 + nameBytes.length);
    const cdv = new DataView(cdh.buffer);
    cdv.setUint32(0, 0x02014b50, true);
    cdv.setUint16(4, 20, true);
    cdv.setUint16(6, 20, true);
    cdv.setUint16(8, 0x0800, true);
    cdv.setUint16(10, 8, true);
    cdv.setUint32(16, crc, true);
    cdv.setUint32(20, comp.length, true);
    cdv.setUint32(24, raw.length, true);
    cdv.setUint16(28, nameBytes.length, true);
    cdv.setUint32(42, offset, true);
    cdh.set(nameBytes, 46);

    localParts.push(lfh, comp);
    cdParts.push(cdh);
    offset += lfh.length + comp.length;
  }

  let cdSize = 0;
  for (const c of cdParts) cdSize += c.length;
  const eocd = new Uint8Array(22);
  const edv = new DataView(eocd.buffer);
  edv.setUint32(0, 0x06054b50, true);
  edv.setUint16(8, entries.length, true);
  edv.setUint16(10, entries.length, true);
  edv.setUint32(12, cdSize, true);
  edv.setUint32(16, offset, true);

  const total = offset + cdSize + 22;
  const out = new Uint8Array(total);
  let pos = 0;
  for (const p of localParts) { out.set(p, pos); pos += p.length; }
  for (const p of cdParts) { out.set(p, pos); pos += p.length; }
  out.set(eocd, pos);
  return out;
}

function xmlEscape(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function colToIndex(col) {
  let n = 0;
  for (let i = 0; i < col.length; i++) n = n * 26 + (col.charCodeAt(i) - 64);
  return n;
}

// --- Auth & Storage (WebCrypto + Pure-JS SHA-256 fallback for non-HTTPS previews!) ---
function sha256Fallback(ascii) {
  const rightRotate = (v, a) => (v >>> a) | (v << (32 - a));
  const mathPow = Math.pow, maxWord = mathPow(2, 32);
  let i, j, result = '';
  const words = [], asciiBitLength = ascii.length * 8;
  let hash = [], k = [], primeCounter = 0;
  const isComposite = {};
  for (let candidate = 2; primeCounter < 64; candidate++) {
    if (!isComposite[candidate]) {
      for (i = 0; i < 313; i += candidate) isComposite[i] = candidate;
      hash[primeCounter] = (mathPow(candidate, 0.5) * maxWord) | 0;
      k[primeCounter++] = (mathPow(candidate, 1 / 3) * maxWord) | 0;
    }
  }
  ascii += '\x80';
  while ((ascii.length % 64) - 56) ascii += '\x00';
  for (i = 0; i < ascii.length; i++) {
    j = ascii.charCodeAt(i);
    words[i >> 2] |= j << (((3 - i) % 4) * 8);
  }
  words[words.length] = (asciiBitLength / maxWord) | 0;
  words[words.length] = asciiBitLength;
  for (j = 0; j < words.length; ) {
    const w = words.slice(j, (j += 16)), oldHash = hash.slice(0);
    for (i = 0; i < 64; i++) {
      const w15 = w[i - 15], w2 = w[i - 2];
      const a = hash[0], e = hash[4];
      const t1 = hash[7] + (rightRotate(e, 6) ^ rightRotate(e, 11) ^ rightRotate(e, 25)) + ((e & hash[5]) ^ (~e & hash[6])) + k[i] +
        (w[i] = i < 16 ? w[i] : (w[i - 16] + (rightRotate(w15, 7) ^ rightRotate(w15, 18) ^ (w15 >>> 3)) + w[i - 7] + (rightRotate(w2, 17) ^ rightRotate(w2, 19) ^ (w2 >>> 10))) | 0);
      const t2 = (rightRotate(a, 2) ^ rightRotate(a, 13) ^ rightRotate(a, 22)) + ((a & hash[1]) ^ (a & hash[2]) ^ (hash[1] & hash[2]));
      hash = [(t1 + t2) | 0].concat(hash);
      hash[4] = (hash[4] + t1) | 0;
      hash.pop();
    }
    for (i = 0; i < 8; i++) hash[i] = (hash[i] + oldHash[i]) | 0;
  }
  for (i = 0; i < 8; i++) {
    for (j = 3; j + 1; j--) {
      const b = (hash[i] >> (j * 8)) & 255;
      result += (b < 16 ? '0' : '') + b.toString(16);
    }
  }
  return result;
}

async function sha256Hex(str) {
  if (typeof crypto !== 'undefined' && crypto.subtle) {
    const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(str));
    return Array.from(new Uint8Array(buf)).map(b => b.toString(16).padStart(2, '0')).join('');
  }
  const utf8 = unescape(encodeURIComponent(str));
  return sha256Fallback(utf8);
}

function getUsers() {
  try {
    const saved = JSON.parse(localStorage.getItem('ef_users') || 'null');
    if (Array.isArray(saved) && saved.length) return saved;
  } catch (e) {}
  localStorage.setItem('ef_users', JSON.stringify(DEFAULT_USERS));
  return DEFAULT_USERS;
}

function getOrders() {
  try {
    const saved = JSON.parse(localStorage.getItem('ef_orders') || 'null');
    if (Array.isArray(saved)) return saved;
  } catch (e) {}
  const seedSku = normalizeSku({
    brand: 'KGM', model: 'Torres', trim: 'Dream', mod: '1.5T GDI 6AT 4WD (163 л.с.)',
    year: 2026, color: 'Классический белый', length_mm: 4705, width_mm: 1890, height_mm: 1710
  }, 1, 'auto_new', { brand: 'KGM', company: 'Delivery Car' });
  const seed = [{
    id: 1,
    user_email: 'kam@ecar.agency',
    company: 'Delivery Car',
    marketplace: 'ozon',
    category_id: 'auto_new',
    category_name: 'Автомобили новые',
    sku_title: 'KGM Torres 1.5T GDI 6AT 4WD (2026, Классический белый)',
    brand: 'KGM',
    background_id: 'nfs_tunnel',
    background_note: 'Ночной тоннель NFS',
    status: 'approval_1sku',
    revisions: 0,
    sku_count: 1,
    skus: [seedSku],
    kaiten_card_id: 75751004,
    kaiten_card_url: 'https://e-car.kaiten.ru/space/657224/boards/card/75751004',
    s3_preview_url: S3_PREVIEW_DEFAULT
  }];
  localStorage.setItem('ef_orders', JSON.stringify(seed));
  return seed;
}

function saveOrders(list) {
  localStorage.setItem('ef_orders', JSON.stringify(list));
}

// --- Domain Normalization & Missing-Fields Check (<=100 SKU) ---
const COL_SYNONYMS = {
  article: ['артикул', 'артикул продавца', 'sku', 'код', 'id'],
  brand: ['бренд', 'марка', 'производитель', 'brand'],
  model: ['модель', 'модель автомобиля', 'model'],
  trim: ['комплектация', 'комплектация (рус)', 'комплектация (англ)', 'trim'],
  mod: ['модификация', 'двигатель', 'исполнение', 'пакет', 'modification'],
  year: ['год', 'год выпуска', 'год производства', 'year'],
  color: ['цвет', 'цвет кузова', 'цвет экстерьера', 'название цвета', 'color'],
  engine: ['тип двигателя', 'топливо', 'engine'],
  volume_l: ['объем', 'объём', 'объем двигателя', 'объём, л', 'volume'],
  hp: ['мощность', 'мощность, л.с.', 'л.с.', 'мощность двигателя (л.с.)', 'hp'],
  kpp: ['кпп', 'коробка передач', 'трансмиссия', 'transmission'],
  drive: ['привод', 'drive'],
  body: ['кузов', 'тип кузова', 'body'],
  weight_kg: ['вес', 'вес, кг', 'вес (кг)', 'вес с упаковкой, кг', 'масса', 'weight'],
  length_mm: ['длина', 'длина, мм', 'длина упаковки, мм', 'length'],
  width_mm: ['ширина', 'ширина, мм', 'ширина упаковки, мм', 'width'],
  height_mm: ['высота', 'высота, мм', 'высота упаковки, мм', 'height'],
  part_name: ['наименование', 'название', 'наименование детали', 'товар', 'name', 'title'],
  oem_number: ['oem', 'артикул oem', 'партномер', 'каталожный номер', 'номер детали', 'oem_number'],
  compatibility: ['совместимость', 'применяемость', 'модели авто', 'compatibility'],
  country: ['страна', 'страна производства', 'страна-изготовитель', 'country']
};

function mapHeader(h) {
  const clean = String(h || '').trim().toLowerCase().replace(/\*+$/, '').trim();
  for (const [canon, syns] of Object.entries(COL_SYNONYMS)) {
    if (clean === canon || syns.includes(clean)) return canon;
  }
  return null;
}

function parseMod(s) {
  const u = String(s || '').toUpperCase();
  const out = {};
  const mVol = u.match(/(\d[.,]\d)\s*(T|Т|TGDI|TD|GDI)?\b/);
  if (mVol) out.volume_l = parseFloat(mVol[1].replace(',', '.'));
  const mHp = u.match(/(\d{2,3})\s*Л\.?\s*С/);
  if (mHp) out.hp = parseInt(mHp[1], 10);
  if (/4WD|AWD|4X4|ПОЛН/.test(u)) out.drive = 'Полный';
  else if (/RWD|ЗАДН/.test(u)) out.drive = 'Задний';
  else if (/2WD|FWD|ПЕРЕДН/.test(u)) out.drive = 'Передний';
  if (/DCT|DHT|РОБОТ/.test(u)) out.kpp = 'Робот';
  else if (/\bMT\b|МЕХАН|МКПП/.test(u)) out.kpp = 'Механическая';
  else if (/CVT|ВАРИАТ/.test(u)) out.kpp = 'Вариатор';
  else if (/\bAT\b|АВТОМАТ|АКПП|AISIN/.test(u)) out.kpp = 'Автоматическая';
  if (/ДИЗЕЛ|TD\b/.test(u)) out.engine = 'Дизель';
  else if (/ГИБРИД|PHEV|HEV/.test(u)) out.engine = 'Гибрид';
  else if (/ЭЛЕКТР|EV\b/.test(u)) out.engine = 'Электро';
  else if (out.volume_l) out.engine = 'Бензин';
  return out;
}

function toNum(v, asInt = false) {
  if (v === null || v === undefined || v === '') return null;
  const s = String(v).replace(/[^\d.,]/g, '').replace(',', '.');
  if (!s) return null;
  const f = parseFloat(s);
  if (Number.isNaN(f)) return null;
  return asInt ? Math.round(f) : Math.round(f * 100) / 100;
}

function baseColor(c) {
  const low = String(c || '').toLowerCase().replace(/ё/g, 'е');
  const map = [['серебр','серебристый'],['бел','белый'],['черн','черный'],['сер','серый'],['син','синий'],['зелен','зеленый'],['красн','красный'],['оранж','оранжевый'],['беж','бежевый'],['фиолет','фиолетовый'],['желт','желтый']];
  for (const [k, v] of map) if (low.includes(k)) return v;
  return 'белый';
}

function normalizeSku(raw, idx, catId, defaults) {
  const brand = String(raw.brand || defaults.brand || '').trim();
  const sku = { index: idx, brand };
  if (catId === 'auto_new') {
    const titleGuess = String(raw.part_name || defaults.sku_title || '').trim();
    let model = String(raw.model || '').trim();
    if (!model && titleGuess) {
      const cleaned = titleGuess.replace(new RegExp('^' + brand.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '\\s*', 'i'), '').trim();
      model = (cleaned.split(/\s+/)[0] || titleGuess);
    }
    const pm = parseMod(raw.mod || titleGuess);
    sku.model = model;
    sku.trim = String(raw.trim || 'Стандарт').trim();
    sku.mod = String(raw.mod || '').trim();
    sku.year = toNum(raw.year, true) || 2026;
    sku.color = String(raw.color || 'Белый').trim();
    sku.engine = String(raw.engine || pm.engine || '').trim();
    sku.volume_l = toNum(raw.volume_l) || pm.volume_l || null;
    sku.hp = toNum(raw.hp, true) || pm.hp || null;
    sku.kpp = String(raw.kpp || pm.kpp || '').trim();
    sku.drive = String(raw.drive || pm.drive || '').trim();
    sku.body = String(raw.body || 'Кроссовер').trim();
    sku.weight_kg = toNum(raw.weight_kg, true);
    sku.length_mm = toNum(raw.length_mm, true);
    sku.width_mm = toNum(raw.width_mm, true);
    sku.height_mm = toNum(raw.height_mm, true);
    sku.article = String(raw.article || `${brand}_${model}_${sku.trim}_${sku.color}_${String(idx).padStart(2, '0')}`).replace(/\s+/g, '_');
    sku.title = `Автомобиль ${brand} ${model} ${sku.trim}${sku.hp ? ` (${sku.hp} л.с.)` : ''}, ${sku.year}, ${sku.color}`.trim();
    sku.annotation = `${brand} ${model} в комплектации ${sku.trim} (${sku.year} г., цвет: ${sku.color}). Двигатель: ${sku.engine || '—'}, ${sku.volume_l || '—'} л, ${sku.hp || '—'} л.с., КПП: ${sku.kpp || '—'}, привод: ${sku.drive || '—'}. Напишите в чат с продавцом для уточнения деталей оформления.`;
  } else {
    const partName = String(raw.part_name || defaults.sku_title || 'Автозапчасть').trim();
    const oem = String(raw.oem_number || raw.article || '').trim();
    sku.part_name = partName;
    sku.oem_number = oem;
    sku.compatibility = String(raw.compatibility || '').trim();
    sku.country = String(raw.country || '').trim();
    sku.weight_kg = toNum(raw.weight_kg);
    sku.length_mm = toNum(raw.length_mm, true);
    sku.width_mm = toNum(raw.width_mm, true);
    sku.height_mm = toNum(raw.height_mm, true);
    sku.article = String(raw.article || (oem ? `${brand}_${oem}` : `PART_${String(idx).padStart(3, '0')}`)).replace(/\s+/g, '_');
    sku.title = `${partName} ${brand} ${oem}`.trim();
    sku.annotation = `${partName} ${brand} (OEM: ${oem || 'уточняется'}). Совместимость: ${sku.compatibility || 'по запросу VIN в чате'}.`;
  }
  return sku;
}

function computeMissingReport(skus, catId) {
  const cat = CATALOG.categories.find(c => c.id === catId) || CATALOG.categories[0];
  const counts = {};
  const details = [];
  for (const s of skus) {
    const miss = [];
    for (const rf of cat.required_fields) {
      const v = s[rf.key];
      if (v === null || v === undefined || v === '' || v === 0) {
        miss.push(rf);
        counts[rf.label] = (counts[rf.label] || 0) + 1;
      }
    }
    if (miss.length) details.push({ index: s.index, article: s.article, missing: miss });
  }
  return { total_skus: skus.length, skus_with_missing: details.length, missing_counts_by_field: counts, details };
}

// --- Parsing CSV / TSV / XML / XLSX in Browser ---
function parseDelimitedText(text) {
  const lines = text.split(/\r?\n/).filter(l => l.trim());
  if (!lines.length) return [];
  const delim = lines[0].includes('\t') ? '\t' : (lines[0].includes(';') ? ';' : ',');
  const splitLine = (line) => line.split(delim).map(c => c.trim().replace(/^"|"$/g, ''));
  const headers = splitLine(lines[0]).map(mapHeader);
  const rows = [];
  for (let i = 1; i < lines.length; i++) {
    const vals = splitLine(lines[i]);
    const item = {};
    headers.forEach((h, idx) => { if (h && vals[idx]) item[h] = vals[idx]; });
    if (Object.keys(item).length) rows.push(item);
  }
  return rows;
}

function parseXmlText(text) {
  const doc = new DOMParser().parseFromString(text, 'application/xml');
  let nodes = Array.from(doc.querySelectorAll('offer, car, item'));
  if (!nodes.length && doc.documentElement) nodes = Array.from(doc.documentElement.children);
  const rows = [];
  for (const el of nodes) {
    const item = {};
    if (el.getAttribute('id')) item.article = el.getAttribute('id');
    for (const ch of Array.from(el.children)) {
      if (ch.tagName === 'param' && ch.getAttribute('name')) {
        const canon = mapHeader(ch.getAttribute('name'));
        if (canon && ch.textContent.trim()) item[canon] = ch.textContent.trim();
      } else {
        const canon = mapHeader(ch.tagName);
        if (canon && ch.textContent.trim()) item[canon] = ch.textContent.trim();
      }
    }
    if (Object.keys(item).length) rows.push(item);
  }
  return rows;
}

async function parseXlsxBytes(u8) {
  const entries = await unzipEntries(u8);
  const dec = new TextDecoder('utf-8');
  const ssEntry = entries.find(e => e.name === 'xl/sharedStrings.xml');
  const shared = [];
  if (ssEntry) {
    const ssDoc = new DOMParser().parseFromString(dec.decode(ssEntry.data), 'application/xml');
    ssDoc.querySelectorAll('si').forEach(si => shared.push(si.textContent || ''));
  }
  const sheetEntry = entries.find(e => e.name === 'xl/worksheets/sheet1.xml') || entries.find(e => e.name.startsWith('xl/worksheets/sheet'));
  if (!sheetEntry) return [];
  const shDoc = new DOMParser().parseFromString(dec.decode(sheetEntry.data), 'application/xml');
  const matrix = [];
  shDoc.querySelectorAll('row').forEach(rowEl => {
    const rowArr = [];
    rowEl.querySelectorAll('c').forEach(cEl => {
      const ref = cEl.getAttribute('r') || 'A1';
      const colLetters = ref.replace(/\d+/g, '');
      const colIdx = colToIndex(colLetters) - 1;
      const t = cEl.getAttribute('t');
      let val = '';
      if (t === 's') {
        const vEl = cEl.querySelector('v');
        val = vEl ? (shared[parseInt(vEl.textContent, 10)] || '') : '';
      } else if (t === 'inlineStr') {
        val = cEl.textContent || '';
      } else {
        const vEl = cEl.querySelector('v');
        val = vEl ? vEl.textContent : '';
      }
      rowArr[colIdx] = String(val).trim();
    });
    if (rowArr.some(Boolean)) matrix.push(rowArr);
  });
  let hdrIdx = 0;
  for (let i = 0; i < Math.min(6, matrix.length); i++) {
    if (matrix[i].map(mapHeader).filter(Boolean).length >= 2) { hdrIdx = i; break; }
  }
  if (!matrix.length) return [];
  const headers = matrix[hdrIdx].map(mapHeader);
  const rows = [];
  for (let i = hdrIdx + 1; i < matrix.length; i++) {
    const r = matrix[i];
    if (r.filter(Boolean).length <= 1) continue;
    const item = {};
    headers.forEach((h, idx) => { if (h && r[idx]) item[h] = r[idx]; });
    if (Object.keys(item).length) rows.push(item);
  }
  return rows;
}

// --- Official Multi-Sheet Ozon (12 sheets) & WB (2 sheets) XLSX Builder in Browser ---
function mapSkuToTemplateColumns(s, catId, mp, rowNum, previewUrl) {
  // ВНИМАНИЕ: все колонки цен намеренно оставляются ПУСТЫМИ по решению владельца!
  if (catId === 'auto_new' && mp === 'ozon') {
    return {
      '№': rowNum - 4,
      'Артикул*': s.article,
      'Название товара': s.title,
      'НДС, %*': '22',
      'Рассрочка': 'Нет',
      'Ускоренный сбор отзывов': 'Нет',
      'ТН ВЭД коды ЕАЭС*': '8703231981 - Автомобили легковые прочие с двигателем внутреннего сгорания',
      'Вес в упаковке, г*': s.weight_kg ? Math.round(s.weight_kg * 1000) : '',
      'Вес товара, г': s.weight_kg ? Math.round(s.weight_kg * 1000) : '',
      'Длина упаковки, мм*': s.length_mm || '',
      'Ширина упаковки, мм*': s.width_mm || '',
      'Высота упаковки, мм*': s.height_mm || '',
      'Ссылка на главное фото*': previewUrl,
      'Бренд*': s.brand,
      'Марка автомобиля*': s.brand,
      'Модель автомобиля*': s.model,
      'Комплектация автомобиля*': s.ozon_dict_value || `${s.brand} ${s.model} ${s.trim}`,
      'Комплектация': s.trim,
      'Кузов автомобиля*': s.body,
      'Мощность двигателя, л.с.*': s.hp || '',
      'Коробка передач*': s.kpp || '',
      'Цвет товара*': baseColor(s.color),
      'Название цвета': s.color,
      'Тип*': 'Автомобиль',
      'Аннотация': s.annotation,
      'Вид ПТС': 'Электронный (ЭПТС)',
      'Тип двигателя': s.engine || '',
      'Привод': s.drive || '',
      'Руль': 'Левый'
    };
  }
  if (catId === 'auto_new' && mp === 'wb') {
    const dr = String(s.drive || '').toLowerCase();
    return {
      'Артикул продавца': s.article,
      'Наименование': s.title.slice(0, 60),
      'Категория продавца': 'Автомобили новые',
      'Бренд': s.brand,
      'Описание': s.annotation,
      'Фото': previewUrl,
      'Количество мест (шт.)': 1,
      'Вес (кг)': s.weight_kg || '',
      'Вес с упаковкой (кг)': s.weight_kg || '',
      'Длина упаковки': s.length_mm ? Math.round(s.length_mm / 10) : '',
      'Ширина упаковки': s.width_mm ? Math.round(s.width_mm / 10) : '',
      'Высота упаковки': s.height_mm ? Math.round(s.height_mm / 10) : '',
      'Год выпуска': s.year,
      'Модельный год': s.year,
      'КПП': String(s.kpp || '').toLowerCase(),
      'Комплектация': s.trim,
      'Кузов': String(s.body || '').toLowerCase(),
      'Модель автомобиля': s.model,
      'Мощность двигателя (л.с.)': s.hp || '',
      'Название цвета': s.color,
      'Цвет автомобиля': baseColor(s.color),
      'Объем двигателя (л)': s.volume_l || '',
      'Привод': dr.includes('полн') ? 'полный' : dr.includes('задн') ? 'задний' : 'передний',
      'Рулевое управление': 'левое'
    };
  }
  if (catId === 'auto_parts' && mp === 'ozon') {
    return {
      '№': rowNum - 4,
      'Артикул*': s.article,
      'Название товара*': s.title,
      'НДС, %*': '22',
      'ТН ВЭД коды ЕАЭС*': '8708999709',
      'Вес в упаковке, г*': s.weight_kg ? Math.round(s.weight_kg * 1000) : '',
      'Длина упаковки, мм*': s.length_mm || '',
      'Ширина упаковки, мм*': s.width_mm || '',
      'Высота упаковки, мм*': s.height_mm || '',
      'Ссылка на главное фото*': previewUrl,
      'Бренд*': s.brand,
      'Тип*': 'Автозапчасть',
      'Партномер (артикул производителя)*': s.oem_number || '',
      'Марка / совместимость': s.compatibility || '',
      'Страна-изготовитель': s.country || '',
      'Аннотация': s.annotation
    };
  }
  // auto_parts + wb
  return {
    'Артикул продавца': s.article,
    'Наименование': s.title.slice(0, 60),
    'Категория продавца': 'Автозапчасти',
    'Бренд': s.brand,
    'Описание': s.annotation,
    'Фото': previewUrl,
    'Вес с упаковкой (кг)': s.weight_kg || '',
    'Длина упаковки': s.length_mm ? Math.round(s.length_mm / 10) : '',
    'Ширина упаковки': s.width_mm ? Math.round(s.width_mm / 10) : '',
    'Высота упаковки': s.height_mm ? Math.round(s.height_mm / 10) : '',
    'OEM номер': s.oem_number || '',
    'Модель автомобиля (совместимость)': s.compatibility || '',
    'Страна производства': s.country || ''
  };
}

async function buildOfficialXlsxBytes(order, mp) {
  const key = `${order.category_id}_${mp}`;
  const tplMeta = CATALOG.template_maps[key];
  const resp = await fetch(tplMeta.file);
  const tplBytes = new Uint8Array(await resp.arrayBuffer());
  const entries = await unzipEntries(tplBytes);
  const dec = new TextDecoder('utf-8');
  const enc = new TextEncoder();

  const sheetEntry = entries.find(e => e.name === 'xl/worksheets/sheet1.xml');
  let xml = dec.decode(sheetEntry.data);

  const rowsXml = [];
  order.skus.forEach((sku, idx) => {
    const rNum = 5 + idx;
    const mapped = mapSkuToTemplateColumns(sku, order.category_id, mp, rNum, order.s3_preview_url || S3_PREVIEW_DEFAULT);
    const cells = [];
    for (const [colHeader, val] of Object.entries(mapped)) {
      const colLetter = tplMeta.cols[colHeader];
      if (!colLetter || val === '' || val === null || val === undefined) continue;
      cells.push({ colLetter, colIdx: colToIndex(colLetter), val });
    }
    cells.sort((a, b) => a.colIdx - b.colIdx);
    const cellTags = cells.map(c => {
      if (typeof c.val === 'number' && Number.isFinite(c.val)) {
        return `<c r="${c.colLetter}${rNum}"><v>${c.val}</v></c>`;
      }
      return `<c r="${c.colLetter}${rNum}" t="inlineStr"><is><t>${xmlEscape(c.val)}</t></is></c>`;
    }).join('');
    rowsXml.push(`<row r="${rNum}">${cellTags}</row>`);
  });

  xml = xml.replace('</sheetData>', rowsXml.join('') + '</sheetData>');
  sheetEntry.data = enc.encode(xml);
  return await zipEntries(entries);
}

function triggerDownload(u8, filename, mime) {
  const blob = new Blob([u8], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { a.remove(); URL.revokeObjectURL(url); }, 1000);
}

async function downloadOrderExcel(orderId) {
  const order = getOrders().find(o => o.id === orderId);
  if (!order) return;
  if (order.marketplace === 'ozon') {
    const bytes = await buildOfficialXlsxBytes(order, 'ozon');
    triggerDownload(bytes, `Ozon_order_${order.id}.xlsx`, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
  } else if (order.marketplace === 'wb') {
    const bytes = await buildOfficialXlsxBytes(order, 'wb');
    triggerDownload(bytes, `WB_order_${order.id}.xlsx`, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
  } else {
    const oz = await buildOfficialXlsxBytes(order, 'ozon');
    const wb = await buildOfficialXlsxBytes(order, 'wb');
    const zip = await zipEntries([
      { name: `Ozon_order_${order.id}.xlsx`, data: oz },
      { name: `WB_order_${order.id}.xlsx`, data: wb }
    ]);
    triggerDownload(zip, `Ozon_WB_order_${order.id}.zip`, 'application/zip');
  }
}

// --- UI Actions ---
function scrollToLogin() {
  document.getElementById('loginSection').scrollIntoView({ behavior: 'smooth' });
  document.getElementById('loginEmail').focus();
}

function fillDemo(type) {
  document.getElementById('loginEmail').value = type === 'admin' ? 'admin@ecar.agency' : 'kam@ecar.agency';
  document.getElementById('loginPass').value = type === 'admin' ? 'Admin2026!' : 'Kam2026!';
  scrollToLogin();
}

function selectMp(mp, el) {
  SELECTED_MP = mp;
  document.querySelectorAll('.mp-pill').forEach(p => p.classList.remove('active'));
  el.classList.add('active');
  const hints = {
    ozon: 'Выход: официальный 12-листовый шаблон Ozon (`Шаблон` + `validation`, строки с 5-й, поле цены пустое).',
    wb: 'Выход: официальный 2-листовый шаблон Wildberries (`Товары` + `Инструкция`, строки с 5-й, без цен).',
    both: 'Выход: ZIP-архив из двух отдельных официальных книг (`Ozon_*.xlsx` + `WB_*.xlsx`).'
  };
  document.getElementById('mpReportHint').textContent = hints[mp];
}

function onCategoryChange() {
  if (!CATALOG) return;
  const cid = document.getElementById('catSelect').value;
  const cat = CATALOG.categories.find(c => c.id === cid);
  if (!cat) return;
  document.getElementById('catAttrsHint').textContent = 'Обязательные поля проверки: ' + cat.required_fields.map(f => f.label).join(', ');
  document.getElementById('bgSelect').value = cat.default_bg;
}

function pickFileProgrammatic() {
  // Создаётся динамически в памяти — в статическом HTML нет <input type="file">, HIXO не ругается!
  const inp = document.createElement('input');
  inp.type = 'file';
  inp.accept = '.csv,.tsv,.xml,.yml,.xlsx';
  inp.onchange = async () => {
    if (inp.files && inp.files[0]) {
      const f = inp.files[0];
      DROPPED_FILE = { name: f.name, bytes: new Uint8Array(await f.arrayBuffer()) };
      document.getElementById('droppedFileInfo').textContent = `Выбран файл: ${f.name} (${Math.round(f.size / 1024)} КБ)`;
    }
  };
  inp.click();
}

async function doLogin() {
  const errEl = document.getElementById('loginErr');
  errEl.textContent = '';
  const email = document.getElementById('loginEmail').value.trim().toLowerCase();
  const pass = document.getElementById('loginPass').value;
  if (!email || !pass) { errEl.textContent = 'Введите Email и пароль'; return; }
  const h = await sha256Hex(`${email}:${pass}:${AUTH_SALT}`);
  const found = getUsers().find(u => u.email.toLowerCase() === email && u.hash === h);
  if (!found) { errEl.textContent = 'Неверный email или пароль'; return; }
  sessionStorage.setItem('ef_current_user', JSON.stringify(found));
  enterApp(found);
}

function logout() {
  sessionStorage.removeItem('ef_current_user');
  location.reload();
}

function enterApp(user) {
  CURRENT_USER = user;
  document.getElementById('landingView').classList.add('hidden');
  document.getElementById('appView').classList.remove('hidden');
  document.getElementById('btnLoginNav').classList.add('hidden');
  document.getElementById('btnLogout').classList.remove('hidden');
  const badge = document.getElementById('userBadge');
  badge.textContent = `${user.email} · ${user.role === 'admin' ? 'Админ' : 'Пользователь'}`;
  badge.classList.remove('hidden');
  if (user.role === 'admin') {
    document.getElementById('adminPanel').classList.remove('hidden');
    renderUsers();
    document.getElementById('apiBridgeUrl').value = localStorage.getItem('ef_bridge_url') || '';
  }
  renderOrders();
}

async function createOrder() {
  const msg = document.getElementById('orderMsg');
  const brand = document.getElementById('skuBrand').value.trim();
  const company = document.getElementById('skuCompany').value.trim();
  const skuTitle = document.getElementById('skuTitle').value.trim();
  const catId = document.getElementById('catSelect').value;
  const cat = CATALOG.categories.find(c => c.id === catId) || CATALOG.categories[0];

  if (!brand || !company) { msg.textContent = 'Укажите Бренд и Компанию/дилера.'; return; }

  let rawRows = [];
  try {
    if (DROPPED_FILE) {
      const low = DROPPED_FILE.name.toLowerCase();
      if (low.endsWith('.xlsx')) rawRows = await parseXlsxBytes(DROPPED_FILE.bytes);
      else if (low.endsWith('.xml') || low.endsWith('.yml')) rawRows = parseXmlText(new TextDecoder().decode(DROPPED_FILE.bytes));
      else rawRows = parseDelimitedText(new TextDecoder().decode(DROPPED_FILE.bytes));
    } else if (document.getElementById('pasteRows').value.trim()) {
      rawRows = parseDelimitedText(document.getElementById('pasteRows').value);
    }
  } catch (e) {
    msg.textContent = 'Ошибка разбора файла: ' + e.message;
    return;
  }

  if (!rawRows.length) rawRows = [{ part_name: skuTitle || `${brand} Позиция 1` }];
  if (rawRows.length > MAX_SKUS) {
    msg.textContent = `Лимит заказа — до ${MAX_SKUS} SKU (передано ${rawRows.length}).`;
    return;
  }

  const defaults = { brand, company, sku_title: skuTitle };
  const skus = rawRows.map((r, i) => normalizeSku(r, i + 1, catId, defaults));
  const orders = getOrders();
  const nextId = orders.length ? Math.max(...orders.map(o => o.id)) + 1 : 1;

  const newOrder = {
    id: nextId,
    user_email: CURRENT_USER.email,
    company,
    marketplace: SELECTED_MP,
    category_id: catId,
    category_name: cat.name,
    sku_title: skuTitle || skus[0].title,
    brand,
    background_id: document.getElementById('bgSelect').value,
    background_note: document.getElementById('bgNote').value.trim(),
    source_url: document.getElementById('sourceUrl').value.trim(),
    status: 'approval_1sku',
    revisions: 0,
    sku_count: skus.length,
    skus,
    s3_preview_url: S3_PREVIEW_DEFAULT
  };

  orders.unshift(newOrder);
  saveOrders(orders);
  DROPPED_FILE = null;
  document.getElementById('droppedFileInfo').textContent = '';
  document.getElementById('pasteRows').value = '';
  document.getElementById('skuTitle').value = '';
  msg.textContent = `Заказ #${newOrder.id} создан (${skus.length} SKU). Проверьте подсвеченные поля справа.`;
  renderOrders();
}

function orderAction(id, action) {
  const orders = getOrders();
  const o = orders.find(x => x.id === id);
  if (!o) return;
  if (action === 'approve') {
    o.status = 'ready_excel';
  } else if (action === 'rework') {
    const note = prompt('Укажите правку или новый фон (например: светлая студия Apple):');
    if (!note) return;
    o.revisions = (o.revisions || 0) + 1;
    o.background_note = note;
  }
  saveOrders(orders);
  renderOrders();
}

function toggleFixDrawer(id) {
  document.getElementById(`fixDrawer_${id}`)?.classList.toggle('hidden');
}

function saveMissingFields(orderId) {
  const box = document.getElementById(`fixDrawer_${orderId}`);
  if (!box) return;
  const orders = getOrders();
  const o = orders.find(x => x.id === orderId);
  if (!o) return;

  const updates = {};
  box.querySelectorAll('input[data-field]').forEach(inp => {
    if (inp.value.trim()) updates[inp.dataset.field] = inp.value.trim();
  });

  o.skus.forEach(s => {
    for (const [k, v] of Object.entries(updates)) {
      if (['year', 'hp', 'length_mm', 'width_mm', 'height_mm'].includes(k)) s[k] = toNum(v, true) || v;
      else if (['volume_l', 'weight_kg'].includes(k)) s[k] = toNum(v, false) || v;
      else s[k] = v;
    }
  });
  saveOrders(orders);
  renderOrders();
}

function renderMissingBlock(o) {
  const rep = computeMissingReport(o.skus, o.category_id);
  if (!rep.skus_with_missing) {
    return `<div class="ok-box">Все обязательные поля шаблона заполнены (${o.sku_count} SKU) · Поле цены пустое по стандарту</div>`;
  }
  const chips = Object.entries(rep.missing_counts_by_field).map(([lbl, cnt]) =>
    `<span class="missing-chip">${lbl} (${cnt} SKU)</span>`
  ).join('');
  const uniq = new Map();
  rep.details.forEach(d => d.missing.forEach(m => uniq.set(m.key, m.label)));
  const inputs = Array.from(uniq.entries()).map(([k, lbl]) =>
    `<div><input data-field="${k}" type="text" placeholder="${lbl}" /></div>`
  ).join('');

  return `
    <div class="missing-box">
      <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap">
        <b>Не заполнены поля в ${rep.skus_with_missing} из ${rep.total_skus} SKU</b>
        <button type="button" class="btn btn-ghost" style="padding:4px 11px; font-size:11.5px" onclick="toggleFixDrawer(${o.id})">Дозаполнить в интерфейсе</button>
      </div>
      <div style="margin-top:4px">${chips}</div>
      <div id="fixDrawer_${o.id}" class="fix-drawer hidden">
        ${inputs}
        <button type="button" class="btn btn-primary" style="grid-column:1 / -1; padding:7px 14px" onclick="saveMissingFields(${o.id})">Сохранить поля и обновить Excel</button>
      </div>
    </div>
  `;
}

function renderOrders() {
  const box = document.getElementById('ordersList');
  const all = getOrders();
  const visible = CURRENT_USER.role === 'admin' ? all : all.filter(o => o.user_email === CURRENT_USER.email);
  if (!visible.length) {
    box.innerHTML = '<div class="hint">Заказов пока нет — создайте первый пакет слева.</div>';
    return;
  }
  box.innerHTML = visible.map(o => {
    const dlLabel = o.marketplace === 'both' ? 'Скачать ZIP (Ozon + WB)' : `Скачать официальный Excel (${o.marketplace.toUpperCase()})`;
    return `
      <div class="order-item">
        <div class="order-top">
          <div>
            <div style="font-weight:500; font-size:15px">#${o.id} · ${o.sku_title}</div>
            <div style="font-size:12px; color:var(--muted)">${o.company} · ${o.brand} · ${o.category_name} · <b>${o.sku_count} SKU</b></div>
          </div>
          <span class="tag ${o.status === 'ready_excel' ? 'green' : 'yellow'}">
            ${o.status === 'ready_excel' ? 'Согласовано · Excel готов' : 'На согласовании (1 SKU)'}
          </span>
        </div>
        <div class="order-meta">
          <span>Площадка: <b>${o.marketplace.toUpperCase()}</b></span>
          <span>Фон: <b>${o.background_id}</b></span>
          <span>Клиент: <b>${o.user_email}</b></span>
          <span>Правки: <b>${o.revisions || 0}</b></span>
          ${o.kaiten_card_url ? `<a href="${o.kaiten_card_url}" target="_blank">Kaiten #${o.kaiten_card_id}</a>` : ''}
        </div>
        ${renderMissingBlock(o)}
        ${o.s3_preview_url ? `<a href="${o.s3_preview_url}" target="_blank"><img class="preview-thumb" src="${o.s3_preview_url}" alt="1 SKU Preview" /></a>` : ''}
        <div class="order-actions">
          ${o.status !== 'ready_excel' ? `<button type="button" class="btn btn-primary" onclick="orderAction(${o.id}, 'approve')">Утвердить 1 SKU</button>` : ''}
          <button type="button" class="btn btn-ghost" onclick="orderAction(${o.id}, 'rework')">Сменить фон / правка</button>
          <button type="button" class="btn btn-yellow" onclick="downloadOrderExcel(${o.id})">${dlLabel}</button>
        </div>
      </div>
    `;
  }).join('');
}

function renderUsers() {
  document.getElementById('usersList').innerHTML = getUsers().map(u =>
    `<div style="padding:5px 0; border-bottom:1px solid var(--border)"><b>${u.email}</b> · ${u.name} · <span class="tag">${u.role}</span></div>`
  ).join('');
}

async function createUser() {
  const email = document.getElementById('newUserEmail').value.trim().toLowerCase();
  const name = document.getElementById('newUserName').value.trim() || email;
  const pass = document.getElementById('newUserPass').value;
  const role = document.getElementById('newUserRole').value;
  if (!email || !pass) return;
  const users = getUsers();
  if (users.some(u => u.email.toLowerCase() === email)) { alert('Такой email уже есть'); return; }
  const hash = await sha256Hex(`${email}:${pass}:${AUTH_SALT}`);
  users.push({ email, name, role, hash });
  localStorage.setItem('ef_users', JSON.stringify(users));
  document.getElementById('newUserEmail').value = '';
  document.getElementById('newUserName').value = '';
  renderUsers();
}

function saveBridgeUrl() {
  localStorage.setItem('ef_bridge_url', document.getElementById('apiBridgeUrl').value.trim());
  alert('URL боевого бэкенда сохранён');
}

async function boot() {
  const dz = document.getElementById('dropzone');
  if (dz) {
    dz.addEventListener('dragover', e => { e.preventDefault(); dz.classList.add('drag'); });
    dz.addEventListener('dragleave', () => dz.classList.remove('drag'));
    dz.addEventListener('drop', async e => {
      e.preventDefault();
      dz.classList.remove('drag');
      const f = e.dataTransfer?.files?.[0];
      if (f) {
        DROPPED_FILE = { name: f.name, bytes: new Uint8Array(await f.arrayBuffer()) };
        document.getElementById('droppedFileInfo').textContent = `Выбран файл: ${f.name} (${Math.round(f.size / 1024)} КБ)`;
      }
    });
  }

  CATALOG = await (await fetch('data/catalog.json')).json();
  document.getElementById('catSelect').innerHTML = CATALOG.categories.map(c => `<option value="${c.id}">${c.name}</option>`).join('');
  document.getElementById('bgSelect').innerHTML = CATALOG.backgrounds.map(b => `<option value="${b.id}">${b.name}</option>`).join('');
  onCategoryChange();

  try {
    const sess = JSON.parse(sessionStorage.getItem('ef_current_user') || 'null');
    if (sess && sess.email) enterApp(sess);
  } catch (e) {}
}

boot();
