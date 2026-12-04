# Rough hints pulled from a job's card/detail text: pay, language, shifts, track.
# Only used to sort and label jobs - never to drop one. When unsure, return None.

import re

HOURS_PER_MONTH_FACTOR = 52 / 12      # weeks per month

# --- pay -------------------------------------------------------------------

# 3.100 / 42,000 / 3 100 (thousands) or 15,05 / 20.11 (decimals)
NUM = r"\d{1,3}(?:[.,\s]\d{3})+(?:,\d{1,2})?(?!\d)|\d+(?:[.,]\d{1,2})?(?!\d)"
PAY_RX = re.compile(
    r"€\s?(?P<a>" + NUM + r")(?:\s?,-)?"
    r"(?:\s*(?:-|–|—|tot|to|t/m|a|à)\s*(?:€\s?)?(?P<b>" + NUM + r")(?:\s?,-)?)?",
    re.I,
)
# "tussen €3.000 en €3.400" / "between €42,000 and €50,000": one range, not two separate amounts
BETWEEN_RX = re.compile(
    r"(?:tussen|between)\s+(?:de\s+|the\s+)?€\s?(?P<a>" + NUM + r")(?:\s?,-)?\s+(?:en|and)\s+(?:€\s?)?(?P<b>" + NUM + r")(?:\s?,-)?",
    re.I,
)
# "3000 – 4500 euro" (salary fields written without the € sign)
EURO_WORD_RX = re.compile(
    r"(?<![\d.,€])(?P<a>" + NUM + r")(?:\s*(?:-|–|—|tot|to|t/m)\s*(?P<b>" + NUM + r"))?\s*(?:euro|eur)\b",
    re.I,
)
UNIT_RX = [
    ("hour", re.compile(r"^\W{0,3}(per\s+uur|p/u|/\s?uur|/\s?u\b|uur\b|per\s+hour|/\s?h(ou)?r?\b|an\s+hour|hourly|bruto\s+per\s+uur)", re.I)),
    ("month", re.compile(r"^\W{0,3}(per\s+maand|p/m|/\s?maand|/\s?mnd|maand\b|per\s+month|/\s?month|a\s+month|monthly|bruto\s+per\s+maand|pm\b|bpm\b|b\.p\.m)", re.I)),
    ("year", re.compile(r"^\W{0,3}(per\s+jaar|/\s?jaar|jaar\b|per\s+year|/\s?year|a\s+year|annual|yearly|bruto\s+per\s+jaar)", re.I)),
    ("week", re.compile(r"^\W{0,3}(per\s+week|/\s?week)", re.I)),
]
PLAUSIBLE = {"hour": (10, 90), "week": (300, 3000), "month": (1500, 15000), "year": (18000, 180000)}


def to_number(s):
    """'3.100' -> 3100, '15,05' -> 15.05, '20.11' -> 20.11, '3,516' -> 3516."""
    s = s.replace(" ", "").replace(" ", "")
    m = re.fullmatch(r"(\d{1,3})((?:[.,]\d{3})+)(?:,(\d{1,2}))?", s)
    if m:                                   # dot or comma used as thousands separator
        whole = m.group(1) + re.sub(r"[.,]", "", m.group(2))
        return float(whole + ("." + m.group(3) if m.group(3) else ""))
    return float(s.replace(",", "."))


def guess_unit(v):
    if v < 100:
        return "hour"
    if v < 15000:
        return "month"
    return "year"


def find_pay(text):
    """All plausible pay ranges in the text, as (min, max, unit, explicit_unit), in the order they appear."""
    text = text or ""
    found, taken = [], []
    for rx in (BETWEEN_RX, PAY_RX, EURO_WORD_RX):
        for m in rx.finditer(text):
            if any(m.start() < e and s < m.end() for s, e in taken):
                continue                    # already read as part of a longer match
            try:
                a = to_number(m.group("a"))
                b = to_number(m.group("b")) if m.group("b") else a
            except ValueError:
                continue
            if b < a:
                a, b = b, a
            tail = text[m.end():m.end() + 40]
            if rx is EURO_WORD_RX:
                tail = re.sub(r"^\s*(?:euro|eur)\b", "", tail, flags=re.I)
            unit, explicit = None, False
            for name, urx in UNIT_RX:
                if urx.search(tail):
                    unit, explicit = name, True
                    break
            if unit is None:
                unit = guess_unit(b)
            lo, hi = PLAUSIBLE[unit]
            if lo <= a <= hi and lo <= b <= hi and b <= a * 3:
                found.append((m.start(), (a, b, unit, explicit)))
                taken.append((m.start(), m.end()))
    return [p for _, p in sorted(found, key=lambda x: x[0])]


