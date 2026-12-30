/* Ecar.factory v2.3 — Guided 5-Step Quiz SPA (HIXO Static & Enterprise Compatible)
 * Zero <form> / <input type="file"> warnings, native browser 12-sheet Ozon & 2-sheet WB XLSX builder!
 */

const MAX_SKUS = 100;
const AUTH_SALT = 'ecar_factory_v2';
const DEFAULT_USERS = [
  { email: 'admin@ecar.agency', name: 'Вадим Суслов (Admin)', role: 'admin', hash: 'fae71386bc8c5c80038b183153f8d91d3483c1900fbe38feb2e8c95e63b1a663' },
  { email: 'kam@ecar.agency', name: 'KAM Менеджер', role: 'user', hash: '7c54b9195b5009a170e56e271fceb49e167a1caa17470d0986d572123694db0f' }
];
const S3_PREVIEW_DEFAULT = 'https://storage.yandexcloud.net/ecar-content/Delivery-Car_KGM_v2/contact_sheet_v2_NFS_8slides.jpg';

// Безопасное хранилище с авто-фоллбэком в память (не падает в sandboxed iframe / HIXO preview / инкогнито!)
const MEM_STORE = {};
const safeLocal = {
  get(k) { try { return window.localStorage.getItem(k); } catch (e) { return MEM_STORE['L_' + k] ?? null; } },
  set(k, v) { MEM_STORE['L_' + k] = String(v); try { window.localStorage.setItem(k, String(v)); } catch (e) {} }
};
const safeSession = {
  get(k) { try { return window.sessionStorage.getItem(k); } catch (e) { return MEM_STORE['S_' + k] ?? null; } },
  set(k, v) { MEM_STORE['S_' + k] = String(v); try { window.sessionStorage.setItem(k, String(v)); } catch (e) {} },
  remove(k) { delete MEM_STORE['S_' + k]; try { window.sessionStorage.removeItem(k); } catch (e) {} }
};

// Встроенный каталог (гарантирует работу даже если fetch('data/catalog.json') недоступен в предпросмотре)
const FALLBACK_CATALOG = {
  categories: [
    {
      id: 'auto_new', name: 'Автомобили новые', ozon_type_id: 970709172, wb_subject: 'Автомобили новые', default_bg: 'nfs_tunnel',
      required_fields: [
        { key: 'brand', label: 'Бренд' }, { key: 'model', label: 'Модель' }, { key: 'trim', label: 'Комплектация' },
        { key: 'year', label: 'Год выпуска' }, { key: 'color', label: 'Цвет кузова' }, { key: 'engine', label: 'Тип двигателя' },
        { key: 'volume_l', label: 'Объём двигателя, л' }, { key: 'hp', label: 'Мощность, л.с.' }, { key: 'kpp', label: 'КПП' },
        { key: 'drive', label: 'Привод' }, { key: 'body', label: 'Тип кузова' }, { key: 'weight_kg', label: 'Вес автомобиля, кг' },
        { key: 'length_mm', label: 'Длина, мм' }, { key: 'width_mm', label: 'Ширина, мм' }, { key: 'height_mm', label: 'Высота, мм' }
      ]
    },
    {
      id: 'auto_parts', name: 'Автозапчасти и автотовары', ozon_type_id: 91500, wb_subject: 'Автозапчасти', default_bg: 'dark_studio',
      required_fields: [
        { key: 'brand', label: 'Бренд' }, { key: 'part_name', label: 'Наименование детали' },
        { key: 'oem_number', label: 'Партномер / Артикул OEM' }, { key: 'compatibility', label: 'Совместимость (марка / модель авто)' },
        { key: 'country', label: 'Страна-изготовитель' }, { key: 'weight_kg', label: 'Вес с упаковкой, кг' },
        { key: 'length_mm', label: 'Длина упаковки, мм' }, { key: 'width_mm', label: 'Ширина упаковки, мм' }, { key: 'height_mm', label: 'Высота упаковки, мм' }
      ]
    }
  ],
  backgrounds: [
    { id: 'nfs_tunnel', name: 'Футуристичный NFS' },
    { id: 'apple_light', name: 'Светлая студия Apple' },
    { id: 'dark_studio', name: 'Тёмный подиум' },
    { id: 'lifestyle_interior', name: 'Реальный автосалон' }
  ],
  template_maps: {}
};

let CATALOG = FALLBACK_CATALOG;
let CURRENT_USER = null;
let STEP = 1;
let QUIZ = { category_id: 'auto_new', marketplace: 'ozon', background_id: 'nfs_tunnel' };
let DROPPED_FILE = null;
let ACTIVE_ORDER_ID = null;

