"""Sums and unit conversion in the search box. Only numbers and known functions are evaluated, never code.

Both English and Turkish ways of writing work: "%18 200", "200'ün %18'i", "5 km kaç mil", "5 km to mi", "karekök(2)".
"""

import ast
import math
import operator
import re

_OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
              ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow}
_FUNCTIONS = {"sqrt": math.sqrt, "karekok": math.sqrt, "karekök": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
              "log": math.log10, "ln": math.log, "log2": math.log2, "abs": abs, "mutlak": abs, "round": round, "yuvarla": round,
              "fact": lambda n: math.factorial(_whole(n)), "faktoriyel": lambda n: math.factorial(_whole(n))}
_CONSTANTS = {"pi": math.pi, "e": math.e}


def _whole(n) -> int:
    if n != int(n) or not 0 <= n <= 170:
        raise ValueError
    return int(n)


def _value(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.Name) and node.id in _CONSTANTS:
        return _CONSTANTS[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        v = _value(node.operand)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
        a, b = _value(node.left), _value(node.right)
        if isinstance(node.op, ast.Pow) and (abs(b) > 1000 or (abs(a) > 1 and abs(b) * math.log10(abs(a) + 1) > 300)):
            raise ValueError  # too big to bother
        return _OPERATORS[type(node.op)](a, b)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCTIONS and not node.keywords and len(node.args) <= 2:
        return _FUNCTIONS[node.func.id](*(_value(a) for a in node.args))
    raise ValueError


def show(v: float, comma: bool = False) -> str:
    if isinstance(v, float):
        v = int(v) if v == int(v) and abs(v) < 1e15 else float(f"{v:.10g}")
    if isinstance(v, int):
        return f"{v:.6e}" if abs(v) >= 10**18 else str(v)
    text = f"{v:.10g}"
    return text.replace(".", ",") if comma else text


def calculate(text: str, language: str = "en") -> tuple[str, str] | None:
    """(the sum, its result), or None when it is not a sum."""
    s = text.strip().lower().rstrip("= ").replace("×", "*").replace("÷", "/").replace("−", "-").replace("^", "**")
    if not s or len(s) > 120 or not re.search(r"\d|pi", s):
        return None
    dot, comma = re.search(r"\d\.\d", s), re.search(r"\d,\d", s)
    if comma and not dot:
        s = re.sub(r"(\d),(\d)", r"\1.\2", s)
    s = re.sub(r"(?<=\d)\s*x\s*(?=[\d(])", "*", s)
    number = r"(\d+(?:\.\d+)?)"
    s = re.sub(rf"^%{number}\s+{number}$", r"\2*\1/100", s)                                      # %18 200
    s = re.sub(rf"^{number}(?:'?[a-zıü]+)?\s+%{number}(?:'?[a-zıü]+)?$", r"\1*\2/100", s)         # 200'ün %18'i
    s = re.sub(rf"^(.+?)\s*([+-])\s*(?:%{number}|{number}%)$", lambda m: f"({m[1]})*(1{m[2]}{m[3] or m[4]}/100)", s)  # 200 + %18
    s = re.sub(rf"(?:%{number}|{number}%)(?!\s*[\d(a-z])", lambda m: f"({m[1] or m[2]}/100)", s)
    if not re.fullmatch(r"[\d\s+\-*/().,%a-zöü]+", s) or re.fullmatch(r"[\d\s.]+", s):
        return None
    if not re.search(r"[+\-*/%(]", s) and s.strip() not in _CONSTANTS:
        return None
    try:
        v = _value(ast.parse(s.strip(), mode="eval").body)
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, TypeError, RecursionError, MemoryError):
        return None
    if isinstance(v, complex) or math.isnan(v) or math.isinf(v):
        return None
    return text.strip().rstrip("= "), show(v, not dot and bool(comma or language == "tr"))


