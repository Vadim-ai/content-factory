#!/usr/bin/env python3
"""OpenAI API helpers for E.Car card artwork and marketplace rich content.

Examples:
  python3 "Интеграции/openai_content.py" image --prompt-file prompt.txt --out scene.png
  python3 "Интеграции/openai_content.py" rich --platform ozon --facts facts.json \
      --template "Описание и рич-контент/База знаний/Шаблон rich Ozon.json" --out rich.json
  python3 "Интеграции/openai_content.py" rich --platform wb --facts facts.json \
      --template "Описание и рич-контент/База знаний/Шаблон rich WB.json" --out rich_wb.md

The API key is read from OPENAI_API_KEY in the process environment or the root .env.
No credentials are printed or written to logs.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"
DEFAULT_TEXT_MODEL = "gpt-6.1-sol"
DEFAULT_IMAGE_MODEL = "gpt-image-2.5-sunburst"


def load_env_file() -> None:
    """Load missing environment variables from .env without echoing values."""
    if not ENV_FILE.exists():
        return
    for raw in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if value and value[0:1] in ("'", '"') and value[-1:] == value[0:1]:
            value = value[1:-1]
        if key and value:
            os.environ.setdefault(key, value)


def api_key() -> str:
    load_env_file()
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("Не задан OPENAI_API_KEY: добавьте ключ в корневой .env.")
    return key


def request_json(url: str, payload: dict[str, Any], timeout: int = 240) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Authorization": f"Bearer {api_key()}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1200]
        raise RuntimeError(f"OpenAI API вернул HTTP {exc.code}: {detail}") from None
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Нет соединения с OpenAI API: {exc.reason}") from None


def image_generate(args: argparse.Namespace) -> None:
    model = args.model or os.getenv("OPENAI_IMAGE_MODEL", DEFAULT_IMAGE_MODEL)
    prompt = Path(args.prompt_file).read_text(encoding="utf-8").strip() if args.prompt_file else args.prompt
    if not prompt:
        raise ValueError("Передайте --prompt или --prompt-file.")
    prompt += (
        "\n\nЭто только фон/сцена для рекламной карточки автомобиля. "
        "Не изображай автомобиль, логотипы, текст, цифры, номерные знаки, "
        "плашки или водяные знаки: автомобиль будет наложен отдельно из официального фото. "
        "Оставь спокойную центральную область и не перегружай кадр мелкими деталями."
    )
    result = request_json(
        "https://api.openai.com/v1/images/generations",
        {
            "model": model,
            "prompt": prompt,
            "size": args.size,
            "quality": args.quality,
            "output_format": "png",
        },
        timeout=600,
    )
    items = result.get("data") or []
    if not items or not items[0].get("b64_json"):
        raise RuntimeError("API не вернул изображение в формате b64_json.")
    output = Path(args.out).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(base64.b64decode(items[0]["b64_json"], validate=True))
    print(json.dumps({"saved": str(output), "model": model}, ensure_ascii=False))


def infer_schema(value: Any) -> dict[str, Any]:
    """Build a JSON schema matching the template's shape while leaving values editable."""
    if isinstance(value, dict):
        return {
            "type": "object",
            "properties": {key: infer_schema(item) for key, item in value.items()},
            "required": list(value),
            "additionalProperties": False,
        }
    if isinstance(value, list):
        if not value:
            return {"type": "array", "items": {"type": "string"}}
        return {"type": "array", "items": infer_schema(value[0])}
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, int):
        return {"type": "integer"}
    if isinstance(value, float):
        return {"type": "number"}
    if value is None:
        return {"type": ["string", "null"]}
    return {"type": "string"}


EDITABLE_KEYS = {"content", "data", "alt"}
LOCKED_KEYS = {
    "widgetName", "type", "version", "size", "align", "color", "position",
    "positionMobile", "style", "src", "srcMobile",
}


def validate_and_restore(template: Any, generated: Any, key: str = "") -> Any:
    """Reject structural drift and keep template metadata/media refs unchanged."""
    if isinstance(template, dict):
        if not isinstance(generated, dict) or template.keys() != generated.keys():
            raise ValueError("GPT изменил структуру Rich Ozon; результат не записан.")
        return {
            k: (template[k] if k in LOCKED_KEYS else validate_and_restore(template[k], generated[k], k))
            for k in template
        }
    if isinstance(template, list):
        if not isinstance(generated, list) or len(template) != len(generated):
            raise ValueError("GPT изменил число элементов шаблона Rich Ozon; результат не записан.")
        return [validate_and_restore(a, b, key) for a, b in zip(template, generated)]
    if key in EDITABLE_KEYS:
        if isinstance(template, list):
            if not isinstance(generated, list) or not all(isinstance(x, str) for x in generated):
                raise ValueError("Ожидался текстовый список Rich Ozon; результат не записан.")
            return generated
        if not isinstance(generated, str):
            raise ValueError("Ожидался текст Rich Ozon; результат не записан.")
        return generated
    if type(template) is not type(generated):
        raise ValueError("GPT изменил тип поля шаблона Rich Ozon; результат не записан.")
    return template