// --- CRC32 & Native Browser ZIP Read/Write ---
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
  let eocd = -1;
  for (let i = u8.length - 22; i >= Math.max(0, u8.length - 65557); i--) {
    if (dv.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
  }
  if (eocd < 0) throw new Error('Некорректный XLSX архив');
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
  const localParts = [], cdParts = [];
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
    ldv.setUint16(6, 0x0800, true);
    ldv.setUint16(8, 8, true);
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

  const out = new Uint8Array(offset + cdSize + 22);
  let pos = 0;
  for (const p of localParts) { out.set(p, pos); pos += p.length; }
  for (const p of cdParts) { out.set(p, pos); pos += p.length; }
  out.set(eocd, pos);
  return out;
}

const xmlEscape = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
function colToIndex(col) {
  let n = 0;
  for (let i = 0; i < col.length; i++) n = n * 26 + (col.charCodeAt(i) - 64);
  return n;
}

// --- SHA-256 Auth (HTTPS + HTTP fallback) ---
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
  for (i = 0; i < ascii.length; i++) words[i >> 2] |= ascii.charCodeAt(i) << (((3 - i) % 4) * 8);
  words[words.length] = (asciiBitLength / maxWord) | 0;
  words[words.length] = asciiBitLength;
  for (j = 0; j < words.length; ) {
    const w = words.slice(j, (j += 16)), oldHash = hash.slice(0);
    for (i = 0; i < 64; i++) {
      const w15 = w[i - 15], w2 = w[i - 2], a = hash[0], e = hash[4];
      const t1 = hash[7] + (rightRotate(e, 6) ^ rightRotate(e, 11) ^ rightRotate(e, 25)) + ((e & hash[5]) ^ (~e & hash[6])) + k[i] +
        (w[i] = i < 16 ? w[i] : (w[i - 16] + (rightRotate(w15, 7) ^ rightRotate(w15, 18) ^ (w15 >>> 3)) + w[i - 7] + (rightRotate(w2, 17) ^ rightRotate(w2, 19) ^ (w2 >>> 10))) | 0);
      const t2 = (rightRotate(a, 2) ^ rightRotate(a, 13) ^ rightRotate(a, 22)) + ((a & hash[1]) ^ (a & hash[2]) ^ (hash[1] & hash[2]));
      hash = [(t1 + t2) | 0].concat(hash);
      hash[4] = (hash[4] + t1) | 0;
      hash.pop();
    }
    for (i = 0; i < 8; i++) hash[i] = (hash[i] + oldHash[i]) | 0;
  }
  for (i = 0; i < 8; i++) for (j = 3; j + 1; j--) {
    const b = (hash[i] >> (j * 8)) & 255;
    result += (b < 16 ? '0' : '') + b.toString(16);
  }
  return result;
}

async function sha256Hex(str) {
  if (typeof crypto !== 'undefined' && crypto.subtle) {
    const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(str));
    return Array.from(new Uint8Array(buf)).map(b => b.toString(16).padStart(2, '0')).join('');
  }
  return sha256Fallback(unescape(encodeURIComponent(str)));
}

function getUsers() {
  try {
    const saved = JSON.parse(safeLocal.get('ef_users') || 'null');
    if (Array.isArray(saved) && saved.length) return saved;
  } catch (e) {}
  safeLocal.set('ef_users', JSON.stringify(DEFAULT_USERS));
  return DEFAULT_USERS;
}

function getOrders() {
  try {
    const saved = JSON.parse(safeLocal.get('ef_orders') || 'null');
    if (Array.isArray(saved)) return saved;
  } catch (e) {}
  const seedSku = normalizeSku({
    brand: 'KGM', model: 'Torres', trim: 'Dream', mod: '1.5T GDI 6AT 4WD (163 л.с.)',
    year: 2026, color: 'Классический белый', weight_kg: 1610, length_mm: 4705, width_mm: 1890, height_mm: 1710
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
    status: 'ready_excel',
    sku_count: 1,
    skus: [seedSku],
    s3_preview_url: S3_PREVIEW_DEFAULT
  }];
  safeLocal.set('ef_orders', JSON.stringify(seed));
  return seed;
}

function saveOrders(list) {
  safeLocal.set('ef_orders', JSON.stringify(list));
  const cnt = document.getElementById('ordersCount');
  if (cnt && CURRENT_USER) {
    const vis = CURRENT_USER.role === 'admin' ? list : list.filter(o => o.user_email === CURRENT_USER.email);
    cnt.textContent = vis.length;
  }
}