# kind: {unit: (factor, other spellings)}. The keys are what is shown; LABELS gives them in Turkish.
_UNITS = {
    "length": {"mm": (0.001, "milimetre milim millimetre millimeter"), "cm": (0.01, "santimetre santim centimetre centimeter"), "m": (1, "metre meter"),
               "km": (1000, "kilometre kilometer"), "in": (0.0254, "inç inc inch inches ''"), "ft": (0.3048, "fit feet foot ayak"),
               "yd": (0.9144, "yarda yard yards"), "mi": (1609.344, "mil mile miles"), "nmi": (1852, "deniz mili")},
    "weight": {"mg": (1e-6, "miligram milligram"), "g": (0.001, "gram gr"), "kg": (1, "kilogram kilo"), "t": (1000, "ton tonne"),
               "lb": (0.45359237, "libre pound pounds lbs"), "oz": (0.028349523125, "ons ounce ounces")},
    "data": {"bit": (0.125, "bits"), "B": (1, "bayt byte bytes b"), "KB": (1024, "kb kilobayt kilobyte"), "MB": (1024**2, "mb megabayt megabyte"),
             "GB": (1024**3, "gb gigabayt gigabyte"), "TB": (1024**4, "tb terabayt terabyte"), "Mbit": (125000, "mbit megabit")},
    "time": {"ms": (0.001, "milisaniye millisecond"), "s": (1, "sn saniye sec second seconds"), "min": (60, "dk dakika minute minutes"),
             "h": (3600, "saat sa hour hours"), "day": (86400, "gün gun days"), "week": (604800, "hafta weeks"), "year": (31557600, "yıl yil years")},
    "speed": {"km/h": (1 / 3.6, "km/sa kmh"), "m/s": (1, "m/sn"), "mph": (0.44704, "mil/sa"), "knot": (0.514444, "kn knots")},
    "area": {"m²": (1, "m2 metrekare"), "km²": (1e6, "km2 kilometrekare"), "cm²": (1e-4, "cm2"), "dönüm": (1000, "donum decare"),
             "ha": (10000, "hektar hectare"), "ft²": (0.09290304, "ft2"), "acre": (4046.8564224, "akre acres")},
    "volume": {"ml": (0.001, "mililitre millilitre"), "cl": (0.01, "santilitre"), "L": (1, "l lt litre liter"), "m³": (1000, "m3 metreküp"),
               "gal": (3.785411784, "galon gallon gallons"), "cup": (0.2365882365, "fincan cups")},
    "temperature": {"°C": (0, "c celsius santigrat derece"), "°F": (0, "f fahrenheit"), "K": (0, "k kelvin")},
}
LABELS = {"tr": {"in": "inç", "mi": "mil", "nmi": "deniz mili", "t": "ton", "s": "sn", "min": "dk", "h": "saat", "day": "gün", "week": "hafta",
                 "year": "yıl", "km/h": "km/sa", "gal": "galon", "cup": "fincan", "ha": "hektar"}}
_NAMES: dict[str, tuple[str, str]] = {}
for _kind, _units in _UNITS.items():
    for _unit, (_factor, _spellings) in _units.items():
        for _spelling in (_unit.lower(), *_spellings.split()):
            _NAMES.setdefault(_spelling, (_kind, _unit))
_DEFAULT = {"in": "cm", "ft": "m", "yd": "m", "mi": "km", "nmi": "km", "km": "mi", "cm": "in", "m": "ft", "lb": "kg", "oz": "g", "kg": "lb",
            "°F": "°C", "°C": "°F", "K": "°C", "mph": "km/h", "km/h": "mph", "knot": "km/h", "GB": "MB", "MB": "GB", "TB": "GB", "Mbit": "MB",
            "h": "min", "min": "h", "day": "h", "week": "day", "dönüm": "m²", "ha": "dönüm", "acre": "m²", "gal": "L", "cup": "ml"}


def convert(text: str, language: str = "en") -> tuple[str, str] | None:
    """('5 km', '3.106856 mi'), or None when it is not a conversion."""
    s = text.strip().lower().replace("i̇", "i")
    m = re.fullmatch(r"(-?\d+(?:[.,]\d+)?)\s*([^\d\s=][^\s=]*(?: mili)?)(?:\s*(?:=|kaç|kac|to|in|->)?\s*([^\d\s=?]\S*?(?: mili)?)?)?(?:\s*\??)", s)
    if not m:
        return None
    comma = "," in m[1] or (language == "tr" and "." not in m[1])
    amount = float(m[1].replace(",", "."))

    def find(name):
        if not name:
            return None
        name = name.rstrip("?")
        return _NAMES.get(name) or _NAMES.get(re.sub(r"'?(?:ye|ya|e|a|dir|eder|yapar)$", "", name))  # Turkish endings: "mile", "kiloya"

    source = find(m[2])
    if source is None:
        return None
    kind, a = source
    if m[3]:
        target = find(m[3])
        if target is None or target[0] != kind:
            return None
        b = target[1]
    else:
        b = _DEFAULT.get(a)
        if b is None:
            return None
    if kind == "temperature":
        c = amount if a == "°C" else (amount - 32) / 1.8 if a == "°F" else amount - 273.15
        v = c if b == "°C" else c * 1.8 + 32 if b == "°F" else c + 273.15
    else:
        v = amount * _UNITS[kind][a][0] / _UNITS[kind][b][0]
    v = float(f"{v:.7g}")
    label = LABELS.get(language, {})
    return f"{show(amount, comma)} {label.get(a, a)}", f"{show(v, comma)} {label.get(b, b)}"
