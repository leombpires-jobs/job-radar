"""Labels for the overview: field, level, place and remote/hybrid for every job.
Guesses from the title first, then the card text (and the ad text for remote and experience).
They only sort and colour jobs on the map; nothing is filtered out because of them."""
import json
import re
from pathlib import Path

# (id, label, track, pattern). The first pattern that matches the title wins; the card text is
# tried only when the title matches none. Order matters: specific before general.
IT_WORDS = (r"(ict|\bit\b|software|developer|ontwikkelaar|programmeur|data|test|cloud|devops|cyber|security|java|\.net|python|"
            r"servicedesk|helpdesk|systeembeheer|applicatiebeheer|functioneel beheer|programmer|coding|code|oracle|\bsap\b|apex|"
            r"salesforce|azure|aws|linux|sql|\berp\b|mendix|outsystems|low[- ]?code|servicenow|power platform|dynamics)")
FIELDS = [
    ("trainee", "IT traineeship / career switch", "dev",
     r"\b(trainee\w*|traineeship|omscholing\w*|zij-?instro\w*|career[- ]?switch\w*|carri[eè]re ?switch\w*|young professional|"
     r"academy|bootcamp|leer-?werktraject|opleidingstraject|graduate (program\w*|scheme)|\w+ graduate$)\b"),
    ("gameqa", "Game QA & localisation", "dev",
     r"\b(game|games|gaming)\b.*\b(qa|tester|testing|quality|locali[sz]\w*|lokali\w*|linguist\w*|vertal\w*|lqa)\b|"
     r"\b(qa|tester|testing|locali[sz]\w*|lqa)\b.*\b(game|games|gaming)\b|\blocali[sz]ation (tester|qa|specialist)\b"),
    ("game", "Game development & XR", "dev",
     r"\b(game|games|gaming|unity|unreal|gameplay|level designer|virtual reality|augmented reality|mixed reality|xr|vr developer|"
     r"simulation developer|serious games?|3d developer|technical artist)\b"),
    ("bio", "Bioinformatics & life-science data", "dev",
     r"\b(bioinforma\w*|computational biolog\w*|genomic\w*|biostatisti\w*|omics|ngs|sequencing|cheminforma\w*)\b|"
     r"\b(data|analist|analyst|scientist)\b.*\b(bio\w*|plant\w*|life ?science\w*|pharma\w*|genom\w*|"
     r"breeding|veredel\w*|gewas\w*|zaad\w*|seed\w*)\b"),
    ("labsw", "Lab & scientific software", "dev",
     r"\b(lims|eln|laboratory information|lab ?automation|labautomatisering|scientific software|research software|lab ?software|"
     r"lab data|application scientist|chromatography data)\b"),
    ("testauto", "Test automation", "dev",
     r"\b(test ?automat\w*|testautomat\w*|automation tester|test automation engineer|sdet|software development engineer in test|"
     r"selenium|cypress|playwright)\b"),
    ("test", "Testing & QA (software)", "dev",
     r"\b(tester|test ?engineer|test ?anal(ist|yst)|test ?co[oö]rdinator|test ?lead|test ?manager|qa engineer|qa analyst|"
     r"quality assurance engineer|software quality|testconsultant|test consultant)\b"),
    ("data", "Data, BI & analysis", "dev",
     r"\b(data[- ]?anal(ist|yst)|business intelligence|bi[- ](developer|specialist|consultant|anal(ist|yst)|engineer)|"
     r"data ?engineer|data ?scientist|data ?specialist|power ?bi|analytics engineer|data ?consultant|data ?steward|"
     r"reporting anal\w*|machine learning|ml engineer|ai engineer|business anal(ist|yst)|informatieanal\w*|functioneel ontwerper|"
     r"data[- ]?scien\w*|data[- ]?analy\w*|business analytics|data ?management)\b"),
    ("itsup", "IT support & application management", "dev",
     r"\b(service ?desk|help ?desk|it[- ]support|ict[- ]support|support engineer|technical support|applicatiebeheer\w*|"
     r"functioneel (applicatie)?beheer\w*|application (manager|specialist|consultant|beheerder)|systeembeheer\w*|"
     r"system administrator|sysadmin|werkplekbeheer\w*|ict[- ]medewerker|it[- ]medewerker|it[- ]specialist|netwerkbeheer\w*|"
     r"it[- ]beheerder|ict[- ]beheerder|key[- ]user|implementatieconsultant|implementation consultant)\b"),
    ("sw", "Software development", "dev",
     r"\b(developer|ontwikkelaar|programmeur|programmer|software ?engineer|softwareontwikkelaar|software ?developer|"
     r"full[- ]?stack|front[- ]?end|back[- ]?end|\.net|c#|java|python|javascript|typescript|react|angular|devops|"
     r"cloud engineer|embedded software|mobile developer|app developer|web ?developer|ios|android|php|golang|"
     r"software architect|platform engineer|site reliability)\b"),
    ("itother", "Other IT (architecture, security, cloud, consulting)", "dev",
     r"\b((solution|enterprise|cloud|data|it|ict|security|infra\w*|integration|technical) ?architect|it[- ]architect\w*|"
     r"(it|ict|cyber|information|informatie)[- ]?(security|beveiliging\w*)|security (officer|anal(ist|yst)|specialist|consultant|"
     r"adviseur|operations)|soc[- ]anal(ist|yst)|pentest\w*|ethical hack\w*|ciso|cloud|azure|aws|gcp|kubernetes|"
     r"netwerk ?(engineer|specialist|architect|adviseur)|network (engineer|specialist|architect)|\bsap\b|\berp\b|\bcrm\b|"
     r"salesforce|dynamics 365|servicenow|outsystems|mendix|power platform|"
     r"(it|ict)[- ](consultant|adviseur|auditor|manager|projectleider|project ?manager|co[oö]rdinator|lead|engineer)|"
     r"informatiemanage\w*|informatieadviseur|privacy officer|identity (and|&) access|agile coach|it[- ]audit\w*|"
     r"cyber ?security|security engineer|scrum master|product owner)\b"),
    ("lab", "Lab & quality", "stepup",
     r"\b(analist|laborant\w*|laboratorium\w*|lab|mlo|hlo|kwaliteitscontrol\w*|quality control|qc|quality assurance|"
     r"qa[- ](medewerker|specialist|officer|manager)|kwaliteitsmedewerker|kwaliteitsinspecteur|monstername\w*|chemicus|microbiolog\w*|biolog\w*|"
     r"food technolog\w*|research assistant|onderzoeksassistent|bloedafname|phlebotom\w*)\b"),
    ("logistics", "Logistics & warehouse", "stepup",
     r"\b(order ?picker|magazijn\w*|warehouse|logistiek\w*|logistic\w*|reachtruck\w*|heftruck\w*|expeditie\w*|inbound|"
     r"outbound|chauffeur\w*|bezorg\w*|koerier\w*|vrachtwagen\w*|transport\w*|planner|voorraad\w*|inpakker|verzend\w*|"
     r"distributie\w*|picker|sorteer\w*|sorter\w*|sorting|postbezorg\w*|courier|driver|mail|bijrijder\w*)\b"),
    ("production", "Production & operators", "stepup",
     r"\b(productie\w*|production|operator\w*|procesoperator|machine\w*|assemblage\w*|assembly|inpak\w*|lijnwerk\w*|"
     r"fabriek\w*|spuiter|lakker|lasser|cnc|verspan\w*|plaatwerk\w*|metaalbewerk\w*|timmer\w*|meubel\w*)\b"),
    ("technical", "Technical & maintenance", "stepup",
     r"\b(monteur\w*|technicus|technician|engineer|onderhoud\w*|maintenance|elektro\w*|elektricien|werktuigbouw\w*|"
     r"installat\w*|mechanic|mechatron\w*|storingsmonteur|tekenaar|constructeur|werkvoorbereid\w*|calculator|"
     r"project ?leider|automation engineer|plc|ingenieur\w*|technisch\w*|technische dienst|bouw\w*|schilder\w*|glaszet\w*|"
     r"metsel\w*|stukad\w*|loodgiet\w*|dakdek\w*|installateur\w*|lasser\w*|smid)\b"),
    ("office", "Office, sales & customer service", "stepup",
     r"\b(administrat\w*|klantenservice|customer service|klantcontact\w*|call ?cent\w*|receptie\w*|receptionist|"
     r"secretar\w*|office|hr|recruit\w*|financ\w*|boekhoud\w*|account ?manager|sales|verkoop\w*|inkoop\w*|buyer|"
     r"marketing|communicatie\w*|binnendienst|controller|accountant|juridisch\w*|klantadviseur|advis\w*|consultant)\b"),
]
OTHER = ("other", "Other", "stepup")
_FIELD_RX = [(fid, label, track, re.compile(rx, re.I)) for fid, label, track, rx in FIELDS]
_IT_RX = re.compile(IT_WORDS, re.I)