// --- SKU Normalization & Missing Check ---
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
  for (const [canon, syns] of Object.entries(COL_SYNONYMS)) if (clean === canon || syns.includes(clean)) return canon;
  return null;
}

function parseMod(s) {
  const u = String(s || '').toUpperCase(), out = {};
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
  return Number.isNaN(f) ? null : (asInt ? Math.round(f) : Math.round(f * 100) / 100);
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
      model = cleaned.split(/\s+/)[0] || titleGuess;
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
    sku.article = String(raw.article || `${brand}_${model}_${sku.trim}_${String(idx).padStart(2, '0')}`).replace(/\s+/g, '_');
    sku.title = `Автомобиль ${brand} ${model} ${sku.trim}${sku.hp ? ` (${sku.hp} л.с.)` : ''}, ${sku.year}, ${sku.color}`.trim();
    sku.annotation = `${brand} ${model} ${sku.trim} (${sku.year}, ${sku.color}). Двигатель: ${sku.engine || '—'}, ${sku.volume_l || '—'} л, ${sku.hp || '—'} л.с., КПП: ${sku.kpp || '—'}, привод: ${sku.drive || '—'}.`;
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
    sku.annotation = `${partName} ${brand} (OEM: ${oem || 'уточняется'}). Совместимость: ${sku.compatibility || 'по VIN в чате'}.`;
  }
  return sku;
}

function computeMissingReport(skus, catId) {
  const cat = CATALOG.categories.find(c => c.id === catId) || CATALOG.categories[0];
  const counts = {}, details = [];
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

// --- Input Parsers ---
function parsePastedOrCsv(text) {
  const lines = text.split(/\r?\n/).map(l => l.trim()).filter(Boolean);
  if (!lines.length) return [];
  const delim = lines[0].includes('\t') ? '\t' : (lines[0].includes(';') ? ';' : ',');
  const firstCols = lines[0].split(delim).map(c => c.trim().replace(/^"|"$/g, ''));
  const mappedHeaders = firstCols.map(mapHeader);
  if (mappedHeaders.filter(Boolean).length >= 2) {
    const rows = [];
    for (let i = 1; i < lines.length; i++) {
      const vals = lines[i].split(delim).map(c => c.trim().replace(/^"|"$/g, ''));
      const item = {};
      mappedHeaders.forEach((h, idx) => { if (h && vals[idx]) item[h] = vals[idx]; });
      if (Object.keys(item).length) rows.push(item);
    }
    return rows;
  }
  // Если просто ввели 1..N названий построчно без заголовков
  return lines.map(l => ({ part_name: l }));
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
      const canon = mapHeader(ch.tagName === 'param' ? ch.getAttribute('name') : ch.tagName);
      if (canon && ch.textContent.trim()) item[canon] = ch.textContent.trim();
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
      const colIdx = colToIndex((cEl.getAttribute('r') || 'A1').replace(/\d+/g, '')) - 1;
      const t = cEl.getAttribute('t');
      const vEl = cEl.querySelector('v');
      const val = t === 's' ? (vEl ? (shared[parseInt(vEl.textContent, 10)] || '') : '') : (t === 'inlineStr' ? (cEl.textContent || '') : (vEl ? vEl.textContent : ''));
      rowArr[colIdx] = String(val).trim();
    });
    if (rowArr.some(Boolean)) matrix.push(rowArr);
  });
  if (!matrix.length) return [];
  let hdrIdx = 0;
  for (let i = 0; i < Math.min(6, matrix.length); i++) if (matrix[i].map(mapHeader).filter(Boolean).length >= 2) { hdrIdx = i; break; }
  const headers = matrix[hdrIdx].map(mapHeader);
  const rows = [];
  for (let i = hdrIdx + 1; i < matrix.length; i++) {
    if (matrix[i].filter(Boolean).length <= 1) continue;
    const item = {};
    headers.forEach((h, idx) => { if (h && matrix[i][idx]) item[h] = matrix[i][idx]; });
    if (Object.keys(item).length) rows.push(item);
  }
  return rows;
}