def response_text(response: dict[str, Any]) -> str:
    for item in response.get("output", []):
        if item.get("type") == "message":
            for part in item.get("content", []):
                if part.get("type") == "output_text":
                    return part.get("text", "")
    raise RuntimeError("Responses API не вернул текстовый ответ.")


def rich_generate(args: argparse.Namespace) -> None:
    model = args.model or os.getenv("OPENAI_TEXT_MODEL", DEFAULT_TEXT_MODEL)
    facts_path, template_path, output = map(lambda p: Path(p).expanduser().resolve(), (args.facts, args.template, args.out))
    facts = json.loads(facts_path.read_text(encoding="utf-8"))
    template_text = template_path.read_text(encoding="utf-8")
    system = (
        "Ты выпускающий редактор Rich-контента карточек автомобилей для маркетплейсов РФ. "
        "Используй только факты из входного facts JSON. Не добавляй характеристики, обещания, "
        "цифры и условия, которых там нет. Запрещены цены, скидки, телефоны, адреса, сайты, "
        "ссылки, QR, слова «лучший», «№1», «самый», неподтверждённые отзывы и подарки. "
        "УТП должны относиться именно к указанной комплектации. Призыв — только написать в чат. "
        "Сохраняй все идентификаторы виджетов, стили, порядок блоков и ссылки на изображения из шаблона."
    )
    if args.platform == "ozon":
        template = json.loads(template_text)
        schema = infer_schema(template)
        prompt = (
            "Заполни текстовые поля шаблона Rich Ozon фактами из facts JSON. "
            "Верни объект той же структуры и с тем же количеством элементов. "
            "Меняй только строки текста в полях content, data и alt. "
            "Не меняй widgetName, type, version, style, position, src и srcMobile. "
            "Не оставляй фигурные скобки-шаблоны.\n\nFACTS:\n"
            + json.dumps(facts, ensure_ascii=False)
            + "\n\nTEMPLATE:\n"
            + template_text
        )
        fmt = {"type": "json_schema", "name": "ozon_rich_content", "strict": True, "schema": schema}
    else:
        prompt = (
            "Подготовь текстовый план Rich WB по шаблону, используя только факты из facts JSON. "
            "Сохрани заголовки и порядок разделов шаблона, подписи к картинкам оставь привязанными "
            "к тем же слайдам. Верни готовый Markdown в поле rich_content.\n\nFACTS:\n"
            + json.dumps(facts, ensure_ascii=False)
            + "\n\nTEMPLATE:\n"
            + template_text
        )
        fmt = {
            "type": "json_schema", "name": "wb_rich_content", "strict": True,
            "schema": {"type": "object", "properties": {"rich_content": {"type": "string"}},
                       "required": ["rich_content"], "additionalProperties": False},
        }
    response = request_json(
        "https://api.openai.com/v1/responses",
        {
            "model": model,
            "instructions": system,
            "input": prompt,
            "text": {"format": fmt},
            "store": False,
        },
    )
    text = response_text(response)
    if args.platform == "ozon":
        generated = json.loads(text)
        final = validate_and_restore(template, generated)
        rendered = json.dumps(final, ensure_ascii=False, indent=1) + "\n"
    else:
        generated = json.loads(text)
        rendered = generated["rich_content"].rstrip() + "\n"
        missing = [line for line in template_text.splitlines() if line.startswith("#") and line not in rendered]
        if missing:
            raise ValueError("GPT потерял заголовки/структуру Rich WB; результат не записан.")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(rendered, encoding="utf-8")
    print(json.dumps({"saved": str(output), "platform": args.platform, "model": model}, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(description="OpenAI API: изображения для карточек и Rich-контент WB/Ozon")
    sub = parser.add_subparsers(dest="command", required=True)
    image = sub.add_parser("image", help="создать фон/сцену (без автомобиля и надписей)")
    image.add_argument("--prompt")
    image.add_argument("--prompt-file")
    image.add_argument("--out", required=True)
    image.add_argument("--model")
    image.add_argument("--size", default="1024x1536")
    image.add_argument("--quality", default="high", choices=("low", "medium", "high", "xhigh", "max"))
    image.set_defaults(run=image_generate)
    rich = sub.add_parser("rich", help="сгенерировать Rich Ozon JSON или Rich WB Markdown")
    rich.add_argument("--platform", choices=("ozon", "wb"), required=True)
    rich.add_argument("--facts", required=True, help="JSON с подтверждёнными фактами по одной позиции")
    rich.add_argument("--template", required=True, help="шаблон Rich соответствующей площадки")
    rich.add_argument("--out", required=True)
    rich.add_argument("--model")
    rich.set_defaults(run=rich_generate)
    args = parser.parse_args()
    try:
        args.run(args)
    except Exception as exc:
        print(f"Ошибка OpenAI content: {exc}", file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
