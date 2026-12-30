"""无参数时读取 config.json 并更新 output/；指定数字或接口时只更新脚本旁的 nixie.svg。"""

import argparse
import base64
import json
import re
import sys
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "nixie.svg"
TUBES = ROOT / "zm1082"
LAYERS = ROOT / "layers"
MAX_RESPONSE = 16 * 1024 * 1024
UPDATE_ERRORS = (OSError, HTTPException, ValueError, InvalidOperation, RecursionError)
WIDTH, HEIGHT = 52, 130
WINDOW = (4, 44, 44, 48)  # 内芯的 x、y、宽、高，与常用缩放比例对齐。
MARKS = {".": "point", "-": "minus", "+": "plus"}


def request_json(url):
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "nixie-render"})
    with urlopen(request, timeout=15) as response:
        if response.status == 206:
            raise ValueError("接口只返回了部分内容（HTTP 206）")
        length = None if response.chunked else response.getheader("Content-Length")
        body = response.read(MAX_RESPONSE + 1)
    if len(body) > MAX_RESPONSE:
        raise ValueError("接口响应超过 16 MiB")
    # 限量 read(n) 在提前断开时可能只返回数字前缀，而前缀本身也是合法 JSON。
    if length is not None and len(body) != int(length):
        raise ValueError("接口响应不完整，实际长度与 Content-Length 不符")
    # 保留原始的十进制写法，不把 1.200 先转成浮点数。
    return json.loads(body, parse_int=str, parse_float=str)


def fetch(url, field, responses=None):
    # 同一批次复用接口响应。
    if responses is None:
        responses = {}
    if url not in responses:
        try:
            responses[url] = request_json(url)
        except UPDATE_ERRORS as exc:
            responses[url] = exc
    value = responses[url]
    if isinstance(value, Exception):
        raise ValueError(str(value)) from value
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
        text = format(n, "+f" if text.startswith("+") else "f")
    if len(text) > 256:
        raise ValueError("最多显示 256 个字符")
    return text


def matching_faces(originals):
    """原图和内芯必须同时匹配内置素材，才可以共用管壳。"""
    try:
        index = json.loads((LAYERS / "index.json").read_bytes())
    except (OSError, ValueError):
        return {}
    if not isinstance(index, dict):
        return {}
    faces = {}
    for key, png in originals.items():
        try:
            face = (LAYERS / f"{key}.png").read_bytes()
        except OSError:
            continue
        if sha256(png + face).hexdigest() == index.get(key):
            faces[key] = face
    return faces


def image(key, png, face):
    if face is None:
        bounds = f'width="{WIDTH}" height="{HEIGHT}"'
    else:
        png = face
        x, y, w, h = WINDOW
        bounds = f'x="{x}" y="{y}" width="{w}" height="{h}"'
    data = base64.b64encode(png).decode("ascii")
    return f'<image id="tube-{key}" {bounds} xlink:href="data:image/png;base64,{data}"/>'


def check_name(name):
    if not isinstance(name, str) or not re.fullmatch(r"[\w-]{1,80}", name):
        raise ValueError("图片名和主题名应为 1 到 80 个文字、数字、下划线或短横线，不能带路径")
    if re.fullmatch(r"con|prn|aux|nul|(?:com|lpt)[1-9]", name, re.I):
        raise ValueError(f"不能使用系统保留名称：{name}")


def theme_folder(theme):
    if theme == "zm1082":
        return TUBES
    check_name(theme)
    folder = ROOT / "assets" / theme
    if not folder.is_dir() or folder.resolve() != ROOT.resolve() / "assets" / theme:
        raise ValueError(f"找不到主题，请检查 assets/{theme}/")
    return folder