// --- Official Multi-Sheet XLSX Export (Prices Strictly Empty) ---
function mapSkuToTemplateColumns(s, catId, mp, rowNum, previewUrl) {
  if (catId === 'auto_new' && mp === 'ozon') {
    return {
      '№': rowNum - 4, 'Артикул*': s.article, 'Название товара': s.title, 'НДС, %*': '22',
      'Рассрочка': 'Нет', 'Ускоренный сбор отзывов': 'Нет',
      'ТН ВЭД коды ЕАЭС*': '8703231981 - Автомобили легковые прочие с двигателем внутреннего сгорания',
      'Вес в упаковке, г*': s.weight_kg ? Math.round(s.weight_kg * 1000) : '',
      'Вес товара, г': s.weight_kg ? Math.round(s.weight_kg * 1000) : '',
      'Длина упаковки, мм*': s.length_mm || '', 'Ширина упаковки, мм*': s.width_mm || '', 'Высота упаковки, мм*': s.height_mm || '',
      'Ссылка на главное фото*': previewUrl, 'Бренд*': s.brand, 'Марка автомобиля*': s.brand, 'Модель автомобиля*': s.model,
      'Комплектация автомобиля*': s.ozon_dict_value || `${s.brand} ${s.model} ${s.trim}`, 'Комплектация': s.trim,
      'Кузов автомобиля*': s.body, 'Мощность двигателя, л.с.*': s.hp || '', 'Коробка передач*': s.kpp || '',
      'Цвет товара*': baseColor(s.color), 'Название цвета': s.color, 'Тип*': 'Автомобиль',
      'Аннотация': s.annotation, 'Вид ПТС': 'Электронный (ЭПТС)', 'Тип двигателя': s.engine || '', 'Привод': s.drive || '', 'Руль': 'Левый'
    };
  }
  if (catId === 'auto_new' && mp === 'wb') {
    const dr = String(s.drive || '').toLowerCase();
    return {
      'Артикул продавца': s.article, 'Наименование': s.title.slice(0, 60), 'Категория продавца': 'Автомобили новые',
      'Бренд': s.brand, 'Описание': s.annotation, 'Фото': previewUrl, 'Количество мест (шт.)': 1,
      'Вес (кг)': s.weight_kg || '', 'Вес с упаковкой (кг)': s.weight_kg || '',
      'Длина упаковки': s.length_mm ? Math.round(s.length_mm / 10) : '',
      'Ширина упаковки': s.width_mm ? Math.round(s.width_mm / 10) : '',
      'Высота упаковки': s.height_mm ? Math.round(s.height_mm / 10) : '',
      'Год выпуска': s.year, 'Модельный год': s.year, 'КПП': String(s.kpp || '').toLowerCase(),
      'Комплектация': s.trim, 'Кузов': String(s.body || '').toLowerCase(), 'Модель автомобиля': s.model,
      'Мощность двигателя (л.с.)': s.hp || '', 'Название цвета': s.color, 'Цвет автомобиля': baseColor(s.color),
      'Объем двигателя (л)': s.volume_l || '',
      'Привод': dr.includes('полн') ? 'полный' : dr.includes('задн') ? 'задний' : 'передний', 'Рулевое управление': 'левое'
    };
  }
  if (catId === 'auto_parts' && mp === 'ozon') {
    return {
      '№': rowNum - 4, 'Артикул*': s.article, 'Название товара*': s.title, 'НДС, %*': '22', 'ТН ВЭД коды ЕАЭС*': '8708999709',
      'Вес в упаковке, г*': s.weight_kg ? Math.round(s.weight_kg * 1000) : '',
      'Длина упаковки, мм*': s.length_mm || '', 'Ширина упаковки, мм*': s.width_mm || '', 'Высота упаковки, мм*': s.height_mm || '',
      'Ссылка на главное фото*': previewUrl, 'Бренд*': s.brand, 'Тип*': 'Автозапчасть',
      'Партномер (артикул производителя)*': s.oem_number || '', 'Марка / совместимость': s.compatibility || '',
      'Страна-изготовитель': s.country || '', 'Аннотация': s.annotation
    };
  }
  return {
    'Артикул продавца': s.article, 'Наименование': s.title.slice(0, 60), 'Категория продавца': 'Автозапчасти',
    'Бренд': s.brand, 'Описание': s.annotation, 'Фото': previewUrl, 'Вес с упаковкой (кг)': s.weight_kg || '',
    'Длина упаковки': s.length_mm ? Math.round(s.length_mm / 10) : '',
    'Ширина упаковки': s.width_mm ? Math.round(s.width_mm / 10) : '',
    'Высота упаковки': s.height_mm ? Math.round(s.height_mm / 10) : '',
    'OEM номер': s.oem_number || '', 'Модель автомобиля (совместимость)': s.compatibility || '', 'Страна производства': s.country || ''
  };
}