# Pages often show more amounts than the job's own pay: bonuses, a growth path ("doorgroeien tot ...") and,
# under the ad, other jobs with their salaries. The job's pay is the one labelled or worded as salary,
# the first such one, never simply the highest number on the page.

# a page's list of *other* vacancies starts with a heading like these; amounts below it belong to those jobs
OTHER_JOBS_RX = re.compile(
    r"^\W*(?:(?:gerelateerde|vergelijkbare|soortgelijke|andere|meer|recente|nieuwste|populaire|uitgelichte|"
    r"related|similar|other|more|recent|latest|featured)\s+(?:vacatures|banen|jobs|vacancies|positions|openings)\b"
    r"|bekijk ook\b|(?:misschien )?ook interessant\b|recent bekeken\b|you (?:may|might) also like\b|"
    r"people also viewed\b|jobs you (?:may|might) like\b)",
    re.I | re.M)
SALARY_WORDS = re.compile(
    r"\b(salaris\w*|salary|salaries|loon|uurloon|maandloon|startsalaris|maandsalaris|jaarsalaris|bruto|gross|"
    r"verdien\w*|earn\w*|beloning|compensation|inkomen|wage|pay|schaal|scale)\b", re.I)
# a salary field: "Salaris: € 3.100 - € 3.600" or "Salaris:" with the amount on the next line
SALARY_LABEL = re.compile(
    r"^\W*(?:salaris(?:indicatie|schaal)?|salary(?:\s+range|\s+indication)?|beloning|uurloon|maandsalaris|"
    r"compensation|pay)\s*:\s*(?P<rest>.*)$", re.I)


def own_ad(text):
    """The ad without the other jobs some sites list under it. A heading near the very top is the
    site's menu, not the end of the ad, so only one after the first few lines counts."""
    text = text or ""
    for m in OTHER_JOBS_RX.finditer(text):
        if m.start() >= 200:
            return text[:m.start()]
    return text


def pay_from(card, detail, hours=None):
    """The job's own pay as (min, max, unit, explicit): the card's salary badge if it has one,
    otherwise the ad's salary field or the first amount worded as salary."""
    pays = find_pay(card)
    if pays:
        # the badge: explicit units first, then the higher figure (a badge range is one offer)
        return max(pays, key=lambda p: (p[3], monthly(p[1], p[2], hours)))
    best = None
    lines = own_ad(detail).splitlines()
    for i, line in enumerate(lines):
        prev = lines[i - 1] if i else ""
        here, before = SALARY_LABEL.match(line), SALARY_LABEL.match(prev)
        labelled = bool(here) or bool(before and not before.group("rest").strip())
        worded = labelled or bool(SALARY_WORDS.search(line)) or bool(SALARY_WORDS.search(prev))
        for p in find_pay(line):
            if not (p[3] or worded):
                continue                    # a bare number with no unit and no salary word: not pay
            rank = 0 if labelled else 1 if worded and p[3] else 2 if worded else 3
            if best is None or (rank, i) < best[0]:
                best = ((rank, i), p)
    return best[1] if best else None


def monthly(v, unit, hours):
    if unit == "hour":
        return v * (hours or 40) * HOURS_PER_MONTH_FACTOR
    if unit == "week":
        return v * HOURS_PER_MONTH_FACTOR
    if unit == "year":
        return v / 12.96       # most Dutch year figures include 8% holiday pay
    return v