LEVELS = [
    ("intern", "Internship / student"),
    ("trainee", "Traineeship"),
    ("junior", "Junior / entry"),
    ("open", "Open to all levels"),
    ("medior", "Medior"),
    ("senior", "Senior / lead"),
    ("unknown", "Not stated"),
]
# lowest level named wins: "Junior/Medior developer" is junior
_LEVEL_TITLE = [
    ("intern", re.compile(r"\b(stage\w*|stagiair\w*|intern|internship|afstudeer\w*|werkstudent|working student|bijbaan|"
                          r"vakantie\w*|scholier\w*|student\w*)\b", re.I)),
    ("trainee", re.compile(r"\b(trainee\w*|traineeship|graduate\w*|young professional|omscholing\w*|zij-?instro\w*|"
                           r"career[- ]?switch\w*|leer-?werk\w*|bbl|academy|bootcamp)\b", re.I)),
    ("junior", re.compile(r"\b(junior|jr\.?|starter|entry[- ]level|beginnend\w*|startend\w*)\b", re.I)),
    ("medior", re.compile(r"\b(medior|mid[- ]?level|intermediate)\b", re.I)),
    ("senior", re.compile(r"\b(senior|sr\.?|lead|principal|staff engineer|head of|hoofd|manager|architect|teamleider|"
                          r"team ?lead|director|directeur|expert)\b", re.I)),
]
_NO_EXPERIENCE = re.compile(r"\b(geen (werk)?ervaring (nodig|vereist|nodig\.)|zonder ervaring|no (prior )?experience "
                            r"(needed|required)|ervaring is niet nodig|ervaring niet vereist)\b", re.I)