async function buildOfficialXlsxBytes(order, mp) {
  const tplMeta = CATALOG.template_maps[`${order.category_id}_${mp}`];
  const resp = await fetch(tplMeta.file);
  const entries = await unzipEntries(new Uint8Array(await resp.arrayBuffer()));
  const dec = new TextDecoder('utf-8'), enc = new TextEncoder();
  const sheetEntry = entries.find(e => e.name === 'xl/worksheets/sheet1.xml');
  let xml = dec.decode(sheetEntry.data);
  const rowsXml = order.skus.map((sku, idx) => {
    const rNum = 5 + idx;
    const mapped = mapSkuToTemplateColumns(sku, order.category_id, mp, rNum, order.s3_preview_url || S3_PREVIEW_DEFAULT);
    const cells = [];
    for (const [colHeader, val] of Object.entries(mapped)) {
      const colLetter = tplMeta.cols[colHeader];
      if (!colLetter || val === '' || val === null || val === undefined) continue;
      cells.push({ colLetter, colIdx: colToIndex(colLetter), val });
    }
    cells.sort((a, b) => a.colIdx - b.colIdx);
    return `<row r="${rNum}">` + cells.map(c =>
      (typeof c.val === 'number' && Number.isFinite(c.val))
        ? `<c r="${c.colLetter}${rNum}"><v>${c.val}</v></c>`
        : `<c r="${c.colLetter}${rNum}" t="inlineStr"><is><t>${xmlEscape(c.val)}</t></is></c>`
    ).join('') + `</row>`;
  });
  sheetEntry.data = enc.encode(xml.replace('</sheetData>', rowsXml.join('') + '</sheetData>'));
  return await zipEntries(entries);
}

function triggerDownload(u8, filename, mime) {
  const url = URL.createObjectURL(new Blob([u8], { type: mime }));
  const a = document.createElement('a');
  a.href = url; a.download = filename;
  document.body.appendChild(a); a.click();
  setTimeout(() => { a.remove(); URL.revokeObjectURL(url); }, 1000);
}