HOURS_RX = re.compile(r"(\d{2})\s*(?:-|–|tot|to)\s*(\d{2})\s*(?:uur|u\b|hours|hrs)|(\d{2})\s*(?:uur|hours)\s*(?:per\s+week|p/w|/\s?week|a\s+week)", re.I)


def find_hours(text):
    m = HOURS_RX.search(text or "")
    if not m:
        return None
    vals = [int(x) for x in m.groups() if x]
    h = max(vals)
    return h if 8 <= h <= 48 else None


# --- language ---------------------------------------------------------------

DUTCH_REQUIRED = [re.compile(p, re.I) for p in [
    r"(goede|uitstekende|vloeiende|prima|perfecte)\s+beheersing\s+van\s+de\s+nederlandse\s+taal",
    r"nederlandse\s+taal\s+(goed\s+|vloeiend\s+)?(beheers|spreek|machtig)",
    r"(de\s+)?nederlandse\s+taal\s+(in\s+woord\s+en\s+geschrift|is\s+vereist|vereist|verplicht)",
    r"nederlands\s+(in\s+woord\s+en\s+geschrift|vloeiend|op\s+(b1|b2|c1)|(is\s+)?vereist|verplicht)",
    r"je\s+(spreekt|beheerst|schrijft)\s+(goed\s+|vloeiend\s+|uitstekend\s+)?nederlands",
    r"(spreekt|spreek|beheerst|beheers)\s+(de\s+)?nederlandse\s+taal",
    r"(fluent|good|excellent|proficient|native)\s+(command\s+of\s+|knowledge\s+of\s+|in\s+)?dutch",
    r"dutch\s+(is\s+)?(required|mandatory|a\s+must|essential)",
    r"(speak|write)\s+(fluent\s+)?dutch",
    r"dutch[- ]speaking",
    r"\bnederlandstalig",
]]
ENGLISH_OK = [re.compile(p, re.I) for p in [
    r"(nederlands|dutch)\s+(of|or|en/of|and/or)\s+(engels|english)",
    r"(engels|english)\s+(of|or|en/of|and/or)\s+(nederlands|dutch)",
    r"\bengelstalig",
    r"english[- ]speaking",
    r"no\s+dutch\s+(is\s+)?(required|needed|necessary)",
    r"dutch\s+(is\s+)?not\s+(required|necessary|needed|a\s+requirement)",
    r"(working|company|office|official)\s+language\s+is\s+english",
    r"english\s+is\s+(our|the)\s+(working|main|company)\s+language",
    r"geen\s+nederlands\s+(nodig|vereist)",
    r"(also|ook)\s+(english|engels)[- ]?(speaking|sprekend|talig)",
    r"international\s+(team|environment)",
]]
NL_WORDS = re.compile(r"\b(de|het|een|en|je|jij|wij|we|van|voor|met|naar|bij|ons|onze|jouw|wat|zijn|wordt)\b", re.I)
EN_WORDS = re.compile(r"\b(the|and|you|your|we|our|with|for|this|will|are|is|of|to|in)\b", re.I)


def posting_language(text):
    nl = len(NL_WORDS.findall(text or ""))
    en = len(EN_WORDS.findall(text or ""))
    if nl + en < 15:
        return None
    if nl > en * 1.3:
        return "nl"
    if en > nl * 1.3:
        return "en"
    return None


# --- the rest ---------------------------------------------------------------

DEV_RX = re.compile(
    r"\b(developer|ontwikkelaar|software|programmeur|programmer|tester|testen|test\s?automat\w*|qa\b|devops|"
    r"\.net|c#|java\b|python|unity|full[- ]?stack|back[- ]?end|front[- ]?end|data\s+(analist|analyst|engineer|scientist)|"
    r"ict\b|it[- ]support|traineeship|trainee|cloud|programmer)", re.I)
STEPUP_RX = re.compile(
    r"\b(operator|procesoperator|productie\w*|logisti\w*|magazijn\w*|warehouse|orderpick\w*|heftruck|reachtruck|"
    r"laborant|kwaliteit\w*|quality|inpak\w*|machine\w*|monteur|chauffeur|planner|teamleider|coördinator|coordinator)", re.I)
