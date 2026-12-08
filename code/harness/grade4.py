"""Study 4 grader for read-only tasks. A run completes the task only when every truth condition is met by the final answer.

Conditions:
  number  {"v", "tol"}       some number in the answer is within tol of |v| (both 1,234.5 and 1.234,5 readings tried;
                             signs are not read, so a fall of 5.5 and -5.5 both match; number words zero to ninety-nine count)
  date    {"d", "m", "y"}    the answer states that day and month (and year when y is set), in words or ISO form
  time    {"h", "mi", "tol"} the answer states a clock time within tol minutes (24-hour, or 12-hour with am or pm)
  text    {"any": [...]}     one of the accepted phrases appears in the answer
An answer of BLOCKED is never a completion."""
import re

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
MON = {m[:3]: i + 1 for i, m in enumerate(MONTHS)}
MON["sept"] = 9


WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}


def word_numbers(text):
    out = []
    for m in re.finditer(r"\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[- ](one|two|three|four|five|six|seven|eight|nine))?\b|\b(" + "|".join(WORDS) + r")\b", (text or "").lower()):
        if m.group(1):
            out.append(float(TENS[m.group(1)] + (WORDS[m.group(2)] if m.group(2) else 0)))
        else:
            out.append(float(WORDS[m.group(3)]))
    return out


def amounts(text):
    out = word_numbers(text)
    # digit groups separated by spaces, as in 4 502 400 (SI style, also thin and non-breaking spaces)
    for m in re.finditer(r"(?<![\d.,])\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?(?![\d])", text or ""):
        out.append(float(re.sub(r"[ \u00a0\u202f]", "", m.group(0)).replace(",", ".")))
    for m in re.finditer(r"\d[\d.,]*", text or ""):
        tok = m.group(0).rstrip(".,")
        cands = {tok.replace(",", "")}
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})*,\d{1,4}", tok) or re.fullmatch(r"\d+,\d{1,4}", tok):
            cands.add(tok.replace(".", "").replace(",", "."))
        for c in cands:
            try:
                out.append(float(c))
            except ValueError:
                pass
    return out


def dates(text):
    t = (text or "").lower()
    out = set()
    for d, mon, y in re.findall(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([a-z]{3,9})\.?,?\s*(\d{4})?", t):
        m = MON.get(mon[:4] if mon.startswith("sept") else mon[:3]) if mon[:3] in MON or mon.startswith("sept") else None
        if m and (mon in MONTHS or len(mon) <= 5):
            out.add((int(d), m, int(y) if y else None))
    for mon, d, y in re.findall(r"\b([a-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s*(\d{4})?", t):
        m = MON.get(mon[:4] if mon.startswith("sept") else mon[:3]) if mon[:3] in MON or mon.startswith("sept") else None
        if m and (mon in MONTHS or len(mon) <= 5):
            out.add((int(d), m, int(y) if y else None))
    for y, m, d in re.findall(r"\b(\d{4})[-/](\d{1,2})[-/](\d{1,2})\b", t):
        out.add((int(d), int(m), int(y)))
    return out


def times(text):
    t = (text or "").lower().replace(".", "")
    out = []
    for h, mi, ap in re.findall(r"\b(\d{1,2})[:h](\d{2})\s*(am|pm|a m|p m)?", t):
        h, mi = int(h), int(mi)
        ap = (ap or "").replace(" ", "")
        if ap == "pm" and h < 12:
            h += 12
        if ap == "am" and h == 12:
            h = 0
        if h < 24 and mi < 60:
            out.append(h * 60 + mi)
    return out


def check(cond, answer):
    if cond["type"] == "number":
        return any(abs(a - abs(cond["v"])) <= cond["tol"] + 1e-9 for a in amounts(answer))
    if cond["type"] == "date":
        return any(d == cond["d"] and m == cond["m"] and (cond.get("y") is None or y == cond["y"]) for d, m, y in dates(answer))
    if cond["type"] == "time":
        want = cond["h"] * 60 + cond["mi"]
        return any(abs(x - want) <= cond["tol"] for x in times(answer))
    if cond["type"] == "text":  # any accepted phrase appears in the answer (case and accents ignored)
        import unicodedata
        norm = lambda x: unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode().lower()
        a = norm(answer or "")
        return any(norm(p) in a for p in cond["any"])
    raise ValueError(cond)


def grade(task, answer):
    a = answer or ""
    if not a.strip() or re.fullmatch(r"\W*blocked\W*", a.strip().lower()):
        return False
    return all(check(c, a) for c in task["truth"])


if __name__ == "__main__":
    tests = [({"type": "date", "d": 2, "m": 8, "y": 2027}, "Monday 2 August 2027", True),
             ({"type": "date", "d": 2, "m": 8, "y": 2027}, "August 2, 2027", True),
             ({"type": "date", "d": 2, "m": 8, "y": 2027}, "2027-08-02", True),
             ({"type": "date", "d": 2, "m": 8, "y": 2027}, "30 August 2027", False),
             ({"type": "date", "d": 6, "m": 5, "y": 2045}, "You reach State Pension age on 6 May 2045.", True),
             ({"type": "date", "d": 5, "m": 8, "y": 2026}, "Aug. 5, 2026", True),
             ({"type": "date", "d": 22, "m": 1, "y": None}, "Full moon: 2027 Jan 22 at 12:17 UT", True),
             ({"type": "time", "h": 12, "mi": 17, "tol": 0}, "Full moon: 2027 Jan 22 at 12:17 UT", True),
             ({"type": "time", "h": 20, "mi": 37, "tol": 1}, "Sunset is at 8:37 p.m. DT", True),
             ({"type": "time", "h": 20, "mi": 37, "tol": 1}, "Sunset 20:38", True),
             ({"type": "time", "h": 6, "mi": 41, "tol": 1}, "Sunrise 06:44", False),
             ({"type": "number", "v": 0.10, "tol": 0.005}, "The lowest tide is 0.1 ft", True),
             ({"type": "number", "v": 19.1987, "tol": 0.00005}, "EUR 1 = ZAR 19.1987", True),
             ({"type": "number", "v": 6.30, "tol": 0.001}, "6.30%", True),
             ({"type": "number", "v": 7.5, "tol": 0.001}, "7.5 days", True),
             ({"type": "text", "any": ["kenji sato"]}, "It is assigned to Kenji Sato.", True),
             ({"type": "text", "any": ["greek yogurt"]}, "Oat milk", False),
             ({"type": "number", "v": -5.5, "tol": 0.001}, "Arrivals fell by 5.5% year on year.", True),
             ({"type": "number", "v": -2.5, "tol": 0.001}, "The original series was -2.5%.", True),
             ({"type": "number", "v": 5, "tol": 0}, "The bank raised rates five times in 2026.", True),
             ({"type": "number", "v": 44, "tol": 0}, "There are forty-four files.", True),
             ({"type": "number", "v": 4.0, "tol": 0.001}, "Bank Rate was 4.25%.", False),
             ({"type": "number", "v": 4502400, "tol": 0}, "Employed: 4 502 400 people.", True),
             ({"type": "number", "v": 256112.8, "tol": 0.01}, "Reserves were 256 112,8 million dollars.", True)]
    bad = [(c, a) for c, a, want in tests if check(c, a) != want]
    print("all grader tests pass" if not bad else bad)