def render(text, theme="zm1082"):
    folder = theme_folder(theme)
    keys = [MARKS.get(char, char) for char in text]
    originals = {}
    for key in dict.fromkeys(keys):
        path = folder / f"{key}.png"
        if path.is_symlink():
            raise ValueError(f"请使用完整 PNG 文件：{path.name}")
        try:
            originals[key] = path.read_bytes()
        except FileNotFoundError as exc:
            raise FileNotFoundError(f"主题 {theme} 缺少 {path.name}") from exc
    faces = matching_faces(originals) if len(originals) > 1 else {}
    # 仅匹配内置素材的图片可复用底图。
    base = next(iter(faces), None)
    if base is not None:
        del faces[base]
    images = [image(key, png, faces.get(key)) for key, png in originals.items()]
    tubes = []
    width = WIDTH * len(keys)
    for slot, key in enumerate(keys):
        x = slot * WIDTH
        if key in faces:
            tubes.append(f'<use x="{x}" xlink:href="#tube-{base}"/>')
        tubes.append(f'<use x="{x}" xlink:href="#tube-{key}"/>')
    return "\n".join([
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{width}" height="{HEIGHT}" viewBox="0 0 {width} {HEIGHT}">',
        f"<title>{text}</title>", "<defs>", *images, "</defs>", *tubes, "</svg>", "",
    ]).encode("ascii")


def save(svg, path=None):
    if path is None:
        path = OUTPUT
    if path.is_symlink():
        raise ValueError(f"输出文件不能是符号链接：{path.name}")
    try:
        if path.stat().st_size == len(svg) and path.read_bytes() == svg:
            return
    except FileNotFoundError:
        path.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as folder:
        temp = Path(folder) / path.name
        temp.write_bytes(svg)
        temp.replace(path)


def unique_keys(pairs):
    # 同名文件在不同系统上可能互相覆盖，写图前先检查。
    result, seen = {}, set()
    for key, value in pairs:
        if key.casefold() in seen:
            raise ValueError(f"config.json 中名称重复：{key!r}")
        seen.add(key.casefold())
        result[key] = value
    return result


def update(spec, path, responses):
    if not isinstance(spec, dict) or "source" not in spec:
        raise ValueError("每张图都需要填写 source")
    unknown = spec.keys() - {"source", "field", "theme"}
    if unknown:
        raise ValueError(f"不支持的配置项：{sorted(unknown)}")
    source = spec["source"]
    field = spec.get("field", "")
    if isinstance(source, Decimal):
        source = str(source)
    if not isinstance(source, str) or not isinstance(field, str):
        raise ValueError("source 应为数字或接口地址，field 应为字段名")
    value = source.strip()
    if value.startswith(("https://", "http://")):
        value = fetch(value, field, responses)
    elif field:
        raise ValueError("只有接口地址可以指定 field")
    text = number(value)
    save(render(text, spec.get("theme", "zm1082")), path)
    target = path.name if path == OUTPUT else path.relative_to(ROOT).as_posix()
    print(f"{text} -> {target}")


def run_config():
    config = json.loads(
        (ROOT / "config.json").read_bytes(), object_pairs_hook=unique_keys,
        parse_int=Decimal, parse_float=Decimal,
    )
    if not isinstance(config, dict) or not config:
        raise ValueError("请在 config.json 中至少配置一张图片")
    output = ROOT / "output"
    if output.resolve() != ROOT.resolve() / "output":
        raise ValueError("output 必须是项目内的普通目录")
    responses = {}
    failed = False
    for name, spec in config.items():
        try:
            check_name(name)
            update(spec, output / f"{name}.svg", responses)
        except UPDATE_ERRORS as exc:
            failed = True
            print(f"{name!r} 更新失败：{exc}", file=sys.stderr)
    if failed:
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", help="数字，或返回 JSON 的 HTTP(S) 地址")
    parser.add_argument("field", nargs="?", help="取数字段，例如 data.0.count")
    argv = sys.argv[1:]
    # 较早版本的 argparse 会把 -1e3 当作选项。
    if len(argv) == 1 and re.match(r"-[0-9.]", argv[0]):
        argv.insert(0, "--")
    args = parser.parse_args(argv)
    try:
        if args.source is None:
            run_config()
        else:
            update({"source": args.source, "field": args.field or ""}, OUTPUT, {})
    except UPDATE_ERRORS as exc:
        parser.exit(1, f"更新失败：{exc}\n")


if __name__ == "__main__":
    main()
