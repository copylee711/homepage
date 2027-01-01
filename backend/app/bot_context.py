"""Bounded private history and grounded, editable preferences."""

import base64
import io
import json
import re

from fastapi import HTTPException
from PIL import Image, ImageOps


def avatar(value):
    if value == "":
        return ""
    try:
        if not isinstance(value, str) or len(value) > 2_800_000:
            raise ValueError
        header, encoded = value.split(",", 1)
        if header not in (
            "data:image/jpeg;base64",
            "data:image/png;base64",
            "data:image/webp;base64",
        ):
            raise ValueError
        with Image.open(
            io.BytesIO(base64.b64decode(encoded, validate=True)), formats=("PNG", "JPEG", "WEBP")
        ) as im:
            if im.width * im.height > 16_000_000:
                raise ValueError
            small = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGBA"), (160, 160))
            output = io.BytesIO()
            small.save(output, format="WEBP", quality=86)
            return "data:image/webp;base64," + base64.b64encode(output.getvalue()).decode()
    except (ValueError, OSError, Image.DecompressionBombError, SyntaxError):
        raise HTTPException(400, "请选择 2 MB 内的 JPG、PNG 或 WebP 图片") from None


PRIVATE = re.compile(
    r"密钥|验证码|密码|口令|身份证|银行卡|token|secret|password|api[ _-]?key|sk-|@|\d{7,}|不要?记|别记|不保存|临时",
    re.I,
)
TRAILER = "<bot-memory>"
GUIDE = (
    "\n如本次任务中用户本人透露了长期偏好、姓名、惯用术语或工作习惯，"
    '在回答末尾另起一行附加 <bot-memory>["用户原句"]</bot-memory>。'
    "最多两条，只逐字引用本次任务，不得引用选区、历史或敏感信息。没有则不附加。"
)
CATEGORIES = {
    "称呼": r"^(?:我叫|请?叫我|称呼我为?)",
    "语言": r"(?:中文|英文|英语|汉语|日语|法语).{0,6}(?:作答|回答|回复|交流)",
    "语言偏好": r"^(?:我偏好|我喜欢|我习惯)(?:使用|用)?(?:中文|英文|英语|汉语|日语|法语)$",
}


def category(text):
    return next((k for k, v in CATEGORIES.items() if re.search(v, text)), None)


def learn(d, prompt, answer):
    text, tag, raw = answer.partition(TRAILER)
    if not d["memory"] or PRIVATE.search(prompt):
        return text.rstrip()
    candidates = []
    if tag:
        try:
            items = json.loads(raw.split("</bot-memory>")[0])
            if isinstance(items, list):
                candidates = [x for x in items[:2] if isinstance(x, str) and x in prompt]
        except ValueError:
            pass
    for line in re.split(r"[。！；\n!?]", prompt):
        m = re.match(
            r"^\s*(?:请?记住[，,:： ]*|(?=我(?:叫|喜欢|习惯|偏好|常用|希望以后)|以后|今后|请叫我|默认|I prefer |My name is |Always ))(.+)",
            line,
            re.I,
        )
        if m and not line.rstrip().endswith("？"):
            candidates.append(m[1])
    for value in candidates[:2]:
        value = re.sub(r"^(?:请?记住[，,:： ]*)", "", value.strip()).strip(" 。！")
        if not 2 <= len(value) <= 160 or value in d["memories"]:
            continue
        group = category(value)
        for old in list(d["auto"]):
            if group and category(old) == group:
                d["memories"].remove(old)
                d["auto"].remove(old)
        if len(d["memories"]) >= 30:
            if not d["auto"]:
                break
            d["memories"].remove(d["auto"].pop(0))
        d["memories"].append(value)
        d["auto"].append(value)
    return text.rstrip()


def recent(d):
    if not d["context"]:
        return []
    return [
        {"role": role, "content": turn[field][:1000]}
        for turn in d["history"][-4:]
        if not turn.get("archived")
        for role, field in (("user", "prompt"), ("assistant", "answer"))
    ]
