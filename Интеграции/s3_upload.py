#!/usr/bin/env python3
"""Загрузка слайдов в S3 (Yandex Object Storage), только стандартная библиотека.
Запуск из корня «Конвейер агентов»:
  python3 "Интеграции/s3_upload.py" "<папка со слайдами>" <префикс>
Печатает JSON {имя файла: публичная ссылка}. Ключи — в .env: S3_ENDPOINT, S3_KEY_ID, S3_SECRET, S3_BUCKET."""
import os, sys, json, hmac, hashlib, datetime, urllib.request, urllib.parse, mimetypes, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
E = {}
for line in open(os.path.join(ROOT, ".env"), encoding="utf-8"):
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.strip().split("=", 1); E[k] = v
ENDPOINT = (E.get("S3_ENDPOINT") or "https://storage.yandexcloud.net").rstrip("/")
REGION = E.get("S3_REGION") or "ru-central1"
HOST = urllib.parse.urlparse(ENDPOINT).netloc
TR = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя", ["a","b","v","g","d","e","e","zh","z","i","y","k","l","m","n","o","p","r","s","t","u","f","kh","ts","ch","sh","sch","","y","","e","yu","ya"]))
def safe(s):
    s = "".join((TR[c.lower()].upper() if c.isupper() else TR[c]) if c.lower() in TR else c for c in s)
    return re.sub(r"[^A-Za-z0-9_.\-/]", "-", s)

def _sign(key, msg): return hmac.new(key, msg.encode(), hashlib.sha256).digest()

def put(local, key):
    if not all(E.get(k) for k in ("S3_KEY_ID", "S3_SECRET", "S3_BUCKET")):
        raise SystemExit("Нет ключей S3 в .env (S3_KEY_ID, S3_SECRET, S3_BUCKET)")
    data = open(local, "rb").read()
    ctype = mimetypes.guess_type(local)[0] or "application/octet-stream"
    now = datetime.datetime.utcnow(); amz = now.strftime("%Y%m%dT%H%M%SZ"); day = now.strftime("%Y%m%d")
    path = "/" + E["S3_BUCKET"] + "/" + urllib.parse.quote(key)
    h = {"host": HOST, "x-amz-acl": "public-read", "x-amz-content-sha256": hashlib.sha256(data).hexdigest(), "x-amz-date": amz, "content-type": ctype}
    signed = ";".join(sorted(h))
    creq = "\n".join(["PUT", path, "", "".join(f"{k}:{h[k]}\n" for k in sorted(h)), signed, h["x-amz-content-sha256"]])
    scope = f"{day}/{REGION}/s3/aws4_request"
    sts = "\n".join(["AWS4-HMAC-SHA256", amz, scope, hashlib.sha256(creq.encode()).hexdigest()])
    k = _sign(_sign(_sign(_sign(("AWS4" + E["S3_SECRET"]).encode(), day), REGION), "s3"), "aws4_request")
    sig = hmac.new(k, sts.encode(), hashlib.sha256).hexdigest()
    h["Authorization"] = f"AWS4-HMAC-SHA256 Credential={E['S3_KEY_ID']}/{scope}, SignedHeaders={signed}, Signature={sig}"
    req = urllib.request.Request(ENDPOINT + path, data=data, method="PUT", headers={kk: vv for kk, vv in h.items() if kk != "host"})
    urllib.request.urlopen(req, timeout=120).read()
    return ENDPOINT + path

if __name__ == "__main__":
    folder, prefix = sys.argv[1], safe(sys.argv[2]).strip("/")
    out = {}
    for name in sorted(os.listdir(folder)):
        if name.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
            out[name] = put(os.path.join(folder, name), f"{prefix}/{safe(name)}")
    print(json.dumps(out, ensure_ascii=False, indent=1))