async function downloadOrderExcel(orderId) {
  const order = getOrders().find(o => o.id === orderId);
  if (!order) return;
  if (order.marketplace === 'ozon') {
    triggerDownload(await buildOfficialXlsxBytes(order, 'ozon'), `Ozon_order_${order.id}.xlsx`, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
  } else if (order.marketplace === 'wb') {
    triggerDownload(await buildOfficialXlsxBytes(order, 'wb'), `WB_order_${order.id}.xlsx`, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
  } else {
    const zip = await zipEntries([
      { name: `Ozon_order_${order.id}.xlsx`, data: await buildOfficialXlsxBytes(order, 'ozon') },
      { name: `WB_order_${order.id}.xlsx`, data: await buildOfficialXlsxBytes(order, 'wb') }
    ]);
    triggerDownload(zip, `Ozon_WB_order_${order.id}.zip`, 'application/zip');
  }
}

// --- Quiz UX Controller ---
function fillDemo(type) {
  document.getElementById('loginEmail').value = type === 'admin' ? 'admin@ecar.agency' : 'kam@ecar.agency';
  document.getElementById('loginPass').value = type === 'admin' ? 'Admin2026!' : 'Kam2026!';
}

async function doLogin() {
  const errEl = document.getElementById('loginErr');
  errEl.textContent = '';
  try {
    const email = document.getElementById('loginEmail').value.trim().toLowerCase();
    const pass = document.getElementById('loginPass').value;
    if (!email || !pass) { errEl.textContent = 'Введите Email и пароль'; return; }
    const h = await sha256Hex(`${email}:${pass}:${AUTH_SALT}`);
    const found = getUsers().find(u => u.email.toLowerCase() === email && u.hash === h);
    if (!found) { errEl.textContent = 'Неверный email или пароль'; return; }
    safeSession.set('ef_current_user', JSON.stringify(found));
    enterApp(found);
  } catch (err) {
    errEl.textContent = 'Ошибка входа: ' + (err?.message || err);
  }
}

function logout() {
  safeSession.remove('ef_current_user');
  CURRENT_USER = null;
  document.getElementById('appTabs').classList.add('hidden');
  document.getElementById('btnLogout').classList.add('hidden');
  document.getElementById('userEmailLabel').classList.add('hidden');
  document.getElementById('quizView').classList.add('hidden');
  document.getElementById('historyView').classList.add('hidden');
  document.getElementById('adminView').classList.add('hidden');
  document.getElementById('landingView').classList.remove('hidden');
}

function enterApp(user) {
  CURRENT_USER = user;
  document.getElementById('landingView').classList.add('hidden');
  document.getElementById('appTabs').classList.remove('hidden');
  document.getElementById('btnLogout').classList.remove('hidden');
  const lbl = document.getElementById('userEmailLabel');
  lbl.textContent = user.email;
  lbl.classList.remove('hidden');
  if (user.role === 'admin') {
    document.getElementById('tabAdmin').classList.remove('hidden');
    renderUsers();
  }
  saveOrders(getOrders());
  switchTab('quiz', document.querySelector('.nav-tab[data-tab="quiz"]'));
  goToStep(1);
}

function switchTab(tab, btn) {
  document.querySelectorAll('.nav-tab').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
  document.getElementById('quizView').classList.toggle('hidden', tab !== 'quiz');
  document.getElementById('historyView').classList.toggle('hidden', tab !== 'history');
  document.getElementById('adminView').classList.toggle('hidden', tab !== 'admin');
  if (tab === 'history') renderOrdersHistory();
}

function updateSummaryChip() {
  const catLabel = QUIZ.category_id === 'auto_new' ? 'Автомобили' : 'Автозапчасти';
  const mpLabel = QUIZ.marketplace === 'both' ? 'Ozon + WB' : QUIZ.marketplace.toUpperCase();
  document.getElementById('stepSummaryChip').textContent = `${catLabel} · ${mpLabel}`;
}

function pickCategory(catId, el) {
  QUIZ.category_id = catId;
  document.querySelectorAll('#qStep1 .choice-card').forEach(c => c.classList.remove('selected'));
  el.classList.add('selected');
  updateSummaryChip();
}

function pickMp(mp, el) {
  QUIZ.marketplace = mp;
  document.querySelectorAll('#qStep2 .choice-card').forEach(c => c.classList.remove('selected'));
  el.classList.add('selected');
  updateSummaryChip();
}

function pickBg(bg, el) {
  QUIZ.background_id = bg;
  document.querySelectorAll('#qStep3 .choice-card').forEach(c => c.classList.remove('selected'));
  el.classList.add('selected');
}

function goToStep(n) {
  STEP = n;
  for (let i = 1; i <= 5; i++) {
    document.getElementById(`qStep${i}`).classList.toggle('hidden', i !== n);
  }
  document.getElementById('stepCounter').textContent = `Шаг ${n} из 5`;
  document.getElementById('progressBar').style.width = `${n * 20}%`;
  document.getElementById('btnPrev').classList.toggle('hidden', n === 1 || n === 5);
  document.getElementById('quizFooter').classList.toggle('hidden', n === 5);
  document.getElementById('btnNext').textContent = n === 4 ? 'Собрать пакет →' : 'Далее →';
}

function prevStep() {
  if (STEP > 1) goToStep(STEP - 1);
}

async function nextStep() {
  if (STEP < 4) {
    goToStep(STEP + 1);
    return;
  }
  if (STEP === 4) {
    await buildOrderFromQuiz();
  }
}

function startNewQuiz() {
  DROPPED_FILE = null;
  document.getElementById('droppedFileInfo').textContent = '';
  document.getElementById('pasteRows').value = '';
  document.getElementById('step4Err').textContent = '';
  switchTab('quiz', document.querySelector('.nav-tab[data-tab="quiz"]'));
  goToStep(1);
}

function pickFileProgrammatic() {
  const inp = document.createElement('input');
  inp.type = 'file';
  inp.accept = '.csv,.tsv,.xml,.yml,.xlsx';
  inp.onchange = async () => {
    if (inp.files && inp.files[0]) {
      const f = inp.files[0];
      DROPPED_FILE = { name: f.name, bytes: new Uint8Array(await f.arrayBuffer()) };
      document.getElementById('droppedFileInfo').textContent = `✓ Загружен: ${f.name} (${Math.round(f.size / 1024)} КБ)`;
    }
  };
  inp.click();
}

async function buildOrderFromQuiz() {
  const errEl = document.getElementById('step4Err');
  errEl.textContent = '';
  const brand = document.getElementById('skuBrand').value.trim();
  const company = document.getElementById('skuCompany').value.trim();
  if (!brand || !company) {
    errEl.textContent = 'Пожалуйста, заполните Бренд и Дилера / Компанию.';
    return;
  }

  let rawRows = [];
  try {
    if (DROPPED_FILE) {
      const low = DROPPED_FILE.name.toLowerCase();
      if (low.endsWith('.xlsx')) rawRows = await parseXlsxBytes(DROPPED_FILE.bytes);
      else if (low.endsWith('.xml') || low.endsWith('.yml')) rawRows = parseXmlText(new TextDecoder().decode(DROPPED_FILE.bytes));
      else rawRows = parsePastedOrCsv(new TextDecoder().decode(DROPPED_FILE.bytes));
    } else if (document.getElementById('pasteRows').value.trim()) {
      rawRows = parsePastedOrCsv(document.getElementById('pasteRows').value);
    }
  } catch (e) {
    errEl.textContent = 'Не удалось прочитать файл: ' + e.message;
    return;
  }

  if (!rawRows.length) rawRows = [{ part_name: `${brand} Эталон 1` }];
  if (rawRows.length > MAX_SKUS) {
    errEl.textContent = `Лимит одного пакета — до ${MAX_SKUS} SKU (в файле ${rawRows.length}).`;
    return;
  }

  const cat = CATALOG.categories.find(c => c.id === QUIZ.category_id) || CATALOG.categories[0];
  const skus = rawRows.map((r, i) => normalizeSku(r, i + 1, QUIZ.category_id, { brand, company }));
  const orders = getOrders();
  const nextId = orders.length ? Math.max(...orders.map(o => o.id)) + 1 : 1;

  const order = {
    id: nextId,
    user_email: CURRENT_USER.email,
    company,
    marketplace: QUIZ.marketplace,
    category_id: QUIZ.category_id,
    category_name: cat.name,
    sku_title: skus[0].title,
    brand,
    background_id: QUIZ.background_id,
    background_note: document.getElementById('bgNote').value.trim(),
    status: 'approval_1sku',
    sku_count: skus.length,
    skus,
    s3_preview_url: S3_PREVIEW_DEFAULT
  };

  orders.unshift(order);
  saveOrders(orders);
  ACTIVE_ORDER_ID = order.id;
  renderStep5Result();
  goToStep(5);
}

function saveMissingFromStep5(orderId) {
  const orders = getOrders();
  const o = orders.find(x => x.id === orderId);
  if (!o) return;
  const updates = {};
  document.querySelectorAll('#step5FixBox input[data-field]').forEach(inp => {
    if (inp.value.trim()) updates[inp.dataset.field] = inp.value.trim();
  });
  o.skus.forEach(s => {
    for (const [k, v] of Object.entries(updates)) {
      if (['year', 'hp', 'length_mm', 'width_mm', 'height_mm'].includes(k)) s[k] = toNum(v, true) || v;
      else if (['volume_l', 'weight_kg'].includes(k)) s[k] = toNum(v, false) || v;
      else s[k] = v;
    }
  });
  o.status = 'ready_excel';
  saveOrders(orders);
  renderStep5Result();
}

function renderStep5Result() {
  const o = getOrders().find(x => x.id === ACTIVE_ORDER_ID) || getOrders()[0];
  if (!o) return;
  const rep = computeMissingReport(o.skus, o.category_id);
  const dlLabel = o.marketplace === 'both' ? 'Скачать ZIP (Ozon + WB)' : `Скачать официальный Excel (${o.marketplace.toUpperCase()})`;

  document.getElementById('step5Sub').textContent =
    `Заказ #${o.id} · ${o.company} · Распознано позиций: ${o.sku_count} SKU · Эталон для согласования: 1 SKU`;

  let missingHtml = `<div class="alert-ok">✓ Все обязательные поля заполнены (${o.sku_count} SKU). Поле цены оставлено пустым по стандарту.</div>`;
  if (rep.skus_with_missing > 0) {
    const chips = Object.entries(rep.missing_counts_by_field).map(([lbl, cnt]) =>
      `<span class="chip-miss">${lbl} (${cnt} SKU)</span>`
    ).join('');
    const uniq = new Map();
    rep.details.forEach(d => d.missing.forEach(m => uniq.set(m.key, m.label)));
    const inputs = Array.from(uniq.entries()).map(([k, lbl]) =>
      `<input class="inp" data-field="${k}" type="text" placeholder="${lbl}" />`
    ).join('');
    missingHtml = `
      <div class="alert-missing" id="step5FixBox">
        <h4>Подсвечены пустые поля шаблона (${rep.skus_with_missing} из ${rep.total_skus} SKU)</h4>
        <div style="font-size:12.5px; color:#854d0e; margin-bottom:6px">Заполните их здесь — значения сразу попадут в официальный Excel:</div>
        <div>${chips}</div>
        <div class="inline-grid">${inputs}</div>
        <button id="btnApplyMissing" type="button" class="btn btn-purple btn-sm" style="margin-top:12px" onclick="saveMissingFromStep5(${o.id})">Применить ко всем SKU</button>
      </div>
    `;
  }

  const bgTitles = {
    nfs_tunnel: 'Футуристичный NFS',
    apple_light: 'Светлая студия Apple',
    dark_studio: 'Тёмный подиум',
    lifestyle_interior: 'Реальный автосалон'
  };
  const bgNice = bgTitles[o.background_id] || o.background_id;

  document.getElementById('step5Body').innerHTML = `
    <div class="result-preview">
      <a href="${o.s3_preview_url}" target="_blank"><img src="${o.s3_preview_url}" alt="1 SKU Preview" /></a>
      <div>
        <div class="pill-badge" style="margin-bottom:8px">Эталон 1 SKU · ${bgNice}</div>
        <div style="font-size:16px; font-weight:500; margin-bottom:6px">${o.sku_title}</div>
        <div style="font-size:13px; color:var(--muted); margin-bottom:10px">Категория: ${o.category_name} · Площадка: ${o.marketplace.toUpperCase()}</div>
        <button type="button" class="btn btn-soft btn-sm" onclick="goToStep(3)">Сменить фон</button>
      </div>
    </div>
    ${missingHtml}
    <div style="display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; margin-top:22px">
      <button type="button" class="btn btn-soft" onclick="startNewQuiz()">+ Собрать ещё пакет</button>
      <button id="btnDownloadFinal" type="button" class="btn btn-yellow" onclick="downloadOrderExcel(${o.id})">${dlLabel} ↓</button>
    </div>
  `;
}

function openOrderInStep5(id) {
  ACTIVE_ORDER_ID = id;
  switchTab('quiz', document.querySelector('.nav-tab[data-tab="quiz"]'));
  renderStep5Result();
  goToStep(5);
}

function renderOrdersHistory() {
  const all = getOrders();
  const vis = CURRENT_USER.role === 'admin' ? all : all.filter(o => o.user_email === CURRENT_USER.email);
  const box = document.getElementById('ordersList');
  if (!vis.length) {
    box.innerHTML = '<div style="color:var(--muted)">Пакетов пока нет.</div>';
    return;
  }
  box.innerHTML = vis.map(o => {
    const rep = computeMissingReport(o.skus, o.category_id);
    const missTag = rep.skus_with_missing
      ? `<span class="chip-miss" style="margin:0">Пустых полей: ${ Object.keys(rep.missing_counts_by_field).length }</span>`
      : `<span style="color:var(--green); font-size:12.5px; font-weight:500">✓ Все поля заполнены</span>`;
    return `
      <div class="pkg-row">
        <div>
          <div style="font-weight:500; font-size:15.5px">#${o.id} · ${o.sku_title}</div>
          <div style="font-size:13px; color:var(--muted); margin-top:3px">${o.company} · ${o.category_name} · <b>${o.sku_count} SKU</b> · ${o.marketplace.toUpperCase()}</div>
          <div style="margin-top:6px">${missTag}</div>
        </div>
        <div style="display:flex; gap:8px">
          <button type="button" class="btn btn-soft btn-sm" onclick="openOrderInStep5(${o.id})">Открыть</button>
          <button type="button" class="btn btn-yellow btn-sm" onclick="downloadOrderExcel(${o.id})">Скачать Excel ↓</button>
        </div>
      </div>
    `;
  }).join('');
}

function renderUsers() {
  document.getElementById('usersList').innerHTML = getUsers().map(u =>
    `<div style="padding:8px 0; border-bottom:1px solid var(--border)"><b>${u.email}</b> · ${u.name} · ${u.role}</div>`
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
  users.push({ email, name, role, hash: await sha256Hex(`${email}:${pass}:${AUTH_SALT}`) });
  safeLocal.set('ef_users', JSON.stringify(users));
  document.getElementById('newUserEmail').value = '';
  document.getElementById('newUserName').value = '';
  renderUsers();
}

async function boot() {
  const dz = document.getElementById('dropzone');
  if (dz) {
    dz.addEventListener('dragover', e => { e.preventDefault(); dz.classList.add('drag'); });
    dz.addEventListener('dragleave', () => dz.classList.remove('drag'));
    dz.addEventListener('drop', async e => {
      e.preventDefault(); dz.classList.remove('drag');
      const f = e.dataTransfer?.files?.[0];
      if (f) {
        DROPPED_FILE = { name: f.name, bytes: new Uint8Array(await f.arrayBuffer()) };
        document.getElementById('droppedFileInfo').textContent = `✓ Загружен: ${f.name} (${Math.round(f.size / 1024)} КБ)`;
      }
    });
  }
  try {
    const resp = await fetch('./data/catalog.json');
    if (resp.ok) {
      const loaded = await resp.json();
      if (loaded && Array.isArray(loaded.categories)) CATALOG = loaded;
    }
  } catch (e) {}
  updateSummaryChip();
  try {
    const sess = JSON.parse(safeSession.get('ef_current_user') || 'null');
    if (sess && sess.email) enterApp(sess);
  } catch (e) {}
}

boot();