_EXP_YEARS = re.compile(r"(\d{1,2})\+?\s*(?:jaar|years?)\s*(?:aan\s+|of\s+)?(?:relevante\s+|werk)?(?:ervaring|experience)", re.I)
# "0 - 2 jaar ervaring", "3-5 years of experience" (Magnet.me cards). The lower end is what he'd need, but a range
# that runs from beginner far up ("0 - 5 jaar", "0 - 25 jaar") is an ad for any level, not a junior job: on the
# radar's own data "0 - 2" and "0 - 3" ads pay about €3,100-3,250, "1 - 3" about €3,700, but "0 - 5" about €4,500,
# close to the "2 - 5" medior ads (about €5,000)
_EXP_RANGE = re.compile(r"(\d{1,2})\s*(?:-|–|tot|to)\s*(\d{1,2})\s*(?:jaar|years?)\s*(?:aan\s+|of\s+)?(?:relevante\s+|werk)?"
                        r"(?:ervaring|experience)", re.I)
JUNIOR_TOP = 3     # a range starting at 0-1 years and ending at 3 or less is a junior job; ending higher, open to all levels

_REMOTE = re.compile(r"\b(remote|volledig thuis\w*|100\s?% thuis\w*|thuiswerk(en|plek)?|werken vanuit huis|work from home|"
                     r"home[- ]?based|volledig op afstand|fully remote)\b", re.I)
_HYBRID = re.compile(r"\b(hybride|hybrid|deels thuis\w*|gedeeltelijk thuis\w*|thuiswerk(dag|dagen)|\d+ dag(en)? thuis)\b", re.I)


