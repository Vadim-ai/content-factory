#!/usr/bin/env python3
"""Ключи кабинетов маркетплейсов из репрайсера (решение CPO 02.11.2026, только чтение).
Источник: веб-приложение Apps Script в таблице «E.Car Репрайсер» (REPRICER_URL + REPRICER_TOKEN в .env),
запасной — локальный экспорт листа «Кабинеты»: Интеграции/state/Кабинеты.csv (колонки как в листе).
Ключи НИКОГДА не печатаются: CLI показывает только маску. Модули (mp_export.py) получают их через get_keys() в памяти процесса.
  python3 cabinets.py <ID_кабинета>   → {"id","dealer","city","mp","client_id":"***1234","api_key":"***abcd","active"}"""
import csv, json, os, sys, urllib.parse, urllib.request
INT = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(INT)

def env():
    e = {}
    for l in open(os.path.join(ROOT, ".env"), encoding="utf-8"):
        if "=" in l and not l.lstrip().startswith("#"): k, v = l.split("=", 1); e[k.strip()] = v.strip()
    return e

def _norm(d):
    mp = str(d.get("mp", "")).strip().lower()
    return {"id": str(d.get("id", "")).strip(), "dealer": d.get("dealer"), "city": d.get("city"),
            "mp": "ozon" if "ozon" in mp or "озон" in mp else ("wb" if mp in ("wb", "вб") or "wild" in mp else mp),
            "client_id": str(d.get("client_id") or "").strip(), "api_key": str(d.get("api_key") or "").strip(), "active": d.get("active"), "brands": d.get("brands")}

def get_keys(cab_id):
    E = env(); cab_id = str(cab_id).strip()
    if E.get("REPRICER_URL") and E.get("REPRICER_TOKEN"):
        q = urllib.parse.urlencode({"id": cab_id, "token": E["REPRICER_TOKEN"]})
        with urllib.request.urlopen(E["REPRICER_URL"] + ("&" if "?" in E["REPRICER_URL"] else "?") + q, timeout=60) as r:
            d = json.loads(r.read().decode("utf-8"))
        if d.get("error"): raise RuntimeError(f"репрайсер: {d['error']} (кабинет {cab_id})")
        k = _norm(d); k["matched"] = d.get("matched")
        if not k["api_key"] or "хранилищ" in k["api_key"]: raise RuntimeError(f"ключ кабинета {cab_id} в хранилище репрайсера не найден (свойства: {d.get('matched')})")
        return k
    p = os.path.join(INT, "state", "Кабинеты.csv")
    if os.path.exists(p):
        for row in csv.reader(open(p, encoding="utf-8-sig")):
            if row and row[0].strip() == cab_id:
                return _norm({"id": row[0], "dealer": row[1], "city": row[2], "mp": row[3], "client_id": row[4], "api_key": row[5],
                              "active": row[6] if len(row) > 6 else "", "brands": row[10] if len(row) > 10 else ""})
        raise RuntimeError(f"кабинет {cab_id} не найден в Кабинеты.csv")
    raise RuntimeError("нет доступа к репрайсеру: заполните REPRICER_URL в .env (см. Интеграции/репрайсер_conveyor.gs)")

def mask(v): return ("***" + v[-4:]) if v else ""

if __name__ == "__main__":
    try:
        k = get_keys(sys.argv[1]); k["client_id"], k["api_key"] = mask(k["client_id"]), mask(k["api_key"]); print(json.dumps(k, ensure_ascii=False, default=str))
    except Exception as ex: print(json.dumps({"error": str(ex)}, ensure_ascii=False)); sys.exit(2)
