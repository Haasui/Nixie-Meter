"""把数字或 JSON 接口里的数值写入脚本旁的 nixie.svg。"""

import argparse
import base64
import json
import re
from decimal import Decimal, InvalidOperation
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "nixie.svg"
TUBES = ROOT / "zm1082"
WIDTH, HEIGHT = 52, 130  # 以半尺寸显示 104×260 的透明单管。
MARKS = {".": "point", "-": "minus", "+": "plus"}


def fetch(url, field):
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "nixie-render"})
    with urlopen(request, timeout=15) as response:
        body = response.read(16 * 1024 * 1024 + 1)
    if len(body) > 16 * 1024 * 1024:
        raise ValueError("接口响应超过 16 MiB")
    # 保留原始的十进制写法，不把 1.200 先转成浮点数。
    value = json.loads(body, parse_int=str, parse_float=str)
    if field:
        for key in field.split("."):
            if isinstance(value, dict) and key in value:
                value = value[key]
            elif isinstance(value, list) and key.isdecimal() and int(key) < len(value):
                value = value[int(key)]
            else:
                raise ValueError(f"找不到字段：{field}")
    return value


def number(value):
    text = value.strip() if isinstance(value, str) else ""
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:[.][0-9]+)?|[.][0-9]+)(?:[eE][+-]?[0-9]+)?", text):
        raise ValueError("需要一个数字，例如 1.048596 或 -007.50")
    if "e" in text.lower():
        n = Decimal(text)
        if n.adjusted() > 256 or n.as_tuple().exponent < -256:
            raise ValueError("指数超出显示范围")
        text = format(n, "f")
    if len(text) > 256:
        raise ValueError("最多显示 256 个字符")
    return text


def render(text):
    images, tubes = {}, []
    width = WIDTH * len(text)
    for slot, char in enumerate(text):
        key = MARKS.get(char, char)
        if key not in images:
            png = (TUBES / f"{key}.png").read_bytes()
            data = base64.b64encode(png).decode("ascii")
            images[key] = (f'<image id="tube-{key}" width="{WIDTH}" height="{HEIGHT}" '
                           f'xlink:href="data:image/png;base64,{data}"/>')
        tubes.append(f'<use x="{slot * WIDTH}" xlink:href="#tube-{key}"/>')
    return "\n".join([
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{width}" height="{HEIGHT}" viewBox="0 0 {width} {HEIGHT}">',
        f"<title>{text}</title>", "<defs>", *images.values(), "</defs>", *tubes, "</svg>", "",
    ]).encode("ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="数字，或返回 JSON 的 HTTP(S) 地址")
    parser.add_argument("field", nargs="?", help="取数字段，例如 data.0.count")
    args = parser.parse_args()
    try:
        value = args.source
        if value.startswith(("https://", "http://")):
            value = fetch(value, args.field)
        elif args.field:
            parser.error("只有接口地址可以指定字段")
        text = number(value)
        svg = render(text)
        if not OUTPUT.exists() or OUTPUT.read_bytes() != svg:
            with TemporaryDirectory(dir=ROOT) as folder:
                temp = Path(folder) / OUTPUT.name
                temp.write_bytes(svg)
                temp.replace(OUTPUT)
        print(f"{text} -> {OUTPUT.name}")
    except (OSError, HTTPException, ValueError, InvalidOperation) as exc:
        parser.exit(1, f"更新失败：{exc}\n")


if __name__ == "__main__":
    main()
