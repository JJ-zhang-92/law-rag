"""建索引与查询共用主条号和附条号的语法。"""
import re

_NUMBER = r"(?:[0-9０-９]+|[一二三四五六七八九十百千万零]+)"
_LABEL = rf"第[ \t　]*{_NUMBER}[ \t　]*条(?:[ \t　]*之[ \t　]*{_NUMBER})?"
ARTICLE_HEADER = re.compile(
    rf"^[ \t　]*(?:[-*][ \t　]+|#{{1,6}}[ \t　]*)?(?:\*\*)?({_LABEL})(?:\*\*)?",
    re.MULTILINE,
)
_QUERY = re.compile(rf"第?({_NUMBER})(?:条(?:之({_NUMBER}))?)?")


_CN_NUM = {c: i for i, c in enumerate("零一二三四五六七八九", 0)}


def _cn_to_int(s):
    """中文数字（第X条 的 X）转 int，支持 一/十/百/千 及阿拉伯数字。"""
    s = s.strip()
    if s.isdigit():
        return int(s)
    total, section, num = 0, 0, 0
    unit = {"十": 10, "百": 100, "千": 1000, "万": 10000}
    for ch in s:
        if ch in _CN_NUM:
            num = _CN_NUM[ch]
        elif ch in unit:
            u = unit[ch]
            if u == 10000:
                section = (section + num) * u
                total += section
                section = num = 0
            else:
                if num == 0:
                    num = 1
                section += num * u
                num = 0
        else:
            return None
    return total + section + num


def article_key(value):
    """将“第十条之一”和“第10条之1”都转换为 (10, 1)，主条为 (10, None)。"""
    if type(value) is int:
        return (value, None) if value > 0 else None
    if not isinstance(value, str):
        return None
    match = _QUERY.fullmatch("".join(value.split()))
    if not match:
        return None
    main, suffix = match.groups()
    number = _cn_to_int(main)
    sub = _cn_to_int(suffix) if suffix else None
    if not number or (suffix and not sub):
        return None
    return number, sub
