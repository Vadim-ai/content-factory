// E.Car конвейер: выдача ключей ОДНОГО кабинета по ID (только чтение). Версия 2 (02.11.2026):
// ключи у репрайсера лежат в хранилище (ячейка «🔒 в хранилище с …»), поэтому ищем их в свойствах скрипта/документа по ID кабинета.
// Замените ВЕСЬ текст файла conveyor на этот, сохраните (Cmd+S), затем Развертывание → Управление развертываниями → карандаш → «Новая версия» → Развернуть.
const CONVEYOR_TOKEN = 'hN_3bq8EFNONa7GbfuY5fA4y-79ve1mBEPIf-GygrFY';
function doGet(e) {
  const p = (e && e.parameter) || {};
  if (p.token !== CONVEYOR_TOKEN) return out_({error: 'forbidden'});
  const id = String(p.id || '').trim();
  const rows = SpreadsheetApp.getActive().getSheetByName('Кабинеты').getDataRange().getValues();
  let row = null;
  for (let i = 1; i < rows.length; i++) if (String(rows[i][0]).trim() === id) { row = rows[i]; break; }
  if (!row) return out_({error: 'not_found'});
  const res = {id: id, dealer: row[1], city: row[2], mp: row[3], client_id: String(row[4] || '').trim(), api_key: String(row[5] || '').trim(), active: row[6], brands: row[10]};
  if (res.api_key.indexOf('хранилищ') >= 0 || res.api_key.indexOf('🔒') >= 0) {
    const found = {};
    [PropertiesService.getScriptProperties(), PropertiesService.getDocumentProperties()].forEach(function (store) {
      const all = store.getProperties();
      Object.keys(all).forEach(function (k) { if (k.indexOf(id) >= 0) found[k] = all[k]; });
    });
    const names = Object.keys(found);
    res.matched = names;                       // только имена свойств — для диагностики
    let key = names.filter(function (k) { return /key|token|api|ключ|токен/i.test(k); });
    if (!key.length && names.length === 1) key = names;
    if (key.length) {
      let v = found[key[0]];
      try { const j = JSON.parse(v); v = j.api_key || j.apiKey || j.token || j.key || v; if (j.client_id || j.clientId) res.client_id = String(j.client_id || j.clientId); } catch (err) {}
      res.api_key = String(v).trim();
    } else res.api_key = '';
    const cl = names.filter(function (k) { return /client/i.test(k); });
    if (cl.length && !res.client_id) res.client_id = String(found[cl[0]]).trim();
  }
  return out_(res);
}
function out_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