HEAVY_RX = re.compile(r"\b(fysiek\s+zwaar|lichamelijk\s+zwaar|zwaar\s+werk|zware\s+(dozen|pakketten|werk)|tillen|tilwerk|sjouwen|"
                      r"heavy\s+lifting|lifting|physically\s+demanding|\d{2}\s?kg)\b", re.I)
SHIFT_RX = re.compile(r"(ploegendienst|\d[- ]?ploegen|ploegen\b|nachtdienst|avonddienst|weekenddienst|volcontinu|"
                      r"shifts?\b|rooster|ort\b|onregelmatigheidstoeslag|ploegentoeslag)", re.I)
EDU_RX = re.compile(r"\b(vmbo|mbo|hbo|wo|bachelor|master|msc|bsc|phd)\b", re.I)
SENIOR_RX = re.compile(r"\b(senior|lead\s+developer|principal|architect)\b", re.I)
EXP_RX = re.compile(r"(\d{1,2})\+?\s*(?:jaar|years?)\s*(?:aan\s+|of\s+)?(?:relevante\s+|werk)?(?:ervaring|experience)", re.I)


def analyse(title, card_text="", detail_text=""):
    """Hints for one job. Card text wins for pay (it's the salary badge); detail text adds the rest."""
    title = title or ""
    card = card_text or ""
    detail = detail_text or ""
    allt = "\n".join([title, card, detail])
    h = {}

    hours = find_hours(card) or find_hours(own_ad(detail))
    best = pay_from(card, detail, hours)
    if best:
        h["pay_min"], h["pay_max"], h["pay_unit"] = best[0], best[1], best[2]
        h["pay_month_min"] = round(monthly(best[0], best[2], hours))
        h["pay_month_max"] = round(monthly(best[1], best[2], hours))
    if hours:
        h["hours"] = hours

    nl_check = allt
    for rx in ENGLISH_OK:
        if rx.search(nl_check):
            h["english_ok"] = True
            nl_check = rx.sub(" ", nl_check)   # "speak Dutch or English" isn't a Dutch requirement
    if any(rx.search(nl_check) for rx in DUTCH_REQUIRED):
        h["dutch_required"] = True
    lang = posting_language(detail or card)
    if lang:
        h["posting_lang"] = lang

    dev = bool(DEV_RX.search(title)) or len(DEV_RX.findall(card + " " + detail)) >= 3
    step = bool(STEPUP_RX.search(title))
    h["track"] = "dev" if dev and not step else "stepup" if step and not dev else "both" if dev and step else "?"
    if HEAVY_RX.search(allt):
        h["heavy"] = True
    if SHIFT_RX.search(allt):
        h["shifts"] = True
    edu = sorted({m.lower() for m in EDU_RX.findall(allt)})
    if edu:
        h["edu"] = edu
    if SENIOR_RX.search(title):
        h["senior"] = True
    yrs = [int(x) for x in EXP_RX.findall(allt) if 0 < int(x) < 20]
    if yrs:
        h["exp_years"] = min(yrs)
    return h


KEY_LINES = re.compile(
    r"(taal|language|nederlands|dutch|engels|english|ervaring|experience|opleiding|education|diploma|\bmbo\b|\bhbo\b|"
    r"\bwo\b|bachelor|master|salaris|salary|€|uur|hour|ploeg|shift|dienst|tillen|lifting|fysiek|physical|rijbewijs|"
    r"licen[cs]e|contract|reiskosten|travel|vca|thuiswerk|hybrid|remote|start)", re.I)


def excerpt(detail_text, limit=1200):
    """First lines plus the lines that matter for a quick judgement (language, pay, experience...)."""
    lines = [l.strip() for l in (detail_text or "").splitlines() if l.strip()]
    head = " ".join(lines[:4])[:300]
    keep, size = [], 0
    for l in lines[4:]:
        if KEY_LINES.search(l) and 12 < len(l):
            l = l[:220]
            if size + len(l) > limit:
                break
            keep.append(l)
            size += len(l)
    return head + ("\n" + "\n".join(keep) if keep else "")