_TRACK = {f[0]: f[2] for f in FIELDS}
# a source can say what all its jobs are about ("scope" in sources.json): an IT job board's
# "Solution Architect" is IT, not building work, and every job on a games board is a games job
SCOPE_FALLBACK = {"it": "itother", "games": "game", "bio": "bio"}


def field_of(title, text="", scope=""):
    found = OTHER[0]
    for part in (title or "", (text or "")[:300]):
        for fid, label, track, rx in _FIELD_RX:
            if not rx.search(part):
                continue
            # a traineeship counts as an IT traineeship only when it's about IT (or on an IT board); otherwise look further
            if fid == "trainee" and scope != "it" and not _IT_RX.search(f"{title} {text}"):
                continue
            found = fid
            break
        if found != OTHER[0]:
            break
    if scope == "games":
        qa = found in ("gameqa", "test", "testauto") or re.search(r"\b(qa|quality assurance|tester|testing|locali[sz]\w*|lqa)\b",
                                                                   title or "", re.I)
        return "gameqa" if qa else "game"
    if scope in SCOPE_FALLBACK and _TRACK.get(found, "stepup") != "dev":
        return SCOPE_FALLBACK[scope]
    return found


def level_of(title, text="", detail=""):
    for lid, rx in _LEVEL_TITLE:
        if rx.search(title or ""):
            return lid
    body = f"{text} {detail}"
    if _NO_EXPERIENCE.search(body):
        return "junior"
    ranges = sorted((int(a), int(b)) for a, b in _EXP_RANGE.findall(body) if int(a) <= int(b) < 60)
    if ranges:
        lo, hi = ranges[0]                  # the lowest experience the ad asks for
        if lo <= 1:
            return "junior" if hi <= JUNIOR_TOP else "open"
        return "medior" if lo <= 4 else "senior"
    years = [int(y) for y in _EXP_YEARS.findall(body) if int(y) < 30]
    if years:
        y = min(years)
        return "junior" if y <= 1 else "medior" if y <= 4 else "senior"
    return "unknown"


def remote_of(title, text="", detail=""):
    body = f"{title} {text} {detail}"
    if _REMOTE.search(body):
        return "remote"
    if _HYBRID.search(body):
        return "hybrid"
    return ""


class Places:
    """Dutch place names -> coordinates, matched as whole words, title first."""

    def __init__(self, path=Path(__file__).with_name("nl_places.json")):
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        self.coords = {name: (lat, lon) for name, lat, lon, _pop in doc["places"]}
        names = sorted(list(self.coords) + list(doc.get("aliases", {})), key=len, reverse=True)
        self.alias = doc.get("aliases", {})
        # whole words, as written (place names are capitalised; "best" in a sentence is not Best)
        self.rx = re.compile(r"(?<![\w'-])(" + "|".join(re.escape(n) for n in names) + r")(?![\w-])")

    def find(self, title, text=""):
        for part in (title or "", text or ""):
            m = self.rx.search(part)
            if m:
                name = self.alias.get(m.group(1), m.group(1))
                lat, lon = self.coords[name]
                return name, lat, lon
        return None


_places = None


def place_of(text):
    """A Dutch place named in a short text (e.g. the work location Claude read in the ad), or None."""
    global _places
    if _places is None:
        _places = Places()
    return _places.find(text or "")


AD_KEY_MIN = 40   # letters a card needs beyond its title and towns before two equal cards count as one ad


def same_ad_key(title, text):
    """A fingerprint of a job card with its place names taken out: an ad listed once per city (Magnet.me gives
    each city its own vacancy number) gets one key, so pay figures can count it once. None when the card
    says too little beyond the title, the town and the pay to tell two different jobs apart."""
    global _places
    if _places is None:
        _places = Places()
    card = _places.rx.sub(" ", text or "")
    title_words = set(re.findall(r"[a-zà-ÿ]+", (title or "").lower()))
    rest = [w for w in re.findall(r"[a-zà-ÿ]+", card.lower()) if w not in title_words]
    if len(" ".join(rest)) < AD_KEY_MIN:
        return None
    norm = lambda x: " ".join(re.findall(r"[a-z0-9à-ÿ€]+", x.lower()))
    return norm(title or "") + "|" + norm(card)


