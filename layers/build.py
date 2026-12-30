"""维护内置 ZM1082 压缩数据：python -m layers.build。普通换图不需要运行。"""

import json
from hashlib import sha256
from io import BytesIO

from PIL import Image

from render import HEIGHT, LAYERS, MARKS, TUBES, WIDTH, WINDOW


def main():
    x, y, w, h = WINDOW
    box = (2*x, 2*y, 2*(x+w), 2*(y+h))
    with Image.open(TUBES / "point.png") as src:
        reference = src.convert("RGBA")
    parts = {}
    for key in [*"0123456789", *MARKS.values()]:
        original = (TUBES / f"{key}.png").read_bytes()
        with Image.open(BytesIO(original)) as src:
            tube = src.convert("RGBA")
        if tube.size != (2*WIDTH, 2*HEIGHT):
            raise ValueError(f"{key} 的单管尺寸不匹配")
        face = tube.crop(box).convert("RGB")
        check = reference.copy()
        check.paste(face, box)
        if check.tobytes() != tube.tobytes():
            raise ValueError(f"{key} 无法无损分层，请检查公共管壳和内框的位置")
        parts[key] = original, face

    index = {}
    for key, (original, face) in parts.items():
        path = LAYERS / f"{key}.png"
        face.save(path, optimize=True)
        index[key] = sha256(original + path.read_bytes()).hexdigest()
    (LAYERS / "index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