def label(title, text="", detail="", scope=""):
    """Everything the overview needs about one job. scope: the source's "scope" from sources.json, if any."""
    global _places
    if _places is None:
        _places = Places()
    place = _places.find(title, text)
    return {
        "field": field_of(title, text, scope),
        "level": level_of(title, text, detail),
        "remote": remote_of(title, text, detail),
        "place": place[0] if place else "",
        "lat": place[1] if place else None,
        "lon": place[2] if place else None,
    }


# --- what Claude read in the ad itself (the desktop app asks it for every new job) ---------------
AGENT_ENUMS = {
    "level": ("intern", "trainee", "junior", "medior", "senior"),
    "dutch": ("required", "preferred", "not needed"),
    "english": ("required", "preferred", "not needed"),
    "diploma": ("none", "mbo", "hbo", "wo", "phd"),
    "contract": ("permanent", "temporary", "agency", "traineeship", "internship", "freelance"),
    "remote": ("remote", "hybrid", "onsite"),
    "pay_per": ("hour", "month", "year"),
}
AGENT_SCHEDULE = ("day", "shifts", "evening", "night", "weekend", "flexible", "irregular")


def clean_agent(raw):
    """Keeps only known fields with sane values; "unknown" and empty values are left out. None if nothing is left."""
    if not isinstance(raw, dict):
        return None
    out = {}
    for k, allowed in AGENT_ENUMS.items():
        v = str(raw.get(k) or "").strip().lower()
        if v in allowed:
            out[k] = v

    def num(k, lo, hi):
        try:
            v = float(raw.get(k))
        except (TypeError, ValueError):
            return
        if lo <= v <= hi:
            out[k] = round(v, 2) if v % 1 else int(v)

    num("hours_min", 1, 60)
    num("hours_max", 1, 60)
    num("pay_min", 1, 500000)
    num("pay_max", 1, 500000)
    num("experience_years", 0, 40)
    sched = raw.get("schedule")
    if isinstance(sched, list):
        sched = [x for x in dict.fromkeys(str(v).strip().lower() for v in sched) if x in AGENT_SCHEDULE]
        if sched:
            out["schedule"] = sched
    for k, n, size in (("skills", 8, 40), ("other_languages", 4, 20)):
        v = raw.get(k)
        if isinstance(v, list):
            v = [str(x).strip()[:size] for x in v if str(x).strip()][:n]
            if v:
                out[k] = v
    for k, size in (("place", 60), ("diploma_field", 60), ("summary", 200)):
        v = str(raw.get(k) or "").strip()
        if v and v.lower() not in ("unknown", "none", "n/a", "-"):
            out[k] = v[:size]
    for k in ("car", "lifting"):
        if raw.get(k) is True:
            out[k] = True
    if "pay_min" in out or "pay_max" in out:
        out.setdefault("pay_per", "month")
    return out or None


def agent_pay_month(a):
    """Gross per month from what the ad states: hourly x hours a week x 4.33, yearly / 12."""
    lo, hi = a.get("pay_min"), a.get("pay_max")
    if not lo and not hi:
        return None, None
    lo, hi = lo or hi, hi or lo
    per = a.get("pay_per", "month")
    if per == "hour":
        hours = a.get("hours_max") or a.get("hours_min") or 40
        lo, hi = lo * hours * 4.33, hi * hours * 4.33
    elif per == "year":
        lo, hi = lo / 12, hi / 12
    # a "monthly" figure under 100 or over 25,000 is a misread, not a salary
    if not 100 <= lo <= 25000:
        return None, None
    return round(lo), round(min(hi, 25000))


def field_info():
    return [{"id": f[0], "label": f[1], "track": f[2]} for f in FIELDS] + [{"id": OTHER[0], "label": OTHER[1], "track": OTHER[2]}]


def level_info():
    return [{"id": lid, "label": label_} for lid, label_ in LEVELS]
