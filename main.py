import streamlit as st
import datetime
import json
import os
import math
import re
from difflib import SequenceMatcher
from urllib.parse import quote_plus
import sqlite3 # Is line se database banane aur data save karne ki taqat milti hai
from sidebar_dropdown_fix import apply_sidebar_styles
from io import BytesIO

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
THEME_SETTINGS_FILE = os.path.join(BASE_DIR, "theme_settings.json")


def load_theme_settings():
    if not os.path.exists(THEME_SETTINGS_FILE):
        return {}
    try:
        with open(THEME_SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def save_theme_settings(theme_dict):
    try:
        with open(THEME_SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(theme_dict, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def _clean_pk_phone(phone_raw):
    if not phone_raw:
        return None
    phone = str(phone_raw).strip()
    phone = re.sub(r"[^0-9+]", "", phone)
    if phone.startswith("+"):
        phone = phone[1:]
    if phone.startswith("0092"):
        phone = phone[4:]
    if phone.startswith("92") and len(phone) == 12:
        return phone
    if phone.startswith("0") and len(phone) == 11:
        return f"92{phone[1:]}"
    if len(phone) == 10 and phone.startswith("3"):
        return f"92{phone}"
    if len(phone) == 11 and phone.startswith("03"):
        return f"92{phone[1:]}"
    return None


DEFAULT_CITY_TEHSILS = {
    "Lahore": ["Model Town", "Raiwind", "Shalimar", "Cantonment"],
    "Islamabad": ["Saddar", "Rural", "Shalimar", "Industrial Area"],
    "Rawalpindi": ["Rawalpindi City", "Taxila", "Kahuta", "Kallar Syedan", "Gujar Khan"],
    "Faisalabad": ["Faisalabad City", "Chak Jhumra", "Jaranwala", "Samundri", "Tandlianwala"],
    "Multan": ["Multan City", "Shujabad", "Jalalpur Pirwala"],
    "Gujranwala": ["Gujranwala City", "Kamoke", "Nowshera Virkan", "Wazirabad"],
    "Sialkot": ["Sialkot", "Daska", "Pasrur", "Sambrial"],
    "Bahawalpur": ["Bahawalpur City", "Ahmedpur East", "Yazman", "Hasilpur"],
    "Sargodha": ["Sargodha City", "Bhalwal", "Sahiwal", "Shahpur", "Kot Momin"],
    "Sheikhupura": ["Sheikhupura", "Ferozewala", "Muridke", "Sharaqpur"],
    "Gujrat": ["Gujrat", "Kharian", "Sarai Alamgir"],
    "Jhelum": ["Jhelum", "Dina", "Sohawa", "Pind Dadan Khan"],
    "Kasur": ["Kasur", "Chunian", "Pattoki", "Kot Radha Kishan"],
    "Okara": ["Okara", "Depalpur", "Renala Khurd"],
    "Rahim Yar Khan": ["Rahim Yar Khan", "Liaquatpur", "Sadiqabad", "Khanpur"],
    "Sahiwal": ["Sahiwal", "Chichawatni"],
    "Dera Ghazi Khan": ["Dera Ghazi Khan", "Taunsa", "Kot Chutta"],
    "Attock": ["Attock", "Hasan Abdal", "Jand", "Pindi Gheb", "Fateh Jang"],
    "Chakwal": ["Chakwal", "Talagang", "Kallar Kahar", "Choa Saidan Shah"],
    "Mandi Bahauddin": ["Mandi Bahauddin", "Phalia", "Malakwal"],
    "Jhang": ["Jhang", "Shorkot", "Ahmadpur Sial", "18-Hazari"],
}

STUDENT_FORM_GROUPS = frozenset({
    "Biology",
    "Computer",
    "Pre Medical",
    "Pre Engineering",
    "ICS",
    "O Levels Sciences",
    "General",
    "Choose Group,,,",
})


def format_teacher_experiences_text(exp_raw):
    if not exp_raw or not str(exp_raw).strip():
        return "(none)"
    try:
        items = json.loads(exp_raw)
    except json.JSONDecodeError:
        return str(exp_raw)
    if not isinstance(items, list):
        return str(items)
    lines = []
    for i, item in enumerate(items, 1):
        if isinstance(item, dict):
            if 'subjects' in item:
                subjects_str = ", ".join(item['subjects'])
            else:
                subjects_str = item.get('subject', '')
            lines.append(
                f"{i}. {item.get('institute', '')} | Class: {item.get('class_level', '')} | "
                f"Subject: {subjects_str} | {item.get('year', '')}"
            )
        else:
            lines.append(f"{i}. {item}")
    return "\n".join(lines) if lines else "(empty)"


def normalize_class_name(class_name):
    if not class_name:
        return ""
    name = str(class_name).strip().lower()
    if name.startswith("junior"):
        return "Junior Classes"
    if name in {"9", "9th"}:
        return "9th"
    if name in {"10", "10th"}:
        return "10th"
    if name in {"11", "11th"}:
        return "11th"
    if name in {"12", "12th"}:
        return "12th"
    if name in {"o levels", "o levels sciences"}:
        return "O Levels"
    if name == "pre medical":
        return "Pre Medical"
    if name == "pre engineering":
        return "Pre Engineering"
    if name == "ics":
        return "ICS"
    if name == "middle":
        return "Middle"
    return class_name


def get_fee_area_type(city, tehsil):
    city = str(city or "").strip()
    tehsil = str(tehsil or "").strip()
    premium_cities = {"Lahore", "Islamabad", "Multan", "Sargodha", "Faisalabad", "Gujranwala", "Sheikhupura", "Rawalpindi"}
    low_income_names = {"Jhang", "Shorkot", "Toba", "Toba Tek Singh", "Shortkot", "Tobah"}
    low_income_tehsils = {"Shorkot", "Toba", "Shortkot", "Tobah", "Jhang"}
    if city in low_income_names or tehsil in low_income_tehsils:
        return "low_income"
    if city in premium_cities and tehsil:
        return "premium_tehsil"
    if city in premium_cities:
        return "premium_city"
    return "premium_city"


def get_fee_brackets(area_type, class_name):
    class_name = normalize_class_name(class_name)
    premium_city_rates = {
        "Junior Classes": {1: (10000, 12000), 2: (13000, 16000), 3: (18000, 24000)},
        "Middle": {1: (10000, 12000), 2: (16000, 18000), 3: (18000, 24000)},
        "9th": {1: (14000, 17000), 2: (16000, 18000), 3: (18000, 22000)},
        "10th": {1: (14000, 17000), 2: (16000, 18000), 3: (18000, 22000)},
        "11th": {1: (15000, 18000), 2: (18000, 20000), 3: (22000, 26000)},
        "12th": {1: (15000, 18000), 2: (18000, 20000), 3: (22000, 26000)},
        "O Levels": {1: (15000, 18000), 2: (18000, 20000), 3: (22000, 26000)},
        "Pre Medical": {1: (15000, 18000), 2: (18000, 20000), 3: (22000, 26000)},
        "Pre Engineering": {1: (15000, 18000), 2: (18000, 20000), 3: (22000, 26000)},
        "ICS": {1: (15000, 18000), 2: (18000, 20000), 3: (22000, 26000)},
    }
    tehsil_rates = {
        "Junior Classes": {1: (10000, 11000), 2: (12000, 14000), 3: (14000, 17000)},
        "Middle": {1: (10000, 11000), 2: (12000, 14000), 3: (14000, 17000)},
        "9th": {1: (12000, 14000), 2: (16000, 18000), 3: (18000, 21000)},
        "10th": {1: (12000, 14000), 2: (16000, 18000), 3: (18000, 21000)},
        "11th": {1: (13000, 15000), 2: (18000, 20000), 3: (22000, 24000)},
        "12th": {1: (13000, 15000), 2: (18000, 20000), 3: (22000, 24000)},
        "O Levels": {1: (13000, 15000), 2: (18000, 20000), 3: (22000, 24000)},
        "Pre Medical": {1: (13000, 15000), 2: (18000, 20000), 3: (22000, 24000)},
        "Pre Engineering": {1: (13000, 15000), 2: (18000, 20000), 3: (22000, 24000)},
        "ICS": {1: (13000, 15000), 2: (18000, 20000), 3: (22000, 24000)},
    }
    if area_type == "premium_city":
        return premium_city_rates.get(class_name, {})
    return tehsil_rates.get(class_name, {})


def calculate_student_fee(city, tehsil, class_name, subject_count):
    area_type = get_fee_area_type(city, tehsil)
    class_name = normalize_class_name(class_name)
    if subject_count <= 0:
        return None, 0, None
    if area_type == "low_income" and class_name in {"11th", "12th", "O Levels", "Pre Medical", "Pre Engineering", "ICS"} and subject_count > 1:
        return None, 0, "Intermediate students in this area can only enroll for one subject."
    brackets = get_fee_brackets(area_type, class_name)
    if not brackets:
        return None, 0, "Fee range not defined for selected class."
    key = 1 if subject_count == 1 else 2 if subject_count == 2 else 3
    if key not in brackets:
        return None, 0, "Fee range not available for this number of subjects."
    min_fee, max_fee = brackets[key]
    return f"{min_fee} - {max_fee}", min_fee, None


ADMISSION_CLASS_OPTIONS = ["Junior Classes", "Middle", "O Levels", "9th", "10th", "11th", "12th"]
ADMISSION_GROUP_OPTIONS = [
    "Choose Group,,,",
    "Biology",
    "Computer",
    "Pre Medical",
    "Pre Engineering",
    "ICS",
    "O Levels Sciences",
    "General",
]


def city_hint_from_home_address(home_address):
    """Admission form: District, City, Tehsil, ... — city second segment."""
    if not home_address:
        return ""
    parts = [p.strip() for p in str(home_address).split(",") if p.strip()]
    if len(parts) >= 2:
        return parts[1]
    return ""


def student_home_address_segments(home_address):
    """Comma-separated: District, City, Tehsil, tail… (empty tokens skipped)."""
    parts = [p.strip() for p in str(home_address or "").split(",") if p.strip()]
    district = parts[0] if len(parts) > 0 else ""
    city = parts[1] if len(parts) > 1 else ""
    tehsil = parts[2] if len(parts) > 2 else ""
    rest = parts[3:] if len(parts) > 3 else []
    return district, city, tehsil, rest


def student_rebuild_home_address(home_address, new_city, new_tehsil):
    district, _oc, _ot, rest = student_home_address_segments(home_address)
    nc = (new_city or "").strip()
    nt = (new_tehsil or "").strip()
    seq = [district, nc, nt] + rest
    return ", ".join([x for x in seq if x])


def student_admission_status_to_ui(db_val):
    v = (db_val or "").strip()
    if v == "Enrolled":
        return "Active"
    return v if v else "Pending"


def student_ui_status_to_db(ui_val):
    if (ui_val or "").strip() == "Active":
        return "Enrolled"
    return (ui_val or "").strip()


def teacher_subjects_summary_from_experiences(exp_raw):
    try:
        parsed = json.loads(exp_raw) if exp_raw else []
    except json.JSONDecodeError:
        return ""
    if not isinstance(parsed, list):
        return ""
    subs = []
    for item in parsed:
        if isinstance(item, dict):
            if 'subjects' in item:
                for sub in item['subjects']:
                    s = normalize_subject_name(str(sub).strip())
                    if s:
                        subs.append(s)
            else:
                s = normalize_subject_name(str(item.get("subject", "")).strip())
                if s:
                    subs.append(s)
    return ", ".join(sorted(set(subs))) if subs else ""


def teacher_qualification_from_experiences(exp_raw):
    try:
        parsed = json.loads(exp_raw) if exp_raw else []
    except json.JSONDecodeError:
        return ""
    if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
        return str(parsed[0].get("qualification", "") or "")
    return ""


def teacher_patch_experiences_fields(exp_raw, new_subject_line, new_qualification):
    try:
        items = json.loads(exp_raw) if exp_raw else []
    except json.JSONDecodeError:
        items = []
    if not isinstance(items, list):
        items = []
    subj = (new_subject_line or "").strip()
    qual = (new_qualification or "").strip()
    if not items:
        if subj or qual:
            entry = {"institute": "", "class_level": "", "subject": subj, "year": ""}
            if qual:
                entry["qualification"] = qual
            items = [entry]
    else:
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            if subj:
                item["subject"] = subj
            if i == 0:
                if qual:
                    item["qualification"] = qual
                else:
                    item.pop("qualification", None)
    return json.dumps(items, ensure_ascii=False)


def teacher_ui_status_from_row(blocked, engagement_status, record_bucket):
    if blocked:
        return "Blocked"
    es = (engagement_status or "").strip()
    rb = (record_bucket or "").strip()
    if es == "Left" or rb == "History":
        return "Left"
    return "Active"


def teacher_parse_paid_amount_text(val_text, fallback_int):
    s = (val_text or "").strip().replace(",", "")
    if s == "":
        return int(fallback_int or 0)
    try:
        return int(float(s))
    except ValueError:
        return None


def admin_student_tier_and_group(stored_class, stored_group):
    """Admission form: Selected_Class = tier, Selected_Group = group. Purane rows mein sirf group Selected_Class mein tha."""
    sc = (stored_class or "").strip()
    sg = (stored_group or "").strip()

    if sc in STUDENT_FORM_GROUPS or sc.startswith("Choose"):
        tier = "—"
        grp = sc if sc not in ("", "Choose Group,,,") else "—"
        return tier, grp

    tier_map = {
        "Junior Classes": "Junior",
        "Primary": "Junior",
        "Middle": "Middle",
        "9th": "Matric",
        "10th": "Matric",
        "11th": "Part I",
        "12th": "Part II",
        "O Levels": "O Levels",
        "A Levels": "A Levels",
    }
    tier = tier_map.get(sc, sc if sc else "—")

    if sg and sg != "Choose Group,,,":
        grp = sg
    else:
        grp = "—"

    return tier, grp


def setup_student_class_bucket(selected_class, selected_group):
    """Setup Student Management filter labels: Junior, Middle, Matric, Inter Part 1/2, O-Levels."""
    tier, _ = admin_student_tier_and_group(selected_class, selected_group)
    return {
        "Junior": "Junior",
        "Middle": "Middle",
        "Matric": "Matric",
        "Part I": "Inter Part 1",
        "Part II": "Inter Part 2",
        "O Levels": "O-Levels",
        "A Levels": "A-Levels",
        "—": "Other",
    }.get(tier, "Other")


def extract_lat_lng(value):
    """Read coordinates from either 'lat,lng' text or Google Maps URL."""
    if value is None:
        return None, None
    text = str(value).strip()
    if not text:
        return None, None

    m_plain = re.match(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$", text)
    if m_plain:
        return float(m_plain.group(1)), float(m_plain.group(2))

    patterns = [
        r"@(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)",
        r"[?&]q=(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)",
        r"[?&]query=(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)",
        r"/place/(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)",
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            return float(m.group(1)), float(m.group(2))
    # Fallback: pick first plausible lat,lng pair from any text/URL.
    m_any = re.search(r"(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)", text)
    if m_any:
        lat = float(m_any.group(1))
        lng = float(m_any.group(2))
        if -90 <= lat <= 90 and -180 <= lng <= 180:
            return lat, lng
    return None, None


def calculate_distance_km(lat1, lng1, lat2, lng2):
    """Haversine distance in KM."""
    r = 6371
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lng / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(r * c, 2)


def normalize_subject_name(subject_text):
    """Normalize short/variant subject names for consistent matching."""
    raw = (subject_text or "").strip()
    key = raw.lower().replace(".", "")
    mapping = {
        "math": "Mathematics",
        "maths": "Mathematics",
        "mathematics": "Mathematics",
        "bio": "Biology",
        "biology": "Biology",
        "chem": "Chemistry",
        "chemistry": "Chemistry",
        "comp": "Computer",
        "computer": "Computer",
        "computer science": "Computer",
        "eng": "English",
        "english": "English",
        "urdu": "Urdu",
        "physics": "Physics",
        "general": "General",
        "general subjects": "General",
        "trj quran": "Quran Translation",
        "quran e pak": "Quran Translation",
    }
    return mapping.get(key, raw.title() if raw else "")


def coords_are_valid(lat, lng):
    """True if lat/lng are finite numeric map coordinates (not NaN / not both zero)."""
    if lat is None or lng is None:
        return False
    try:
        la = float(lat)
        ln = float(lng)
    except (TypeError, ValueError):
        return False
    if math.isnan(la) or math.isnan(ln):
        return False
    if abs(la) < 1e-9 and abs(ln) < 1e-9:
        return False
    if abs(la) > 90 or abs(ln) > 180:
        return False
    return True


def fuzzy_text_match(a, b, threshold=0.82):
    """Case-insensitive match: exact, substring, or similarity ratio (typos / short forms)."""
    x = re.sub(r"\s+", " ", (a or "").strip().lower())
    y = re.sub(r"\s+", " ", (b or "").strip().lower())
    if not x or not y:
        return False
    if x == y:
        return True
    if x in y or y in x:
        return True
    return SequenceMatcher(None, x, y).ratio() >= threshold


def student_teacher_subject_overlap(student_subjects_csv, teacher_exp_raw, fuzzy_threshold=0.88):
    """Any student subject matches any teacher experience subject after normalize + fuzzy match."""
    stoks = []
    for part in (student_subjects_csv or "").split(","):
        p = part.strip()
        if p:
            stoks.append(normalize_subject_name(p).lower())
    ttoks = []
    try:
        parsed = json.loads(teacher_exp_raw) if teacher_exp_raw else []
    except json.JSONDecodeError:
        parsed = None
    if isinstance(parsed, list):
        for item in parsed:
            if isinstance(item, dict):
                if 'subjects' in item:
                    for sub in item['subjects']:
                        sub_str = str(sub).strip()
                        if sub_str:
                            ttoks.append(normalize_subject_name(sub_str).lower())
                else:
                    sub = str(item.get("subject", "")).strip()
                    if sub:
                        ttoks.append(normalize_subject_name(sub).lower())
            elif isinstance(item, str) and item.strip():
                ttoks.append(normalize_subject_name(item.strip()).lower())
    elif isinstance(parsed, str) and parsed.strip():
        for tok in re.split(r"[,/|;]+", parsed):
            tok = tok.strip()
            if tok:
                ttoks.append(normalize_subject_name(tok).lower())
    else:
        # Non-JSON legacy/plain experience text support.
        raw = str(teacher_exp_raw or "").strip()
        if raw:
            for tok in re.split(r"[,/|;]+", raw):
                tok = tok.strip()
                if tok:
                    ttoks.append(normalize_subject_name(tok).lower())
    if not stoks or not ttoks:
        return False
    for s in stoks:
        if not s:
            continue
        for t in ttoks:
            if not t:
                continue
            if fuzzy_text_match(s, t, fuzzy_threshold):
                return True
    return False


DEFAULT_DISTRICT_CITIES = {
    "Lahore": ["Lahore"],
    "Islamabad": ["Islamabad"],
    "Rawalpindi": ["Rawalpindi"],
    "Faisalabad": ["Faisalabad"],
    "Multan": ["Multan"],
    "Gujranwala": ["Gujranwala"],
    "Sialkot": ["Sialkot"],
    "Bahawalpur": ["Bahawalpur"],
    "Sargodha": ["Sargodha"],
    "Sheikhupura": ["Sheikhupura"],
    "Gujrat": ["Gujrat"],
    "Jhelum": ["Jhelum"],
    "Kasur": ["Kasur"],
    "Okara": ["Okara"],
    "Rahim Yar Khan": ["Rahim Yar Khan"],
    "Sahiwal": ["Sahiwal"],
    "Dera Ghazi Khan": ["Dera Ghazi Khan"],
    "Attock": ["Attock"],
    "Chakwal": ["Chakwal"],
    "Mandi Bahauddin": ["Mandi Bahauddin"],
    "Jhang": ["Jhang"],
}


conn = sqlite3.connect("edubridge_data.db") # Is line mein conn aur sqlite3 dono maujood hain
c = conn.cursor() # Yeh line database ke andar 'likhne' ka kaam karti hai

student_expected = [
    "id", "Student_Name", "Father_Name", "Selected_Class", "Subjects_List", "Subjects_Count",
    "Base_Fee", "Final_Fee", "Contact", "WhatsApp_Number", "Home_Address", "Map_Location",
    "Easypaisa_Receipt", "Transaction_ID", "Payment_Verified", "Admission_Status",
    "Concession_Type", "Concession_Mode", "Concession_Value", "Concession_Reason",
    "Selected_Group",
]
c.execute(
    "SELECT name FROM sqlite_master WHERE type='table' AND name='students'"
)
if c.fetchone():
    c.execute("PRAGMA table_info(students)")
    _student_cols = [row[1] for row in c.fetchall()]
    if _student_cols and "Selected_Group" not in _student_cols:
        c.execute("ALTER TABLE students ADD COLUMN Selected_Group TEXT DEFAULT ''")
        conn.commit()

c.execute("PRAGMA table_info(students)")
student_existing = [row[1] for row in c.fetchall()]
if student_existing and student_existing != student_expected:
    c.execute("DROP TABLE students")

c.execute("""
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    Student_Name TEXT,
    Father_Name TEXT,
    Selected_Class TEXT,
    Subjects_List TEXT,
    Subjects_Count INTEGER,
    Base_Fee INTEGER,
    Final_Fee INTEGER,
    Contact TEXT,
    WhatsApp_Number TEXT,
    Home_Address TEXT,
    Map_Location TEXT,
    Easypaisa_Receipt TEXT,
    Transaction_ID TEXT,
    Payment_Verified INTEGER DEFAULT 0,
    Admission_Status TEXT DEFAULT 'Pending',
    Concession_Type TEXT DEFAULT '',
    Concession_Mode TEXT DEFAULT '',
    Concession_Value REAL DEFAULT 0,
    Concession_Reason TEXT DEFAULT '',
    Selected_Group TEXT DEFAULT ''
)
""")

teacher_expected = [
    "id", "teacher_name", "father_name", "cnic", "home_address", "experiences", "teacher_location",
    "whatsapp_number", "easypaisa_receipt", "blocked", "commission_percentage", "amount_status", "paid_amount",
    "tuition_start_date", "easypaisa_number", "assigned_student_id", "teacher_partition", "engagement_status", "record_bucket"
]
c.execute("PRAGMA table_info(teachers)")
teacher_existing = [row[1] for row in c.fetchall()]
if teacher_existing and teacher_existing != teacher_expected:
    c.execute("DROP TABLE teachers")

c.execute("""
CREATE TABLE IF NOT EXISTS teachers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    teacher_name TEXT,
    father_name TEXT,
    cnic TEXT UNIQUE,
    home_address TEXT,
    experiences TEXT,
    teacher_location TEXT,
    whatsapp_number TEXT,
    easypaisa_receipt TEXT,
    blocked INTEGER DEFAULT 0,
    commission_percentage INTEGER DEFAULT 0,
    amount_status TEXT DEFAULT 'pending',
    paid_amount INTEGER DEFAULT 0,
    tuition_start_date TEXT DEFAULT '',
    easypaisa_number TEXT DEFAULT '03417503800',
    assigned_student_id INTEGER,
    teacher_partition TEXT DEFAULT 'Inter/O-Level',
    engagement_status TEXT DEFAULT 'Active',
    record_bucket TEXT DEFAULT 'Active'
)
""")

c.execute("""
CREATE TABLE IF NOT EXISTS admin_teacher_chat (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    teacher_id INTEGER,
    sender_role TEXT,
    sender_name TEXT,
    message TEXT,
    created_at TEXT,
    unread_admin INTEGER DEFAULT 0
)
""")

c.execute("""
CREATE TABLE IF NOT EXISTS admin_student_chat (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER,
    sender_role TEXT,
    sender_name TEXT,
    message TEXT,
    created_at TEXT,
    unread_admin INTEGER DEFAULT 0
)
""")

c.execute("""
CREATE TABLE IF NOT EXISTS payment_notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message TEXT,
    created_at TEXT
)
""")

c.execute("""
CREATE TABLE IF NOT EXISTS notices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    audience TEXT,
    notice_text TEXT,
    media_path TEXT,
    created_at TEXT
)
""")

c.execute("""
CREATE TABLE IF NOT EXISTS teacher_service_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    teacher_id INTEGER,
    teacher_name TEXT,
    first_fee_amount INTEGER,
    service_percentage INTEGER,
    service_due INTEGER,
    paid_to_admin INTEGER,
    created_at TEXT
)
""")
conn.commit() # Is line se table hamesha ke liye database mein save ho jaye ga
os.makedirs("receipts", exist_ok=True)
os.makedirs("notices", exist_ok=True)

# Password-protected sections ke default passwords
if "passwords" not in st.session_state:
    st.session_state["passwords"] = {
        "Setup": "1999",
        "Admin Control": "3800",
    }

# App customization ke default settings
if "theme_settings_loaded" not in st.session_state:
    saved_theme = load_theme_settings()
    if isinstance(saved_theme, dict):
        for k, v in saved_theme.items():
            st.session_state[k] = v
    st.session_state["theme_settings_loaded"] = True

if "font_size" not in st.session_state:
    st.session_state["font_size"] = "Medium"
if "font_family" not in st.session_state:
    st.session_state["font_family"] = "Roboto"
if "bg_color" not in st.session_state:
    st.session_state["bg_color"] = "#0a2a66"
if "text_color" not in st.session_state:
    st.session_state["text_color"] = "#f5f8ff"
if "writing_color" not in st.session_state:
    st.session_state["writing_color"] = st.session_state.get("text_color", "#f5f8ff")
if "heading_color" not in st.session_state:
    st.session_state["heading_color"] = "#ffffff"
if "sidebar_color" not in st.session_state:
    st.session_state["sidebar_color"] = "#1f9d55"
if "sidebar_text_color" not in st.session_state:
    st.session_state["sidebar_text_color"] = "#111111"
if "dropdown_bg_color" not in st.session_state:
    st.session_state["dropdown_bg_color"] = "#ffffff"
if "dropdown_text_color" not in st.session_state:
    st.session_state["dropdown_text_color"] = "#111111"
if "dropdown_radius" not in st.session_state:
    st.session_state["dropdown_radius"] = 8
if "heading_font_size" not in st.session_state:
    st.session_state["heading_font_size"] = 34
if "subheading_font_size" not in st.session_state:
    st.session_state["subheading_font_size"] = 24
if "form_font_size" not in st.session_state:
    st.session_state["form_font_size"] = 16
if "report_font_size" not in st.session_state:
    st.session_state["report_font_size"] = 16
if "button_bg_color" not in st.session_state:
    st.session_state["button_bg_color"] = "#34c759"
if "button_text_color" not in st.session_state:
    st.session_state["button_text_color"] = "#ffffff"
if "button_hover_color" not in st.session_state:
    st.session_state["button_hover_color"] = "#0a84ff"
if "city_tehsils" not in st.session_state:
    st.session_state["city_tehsils"] = {city: list(tehsils) for city, tehsils in DEFAULT_CITY_TEHSILS.items()}
if "district_cities" not in st.session_state:
    st.session_state["district_cities"] = {district: list(cities) for district, cities in DEFAULT_DISTRICT_CITIES.items()}

font_size_map = {"Small": "13px", "Medium": "16px", "Large": "20px", "Extra Large": "24px"}
current_font_size = font_size_map.get(st.session_state.get("font_size", "Medium"), "16px")
current_font_family = st.session_state.get("font_family", "Roboto")
current_bg_color = st.session_state.get("bg_color", "#0a2a66")
current_text_color = st.session_state.get("writing_color", st.session_state.get("text_color", "#f5f8ff"))
current_heading_color = st.session_state.get("heading_color", "#ffffff")
current_sidebar_color = st.session_state.get("sidebar_color", "#1f9d55")
current_sidebar_text_color = st.session_state.get("sidebar_text_color", "#111111")
current_dropdown_bg_color = st.session_state.get("dropdown_bg_color", "#ffffff")
current_dropdown_text_color = st.session_state.get("dropdown_text_color", "#111111")
current_dropdown_radius = int(st.session_state.get("dropdown_radius", 8))
current_heading_font_size = int(st.session_state.get("heading_font_size", 34))
current_subheading_font_size = int(st.session_state.get("subheading_font_size", 24))
current_form_font_size = int(st.session_state.get("form_font_size", 16))
current_report_font_size = int(st.session_state.get("report_font_size", 16))
current_button_bg_color = st.session_state.get("button_bg_color", "#34c759")
current_button_text_color = st.session_state.get("button_text_color", "#ffffff")
current_button_hover_color = st.session_state.get("button_hover_color", "#0a84ff")


def hex_to_rgb(value):
    value = str(value or "").strip().lstrip("#")
    if len(value) == 3:
        value = "".join([c * 2 for c in value])
    if len(value) != 6:
        return 255, 255, 255
    try:
        return tuple(int(value[i:i+2], 16) for i in (0, 2, 4))
    except ValueError:
        return 255, 255, 255


def get_relative_luminance(hex_color):
    r, g, b = hex_to_rgb(hex_color)
    rgb = [x / 255.0 for x in (r, g, b)]
    def adjust(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r_l, g_l, b_l = [adjust(c) for c in rgb]
    return 0.2126 * r_l + 0.7152 * g_l + 0.0722 * b_l


def get_contrast_color(hex_color):
    luminance = get_relative_luminance(hex_color)
    return "#ffffff" if luminance < 0.5 else "#000000"


def needs_contrast_override(fg_hex, bg_hex, threshold=0.18):
    return abs(get_relative_luminance(fg_hex) - get_relative_luminance(bg_hex)) < threshold


manual_writing_color = st.session_state.get("writing_color", st.session_state.get("text_color", "#f5f8ff"))
manual_heading_color = st.session_state.get("heading_color", "#ffffff")
current_text_color = manual_writing_color
if needs_contrast_override(manual_writing_color, current_bg_color):
    current_text_color = get_contrast_color(current_bg_color)
current_heading_color = get_contrast_color(current_bg_color) if manual_heading_color in ("", "#ffffff") else manual_heading_color
# Fixed: Input fields now have proper contrast - light bg with dark text when main bg is dark
if get_contrast_color(current_bg_color) == "#ffffff":
    current_input_bg_color = "rgba(255, 255, 255, 0.12)"
    current_input_text_color = "#e0e0e0"
else:
    current_input_bg_color = "rgba(255, 255, 255, 0.95)"
    current_input_text_color = "#000000"


def get_teacher_partition(experiences):
    classes = " ".join([str(item.get("class_level", "")).lower() for item in experiences])
    if "o levels" in classes or "a levels" in classes or "intermediate" in classes:
        return "Inter/O-Level"
    if "primary" in classes or "middle" in classes:
        return "Matric Teachers"
    return "Inter/O-Level"
st.title("EDU-BRIDGE")
app_css = """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Roboto&family=Open+Sans&family=Poppins&display=swap');
    .stApp {
        background-color: __BG_COLOR__;
        font-family: '__FONT_FAMILY__', sans-serif !important;
        font-size: __FONT_SIZE__ !important;
        color: __TEXT_COLOR__ !important;
    }
    [data-testid="stSidebar"] {
        background-color: __SIDEBAR_COLOR__ !important;
    }
    [data-testid="stSidebar"] * {
        color: __SIDEBAR_TEXT_COLOR__ !important;
        font-family: '__FONT_FAMILY__', sans-serif !important;
    }
    [data-testid="stSidebar"] div[data-baseweb="select"] > div,
    [data-testid="stSidebar"] div[data-baseweb="select"] span,
    [data-testid="stSidebar"] div[data-baseweb="select"] input,
    [data-testid="stSidebar"] div[data-baseweb="select"] p,
    [data-testid="stSidebar"] [role="listbox"] *,
    [data-testid="stSidebar"] [role="option"] {
        color: __SIDEBAR_TEXT_COLOR__ !important;
    }
    [data-testid="stSidebar"] div[data-baseweb="select"] > div {
        background-color: #ffffff !important;
        border: 1px solid rgba(0, 0, 0, 0.2) !important;
    }
    [data-testid="stSidebar"] .stButton button {
        background-color: __BTN_BG_COLOR__ !important;
        color: __BTN_TEXT_COLOR__ !important;
        border: 1px solid rgba(0, 0, 0, 0.15) !important;
        border-radius: 8px !important;
        font-weight: 500 !important;
        font-size: 15px !important;
    }
    [data-testid="stSidebar"] .stButton button:hover {
        background-color: __BTN_HOVER_COLOR__ !important;
        color: __BTN_TEXT_COLOR__ !important;
    }
    [data-testid="stSidebar"] .stRadio label {
        color: __SIDEBAR_TEXT_COLOR__ !important;
        font-weight: 500 !important;
    }
    [data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] {
        background-color: #ffffff !important;
    }
    [data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] * {
        color: __SIDEBAR_TEXT_COLOR__ !important;
    }
    [data-testid="stSidebar"] div[style*="background"] p,
    [data-testid="stSidebar"] div[style*="background"] span,
    [data-testid="stSidebar"] div[style*="background"] a {
        color: __SIDEBAR_TEXT_COLOR__ !important;
    }
    [data-testid="stSidebar"] .element-container div[style*="white"],
    [data-testid="stSidebar"] .element-container div[style*="#fff"] {
        color: __SIDEBAR_TEXT_COLOR__ !important;
    }
    [data-testid="stSidebar"] [role="listbox"] [role="option"],
    [data-testid="stSidebar"] [role="listbox"] [role="option"] * {
        color: #000000 !important;
    }
    [data-testid="stAppViewContainer"] .stMarkdown,
    [data-testid="stAppViewContainer"] .stMarkdown p,
    [data-testid="stAppViewContainer"] .stMarkdown li,
    [data-testid="stAppViewContainer"] .stMarkdown span,
    [data-testid="stAppViewContainer"] label,
    [data-testid="stAppViewContainer"] .stText,
    [data-testid="stAppViewContainer"] .stAlert {
        color: __TEXT_COLOR__ !important;
        font-family: '__FONT_FAMILY__', sans-serif !important;
        font-size: __FONT_SIZE__ !important;
    }
    [data-testid="stAppViewContainer"] ul,
    [data-testid="stAppViewContainer"] ol {
        padding-left: 1.4rem;
    }
    [data-testid="stAppViewContainer"] li::marker {
        color: #ffffff !important;
    }
    [data-testid="stAppViewContainer"] [style*="background: #ffffff"],
    [data-testid="stAppViewContainer"] [style*="background: #fff"],
    [data-testid="stAppViewContainer"] [style*="background: rgba(255,255,255"),
    [data-testid="stAppViewContainer"] [style*="background: rgba(255, 255, 255"),
    [data-testid="stAppViewContainer"] [style*="background: #ffffff"] *,
    [data-testid="stAppViewContainer"] [style*="background: #fff"] *,
    [data-testid="stAppViewContainer"] [style*="background: rgba(255,255,255"] *,
    [data-testid="stAppViewContainer"] [style*="background: rgba(255, 255, 255"] *,
    [data-testid="stAppViewContainer"] [style*="background: #ffffff"] input,
    [data-testid="stAppViewContainer"] [style*="background: #fff"] input,
    [data-testid="stAppViewContainer"] [style*="background: rgba(255,255,255"] input,
    [data-testid="stAppViewContainer"] [style*="background: rgba(255, 255, 255"] input,
    [data-testid="stAppViewContainer"] [style*="background: #ffffff"] textarea,
    [data-testid="stAppViewContainer"] [style*="background: #fff"] textarea,
    [data-testid="stAppViewContainer"] [style*="background: rgba(255,255,255"] textarea,
    [data-testid="stAppViewContainer"] [style*="background: rgba(255, 255, 255"] textarea {
        color: #000000 !important;
    }
    div.stButton > button {
        background: __BTN_BG_COLOR__ !important;
        color: __BTN_TEXT_COLOR__ !important;
        border: 0 !important;
        border-radius: 12px !important;
    }
    div.stButton > button:hover {
        background: __BTN_HOVER_COLOR__ !important;
        color: __BTN_TEXT_COLOR__ !important;
    }
    div[data-baseweb="input"] input,
    textarea,
    input,
    select,
    .stTextInput input,
    .stTextArea textarea,
    .stPasswordInput input,
    [data-testid="stTextInput"] input,
    [data-testid="stTextArea"] textarea,
    [data-testid="stPasswordInput"] input {
        background-color: #ffffff !important;
        color: #000000 !important;
        caret-color: #000000 !important;
    }
    div[data-baseweb="select"] > div,
    div[data-baseweb="select"] span,
    div[data-baseweb="select"] input {
        background-color: __DROPDOWN_BG_COLOR__ !important;
        color: __DROPDOWN_TEXT_COLOR__ !important;
        border-radius: __DROPDOWN_RADIUS__px !important;
        border: 1px solid rgba(0, 0, 0, 0.2) !important;
    }
    [data-baseweb="popover"] *,
    [role="listbox"] *,
    [role="option"] {
        color: __DROPDOWN_TEXT_COLOR__ !important;
        background-color: __DROPDOWN_BG_COLOR__ !important;
    }
    [role="listbox"] [role="option"] {
        border-bottom: 1px solid rgba(0, 0, 0, 0.08) !important;
    }
    [data-testid="stAppViewContainer"] [data-testid="stCheckbox"] label,
    [data-testid="stAppViewContainer"] [data-testid="stCheckbox"] label p,
    [data-testid="stAppViewContainer"] [data-testid="stCheckbox"] span {
        color: __TEXT_COLOR__ !important;
    }
    [data-testid="stAppViewContainer"] [data-testid="stRadio"] label,
    [data-testid="stAppViewContainer"] [data-testid="stRadio"] label p,
    [data-testid="stAppViewContainer"] [data-testid="stRadio"] div[role="radiogroup"] label,
    [data-testid="stAppViewContainer"] [data-testid="stRadio"] div[role="radiogroup"] span {
        color: __TEXT_COLOR__ !important;
    }
    [data-testid="stMetricLabel"],
    [data-testid="stMetricLabel"] *,
    [data-testid="stMetricValue"],
    [data-testid="stMetricValue"] * {
        color: __TEXT_COLOR__ !important;
    }
    [data-testid="stExpander"] summary,
    [data-testid="stExpander"] summary *,
    [data-testid="stExpanderDetails"] * {
        color: __TEXT_COLOR__ !important;
    }
    .location-box {
        background-color: rgba(255, 255, 255, 0.07);
        border: 1px solid rgba(255, 255, 255, 0.2);
        border-radius: 8px;
        padding: 12px 16px;
        margin-top: 8px;
    }
    .location-label {
        color: #cbd8eb !important;
        font-size: 14px;
        margin-bottom: 6px;
    }
    .map-link {
        color: #4da6ff !important;
        font-size: 14px;
        text-decoration: none;
        word-break: break-all;
    }
    .map-link:hover {
        color: #80c1ff !important;
        text-decoration: underline;
    }
    .watermark {
        position: fixed;
        top: 62%;
        left: 50%;
        transform: translate(-50%, -50%);
        font-size: 88px;
        color: rgba(0, 0, 0, 0.05);
        z-index: 0;
        pointer-events: none;
        font-weight: 800;
        white-space: nowrap;
    }
    h1, h2, h3, h4, h5, h6 {
        font-family: '__FONT_FAMILY__', sans-serif !important;
        color: __HEADING_COLOR__ !important;
    }
    h1 { font-size: __HEADING_FONT_SIZE__px !important; }
    h2, h3, h4, h5, h6 { font-size: __SUBHEADING_FONT_SIZE__px !important; }
    [data-testid="stForm"] label,
    [data-testid="stForm"] p,
    [data-testid="stForm"] input,
    [data-testid="stForm"] textarea,
    [data-testid="stForm"] span,
    [data-testid="stForm"] div[data-baseweb="select"] * {
        font-size: __FORM_FONT_SIZE__px !important;
    }
    [data-testid="stMetricLabel"],
    [data-testid="stMetricValue"],
    [data-testid="stTable"],
    [data-testid="stDataFrame"],
    [data-testid="stDataFrame"] *,
    [data-testid="stMetricLabel"] *,
    [data-testid="stMetricValue"] * {
        font-size: __REPORT_FONT_SIZE__px !important;
    }
    
    /* AGGRESSIVE TEXT VISIBILITY FIX - ALL WHITE STRIPS */
    input[type="text"],
    input[type="password"],
    input[type="email"],
    input[type="number"],
    input[type="date"],
    input[type="time"],
    input[type="datetime-local"],
    textarea,
    select {
        color: #000000 !important;
        background-color: #ffffff !important;
        caret-color: #000000 !important;
    }
    
    input::placeholder {
        color: #666666 !important;
    }
    
    /* ALL CONTAINERS WITH WHITE BACKGROUND */
    div[style*="background-color: #fff"],
    div[style*="background-color: #ffffff"],
    div[style*="background: #fff"],
    div[style*="background: #ffffff"],
    [data-baseweb="input"],
    [data-baseweb="textarea"],
    [data-baseweb="select"],
    .stTextInput,
    .stTextArea,
    .stDateInput,
    .stTimeInput,
    .stNumberInput,
    .stPasswordInput {
        color: #000000 !important;
    }
    
    .stTextInput input,
    .stTextArea textarea,
    .stDateInput input,
    .stTimeInput input,
    .stNumberInput input,
    .stPasswordInput input {
        color: #000000 !important;
        background-color: #ffffff !important;
        caret-color: #000000 !important;
    }
    
    .stTextInput input::placeholder,
    .stTextArea textarea::placeholder,
    .stPasswordInput input::placeholder {
        color: #999999 !important;
    }
    
    /* FORM ELEMENTS - COMPREHENSIVE */
    form input,
    form textarea,
    form select,
    form [role="textbox"],
    form [role="combobox"] {
        color: #000000 !important;
        background-color: #ffffff !important;
    }
    
    /* STREAMLIT SPECIFIC ELEMENTS */
    [data-testid="stTextInput"] input,
    [data-testid="stTextArea"] textarea,
    [data-testid="stNumberInput"] input,
    [data-testid="stDateInput"] input,
    [data-testid="stTimeInput"] input,
    [data-testid="stPasswordInput"] input {
        color: #000000 !important;
        background-color: #ffffff !important;
        caret-color: #000000 !important;
    }
    
    /* ENSURE WHITE BOXES HAVE BLACK TEXT */
    div[class*="stSelectbox"] input,
    div[class*="stSelectbox"] div,
    [role="textbox"],
    [role="combobox"],
    [role="listbox"] {
        color: #000000 !important;
    }
    
    /* OVERRIDE ANY INLINE STYLES FOR WHITE BACKGROUNDS */
    *[style*="white"] {
        color: #000000 !important;
    }
    
    /* PASSWORD FIELDS SPECIFIC */
    input[type="password"] {
        color: #000000 !important;
        background-color: #ffffff !important;
        caret-color: #000000 !important;
        font-size: 16px !important;
        letter-spacing: 0.3em !important;
    }
    
    /* TEXT IN WHITE BOXES */
    .element-container div[style*="white"] *,
    .element-container div[style*="#fff"] *,
    .element-container input,
    .element-container textarea {
        color: #000000 !important;
        background-color: #ffffff !important;
        caret-color: #000000 !important;
    }
    
    </style>
    <div class="watermark">EDU-BRIDGE</div>
"""
app_css = (
    app_css.replace("__BG_COLOR__", current_bg_color)
    .replace("__FONT_FAMILY__", current_font_family)
    .replace("__FONT_SIZE__", current_font_size)
    .replace("__TEXT_COLOR__", current_text_color)
    .replace("__SIDEBAR_COLOR__", current_sidebar_color)
    .replace("__SIDEBAR_TEXT_COLOR__", current_sidebar_text_color)
    .replace("__HEADING_COLOR__", current_heading_color)
    .replace("__DROPDOWN_BG_COLOR__", current_dropdown_bg_color)
    .replace("__DROPDOWN_TEXT_COLOR__", current_dropdown_text_color)
    .replace("__DROPDOWN_RADIUS__", str(current_dropdown_radius))
    .replace("__HEADING_FONT_SIZE__", str(current_heading_font_size))
    .replace("__SUBHEADING_FONT_SIZE__", str(current_subheading_font_size))
    .replace("__FORM_FONT_SIZE__", str(current_form_font_size))
    .replace("__REPORT_FONT_SIZE__", str(current_report_font_size))
    .replace("__BTN_BG_COLOR__", current_button_bg_color)
    .replace("__BTN_TEXT_COLOR__", current_button_text_color)
    .replace("__BTN_HOVER_COLOR__", current_button_hover_color)
    .replace("__INPUT_BG_COLOR__", current_input_bg_color)
    .replace("__INPUT_TEXT_COLOR__", current_input_text_color)
)
st.markdown(app_css, unsafe_allow_html=True)
st.markdown("<h3 style='text-align:center; color:#f4f8ff; text-shadow:0 0 8px rgba(255,255,255,0.25);'>بِسْمِ اللَّهِ الرَّحْمٰنِ الرَّحِيم</h3>", unsafe_allow_html=True)
apply_sidebar_styles()
st.sidebar.image("Edu.Bridge.jpeg") # Yeh sidebar mein logo dikhaye ga kyunke file ka sahi naam 'Edu.Bridge.jpeg' hai.
st.sidebar.markdown("### Admin Control (Locked)")
choice = st.sidebar.selectbox("Menu", ["Home", "Admission", "For Teacher Registration", "Setup", "Admin Control"]) # Yeh sidebar par aik drop-down menu banaye ga takay aap asani se page badal sakain.

if choice == "Home": # Yeh line check karti hai ke agar operator ne 'Home' select kiya hai to screen par kya dikhana hai.
    st.write("Welcome to EDU-BRIDGE Home Page") # Yeh line Home screen par khush-amdeed ka message dikhaye gi.
    st.markdown("<h1 style='text-align: center; color: #1E90FF;'>EDU-BRIDGE SYSTEM</h1>", unsafe_allow_html=True) # Yeh line software ka naam center mein aur bright blue color mein dikhaye ga.
    st.markdown(
        """
        <h1 style="
            text-align: center;
            color: #ffffff;
            font-weight: 900;
            font-size: 52px;
            line-height: 1.25;
            margin-top: 24px;
            text-shadow: 0 0 10px rgba(255,255,255,0.35), 0 0 25px rgba(173,216,255,0.45);
        ">
            Connecting Expert Tutors with Bright Students - Right at Your Doorstep.
        </h1>
        """,
        unsafe_allow_html=True,
    )
elif choice == "Admission": # Yeh line check karti hai ke agar operator ne sidebar se 'Admission' select kiya hai.
    st.markdown("<h2 style='color:#ffffff;'>New Student Admission</h2>", unsafe_allow_html=True) # Yeh Admission page par ek badi safed heading dikhaye ga.
    Student_Full_Name =  st.text_input("Student_Full_Name") # Yeh line software mein ek khali box banaye gi jahan operator bache ka naam type kare ga.
    Father_Name = st.text_input("Father_Name")# Yeh walid ka naam likhne ke liye dusra box banaye ga.
    st.markdown("<p style='color: #2E8B57; font-weight: bold; font-size: 20px;'>--- Select Academic Details ---</p>", unsafe_allow_html=True) # Yeh line software mein aik sabz (SeaGreen) rang ki heading dikhaye gi.
    selected_class = st.selectbox("selected Class", ADMISSION_CLASS_OPTIONS)
    selected_group = st.selectbox("selected Group", ADMISSION_GROUP_OPTIONS)

    users_subjects = [] # Ye khali list hai jo baad mein data save karegi
    if selected_class == "Junior Classes" and selected_group == "General":
        users_subjects = ["All Subjects", "Urdu", "English", "Mathematics", "Science"]
    elif selected_group == "General":
        users_subjects = ["English", "Mathematics", "Science", "Urdu", "History", "Computer"]
    elif selected_group == "O Levels Sciences":
        users_subjects = ["English", "Mathematics", "Physics", "Chemistry", "Biology", "Economics", "Accounting"]
    elif selected_group == "Biology":
        users_subjects = ["Physics", "Chemistry", "Mathematics", "Biology", "English", "Urdu", "Islamiat", "Quran Translation"]
    elif selected_group == "Computer":
        users_subjects = ["Physics", "Chemistry", "Mathematics", "Computer", "English", "Urdu", "Islamiat", "Quran Translation"]
    elif selected_group == "Pre Medical":
        users_subjects = ["Biology", "Physics", "Chemistry", "English", "Urdu", "Islamiat"]
    elif selected_group == "Pre Engineering":
        users_subjects = ["Mathematics", "Physics", "Chemistry", "English", "Urdu", "Islamiat"]
    elif selected_group == "ICS":
        users_subjects = ["Computer Science", "Mathematics", "Physics", "English", "Urdu", "Islamiat"]
    else:
        users_subjects = ["General", "English", "Urdu"]

    st.write("### Select Subjects for Home Tuition:")
    cols = st.columns(3)
    selected_subjects = []
    for i, sub in enumerate(users_subjects):
        with cols[i % 3]:
            if st.checkbox(sub, key=f"sub_{sub}_{i}"):
                selected_subjects.append(sub)

    count = len(selected_subjects)
    base_fee = 0
    fee_text = None
    fee_note = None

    st.markdown("<hr style='border: 2px solid #1E90FF;'>", unsafe_allow_html=True) # Yeh software mein ek neeli (Blue) line lagaye gi takay fee wala section alag nazar aaye.
    c.execute("SELECT notice_text, media_path, created_at FROM notices WHERE audience = 'parents' ORDER BY id DESC LIMIT 3")
    parent_notices = c.fetchall()
    if parent_notices:
        with st.expander("Latest Parent Notices"):
            for n_text, n_media, n_time in parent_notices:
                st.write(f"[{n_time}] {n_text}")
                if n_media:
                    st.caption(f"Attachment: {n_media}")

    starting_date = datetime.date(1970, 1, 1)
    dob = st.date_input("Date of Birth", min_value=starting_date)
    st.radio("Select Gender", ["Male", "Female"]) # Is se Gender select karne ke liye do options mil jayenge
    Contact_Number = st.text_input("Contact_Number") # Is line mein parents ya student ka phone number likha jaye ga
    Parent_WhatsApp = st.text_input("Parent WhatsApp Number", value=Contact_Number if Contact_Number else "")
    district_col, city_col, tehsil_col = st.columns(3)
    all_districts = sorted(list(st.session_state.get("district_cities", {}).keys()))
    with district_col:
        selected_district = st.selectbox("District", ["-- Select District --"] + all_districts)
    available_cities = st.session_state.get("district_cities", {}).get(selected_district, []) if selected_district != "-- Select District --" else []
    # Sirf un cities ko show karein jin ki tehsil mapping available ho
    available_cities = [c_name for c_name in available_cities if c_name in st.session_state.get("city_tehsils", {})]
    with city_col:
        selected_city = st.selectbox("City", ["-- Select City --"] + available_cities, disabled=selected_district == "-- Select District --")
    with tehsil_col:
        selected_tehsil_options = st.session_state.get("city_tehsils", {}).get(selected_city, []) if selected_city != "-- Select City --" else []
        selected_tehsil = st.selectbox("Tehsil", ["-- Select Tehsil --"] + selected_tehsil_options, disabled=selected_city == "-- Select City --")

    with st.sidebar:
        st.title("💰 Billing Detail")
        if not selected_subjects:
            st.write("Please select at least one subject to see fee range.")
        elif selected_city == "-- Select City --" or selected_tehsil == "-- Select Tehsil --":
            st.write("Select city and tehsil to see fee range.")
        else:
            fee_text, base_fee, fee_note = calculate_student_fee(selected_city, selected_tehsil, selected_class, count)
            if fee_text:
                st.write(f"### Standard Fee: {fee_text} PKR")
                if fee_note:
                    st.markdown(f"<p style='color:#ffffff; background:rgba(255,193,7,0.18); border:1px solid rgba(255,193,7,0.45); border-radius:8px; padding:8px 10px;'>{fee_note}</p>", unsafe_allow_html=True)
            else:
                st.markdown(
                    "<p style='color:#ffffff; background:rgba(255,193,7,0.18); border:1px solid rgba(255,193,7,0.45); border-radius:8px; padding:10px 12px;'>City/tehsil or class selection does not support this fee combination.</p>",
                    unsafe_allow_html=True,
                )

    Home_Address = st.text_area("Home_Address") # Is line mein student ka mukammal ghar ka pata likha jaye ga
    location_parts = []
    if selected_district != "-- Select District --":
        location_parts.append(selected_district)
    if selected_city != "-- Select City --":
        location_parts.append(selected_city)
    if selected_tehsil != "-- Select Tehsil --":
        location_parts.append(selected_tehsil)
    if Home_Address.strip():
        location_parts.append(Home_Address.strip())
    formatted_home_address = ", ".join(location_parts)
    student_maps_link = ""
    if formatted_home_address.strip():
        encoded_address = quote_plus(formatted_home_address.strip())
        student_maps_link = f"https://www.google.com/maps/search/?api=1&query={encoded_address}"
    parent_message = st.text_area("Message for Admin (optional)")
    transaction_id = st.text_input("EasyPaisa Transaction ID")
    s_loc, s_pay = st.columns(2)
    with s_loc:
        st.markdown("#### Student Location")
        s_lat = st.number_input("Latitude", value=31.5204, format="%.6f", key="student_lat")
        s_lon = st.number_input("Longitude", value=74.3587, format="%.6f", key="student_lon")
        st.caption("If you fill the address above, map link is generated automatically. Otherwise enter latitude/longitude manually.")
    with s_pay:
        st.markdown("#### Easypaisa")
        st.markdown(
            "<p style='color:#ffffff; font-weight:700; margin:0;'>Account: 03417503800</p>",
            unsafe_allow_html=True,
        )
        st.link_button("Easypaisa Account", "https://easypaisa.com.pk")
        s_receipt = st.file_uploader("Upload receipt", type=["png", "jpg", "jpeg"], key="student_receipt")

    if st.button("Submit Admission"): # Jab is button par click ho, to niche wala kaam kare
        if fee_text is None and fee_note:
            st.error(fee_note)
        else:
            receipt_path = ""
            if s_receipt is not None:
                receipt_path = os.path.join("receipts", f"student_{Student_Full_Name}_{s_receipt.name}".replace(" ", "_"))
                with open(receipt_path, "wb") as file_out:
                    file_out.write(s_receipt.getbuffer())
            c.execute(
            """
            INSERT INTO students
            (Student_Name, Father_Name, Selected_Class, Selected_Group, Subjects_List, Subjects_Count, Base_Fee, Final_Fee, Contact, WhatsApp_Number, Home_Address, Map_Location, Easypaisa_Receipt, Transaction_ID)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                Student_Full_name,
                Father_name,
                selected_class,
                selected_group,
                ", ".join(selected_subjects),
                count,
                base_fee,
                base_fee,
                Contact_number,
                Parent_WhatsApp,
                formatted_home_address,
                student_maps_link if student_maps_link else f"{s_lat},{s_lon}",
                receipt_path,
                transaction_id.strip(),
            ),
        )
        student_id = c.lastrowid
        if parent_message.strip():
            c.execute(
                """
                INSERT INTO admin_student_chat (student_id, sender_role, sender_name, message, created_at, unread_admin)
                VALUES (?, 'parent', ?, ?, ?, 1)
                """,
                (student_id, Student_Full_name, parent_message.strip(), str(datetime.datetime.now())),
            )
        conn.commit()
        st.markdown(
            f"<p style='color:{current_text_color}; font-weight:700; font-size:16px;'>Admission form submitted successfully.</p>",
            unsafe_allow_html=True,
        )
    st.markdown("<p class='location-label'>📍 Student Location (Address Based)</p>", unsafe_allow_html=True)
    if formatted_home_address.strip():
        st.markdown(
            f"""
            <div class='location-box'>
                <p style='color:#a8c4e8; font-size:12px; margin:0 0 6px 0;'>🗺️ Google Maps Location Link:</p>
                <a href='{student_maps_link}' target='_blank' class='map-link'>📌 {formatted_home_address}</a>
                <p style='color:rgba(255,255,255,0.45); font-size:11px; margin:8px 0 0 0;'>
                    Link par click karke Google Maps mein location dekhein.
                </p>
            </div>
            <div class='location-box' style='margin-top:8px; border-color:rgba(77,166,255,0.35);'>
                <p style='color:#a8c4e8; font-size:12px; margin:0 0 6px 0;'>🔗 Copy Link:</p>
                <p style='color:#ffffff; font-size:12px; margin:0; word-break:break-all;'>{student_maps_link}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            """
            <div class='location-box'>
                <p style='color:rgba(255,255,255,0.42); font-size:13px; margin:0; text-align:center;'>
                    ⬆️ Home_Address bharain, Google Maps link yahan auto-show ho jayega.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
elif choice == "For Teacher Registration":
    st.image(r"c:\Users\ADMIN\Downloads\WhatsApp Image 2026-04-14 at 7.45.13 AM.jpeg")
    st.markdown("<h1 style='color:#ffffff;'>📋 Teacher Registration Form</h1>", unsafe_allow_html=True)
    t_name = st.text_input("Teacher Full Name")
    t_fname = st.text_input("Father's Name")
    t_cnic = st.text_input("CNIC / ID Card Number")
    t_whatsapp = st.text_input("Teacher WhatsApp Number")
    t_district_col, t_city_col, t_tehsil_col = st.columns(3)
    teacher_all_districts = sorted(list(st.session_state.get("district_cities", {}).keys()))
    with t_district_col:
        t_selected_district = st.selectbox("District", ["-- Select District --"] + teacher_all_districts, key="teacher_district")
    teacher_available_cities = st.session_state.get("district_cities", {}).get(t_selected_district, []) if t_selected_district != "-- Select District --" else []
    teacher_available_cities = [c_name for c_name in teacher_available_cities if c_name in st.session_state.get("city_tehsils", {})]
    with t_city_col:
        t_selected_city = st.selectbox(
            "City",
            ["-- Select City --"] + teacher_available_cities,
            disabled=t_selected_district == "-- Select District --",
            key="teacher_city",
        )
    with t_tehsil_col:
        teacher_tehsil_options = st.session_state.get("city_tehsils", {}).get(t_selected_city, []) if t_selected_city != "-- Select City --" else []
        t_selected_tehsil = st.selectbox(
            "Tehsil",
            ["-- Select Tehsil --"] + teacher_tehsil_options,
            disabled=t_selected_city == "-- Select City --",
            key="teacher_tehsil",
        )
    t_address = st.text_area("Home Address")
    teacher_location_parts = []
    if t_selected_district != "-- Select District --":
        teacher_location_parts.append(t_selected_district)
    if t_selected_city != "-- Select City --":
        teacher_location_parts.append(t_selected_city)
    if t_selected_tehsil != "-- Select Tehsil --":
        teacher_location_parts.append(t_selected_tehsil)
    if t_address.strip():
        teacher_location_parts.append(t_address.strip())
    formatted_teacher_address = ", ".join(teacher_location_parts)
    c.execute("SELECT notice_text, media_path, created_at FROM notices WHERE audience = 'teachers' ORDER BY id DESC LIMIT 3")
    teacher_notices = c.fetchall()
    if teacher_notices:
        with st.expander("Latest Teacher Notices"):
            for n_text, n_media, n_time in teacher_notices:
                st.write(f"[{n_time}] {n_text}")
                if n_media:
                    st.caption(f"Attachment: {n_media}")
    st.markdown("<h3 style='color:#ffffff;'>Experience Details (max 7)</h3>", unsafe_allow_html=True)

    if "teacher_experiences" not in st.session_state:
        st.session_state.teacher_experiences = []
    if "teacher_exp_step" not in st.session_state:
        st.session_state.teacher_exp_step = 1

    saved_experiences = st.session_state.teacher_experiences

    if saved_experiences:
        st.markdown("<h3 style='color:#ffffff;'>Added Experiences</h3>", unsafe_allow_html=True)
        for idx, exp_item in enumerate(saved_experiences, start=1):
            subjects_str = ", ".join(exp_item['subjects']) if 'subjects' in exp_item else exp_item.get('subject', '')
            st.markdown(
                f"<p style='color:#ffffff; background:rgba(255,255,255,0.07); border:1px solid rgba(255,255,255,0.2); border-radius:8px; padding:8px 10px; margin:6px 0;'>"
                f"{idx}. {exp_item['institute']} | Class: {exp_item['class_level']} | Subject: {subjects_str} | {exp_item['year']}"
                f"</p>",
                unsafe_allow_html=True,
            )

    if len(saved_experiences) < 7:
        exp_no = st.session_state.teacher_exp_step
        if exp_no <= len(saved_experiences):
            exp_no = len(saved_experiences) + 1
            st.session_state.teacher_exp_step = exp_no
        st.caption(f"Experience #{exp_no}")
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            exp_institute = st.text_input("Institute Name", key=f"exp_institute_{exp_no}")
        with col2:
            exp_class = st.selectbox(
                "Class",
                ["Junior Classes", "Middle", "Matric", "Intermediate", "O Levels", "A Levels"],
                key=f"exp_class_{exp_no}",
            )
        with col3:
            if exp_class == "Junior Classes":
                exp_subject = st.multiselect(
                    "Subjects",
                    ["English", "Mathematics", "Science", "Urdu", "History", "Computer"],
                    key=f"exp_subject_{exp_no}",
                )
            else:
                exp_subject = st.selectbox(
                    "Subject",
                    ["Mathematics", "Physics", "Chemistry", "Computer", "English", "Urdu", "Biology", "General", "Quran Translation", "History"],
                    key=f"exp_subject_{exp_no}",
                )
        with col4:
            exp_year = st.selectbox(
                "Year",
                ["1 year", "2 years", "3 years", "4 years", "5 years", "6 years", "7 years", "8 years", "9 years", "10 years"],
                key=f"exp_year_{exp_no}",
            )

        confirm_exp = st.checkbox(f"Tick to confirm Experience #{exp_no}", key=f"exp_confirm_{exp_no}")
        if confirm_exp and f"exp_added_{exp_no}" not in st.session_state:
            if not exp_institute.strip():
                st.error("Institute name likhna zaroori hai.")
            elif exp_class == "Junior Classes" and not exp_subject:
                st.error("Junior Classes ke liye kam az kam ek subject select karein.")
            elif exp_class != "Junior Classes" and not exp_subject:
                st.error("Subject select karein.")
            else:
                subjects = exp_subject if isinstance(exp_subject, list) else [exp_subject]
                st.session_state.teacher_experiences.append(
                    {
                        "institute": exp_institute.strip(),
                        "class_level": exp_class,
                        "subjects": subjects,
                        "year": exp_year,
                    }
                )
                st.session_state[f"exp_added_{exp_no}"] = True
                st.success(f"Experience #{exp_no} submit ho gaya.")
                st.rerun()

        if f"exp_added_{exp_no}" in st.session_state and len(saved_experiences) < 7:
            if st.button("Next Experience", key=f"next_exp_{exp_no}"):
                st.session_state.teacher_exp_step = min(exp_no + 1, 7)
                st.rerun()
    else:
        st.success("Aap 7 experiences add kar chuke hain.")

    if st.button("Reset Experiences"):
        st.session_state.teacher_experiences = []
        st.session_state.teacher_exp_step = 1
        for i in range(1, 8):
            st.session_state.pop(f"exp_added_{i}", None)
            st.session_state.pop(f"exp_confirm_{i}", None)
        st.rerun()

    st.markdown(
        """
        <style>
        div[data-testid="stVerticalBlock"] div.stButton {
            margin-top: 0.2rem;
            margin-bottom: 0.2rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    c_loc, c_pay = st.columns(2)
    with c_loc:
        st.markdown("<h4 style='color:#ffffff; margin-bottom:6px;'>Teacher Location</h4>", unsafe_allow_html=True)
        t_lat = st.number_input("Latitude", value=31.5204, format="%.6f", key="teacher_lat")
        t_lon = st.number_input("Longitude", value=74.3587, format="%.6f", key="teacher_lon")
        st.caption("If you fill the address above, map link is generated automatically. Otherwise enter latitude/longitude manually.")
    with c_pay:
        st.markdown("#### Easypaisa")
        st.markdown(
            "<p style='color:#ffffff; font-weight:700; margin:0;'>Account: 03417503800</p>",
            unsafe_allow_html=True,
        )
        st.link_button("Easypaisa Account", "https://easypaisa.com.pk")
        t_receipt = st.file_uploader("Upload receipt", type=["png", "jpg", "jpeg"], key="teacher_receipt")
    t_message = st.text_area("Message for Admin (optional)")
    teacher_maps_link = ""
    if formatted_teacher_address.strip():
        encoded_teacher_address = quote_plus(formatted_teacher_address.strip())
        teacher_maps_link = f"https://www.google.com/maps/search/?api=1&query={encoded_teacher_address}"

    if st.button("Submit Registration"):
        if not t_name.strip() or not t_cnic.strip():
            st.error("Teacher Name aur CNIC lazmi hain.")
        elif len(t_cnic.strip()) < 5:
            st.error("CNIC/ID valid format mein likhen.")
        elif len(st.session_state.teacher_experiences) == 0:
            st.error("Kam az kam aik experience add karein.")
        else:
            c.execute("SELECT id FROM teachers WHERE cnic = ?", (t_cnic.strip(),))
            already = c.fetchone()
            if already:
                st.error("Yeh teacher pehle application de chuka hai. Dobara apply nahi kar sakta.")
            else:
                teacher_receipt_path = ""
                if t_receipt is not None:
                    teacher_receipt_path = os.path.join("receipts", f"teacher_{t_name}_{t_receipt.name}".replace(" ", "_"))
                    with open(teacher_receipt_path, "wb") as file_out:
                        file_out.write(t_receipt.getbuffer())
                c.execute(
                    """
                    INSERT INTO teachers
                    (teacher_name, father_name, cnic, home_address, experiences, teacher_location, whatsapp_number, easypaisa_receipt, teacher_partition)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        t_name.strip(),
                        t_fname.strip(),
                        t_cnic.strip(),
                        formatted_teacher_address,
                        json.dumps(st.session_state.teacher_experiences),
                        teacher_maps_link if teacher_maps_link else f"{t_lat},{t_lon}",
                        t_whatsapp.strip(),
                        teacher_receipt_path,
                        get_teacher_partition(st.session_state.teacher_experiences),
                    ),
                )
                teacher_id = c.lastrowid
                if t_message.strip():
                    c.execute(
                        """
                        INSERT INTO admin_teacher_chat (teacher_id, sender_role, sender_name, message, created_at, unread_admin)
                        VALUES (?, 'teacher', ?, ?, ?, 1)
                        """,
                        (teacher_id, t_name.strip(), t_message.strip(), str(datetime.datetime.now())),
                    )
                conn.commit()
                st.session_state.t_name_val = t_name # Auto-fill ke liye naam save kiya
                st.session_state.t_experience_data = st.session_state.teacher_experiences
                st.session_state.show_agreement = True
                st.session_state.teacher_experiences = []
                st.session_state.teacher_exp_step = 1
                for i in range(1, 8):
                    st.session_state.pop(f"exp_added_{i}", None)
                    st.session_state.pop(f"exp_confirm_{i}", None)
                st.markdown(
                    f"<p style='color:{current_text_color}; font-weight:700; font-size:16px;'>Teacher application submitted successfully.</p>",
                    unsafe_allow_html=True,
                )
                st.rerun()
    st.markdown("<p class='location-label'>📍 Teacher Location (Address Based)</p>", unsafe_allow_html=True)
    if formatted_teacher_address.strip():
        st.markdown(
            f"""
            <div class='location-box'>
                <p style='color:#a8c4e8; font-size:12px; margin:0 0 6px 0;'>🗺️ Google Maps Location Link:</p>
                <a href='{teacher_maps_link}' target='_blank' class='map-link'>📌 {formatted_teacher_address}</a>
                <p style='color:rgba(255,255,255,0.45); font-size:11px; margin:8px 0 0 0;'>
                    Link par click karke Google Maps mein location dekhein.
                </p>
            </div>
            <div class='location-box' style='margin-top:8px; border-color:rgba(77,166,255,0.35);'>
                <p style='color:#a8c4e8; font-size:12px; margin:0 0 6px 0;'>🔗 Copy Link:</p>
                <p style='color:#ffffff; font-size:12px; margin:0; word-break:break-all;'>{teacher_maps_link}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            """
            <div class='location-box'>
                <p style='color:rgba(255,255,255,0.42); font-size:13px; margin:0; text-align:center;'>
                    ⬆️ Home Address bharain, Google Maps link yahan auto-show ho jayega.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    if st.session_state.get("show_agreement", False):
        img_url = "https://i.postimg.cc/Xvxz1j3b/agreement-jpg.jpg"
        st.image(img_url, width='stretch')
        t_display = st.session_state.get('t_name_val', 'Teacher')
        st.markdown(
            f"""
            <div style="text-align: center; border: 1px solid #ddd; padding: 10px; background-color: #f9f9f9;">
                <p><b>Teacher Name:</b> {st.session_state.get('t_name_val', 'N/A')}</p>
            </div>
            """,
            unsafe_allow_html=True
        )
        st.info(f"Agreement for: {st.session_state.get('t_name_val', 'Teacher')}")
        if st.button("✅ I Agree to these Terms"):
            st.session_state.agreement_signed = True
            st.markdown(
                f"<p style='color:{current_text_color}; font-weight:700; font-size:16px;'>Agreement submitted successfully for {st.session_state.get('t_name_val', 'Teacher')}.</p>",
                unsafe_allow_html=True,
            )
elif choice == "Setup":
    st.markdown("<h2 style='color:#ffffff;'>Setup</h2>", unsafe_allow_html=True)
    setup_password = st.text_input("Setup password", type="password", max_chars=4, key="setup_password")
    if setup_password != st.session_state["passwords"]["Setup"]:
        if setup_password:
            st.error("Ghalat setup password.")
        else:
            st.info("Setup access ke liye password darj karein.")
    else:
        st.markdown(
            "<p style='color:#ffffff; background:rgba(40,167,69,0.25); border:1px solid rgba(40,167,69,0.55); border-radius:8px; padding:10px 12px;'>Setup access granted.</p>",
            unsafe_allow_html=True,
        )
        st.success("Setup unlock ho gaya hai.")
        if "setup_panel" not in st.session_state:
            st.session_state["setup_panel"] = "city"

        st.markdown("### Setup Menu")
        m1, m2, m3 = st.columns(3)
        with m1:
            if st.button("🏙️ City/Tehsil", width='stretch', key="setup_nav_city"):
                st.session_state["setup_panel"] = "city"
            if st.button("👨‍🏫 Teacher", width='stretch', key="setup_nav_teacher"):
                st.session_state["setup_panel"] = "teacher"
        with m2:
            if st.button("👩‍🎓 Student", width='stretch', key="setup_nav_student"):
                st.session_state["setup_panel"] = "student"
            if st.button("📍 Location", width='stretch', key="setup_nav_location"):
                st.session_state["setup_panel"] = "location"
            if st.button("🎨 Color / Font", width='stretch', key="setup_nav_appearance"):
                st.session_state["setup_panel"] = "appearance"
        with m3:
            if st.button("💰 Accounts", width='stretch', key="setup_nav_accounts"):
                st.session_state["setup_panel"] = "accounts"
            if st.button("📊 Reports", width='stretch', key="setup_nav_reports"):
                st.session_state["setup_panel"] = "reports"
            if st.button("🔑 Password", width='stretch', key="setup_nav_password"):
                st.session_state["setup_panel"] = "password"

        panel = st.session_state.get("setup_panel", "city")
        st.markdown("---")

        if panel == "city":
            import pandas as pd

            st.markdown("<h4 style='color:#ffffff;'>🏙️ City & Tehsil Settings</h4>", unsafe_allow_html=True)
            st.caption(
                "Table se cities/tehsils manage karein; **Save** par student/teacher forms ki dropdown lists update ho jati hain."
            )

            def _city_tehsils_to_df(ct_map):
                rows = []
                nid = 1
                for city in sorted(ct_map.keys()):
                    for tehsil in ct_map[city]:
                        rows.append({"ID": nid, "City": city, "Tehsil": tehsil})
                        nid += 1
                if not rows:
                    return pd.DataFrame(columns=["ID", "City", "Tehsil"])
                return pd.DataFrame(rows)

            if st.button("Reset to Punjab + Islamabad Default List", key="setup_new_reset_defaults"):
                st.session_state["city_tehsils"] = {city: list(tehsils) for city, tehsils in DEFAULT_CITY_TEHSILS.items()}
                st.session_state["district_cities"] = {district: list(cities) for district, cities in DEFAULT_DISTRICT_CITIES.items()}
                st.session_state.pop("setup_location_data", None)
                st.success("Default list restore ho gayi.")
                st.rerun()

            if "setup_location_data" not in st.session_state:
                st.session_state["setup_location_data"] = _city_tehsils_to_df(st.session_state.get("city_tehsils", {}))

            st.write("Nayi row ke liye table ke neeche **+** dabayein. Changes ke baad **Save** karein.")

            edited_df = st.data_editor(
                st.session_state["setup_location_data"],
                num_rows="dynamic",
                width='stretch',
                key="setup_location_editor",
                column_config={
                    "ID": st.column_config.NumberColumn("ID", disabled=True, format="%d"),
                    "City": st.column_config.TextColumn("City", max_chars=100),
                    "Tehsil": st.column_config.TextColumn("Tehsil", max_chars=100),
                },
                hide_index=True,
            )

            save_col, _ = st.columns([1, 4])
            with save_col:
                save_clicked = st.button("💾 Save Changes", width='stretch', key="setup_city_tehsil_save")

            if save_clicked:
                if edited_df.empty:
                    st.error("Kam az kam ek row darkar hai.")
                else:
                    city_series = edited_df["City"].astype(str).str.strip()
                    tehsil_series = edited_df["Tehsil"].astype(str).str.strip()
                    empty_city = city_series.eq("") | city_series.str.lower().eq("nan")
                    empty_tehsil = tehsil_series.eq("") | tehsil_series.str.lower().eq("nan")
                    if (empty_city | empty_tehsil).any():
                        st.error("❌ City aur Tehsil dono fields zaroor bharein!")
                    else:
                        new_map = {}
                        for c, t in zip(city_series, tehsil_series):
                            new_map.setdefault(c, [])
                            if t not in new_map[c]:
                                new_map[c].append(t)
                        new_map = {c: sorted(ts) for c, ts in new_map.items()}
                        st.session_state["city_tehsils"] = new_map
                        dc = {k: list(v) for k, v in st.session_state.get("district_cities", {}).items()}
                        for c in new_map:
                            if not any(c in cities for cities in dc.values()):
                                dc.setdefault(c, [c])
                        st.session_state["district_cities"] = dc
                        st.session_state["setup_location_data"] = _city_tehsils_to_df(new_map)
                        st.success("✅ City/Tehsil list save ho gayi!")
                        st.rerun()

            st.stop()

        if panel == "teacher":
            import pandas as pd

            st.markdown("<h4 style='color:#ffffff;'>👨‍🏫 Teacher Management (Setup)</h4>", unsafe_allow_html=True)
            st.caption("Sheet order: **☑ checkbox → T_ID → Name → Subject → Status**. Ek waqt mein ek hi checkbox.")

            c.execute(
                """
                SELECT id, teacher_name, father_name, cnic, home_address, experiences,
                       teacher_location, whatsapp_number, blocked,
                       engagement_status, record_bucket, paid_amount, tuition_start_date
                FROM teachers ORDER BY id DESC
                """
            )
            rows = c.fetchall()
            if not rows:
                st.info("Koi teacher record nahi mila.")
                st.stop()

            base_df = pd.DataFrame(
                rows,
                columns=[
                    "_tid",
                    "Name",
                    "Father_Name",
                    "CNIC",
                    "Home_Address",
                    "Experiences",
                    "Teacher_Location",
                    "WhatsApp",
                    "_blocked",
                    "_engagement",
                    "_record_bucket",
                    "_paid_amount",
                    "_tuition_start",
                ],
            )
            base_df["T_ID"] = base_df["_tid"].apply(lambda x: f"T-{int(x):03d}")
            base_df["Subject"] = base_df["Experiences"].apply(teacher_subjects_summary_from_experiences)
            base_df["Status"] = base_df.apply(
                lambda r: teacher_ui_status_from_row(
                    r["_blocked"], r["_engagement"], r["_record_bucket"]
                ),
                axis=1,
            )

            picked = st.session_state.get("setup_teacher_pick")
            base_df["Select"] = base_df["T_ID"].astype(str).eq(str(picked)) if picked else False

            edited_teacher_df = st.data_editor(
                base_df[["Select", "T_ID", "Name", "Subject", "Status"]],
                column_order=["Select", "T_ID", "Name", "Subject", "Status"],
                column_config={
                    "Select": st.column_config.CheckboxColumn(
                        "☑",
                        help="Teacher select karein (ek waqt mein ek).",
                        default=False,
                    ),
                    "T_ID": st.column_config.TextColumn("T_ID", disabled=True),
                    "Name": st.column_config.TextColumn("Name", disabled=True),
                    "Subject": st.column_config.TextColumn("Subject", disabled=True),
                    "Status": st.column_config.TextColumn("Status", disabled=True),
                },
                hide_index=True,
                width='stretch',
                key="setup_teacher_table_editor",
            )

            n_sel = int(edited_teacher_df["Select"].sum()) if "Select" in edited_teacher_df.columns else 0
            if n_sel > 1:
                st.warning("⚠️ Ek waqt mein sirf ek teacher select karein — extra checkboxes hata dein.")
                st.session_state.pop("setup_teacher_pick", None)
                selected_teacher = pd.DataFrame()
            elif n_sel == 1:
                selected_teacher = edited_teacher_df[edited_teacher_df["Select"]]
                st.session_state["setup_teacher_pick"] = str(selected_teacher.iloc[0]["T_ID"])
            else:
                st.session_state.pop("setup_teacher_pick", None)
                selected_teacher = pd.DataFrame()

            if not selected_teacher.empty:
                t_label = str(selected_teacher.iloc[0]["T_ID"])
                tid = int(str(t_label).split("-", 1)[1])
                row = next(r for r in rows if int(r[0]) == tid)
                (
                    _tid,
                    t_name,
                    t_father,
                    t_cnic,
                    t_home,
                    t_exp_raw,
                    t_teacher_location,
                    t_whatsapp,
                    t_blocked,
                    t_engagement,
                    t_record_bucket,
                    t_paid,
                    t_start_date,
                ) = row
                subj_hint = teacher_subjects_summary_from_experiences(t_exp_raw)
                qual_hint = teacher_qualification_from_experiences(t_exp_raw)
                ui_stat = teacher_ui_status_from_row(t_blocked, t_engagement, t_record_bucket)

                st.divider()
                st.markdown(f"### 📝 Editing: **{t_name}** — `{t_label}`")

                status_opts = ["Active", "Blocked", "Left"]
                status_index = status_opts.index(ui_stat) if ui_stat in status_opts else 0

                with st.form("setup_edit_teacher_form", clear_on_submit=False):
                    col1, col2 = st.columns(2)
                    with col1:
                        t_name_in = st.text_input("👤 Teacher Name", value=t_name or "", key="setup_et_name")
                        t_father_in = st.text_input("👤 Father Name", value=t_father or "", key="setup_et_father")
                        t_cnic_in = st.text_input("🆔 CNIC", value=t_cnic or "", key="setup_et_cnic")
                        t_subject_in = st.text_input(
                            "📚 Subject / Specialization",
                            value=subj_hint,
                            key="setup_et_subject",
                        )
                        t_qual_in = st.text_input(
                            "🎓 Qualification",
                            value=qual_hint,
                            key="setup_et_qual",
                        )
                    with col2:
                        t_status_in = st.selectbox(
                            "📌 Status",
                            status_opts,
                            index=status_index,
                            key="setup_et_status",
                        )
                        t_phone_in = st.text_input(
                            "📞 Contact (WhatsApp)",
                            value=t_whatsapp or "",
                            key="setup_et_phone",
                        )
                        t_salary_in = st.text_input(
                            "💰 Paid amount (Rs)",
                            value=str(int(t_paid or 0)),
                            key="setup_et_salary",
                        )
                        t_join_in = st.text_input(
                            "📅 Tuition start / join date",
                            value=str(t_start_date or ""),
                            key="setup_et_join",
                        )

                    st.markdown("---")
                    t_home_in = st.text_area(
                        "🏠 Home Address",
                        value=t_home or "",
                        height=100,
                        key="setup_et_home",
                    )
                    t_location_in = st.text_input(
                        "🗺 Map Location",
                        value=t_teacher_location or "",
                        key="setup_et_map",
                    )
                    st.markdown("---")
                    b1, b2, b3, b4 = st.columns(4)
                    with b1:
                        save_t = st.form_submit_button("💾 Save / Edit", width='stretch')
                    with b2:
                        delete_t = st.form_submit_button(
                            "🗑 Delete",
                            width='stretch',
                            type="primary",
                        )
                    with b3:
                        block_t = st.form_submit_button("🚫 Block", width='stretch')
                    with b4:
                        rejoin_t = st.form_submit_button("🔄 Rejoin", width='stretch')

                new_exp_json = teacher_patch_experiences_fields(
                    t_exp_raw, t_subject_in, t_qual_in,
                )
                try:
                    json.loads(new_exp_json)
                except json.JSONDecodeError:
                    new_exp_json = t_exp_raw if t_exp_raw else "[]"

                paid_parsed = teacher_parse_paid_amount_text(t_salary_in, t_paid)

                if save_t:
                    if not (t_name_in or "").strip():
                        st.error("Teacher name khali nahi ho sakta.")
                    elif paid_parsed is None:
                        st.error("Paid amount valid number hona chahiye.")
                    else:
                        if t_status_in == "Active":
                            blk, eng, rb = 0, "Active", "Active"
                        elif t_status_in == "Blocked":
                            blk = 1
                            eng, rb = t_engagement or "Active", t_record_bucket or "Active"
                        else:
                            blk, eng, rb = 0, "Left", "History"
                        c.execute(
                            """
                            UPDATE teachers SET teacher_name=?, father_name=?, cnic=?, home_address=?,
                                experiences=?, teacher_location=?, whatsapp_number=?,
                                blocked=?, engagement_status=?, record_bucket=?,
                                paid_amount=?, tuition_start_date=?
                            WHERE id=?
                            """,
                            (
                                t_name_in.strip(),
                                t_father_in.strip(),
                                t_cnic_in.strip(),
                                t_home_in.strip(),
                                new_exp_json,
                                t_location_in.strip(),
                                t_phone_in.strip(),
                                blk,
                                eng,
                                rb,
                                paid_parsed,
                                t_join_in.strip(),
                                tid,
                            ),
                        )
                        conn.commit()
                        st.success(f"✅ {t_name_in.strip()} ka record update ho gaya!")
                        st.session_state.pop("setup_teacher_pick", None)
                        st.rerun()

                if delete_t:
                    c.execute("DELETE FROM admin_teacher_chat WHERE teacher_id = ?", (tid,))
                    c.execute("DELETE FROM teacher_service_records WHERE teacher_id = ?", (tid,))
                    c.execute("DELETE FROM teachers WHERE id = ?", (tid,))
                    conn.commit()
                    st.warning(f"🗑 {t_name} ka record delete ho gaya!")
                    st.session_state.pop("setup_teacher_pick", None)
                    st.rerun()

                if block_t:
                    c.execute("UPDATE teachers SET blocked = 1 WHERE id = ?", (tid,))
                    conn.commit()
                    st.error(f"🚫 {t_name} block ho gaya!")
                    st.session_state.pop("setup_teacher_pick", None)
                    st.rerun()

                if rejoin_t:
                    c.execute(
                        """
                        UPDATE teachers SET blocked = 0, engagement_status = 'Active',
                            record_bucket = 'Active'
                        WHERE id = ?
                        """,
                        (tid,),
                    )
                    conn.commit()
                    st.info(f"🔄 {t_name} wapis active ho gaya!")
                    st.session_state.pop("setup_teacher_pick", None)
                    st.rerun()
            else:
                if n_sel == 0:
                    st.info("👆 Kisi teacher ka checkbox tick karein record dekhne aur edit karne ke liye.")

            st.stop()

        if panel == "student":
            import pandas as pd

            st.markdown("<h4 style='color:#ffffff;'>📋 Student Management (Setup)</h4>", unsafe_allow_html=True)
            st.caption("Sheet order: **☑ checkbox → ID → Name → City → Status**. Ek waqt mein ek hi checkbox.")

            c.execute(
                """
                SELECT id, Student_Name, Contact, WhatsApp_Number, Home_Address, Admission_Status,
                       Selected_Class, Selected_Group, Subjects_List, Map_Location
                FROM students ORDER BY id DESC
                """
            )
            rows = c.fetchall()
            if not rows:
                st.info("Koi student record nahi mila.")
                st.stop()

            base_df = pd.DataFrame(
                rows,
                columns=[
                    "_sid",
                    "Name",
                    "Contact",
                    "WhatsApp",
                    "Home_Address",
                    "_db_status",
                    "Class",
                    "Group",
                    "Subjects",
                    "Map_Location",
                ],
            )
            base_df["ID"] = base_df["_sid"].astype(int).astype(str)
            base_df["City"] = base_df["Home_Address"].apply(lambda h: student_home_address_segments(h)[1])
            base_df["Status"] = base_df["_db_status"].apply(student_admission_status_to_ui)

            picked = st.session_state.get("setup_student_pick")
            base_df["Select"] = base_df["ID"].astype(str).eq(str(picked)) if picked else False

            edited_df = st.data_editor(
                base_df[["Select", "ID", "Name", "City", "Status"]],
                column_order=["Select", "ID", "Name", "City", "Status"],
                column_config={
                    "Select": st.column_config.CheckboxColumn(
                        "☑",
                        help="Student ka form kholne ke liye tick karein (ek waqt mein ek).",
                        default=False,
                    ),
                    "ID": st.column_config.TextColumn("ID", disabled=True),
                    "Name": st.column_config.TextColumn("Name", disabled=True),
                    "City": st.column_config.TextColumn("City", disabled=True),
                    "Status": st.column_config.TextColumn("Status", disabled=True),
                },
                hide_index=True,
                width='stretch',
                key="setup_student_table_editor",
            )

            n_sel = int(edited_df["Select"].sum()) if "Select" in edited_df.columns else 0
            if n_sel > 1:
                st.warning("⚠️ Ek waqt mein sirf ek student select karein — extra checkboxes hata dein.")
                st.session_state.pop("setup_student_pick", None)
                selected_rows = pd.DataFrame()
            elif n_sel == 1:
                selected_rows = edited_df[edited_df["Select"]]
                sid_str = str(selected_rows.iloc[0]["ID"])
                st.session_state["setup_student_pick"] = sid_str
            else:
                st.session_state.pop("setup_student_pick", None)
                selected_rows = pd.DataFrame()

            if not selected_rows.empty:
                sid = int(selected_rows.iloc[0]["ID"])
                row = next(r for r in rows if int(r[0]) == sid)
                _rid, s_name, s_contact, s_whatsapp, s_home, s_db_stat, s_class, s_group, s_subjects, s_map = row
                _dist_hint, _c_hint, s_tehsil_hint, _rest_hint = student_home_address_segments(s_home or "")
                ui_status = student_admission_status_to_ui(s_db_stat)

                st.divider()
                st.markdown(f"### 📝 Editing: **{s_name}** — ID: `{sid}`")

                status_options = ["Pending", "Active", "Blocked", "Left"]
                status_index = status_options.index(ui_status) if ui_status in status_options else 0

                with st.form("setup_edit_student_form", clear_on_submit=False):
                    col1, col2 = st.columns(2)
                    with col1:
                        new_name = st.text_input("👤 Student Name", value=s_name or "", key="setup_es_name")
                        new_class = st.text_input("🎒 Class", value=s_class or "", key="setup_es_class")
                        new_group = st.text_input("📚 Group", value=s_group or "", key="setup_es_group")
                        new_contact = st.text_input("📞 Contact", value=s_contact or "", key="setup_es_contact")
                        new_whatsapp = st.text_input(
                            "📱 WhatsApp",
                            value=s_whatsapp or "",
                            key="setup_es_wa",
                        )
                    with col2:
                        new_status = st.selectbox(
                            "📌 Status",
                            status_options,
                            index=status_index,
                            key="setup_es_status",
                        )
                        new_city = st.text_input(
                            "🏙 City",
                            value=city_hint_from_home_address(s_home) or "",
                            key="setup_es_city",
                        )
                        new_tehsil = st.text_input("📍 Tehsil", value=s_tehsil_hint or "", key="setup_es_tehsil")
                        new_subjects = st.text_area(
                            "📘 Subjects",
                            value=s_subjects or "",
                            height=100,
                            key="setup_es_subjects",
                        )

                    st.markdown("---")
                    new_home = st.text_area(
                        "🏠 Full Home Address",
                        value=s_home or "",
                        height=100,
                        key="setup_es_home",
                    )
                    new_map_location = st.text_input(
                        "🗺 Map Location",
                        value=s_map or "",
                        key="setup_es_map",
                    )
                    st.markdown("---")
                    b1, b2, b3, b4 = st.columns(4)
                    with b1:
                        save = st.form_submit_button("✅ Save / Edit", width='stretch')
                    with b2:
                        delete = st.form_submit_button(
                            "🗑 Delete",
                            width='stretch',
                            type="primary",
                        )
                    with b3:
                        block = st.form_submit_button("🚫 Block", width='stretch')
                    with b4:
                        rejoin = st.form_submit_button("🔄 Rejoin", width='stretch')

                stored_home = new_home.strip() if new_home.strip() else student_rebuild_home_address(s_home, new_city, new_tehsil)
                db_status_save = student_ui_status_to_db(new_status)

                if save:
                    if not (new_name or "").strip():
                        st.error("Student name khali nahi ho sakta.")
                    elif not stored_home.strip():
                        st.error("Home Address khali nahi ho sakta.")
                    else:
                        c.execute(
                            """
                            UPDATE students
                            SET Student_Name=?, Contact=?, WhatsApp_Number=?,
                                Home_Address=?, Map_Location=?, Subjects_List=?, Selected_Class=?, Selected_Group=?, Admission_Status=?
                            WHERE id=?
                            """,
                            (
                                new_name.strip(),
                                new_contact.strip(),
                                new_whatsapp.strip(),
                                stored_home,
                                new_map_location.strip(),
                                new_subjects.strip(),
                                new_class.strip(),
                                new_group.strip(),
                                db_status_save,
                                sid,
                            ),
                        )
                        conn.commit()
                        st.success(f"✅ {sid} — data update ho gaya!")
                        st.session_state.pop("setup_student_pick", None)
                        st.rerun()

                if delete:
                    c.execute("DELETE FROM admin_student_chat WHERE student_id = ?", (sid,))
                    c.execute("DELETE FROM students WHERE id = ?", (sid,))
                    conn.commit()
                    st.warning(f"🗑 {s_name} delete ho gaya!")
                    st.session_state.pop("setup_student_pick", None)
                    st.rerun()

                if block:
                    c.execute(
                        "UPDATE students SET Admission_Status='Blocked' WHERE id=?",
                        (sid,),
                    )
                    conn.commit()
                    st.error(f"🚫 {s_name} block ho gaya!")
                    st.session_state.pop("setup_student_pick", None)
                    st.rerun()

                if rejoin:
                    c.execute(
                        "UPDATE students SET Admission_Status='Enrolled' WHERE id=?",
                        (sid,),
                    )
                    conn.commit()
                    st.info(f"🔄 {s_name} wapis active (Enrolled) ho gaya!")
                    st.session_state.pop("setup_student_pick", None)
                    st.rerun()
            else:
                if n_sel == 0:
                    st.info("👆 Kisi student ka checkbox tick karein us ki details dekhne ke liye.")

            st.stop()

            if panel == "location":
                import math, json, re
                from urllib.parse import quote_plus

                st.markdown(
                    "<h4 style='color:#ffffff;'>📍 Location Matching — Student ↔ Teacher</h4>",
                    unsafe_allow_html=True,
                )
                st.caption(
                    "City / Class / Subject filter → student select → nearby teachers list (distance ke saath) → "
                    "notification ya WhatsApp bhejein."
                )

                # ── helpers (agar app.py mein pehle se hain tu duplicate nahi karein) ──

                def _extract_lat_lng(val):
                    if not val:
                        return None, None
                    text = str(val).strip()
                    m = re.match(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$", text)
                    if m:
                        return float(m.group(1)), float(m.group(2))
                    for pat in [
                        r"@(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)",
                        r"[?&]q=(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)",
                        r"[?&]query=(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)",
                    ]:
                        m2 = re.search(pat, text)
                        if m2:
                            return float(m2.group(1)), float(m2.group(2))
                    return None, None

                def _haversine(lat1, lng1, lat2, lng2):
                    R = 6371
                    dlat = math.radians(lat2 - lat1)
                    dlng = math.radians(lng2 - lng1)
                    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng / 2) ** 2
                    return round(R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)

                def _coords_ok(lat, lng):
                    try:
                        la, ln = float(lat), float(lng)
                        return not (math.isnan(la) or math.isnan(ln) or (abs(la) < 1e-9 and abs(ln) < 1e-9) or abs(la) > 90 or abs(ln) > 180)
                    except Exception:
                        return False

                def _addr_parts(home):
                    parts = [p.strip() for p in str(home or "").split(",") if p.strip()]
                    district = parts[0] if parts else ""
                    city     = parts[1] if len(parts) > 1 else ""
                    tehsil   = parts[2] if len(parts) > 2 else ""
                    return district, city, tehsil

                def _clean_pk(phone):
                    if not phone:
                        return None
                    p = re.sub(r"[^0-9+]", "", str(phone).strip())
                    if p.startswith("+"):
                        p = p[1:]
                    if p.startswith("0092"):
                        p = p[4:]
                    if p.startswith("92") and len(p) == 12:
                        return p
                    if p.startswith("0") and len(p) == 11:
                        return "92" + p[1:]
                    if len(p) == 10 and p.startswith("3"):
                        return "92" + p
                    return None

                def _teacher_subjects(exp_raw):
                    subs = []
                    try:
                        parsed = json.loads(exp_raw) if exp_raw else []
                    except Exception:
                        parsed = []
                    if isinstance(parsed, list):
                        for item in parsed:
                            if isinstance(item, dict):
                                if "subjects" in item:
                                    subs.extend([s.strip() for s in item["subjects"] if str(s).strip()])
                                elif item.get("subject"):
                                    subs.append(str(item["subject"]).strip())
                    return sorted(set(s for s in subs if s))

                # ── fetch data ──
                c.execute(
                    """
                    SELECT id, Student_Name, Selected_Class, Selected_Group, Subjects_List,
                           Map_Location, Home_Address, WhatsApp_Number, Contact
                    FROM students
                    WHERE Admission_Status NOT IN ('Blocked','Left')
                    ORDER BY id DESC
                    """
                )
                all_students = c.fetchall()

                c.execute(
                    """
                    SELECT id, teacher_name, experiences, teacher_location, whatsapp_number, home_address, blocked
                    FROM teachers
                    WHERE record_bucket = 'Active' AND blocked = 0
                    ORDER BY id DESC
                    """
                )
                all_teachers = c.fetchall()

                # ── build lookup structures ──
                student_records = []
                for row in all_students:
                    sid, sname, sclass, sgroup, ssubs, sloc, shome, swp, scont = row
                    slat, slng = _extract_lat_lng(sloc)
                    _, scity, stehsil = _addr_parts(shome)
                    subs_list = [s.strip() for s in (ssubs or "").split(",") if s.strip()]
                    student_records.append({
                        "id": sid, "name": sname or f"Student #{sid}",
                        "class": sclass or "", "group": sgroup or "",
                        "subjects": subs_list,
                        "lat": slat, "lng": slng,
                        "city": scity, "tehsil": stehsil,
                        "wp": swp or scont or "",
                        "loc_raw": sloc or "",
                    })

                teacher_records = []
                for row in all_teachers:
                    tid, tname, texp, tloc, twp, thome, tblocked = row
                    tlat, tlng = _extract_lat_lng(tloc)
                    _, tcity, ttehsil = _addr_parts(thome)
                    tsubs = _teacher_subjects(texp)
                    teacher_records.append({
                        "id": tid, "name": tname or f"Teacher #{tid}",
                        "subjects": tsubs,
                        "lat": tlat, "lng": tlng,
                        "city": tcity, "tehsil": ttehsil,
                        "wp": twp or "",
                        "loc_raw": tloc or "",
                    })

                # ── Tab selection ──
                loc_tab = st.radio(
                    "View",
                    ["👩‍🎓 Student → Teachers", "👨‍🏫 Teacher → Students"],
                    horizontal=True,
                    key="loc_tab_main",
                )

                st.markdown("---")

                # ════════════════════════════════════════════════════════
                # TAB 1 — Student → Teachers
                # ════════════════════════════════════════════════════════
                if loc_tab == "👩‍🎓 Student → Teachers":

                    # ── Step 1: Filters ──
                    st.markdown("### Step 1 — Filter Students")

                    all_cities = sorted({s["city"] for s in student_records if s["city"]})
                    f1, f2, f3 = st.columns(3)
                    with f1:
                        sel_city = st.selectbox("City", ["-- All --"] + all_cities, key="loc_s_city")
                    with f2:
                        all_classes = sorted({s["class"] for s in student_records if s["class"]})
                        sel_class = st.selectbox("Class", ["-- All --"] + all_classes, key="loc_s_class")
                    with f3:
                        all_subs = sorted({sub for s in student_records for sub in s["subjects"]})
                        sel_sub = st.selectbox("Subject", ["-- All --"] + all_subs, key="loc_s_sub")

                    filtered_students = student_records
                    if sel_city != "-- All --":
                        filtered_students = [s for s in filtered_students if s["city"] == sel_city]
                    if sel_class != "-- All --":
                        filtered_students = [s for s in filtered_students if s["class"] == sel_class]
                    if sel_sub != "-- All --":
                        filtered_students = [s for s in filtered_students if sel_sub in s["subjects"]]

                    st.caption(f"{len(filtered_students)} students match filter")

                    # ── Step 2: Student checkboxes ──
                    st.markdown("### Step 2 — Student select karein (tick karein)")

                    if not filtered_students:
                        st.info("Koi student filter se match nahi kiya.")
                        st.stop()

                    selected_student_ids = []
                    for s in filtered_students:
                        label = (
                            f"**{s['name']}** | Class: {s['class']} | "
                            f"Subjects: {', '.join(s['subjects']) or '—'} | "
                            f"City: {s['city']} | Tehsil: {s['tehsil']} | "
                            f"WP: {s['wp'] or '—'}"
                        )
                        checked = st.checkbox(label, key=f"loc_stu_chk_{s['id']}")
                        if checked:
                            selected_student_ids.append(s["id"])

                    if not selected_student_ids:
                        st.info("👆 Kam az kam ek student tick karein — teachers ki list neeche ayegi.")
                        st.stop()

                    # ── Step 3: Find nearby teachers ──
                    st.markdown("---")
                    st.markdown("### Step 3 — Nearby Teachers (sorted by distance)")

                    # Determine reference point = average of selected students
                    sel_s_data = [s for s in student_records if s["id"] in selected_student_ids]
                    valid_s = [s for s in sel_s_data if _coords_ok(s["lat"], s["lng"])]

                    # Subject filter for teachers = union of selected students' subjects
                    wanted_subjects = set()
                    for s in sel_s_data:
                        wanted_subjects.update(s["subjects"])

                    # Further narrow by the dropdown subject if chosen
                    if sel_sub != "-- All --":
                        wanted_subjects = {sel_sub}

                    # Build ranked teacher list
                    ranked = []
                    skipped_no_coords = 0
                    for t in teacher_records:
                        # Subject match
                        if wanted_subjects and not (wanted_subjects & set(t["subjects"])):
                            continue
                        # City match (soft — show anyway if no city filter)
                        if sel_city != "-- All --" and t["city"] and t["city"] != sel_city:
                            pass  # still show but note distance will be bigger

                        if not _coords_ok(t["lat"], t["lng"]):
                            skipped_no_coords += 1
                            continue

                        # Distance = min distance to any valid selected student
                        dists = []
                        for s in valid_s:
                            dists.append(_haversine(s["lat"], s["lng"], t["lat"], t["lng"]))
                        if not dists:
                            # No valid student coords — show teacher with distance = ?
                            ranked.append({"teacher": t, "dist": None})
                        else:
                            ranked.append({"teacher": t, "dist": min(dists)})

                    ranked_with_dist = [r for r in ranked if r["dist"] is not None]
                    ranked_no_dist   = [r for r in ranked if r["dist"] is None]
                    ranked_with_dist.sort(key=lambda x: x["dist"])
                    ranked_all = ranked_with_dist + ranked_no_dist

                    if not ranked_all:
                        st.warning("Koi matching teacher nahi mila (subject + active filter ke baad).")
                        if skipped_no_coords:
                            st.caption(f"{skipped_no_coords} teacher(s) skip — map coordinates nahi milein.")
                        st.stop()

                    if skipped_no_coords:
                        st.caption(f"ℹ️ {skipped_no_coords} teacher(s) coordinates nahi hain — list mein nahi hain.")

                    if not valid_s:
                        st.warning("Selected students ka valid map location nahi mila — distance nahi dikhaya ja sakta, lekin subject-matched teachers neeche hain.")

                    # ── Send All Notification bar ──
                    notif_msg_default = ""
                    if sel_sub != "-- All --":
                        notif_msg_default = f"{sel_sub} home tuition available — {sel_city if sel_city != '-- All --' else 'area mein'}"

                    with st.expander("📢 Send Notification to ALL matched teachers", expanded=False):
                        notif_text = st.text_input(
                            "Notification message",
                            value=notif_msg_default,
                            key="loc_notif_msg_all",
                            placeholder="Physics tuition available — Model Town",
                        )
                        if st.button("📤 Send to All Teachers Below", key="loc_send_all_notif"):
                            count = 0
                            for r in ranked_all:
                                t = r["teacher"]
                                p = _clean_pk(t["wp"])
                                if p:
                                    count += 1
                            st.success(
                                f"✅ Notification send ho gayi — {count} teachers ke WhatsApp links generate hue. "
                                "Neeche har teacher ke saamne individual link bhi hai."
                            )
                            st.session_state["loc_notif_sent_all"] = True
                            st.session_state["loc_notif_sent_msg"] = notif_text

                    st.markdown("---")

                    # ── Per-teacher rows ──
                    for rank_idx, r in enumerate(ranked_all, 1):
                        t    = r["teacher"]
                        dist = r["dist"]

                        # Distance badge color
                        if dist is None:
                            dist_label = "📍 Distance unknown"
                            dist_color = "#888"
                        elif dist <= 1:
                            dist_label = f"🟢 {dist} km  (0-1 km — qareeb tareen)"
                            dist_color = "#27500A"
                        elif dist <= 3:
                            dist_label = f"🟡 {dist} km  (1-3 km — qareeb)"
                            dist_color = "#633806"
                        elif dist <= 6:
                            dist_label = f"🟠 {dist} km  (3-6 km — theek)"
                            dist_color = "#854F0B"
                        else:
                            dist_label = f"🔴 {dist} km  (6+ km — door)"
                            dist_color = "#A32D2D"

                        matched_subs = sorted(set(t["subjects"]) & wanted_subjects) if wanted_subjects else t["subjects"]

                        with st.expander(
                            f"#{rank_idx} — {t['name']}  |  {dist_label}  |  Subjects: {', '.join(matched_subs) or ', '.join(t['subjects']) or '—'}",
                            expanded=(rank_idx <= 3),
                        ):
                            st.markdown(
                                f"<p style='color:#cccccc; font-size:13px;'>"
                                f"City: {t['city'] or '—'} | Tehsil: {t['tehsil'] or '—'} | "
                                f"WhatsApp: {t['wp'] or '—'}</p>",
                                unsafe_allow_html=True,
                            )

                            col_n, col_wa, col_loc = st.columns(3)

                            # ── Notification button ──
                            with col_n:
                                notif_key = f"loc_notif_t_{t['id']}_{rank_idx}"
                                if st.button(f"🔔 Notification", key=notif_key):
                                    p = _clean_pk(t["wp"])
                                    msg_t = st.session_state.get(
                                        "loc_notif_sent_msg",
                                        notif_msg_default or f"Tuition available — please contact.",
                                    )
                                    if p:
                                        wa_link = f"https://wa.me/{p}?text={quote_plus(msg_t)}"
                                        st.markdown(
                                            f"<a href='{wa_link}' target='_blank' style='color:#4da6ff;'>📲 Click to send WA notification to {t['name']}</a>",
                                            unsafe_allow_html=True,
                                        )
                                        st.success(f"✅ Notification ready — {t['name']}")
                                    else:
                                        st.warning(f"Valid WhatsApp number nahi mila ({t['wp'] or 'empty'}).")

                            # ── WhatsApp Location button ──
                            with col_wa:
                                wa_loc_key = f"loc_wa_loc_{t['id']}_{rank_idx}"
                                if st.button("📍 WA Location", key=wa_loc_key):
                                    # Send student location to teacher
                                    p = _clean_pk(t["wp"])
                                    # pick first selected student with coords for location link
                                    ref_s = valid_s[0] if valid_s else None
                                    if not p:
                                        st.warning("Teacher ka WhatsApp number nahi mila.")
                                    elif ref_s:
                                        maps_url = (
                                            f"https://www.google.com/maps/search/?api=1&query={ref_s['lat']},{ref_s['lng']}"
                                            if _coords_ok(ref_s["lat"], ref_s["lng"])
                                            else f"https://www.google.com/maps/search/?api=1&query={quote_plus(ref_s.get('loc_raw',''))}"
                                        )
                                        msg_loc = (
                                            f"Aoa {t['name']} bhai/bahen, "
                                            f"ek student ke liye home tuition ki zaroorat hai. "
                                            f"Student ka location: {maps_url} — "
                                            f"Subject: {', '.join(wanted_subjects) or '—'}. "
                                            f"Interested ho tu rabta karein."
                                        )
                                        wa_link = f"https://wa.me/{p}?text={quote_plus(msg_loc)}"
                                        st.markdown(
                                            f"<a href='{wa_link}' target='_blank' style='color:#4da6ff; font-size:13px;'>"
                                            f"📲 {s['name']} ko teacher info bhejna — click</a>",
                                            unsafe_allow_html=True,
                                        )
                                    else:
                                        st.info("Selected student ka valid map location nahi — sirf text message bheja jayega.")
                                        msg_no_loc = f"Aoa {t['name']}, subject {', '.join(wanted_subjects) or '—'} ke liye student available hai — rabta karein."
                                        wa_link = f"https://wa.me/{p}?text={quote_plus(msg_no_loc)}"
                                        st.markdown(
                                            f"<a href='{wa_link}' target='_blank' style='color:#4da6ff;'>📲 WA message</a>",
                                            unsafe_allow_html=True,
                                        )

                            # ── Teacher map link ──
                            with col_loc:
                                if t["loc_raw"]:
                                    if t["loc_raw"].startswith("http"):
                                        t_map_url = t["loc_raw"]
                                    elif _coords_ok(t["lat"], t["lng"]):
                                        t_map_url = f"https://www.google.com/maps/search/?api=1&query={t['lat']},{t['lng']}"
                                    else:
                                        t_map_url = f"https://www.google.com/maps/search/?api=1&query={quote_plus(t['loc_raw'])}"
                                    st.markdown(
                                        f"<a href='{t_map_url}' target='_blank' style='color:#4da6ff; font-size:13px;'>🗺 Teacher ka Map</a>",
                                        unsafe_allow_html=True,
                                    )

                            # ── Student WA checkboxes ──
                            st.markdown(
                                "<p style='color:#aaaaaa; font-size:12px; margin-top:8px;'>Selected students ko is teacher ki info bhejna:</p>",
                                unsafe_allow_html=True,
                            )
                            for s in sel_s_data:
                                chk_key = f"loc_s_to_t_{s['id']}_{t['id']}"
                                if st.checkbox(f"📤 {s['name']} ({s['wp'] or 'no WP'})", key=chk_key):
                                    p_s = _clean_pk(s["wp"])
                                    if p_s:
                                        t_maps = ""
                                        if _coords_ok(t["lat"], t["lng"]):
                                            t_maps = f"https://www.google.com/maps/search/?api=1&query={t['lat']},{t['lng']}"
                                        elif t["loc_raw"] and t["loc_raw"].startswith("http"):
                                            t_maps = t["loc_raw"]
                                        msg_s = (
                                            f"Aoa, aapke liye {', '.join(wanted_subjects) or 'subject'} ka teacher "
                                            f"{t['name']} available hai. "
                                            f"{'Location: ' + t_maps if t_maps else ''} "
                                            f"WhatsApp: {t['wp'] or '—'}. "
                                            f"EDU-BRIDGE."
                                        )
                                        wa_link_s = f"https://wa.me/{p_s}?text={quote_plus(msg_s)}"
                                        st.markdown(
                                            f"<a href='{wa_link_s}' target='_blank' style='color:#4da6ff; font-size:12px;'>"
                                            f"📲 {s['name']} ko teacher info bhejna — click</a>",
                                            unsafe_allow_html=True,
                                        )
                                    else:
                                        st.caption(f"{s['name']} ka valid WP number nahi mila.")

                # ════════════════════════════════════════════════════════
                # TAB 2 — Teacher → Students
                # ════════════════════════════════════════════════════════
                else:
                    st.markdown("### Step 1 — Filter Teachers")

                    all_t_cities = sorted({t["city"] for t in teacher_records if t["city"]})
                    all_t_subs   = sorted({sub for t in teacher_records for sub in t["subjects"]})
                    tf1, tf2 = st.columns(2)
                    with tf1:
                        sel_t_city = st.selectbox("City", ["-- All --"] + all_t_cities, key="loc_t_city")
                    with tf2:
                        sel_t_sub = st.selectbox("Subject", ["-- All --"] + all_t_subs, key="loc_t_sub")

                    filtered_teachers = teacher_records
                    if sel_t_city != "-- All --":
                        filtered_teachers = [t for t in filtered_teachers if t["city"] == sel_t_city]
                    if sel_t_sub != "-- All --":
                        filtered_teachers = [t for t in filtered_teachers if sel_t_sub in t["subjects"]]

                    st.caption(f"{len(filtered_teachers)} teachers match filter")
                    st.markdown("### Step 2 — Teacher select karein")

                    if not filtered_teachers:
                        st.info("Koi teacher filter se match nahi kiya.")
                        st.stop()

                    selected_teacher_ids_t = []
                    for t in filtered_teachers:
                        lbl = (
                            f"**{t['name']}** | Subjects: {', '.join(t['subjects']) or '—'} | "
                            f"City: {t['city']} | WP: {t['wp'] or '—'}"
                        )
                        if st.checkbox(lbl, key=f"loc_t_chk_{t['id']}"):
                            selected_teacher_ids_t.append(t["id"])

                    if not selected_teacher_ids_t:
                        st.info("👆 Kam az kam ek teacher tick karein.")
                        st.stop()

                    st.markdown("---")
                    st.markdown("### Step 3 — Nearby Students")

                    sel_t_data = [t for t in teacher_records if t["id"] in selected_teacher_ids_t]
                    valid_t    = [t for t in sel_t_data if _coords_ok(t["lat"], t["lng"])]
                    wanted_subs_t = set()
                    for t in sel_t_data:
                        wanted_subs_t.update(t["subjects"])
                    if sel_t_sub != "-- All --":
                        wanted_subs_t = {sel_t_sub}

                    ranked_s = []
                    for s in student_records:
                        if wanted_subs_t and not (wanted_subs_t & set(s["subjects"])):
                            continue
                        if not _coords_ok(s["lat"], s["lng"]):
                            continue
                        dists = []
                        for t in valid_t:
                            dists.append(_haversine(t["lat"], t["lng"], s["lat"], s["lng"]))
                        if dists:
                            ranked_s.append({"student": s, "dist": min(dists)})

                    ranked_s.sort(key=lambda x: x["dist"])

                    if not ranked_s:
                        st.warning("Koi matching student nahi mila.")
                        st.stop()

                    for rank_idx, r in enumerate(ranked_s, 1):
                        s    = r["student"]
                        dist = r["dist"]

                        if dist <= 1:
                            dist_label = f"🟢 {dist} km"
                        elif dist <= 3:
                            dist_label = f"🟡 {dist} km"
                        elif dist <= 6:
                            dist_label = f"🟠 {dist} km"
                        else:
                            dist_label = f"🔴 {dist} km"

                        with st.expander(
                            f"#{rank_idx} — {s['name']}  |  {dist_label}  |  {s['class']} | Subs: {', '.join(s['subjects']) or '—'}",
                            expanded=(rank_idx <= 3),
                        ):
                            st.markdown(
                                f"<p style='color:#cccccc;font-size:13px;'>"
                                f"City: {s['city']} | Tehsil: {s['tehsil']} | WP: {s['wp'] or '—'}</p>",
                                unsafe_allow_html=True,
                            )
                            sc1, sc2 = st.columns(2)
                            with sc1:
                                if st.button("🔔 Student ko Notify", key=f"loc_notif_s_{s['id']}_{rank_idx}"):
                                    p_s = _clean_pk(s["wp"])
                                    if p_s:
                                        msg_n = (
                                            f"Aoa, aapke {', '.join(s['subjects'])}"
                                            f" subject ke liye ek qareeb teacher available hai. "
                                            f"EDU-BRIDGE — rabta karein."
                                        )
                                        wa_l = f"https://wa.me/{p_s}?text={quote_plus(msg_n)}"
                                        st.markdown(
                                            f"<a href='{wa_l}' target='_blank' style='color:#4da6ff;'>📲 Click to notify {s['name']}</a>",
                                            unsafe_allow_html=True,
                                        )
                                    else:
                                        st.warning("Valid WP number nahi mila.")
                            with sc2:
                                if s["loc_raw"]:
                                    if s["loc_raw"].startswith("http"):
                                        s_map_url = s["loc_raw"]
                                    elif _coords_ok(s["lat"], s["lng"]):
                                        s_map_url = f"https://www.google.com/maps/search/?api=1&query={s['lat']},{s['lng']}"
                                    else:
                                        s_map_url = f"https://www.google.com/maps/search/?api=1&query={quote_plus(s['loc_raw'])}"
                                    st.markdown(
                                        f"<a href='{s_map_url}' target='_blank' style='color:#4da6ff;font-size:13px;'>🗺 Student ka Map</a>",
                                        unsafe_allow_html=True,
                                    )

                st.stop()
 
        if panel == "accounts":
            st.markdown("<h4 style='color:#ffffff;'>💰 Accounts</h4>", unsafe_allow_html=True)
            c.execute("SELECT teacher_name, paid_amount, amount_status FROM teachers ORDER BY id DESC")
            rows = c.fetchall()
            if not rows:
                st.info("Accounts data available nahi.")
            else:
                import pandas as pd

                df = pd.DataFrame(rows, columns=["Teacher", "Paid Amount", "Status"])
                st.dataframe(df, width='stretch')
            st.stop()

        if panel == "reports":
            st.markdown("<h4 style='color:#ffffff;'>📊 Reports</h4>", unsafe_allow_html=True)
            c.execute("SELECT COUNT(*) FROM teachers")
            t_count = c.fetchone()[0]
            c.execute("SELECT COUNT(*) FROM students")
            s_count = c.fetchone()[0]
            c.execute("SELECT COUNT(*) FROM students WHERE Admission_Status='Enrolled'")
            enrolled = c.fetchone()[0]
            c1, c2, c3 = st.columns(3)
            c1.metric("Teachers", t_count)
            c2.metric("Students", s_count)
            c3.metric("Enrolled", enrolled)
            st.stop()

        if panel == "password":
            st.markdown("<h4 style='color:#ffffff;'>🔑 Change Password</h4>", unsafe_allow_html=True)
            selected_section = st.selectbox("Section", ["Setup", "Admin Control"], key="setup_new_pwd_section")
            old_pw = st.text_input("Old Password", type="password", key="setup_new_old")
            new_pw = st.text_input("New Password (4 chars)", type="password", max_chars=4, key="setup_new_new")
            conf_pw = st.text_input("Confirm Password", type="password", max_chars=4, key="setup_new_conf")
            if st.button("Apply Password Change", key="setup_new_apply"):
                current_passwords = {"Setup": "1999", "Admin Control": "3800"}
                effective_passwords = {**current_passwords, **st.session_state.get("passwords", {})}
                if old_pw != effective_passwords.get(selected_section, "1999"):
                    st.error("Old password incorrect.")
                elif len(new_pw) != 4:
                    st.error("New password 4 chars hona chahiye.")
                elif new_pw != conf_pw:
                    st.error("Confirm password match nahi kar raha.")
                else:
                    st.session_state["passwords"][selected_section] = new_pw
                    st.success("Password update ho gaya.")
            st.stop()

        st.markdown("---")
        if panel == "appearance":
            st.markdown(
                "<h4 style='color:#ffffff;'>🎨 App Customization (UI/UX Settings)</h4>",
                unsafe_allow_html=True
            )

            tab1, tab2, tab3 = st.tabs(["Font Settings", "Color Settings", "Preview"])

            with tab1:
                st.markdown(
                    "<p style='color:#ffffff;font-weight:600;'>Font Size</p>",
                    unsafe_allow_html=True
                )
                font_size_label = st.select_slider(
                    "Drag to adjust font size:",
                    options=["Small", "Medium", "Large", "Extra Large"],
                    value=st.session_state.get("font_size", "Medium"),
                    key="font_size",
                )

                size_preview_px = font_size_map[font_size_label]
                st.markdown(
                    f"<p style='color:#ffffff;font-size:{size_preview_px};margin-top:6px;'>"
                    f"Preview: This is how your text will look ({font_size_label} - {size_preview_px})</p>",
                    unsafe_allow_html=True
                )

                st.markdown("<br>", unsafe_allow_html=True)
                st.markdown(
                    "<p style='color:#ffffff;font-weight:600;'>Font Style</p>",
                    unsafe_allow_html=True
                )

                font_options = [
                    "Roboto",
                    "Open Sans",
                    "Arial",
                    "Georgia",
                    "Courier New",
                    "Trebuchet MS",
                    "Verdana",
                    "Times New Roman",
                    "Tahoma",
                    "Poppins",
                ]

                selected_font = st.selectbox(
                    "Choose font family:",
                    options=font_options,
                    index=font_options.index(st.session_state["font_family"])
                    if st.session_state["font_family"] in font_options else 0,
                    key="font_family",
                )

                st.markdown(
                    f"<p style='font-family:{selected_font};color:#ffffff;"
                    f"font-size:{size_preview_px};margin-top:8px;'>"
                    f"Font Preview: EDU-BRIDGE System - {selected_font}</p>",
                    unsafe_allow_html=True
                )

                st.markdown("<br>", unsafe_allow_html=True)
                st.markdown(
                    "<p style='color:#ffffff;font-weight:600;'>Advanced Typography</p>",
                    unsafe_allow_html=True
                )
                t1, t2 = st.columns(2)
                with t1:
                    st.slider(
                        "Heading Size (H1)",
                        min_value=22,
                        max_value=64,
                        value=int(st.session_state["heading_font_size"]),
                        key="heading_font_size",
                    )
                    st.slider(
                        "Form Text Size",
                        min_value=12,
                        max_value=28,
                        value=int(st.session_state["form_font_size"]),
                        key="form_font_size",
                    )
                with t2:
                    st.slider(
                        "Subheading Size (H2-H6)",
                        min_value=16,
                        max_value=40,
                        value=int(st.session_state["subheading_font_size"]),
                        key="subheading_font_size",
                    )
                    st.slider(
                        "Reports/Metric Text Size",
                        min_value=12,
                        max_value=28,
                        value=int(st.session_state["report_font_size"]),
                        key="report_font_size",
                    )

                st.markdown("<br>", unsafe_allow_html=True)
                st.markdown(
                    "<p style='color:#ffffff;font-weight:600;'>Font Size Quick Apply (Checkbox)</p>",
                    unsafe_allow_html=True
                )
                fcol1, fcol2 = st.columns(2)
                with fcol1:
                    fs_small = st.checkbox("Small fonts", key="quick_font_small")
                    fs_medium = st.checkbox("Medium fonts", key="quick_font_medium")
                with fcol2:
                    fs_large = st.checkbox("Large fonts", key="quick_font_large")
                    fs_xl = st.checkbox("Extra Large fonts", key="quick_font_xl")

                if st.button("Apply Checked Font Size", key="apply_checked_font_size"):
                    if fs_small:
                        st.session_state["font_size"] = "Small"
                        st.session_state["heading_font_size"] = 28
                        st.session_state["subheading_font_size"] = 18
                        st.session_state["form_font_size"] = 13
                        st.session_state["report_font_size"] = 13
                    if fs_medium:
                        st.session_state["font_size"] = "Medium"
                        st.session_state["heading_font_size"] = 34
                        st.session_state["subheading_font_size"] = 24
                        st.session_state["form_font_size"] = 16
                        st.session_state["report_font_size"] = 16
                    if fs_large:
                        st.session_state["font_size"] = "Large"
                        st.session_state["heading_font_size"] = 42
                        st.session_state["subheading_font_size"] = 30
                        st.session_state["form_font_size"] = 19
                        st.session_state["report_font_size"] = 19
                    if fs_xl:
                        st.session_state["font_size"] = "Extra Large"
                        st.session_state["heading_font_size"] = 52
                        st.session_state["subheading_font_size"] = 36
                        st.session_state["form_font_size"] = 22
                        st.session_state["report_font_size"] = 22
                    st.success("Checked font-size preset apply ho gaya.")
                    st.rerun()

            with tab2:
                col_a, col_b = st.columns(2)

                with col_a:
                    st.markdown(
                        "<p style='color:#ffffff;font-weight:600;'>Background Color</p>",
                        unsafe_allow_html=True
                    )
                    st.color_picker(
                        "Pick background color:",
                        value=st.session_state["bg_color"],
                        key="bg_color"
                    )

                st.markdown("<br>", unsafe_allow_html=True)
                st.markdown(
                    "<p style='color:#ffffff;font-weight:600;'>Sidebar Color</p>",
                    unsafe_allow_html=True
                )
                st.color_picker(
                    "Pick sidebar color:",
                    value=st.session_state["sidebar_color"],
                    key="sidebar_color"
                )

                st.markdown("<br>", unsafe_allow_html=True)
                st.markdown(
                    "<p style='color:#ffffff;font-weight:600;'>Quick Apply (Checkbox Presets)</p>",
                    unsafe_allow_html=True
                )
                apply_white_bg = st.checkbox("White background", key="quick_bg_white")
                apply_green_bg = st.checkbox("Green background", key="quick_bg_green")
                apply_red_bg = st.checkbox("Red background", key="quick_bg_red")
                apply_lightblue_bg = st.checkbox("Light blue background", key="quick_bg_lightblue")
                apply_sidebar_white = st.checkbox("White sidebar", key="quick_side_white")
                apply_sidebar_green = st.checkbox("Green sidebar", key="quick_side_green")
                apply_sidebar_red = st.checkbox("Red sidebar", key="quick_side_red")
                apply_sidebar_lightblue = st.checkbox("Light blue sidebar", key="quick_side_lightblue")
                apply_text_white = st.checkbox("White writing", key="quick_text_white")
                apply_text_black = st.checkbox("Black writing", key="quick_text_black")
                apply_text_lightblue = st.checkbox("Light blue writing", key="quick_text_lightblue")
                apply_writing_white = st.checkbox("White writing override", key="quick_writing_white")
                apply_writing_black = st.checkbox("Black writing override", key="quick_writing_black")
                apply_writing_lightblue = st.checkbox("Light blue writing override", key="quick_writing_lightblue")
                apply_btn_green = st.checkbox("Green main buttons", key="quick_btn_green")
                apply_btn_red = st.checkbox("Red main buttons", key="quick_btn_red")
                apply_btn_white = st.checkbox("White main buttons", key="quick_btn_white")
                apply_btn_lightblue = st.checkbox("Light blue main buttons", key="quick_btn_lightblue")

                if st.button("Apply Checked Presets", key="apply_checked_presets", width='stretch'):
                    if apply_white_bg:
                        st.session_state["bg_color"] = "#ffffff"
                    if apply_green_bg:
                        st.session_state["bg_color"] = "#166534"
                    if apply_red_bg:
                        st.session_state["bg_color"] = "#991b1b"
                    if apply_lightblue_bg:
                        st.session_state["bg_color"] = "#dbeafe"

                    if apply_sidebar_white:
                        st.session_state["sidebar_color"] = "#ffffff"
                    if apply_sidebar_green:
                        st.session_state["sidebar_color"] = "#1f9d55"
                    if apply_sidebar_red:
                        st.session_state["sidebar_color"] = "#b91c1c"
                    if apply_sidebar_lightblue:
                        st.session_state["sidebar_color"] = "#bfdbfe"

                    if apply_text_white:
                        st.session_state["text_color"] = "#ffffff"
                        st.session_state["writing_color"] = "#ffffff"
                    if apply_text_black:
                        st.session_state["text_color"] = "#111111"
                        st.session_state["writing_color"] = "#111111"
                    if apply_text_lightblue:
                        st.session_state["text_color"] = "#93c5fd"
                        st.session_state["writing_color"] = "#93c5fd"
                    if apply_writing_white:
                        st.session_state["writing_color"] = "#ffffff"
                    if apply_writing_black:
                        st.session_state["writing_color"] = "#111111"
                    if apply_writing_lightblue:
                        st.session_state["writing_color"] = "#93c5fd"

                    if apply_btn_green:
                        st.session_state["button_bg_color"] = "#16a34a"
                        st.session_state["button_hover_color"] = "#15803d"
                        st.session_state["button_text_color"] = "#ffffff"
                    if apply_btn_red:
                        st.session_state["button_bg_color"] = "#dc2626"
                        st.session_state["button_hover_color"] = "#b91c1c"
                        st.session_state["button_text_color"] = "#ffffff"
                    if apply_btn_white:
                        st.session_state["button_bg_color"] = "#ffffff"
                        st.session_state["button_hover_color"] = "#f3f4f6"
                        st.session_state["button_text_color"] = "#111111"
                    if apply_btn_lightblue:
                        st.session_state["button_bg_color"] = "#60a5fa"
                        st.session_state["button_hover_color"] = "#3b82f6"
                        st.session_state["button_text_color"] = "#ffffff"
                    st.success("Checked presets apply ho gaye.")
                    st.rerun()

            with col_b:
                st.markdown(
                    "<h3 style='color:#ffffff;'>Writing / Text Color</h3>",
                    unsafe_allow_html=True
                )
                st.color_picker(
                    "Pick writing color:",
                    value=st.session_state["writing_color"],
                    key="writing_color"
                )
                st.markdown(
                    "<p style='color:#ffffff; font-size:14px; margin:0 0 4px 0;'>Select writing color below and use the buttons to set or reset it.</p>",
                    unsafe_allow_html=True,
                )
                b1, b2, b3, b4 = st.columns(4)
                with b1:
                    if st.button("Black", key="writing_color_black"):
                        st.session_state["writing_color"] = "#111111"
                        st.session_state["text_color"] = "#111111"
                        st.success("Writing color set to Black.")
                        st.rerun()
                with b2:
                    if st.button("White", key="writing_color_white"):
                        st.session_state["writing_color"] = "#ffffff"
                        st.session_state["text_color"] = "#ffffff"
                        st.success("Writing color set to White.")
                        st.rerun()
                with b3:
                    if st.button("Red", key="writing_color_red"):
                        st.session_state["writing_color"] = "#dc2626"
                        st.session_state["text_color"] = "#dc2626"
                        st.success("Writing color set to Red.")
                        st.rerun()
                with b4:
                    if st.button("Green", key="writing_color_green"):
                        st.session_state["writing_color"] = "#16a34a"
                        st.session_state["text_color"] = "#16a34a"
                        st.success("Writing color set to Green.")
                        st.rerun()
                if st.button("Reset Writing Color", key="reset_writing_color"):
                    default_color = get_contrast_color(st.session_state.get("bg_color", "#ffffff"))
                    st.session_state["writing_color"] = default_color
                    st.session_state["text_color"] = default_color
                    st.success("Writing color reset to default contrast color.")
                    st.rerun()
                if st.button("Apply Writing Color", key="apply_writing_color"):
                    selected_color = st.session_state.get("writing_color", st.session_state.get("text_color", "#f5f8ff"))
                    st.session_state["text_color"] = selected_color
                    st.session_state["writing_color"] = selected_color
                    st.success("Writing color apply ho gaya.")
                    st.rerun()
                st.color_picker(
                    "Pick sidebar writing color:",
                    value=st.session_state["sidebar_text_color"],
                    key="sidebar_text_color"
                )
                st.markdown(
                    "<p style='color:#ffffff; font-size:14px; margin:0 0 4px 0;'>Sidebar writing color - set below.</p>",
                    unsafe_allow_html=True,
                )
                sb1, sb2, sb3, sb4 = st.columns(4)
                with sb1:
                    if st.button("Black", key="sidebar_writing_color_black"):
                        st.session_state["sidebar_text_color"] = "#111111"
                        st.success("Sidebar writing color set to Black.")
                        st.rerun()
                with sb2:
                    if st.button("White", key="sidebar_writing_color_white"):
                        st.session_state["sidebar_text_color"] = "#ffffff"
                        st.success("Sidebar writing color set to White.")
                        st.rerun()
                with sb3:
                    if st.button("Red", key="sidebar_writing_color_red"):
                        st.session_state["sidebar_text_color"] = "#dc2626"
                        st.success("Sidebar writing color set to Red.")
                        st.rerun()
                with sb4:
                    if st.button("Green", key="sidebar_writing_color_green"):
                        st.session_state["sidebar_text_color"] = "#16a34a"
                        st.success("Sidebar writing color set to Green.")
                        st.rerun()
                if st.button("Reset Sidebar Writing Color", key="reset_sidebar_writing_color"):
                    default_color = get_contrast_color(st.session_state.get("sidebar_color", "#1f9d55"))
                    st.session_state["sidebar_text_color"] = default_color
                    st.success("Sidebar writing color reset to default contrast color.")
                    st.rerun()
                if st.button("Apply Sidebar Writing Color", key="apply_sidebar_writing_color"):
                    st.success("Sidebar writing color apply ho gaya.")
                    st.rerun()
                if needs_contrast_override(st.session_state.get("writing_color", "#000000"), st.session_state.get("bg_color", "#ffffff")):
                    st.warning(
                        "Writing color aur background ke beech readibility kam hai. System zaroori hone par contrast adjust karega. "
                        "White background par likhne ke liye kala text better hai."
                    )

                st.markdown("<br>", unsafe_allow_html=True)
                st.markdown(
                    "<p style='color:#ffffff;font-weight:600;'>Heading Color</h3>",
                    unsafe_allow_html=True
                )
                st.color_picker(
                    "Pick heading color:",
                    value=st.session_state["heading_color"],
                    key="heading_color"
                )

                st.markdown("<br>", unsafe_allow_html=True)
                st.markdown(
                    "<p style='color:#ffffff;font-weight:600;'>Dropdown Colors</h3>",
                    unsafe_allow_html=True
                )
                st.color_picker(
                    "Dropdown background",
                    value=st.session_state["dropdown_bg_color"],
                    key="dropdown_bg_color"
                )
                st.color_picker(
                    "Dropdown text color",
                    value=st.session_state["dropdown_text_color"],
                    key="dropdown_text_color"
                )
                st.slider(
                    "Dropdown roundness",
                    min_value=0,
                    max_value=20,
                    value=int(st.session_state["dropdown_radius"]),
                    key="dropdown_radius"
                )

                st.markdown("<br>", unsafe_allow_html=True)
                st.markdown(
                    "<p style='color:#ffffff;font-weight:600;'>Main Button Colors</h3>",
                    unsafe_allow_html=True
                )
                st.color_picker(
                    "Button background",
                    value=st.session_state["button_bg_color"],
                    key="button_bg_color"
                )
                st.color_picker(
                    "Button writing color",
                    value=st.session_state["button_text_color"],
                    key="button_text_color"
                )
                st.color_picker(
                    "Button hover color",
                    value=st.session_state["button_hover_color"],
                    key="button_hover_color"
                )

            st.markdown("<br>", unsafe_allow_html=True)
            st.markdown(
                "<p style='color:#ffffff;font-weight:600;'>Quick Presets</p>",
                unsafe_allow_html=True
            )

            def _apply_preset_ocean():
                st.session_state["bg_color"] = "#1a6b8a"
                st.session_state["sidebar_color"] = "#0e4d6e"
                st.session_state["sidebar_text_color"] = "#ffffff"
                st.session_state["text_color"] = "#ffffff"
                st.session_state["writing_color"] = "#ffffff"
                st.session_state["heading_color"] = "#ffd700"
                st.session_state["dropdown_bg_color"] = "#ffffff"
                st.session_state["dropdown_text_color"] = "#111111"
                st.session_state["button_bg_color"] = "#2563eb"
                st.session_state["button_hover_color"] = "#1d4ed8"
                st.session_state["button_text_color"] = "#ffffff"

            def _apply_preset_forest():
                st.session_state["bg_color"] = "#1a5c2e"
                st.session_state["sidebar_color"] = "#0e3d1e"
                st.session_state["sidebar_text_color"] = "#ffffff"
                st.session_state["text_color"] = "#ffffff"
                st.session_state["writing_color"] = "#ffffff"
                st.session_state["heading_color"] = "#a8ff78"
                st.session_state["dropdown_bg_color"] = "#ffffff"
                st.session_state["dropdown_text_color"] = "#111111"
                st.session_state["button_bg_color"] = "#16a34a"
                st.session_state["button_hover_color"] = "#15803d"
                st.session_state["button_text_color"] = "#ffffff"

            def _apply_preset_purple():
                st.session_state["bg_color"] = "#3b1f6e"
                st.session_state["sidebar_color"] = "#250f4a"
                st.session_state["sidebar_text_color"] = "#ffffff"
                st.session_state["text_color"] = "#ffffff"
                st.session_state["writing_color"] = "#ffffff"
                st.session_state["heading_color"] = "#e0aaff"
                st.session_state["dropdown_bg_color"] = "#ffffff"
                st.session_state["dropdown_text_color"] = "#111111"
                st.session_state["button_bg_color"] = "#7c3aed"
                st.session_state["button_hover_color"] = "#6d28d9"
                st.session_state["button_text_color"] = "#ffffff"

            def _apply_preset_dark():
                st.session_state["bg_color"] = "#1a1a2e"
                st.session_state["sidebar_color"] = "#16213e"
                st.session_state["sidebar_text_color"] = "#f9fafb"
                st.session_state["text_color"] = "#e0e0e0"
                st.session_state["writing_color"] = "#e0e0e0"
                st.session_state["heading_color"] = "#00d4ff"
                st.session_state["dropdown_bg_color"] = "#1f2937"
                st.session_state["dropdown_text_color"] = "#f9fafb"
                st.session_state["button_bg_color"] = "#374151"
                st.session_state["button_hover_color"] = "#4b5563"
                st.session_state["button_text_color"] = "#f9fafb"

            preset_col1, preset_col2, preset_col3, preset_col4 = st.columns(4)
            with preset_col1:
                st.button(
                    "Ocean Blue",
                    width='stretch',
                    key="preset_ocean",
                    on_click=_apply_preset_ocean,
                )
            with preset_col2:
                st.button(
                    "Forest Green",
                    width='stretch',
                    key="preset_forest",
                    on_click=_apply_preset_forest,
                )
            with preset_col3:
                st.button(
                    "Royal Purple",
                    width='stretch',
                    key="preset_purple",
                    on_click=_apply_preset_purple,
                )
            with preset_col4:
                st.button(
                    "Dark Mode",
                    width='stretch',
                    key="preset_dark",
                    on_click=_apply_preset_dark,
                )

        with tab3:
            prev_font = st.session_state["font_family"]
            prev_size = font_size_map.get(st.session_state["font_size"], "16px")
            prev_bg = st.session_state["bg_color"]
            prev_text = st.session_state["writing_color"]
            prev_head = st.session_state["heading_color"]
            prev_side = st.session_state["sidebar_color"]

            st.markdown(
                f"""
                <div style="
                    background:{prev_bg};
                    border-radius:12px;
                    padding:20px 24px;
                    margin-top:10px;
                    border:1px solid rgba(255,255,255,0.2);
                ">
                    <h2 style="
                        font-family:{prev_font};
                        color:{prev_head};
                        font-size:calc({prev_size} * 1.4);
                        margin-bottom:8px;
                    ">EDU-BRIDGE System</h2>
                    <p style="
                        font-family:{prev_font};
                        color:{prev_text};
                        font-size:{prev_size};
                        line-height:1.7;
                    ">
                        Welcome to EDU-BRIDGE. This is a preview of your selected
                        font and color settings. Connecting Experts with Bright Students.
                    </p>
                    <div style="
                        background:{prev_side};
                        border-radius:8px;
                        padding:10px 14px;
                        margin-top:12px;
                        display:inline-block;
                    ">
                        <p style="
                            font-family:{prev_font};
                            color:{prev_text};
                            font-size:calc({prev_size} * 0.85);
                            margin:0;
                        ">Sidebar preview - {prev_font} / {st.session_state['font_size']}</p>
                    </div>
                </div>
                """,
                unsafe_allow_html=True
            )

        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("Apply All Customization Settings", width='stretch', key="apply_customization"):
            save_theme_settings({
                "font_size": st.session_state.get("font_size", "Medium"),
                "font_family": st.session_state.get("font_family", "Roboto"),
                "bg_color": st.session_state.get("bg_color", "#0a2a66"),
                "text_color": st.session_state.get("text_color", "#f5f8ff"),
                "writing_color": st.session_state.get("writing_color", st.session_state.get("text_color", "#f5f8ff")),
                "heading_color": st.session_state.get("heading_color", "#ffffff"),
                "sidebar_color": st.session_state.get("sidebar_color", "#1f9d55"),
                "sidebar_text_color": st.session_state.get("sidebar_text_color", "#111111"),
                "dropdown_bg_color": st.session_state.get("dropdown_bg_color", "#ffffff"),
                "dropdown_text_color": st.session_state.get("dropdown_text_color", "#111111"),
                "dropdown_radius": int(st.session_state.get("dropdown_radius", 8)),
                "heading_font_size": int(st.session_state.get("heading_font_size", 34)),
                "subheading_font_size": int(st.session_state.get("subheading_font_size", 24)),
                "form_font_size": int(st.session_state.get("form_font_size", 16)),
                "report_font_size": int(st.session_state.get("report_font_size", 16)),
                "button_bg_color": st.session_state.get("button_bg_color", "#34c759"),
                "button_text_color": st.session_state.get("button_text_color", "#ffffff"),
                "button_hover_color": st.session_state.get("button_hover_color", "#0a84ff"),
            })
            st.success("Customization settings apply + save ho gayi.")
            st.rerun()

        if st.button("Reset to Default Settings", width='stretch', key="reset_customization"):
            st.session_state["font_size"] = "Medium"
            st.session_state["font_family"] = "Roboto"
            st.session_state["bg_color"] = "#0a2a66"
            st.session_state["text_color"] = "#f5f8ff"
            st.session_state["writing_color"] = "#f5f8ff"
            st.session_state["heading_color"] = "#ffffff"
            st.session_state["sidebar_color"] = "#1f9d55"
            st.session_state["sidebar_text_color"] = "#111111"
            st.session_state["dropdown_bg_color"] = "#ffffff"
            st.session_state["dropdown_text_color"] = "#111111"
            st.session_state["dropdown_radius"] = 8
            st.session_state["heading_font_size"] = 34
            st.session_state["subheading_font_size"] = 24
            st.session_state["form_font_size"] = 16
            st.session_state["report_font_size"] = 16
            st.session_state["button_bg_color"] = "#34c759"
            st.session_state["button_text_color"] = "#ffffff"
            st.session_state["button_hover_color"] = "#0a84ff"
            save_theme_settings({
                "font_size": st.session_state["font_size"],
                "font_family": st.session_state["font_family"],
                "bg_color": st.session_state["bg_color"],
                "text_color": st.session_state["text_color"],
                "writing_color": st.session_state.get("writing_color", st.session_state["text_color"]),
                "heading_color": st.session_state["heading_color"],
                "sidebar_color": st.session_state["sidebar_color"],
                "sidebar_text_color": st.session_state["sidebar_text_color"],
                "dropdown_bg_color": st.session_state["dropdown_bg_color"],
                "dropdown_text_color": st.session_state["dropdown_text_color"],
                "dropdown_radius": st.session_state["dropdown_radius"],
                "heading_font_size": st.session_state["heading_font_size"],
                "subheading_font_size": st.session_state["subheading_font_size"],
                "form_font_size": st.session_state["form_font_size"],
                "report_font_size": st.session_state["report_font_size"],
                "button_bg_color": st.session_state["button_bg_color"],
                "button_text_color": st.session_state["button_text_color"],
                "button_hover_color": st.session_state["button_hover_color"],
            })
            st.success("Settings reset to default.")
            st.rerun()

        if panel == "appearance":
            st.stop()

        st.markdown("---")
        st.markdown("<h4 style='color:#ffffff;'>🏙️ City & Tehsil Settings</h4>", unsafe_allow_html=True)
        st.caption("Punjab + Islamabad cities aur un ki tehsils yahan manage karein.")

        if st.button("Reset to Punjab + Islamabad Default List", key="reset_city_tehsil_defaults"):
            st.session_state["city_tehsils"] = {city: list(tehsils) for city, tehsils in DEFAULT_CITY_TEHSILS.items()}
            st.session_state["district_cities"] = {district: list(cities) for district, cities in DEFAULT_DISTRICT_CITIES.items()}
            st.success("Default city/tehsil list restore ho gayi.")
            st.rerun()

        city_tehsil_data = st.session_state.get("city_tehsils", {})
        district_city_data = st.session_state.get("district_cities", {})

        city_manager_col1, city_manager_col2 = st.columns([2, 1])
        with city_manager_col1:
            new_city_name = st.text_input("Add New City", key="setup_new_city_name")
        with city_manager_col2:
            if st.button("Add City", key="setup_add_city_btn", width='stretch'):
                city_name_clean = new_city_name.strip()
                if not city_name_clean:
                    st.error("City name khali nahi ho sakta.")
                elif city_name_clean in city_tehsil_data:
                    st.warning("Yeh city already mojood hai.")
                else:
                    city_tehsil_data[city_name_clean] = []
                    district_city_data.setdefault(city_name_clean, [city_name_clean])
                    st.session_state["city_tehsils"] = city_tehsil_data
                    st.session_state["district_cities"] = district_city_data
                    st.success(f"{city_name_clean} add ho gaya.")
                    st.rerun()

        setup_cities = sorted(list(city_tehsil_data.keys()))
        selected_setup_city = st.selectbox(
            "Select City for Tehsil Management",
            options=["-- Select City --"] + setup_cities,
            key="setup_selected_city",
        )
        if selected_setup_city != "-- Select City --":
            remove_city_col, _ = st.columns([1, 3])
            with remove_city_col:
                if st.button("Remove City", key=f"remove_city_{selected_setup_city}", width='stretch'):
                    city_tehsil_data.pop(selected_setup_city, None)
                    # district list se bhi remove karein
                    for d_name in list(district_city_data.keys()):
                        district_city_data[d_name] = [c for c in district_city_data[d_name] if c != selected_setup_city]
                        if not district_city_data[d_name]:
                            district_city_data.pop(d_name, None)
                    st.session_state["city_tehsils"] = city_tehsil_data
                    st.session_state["district_cities"] = district_city_data
                    st.success(f"{selected_setup_city} remove ho gaya.")
                    st.rerun()

            tehsil_add_col1, tehsil_add_col2 = st.columns([2, 1])
            with tehsil_add_col1:
                new_tehsil_name = st.text_input("Add Tehsil in selected city", key="setup_new_tehsil_name")
            with tehsil_add_col2:
                if st.button("Add Tehsil", key="setup_add_tehsil_btn", width='stretch'):
                    tehsil_clean = new_tehsil_name.strip()
                    city_tehsil_data.setdefault(selected_setup_city, [])
                    if not tehsil_clean:
                        st.error("Tehsil name khali nahi ho sakta.")
                    elif tehsil_clean in city_tehsil_data[selected_setup_city]:
                        st.warning("Yeh tehsil already mojood hai.")
                    else:
                        city_tehsil_data[selected_setup_city].append(tehsil_clean)
                        city_tehsil_data[selected_setup_city] = sorted(city_tehsil_data[selected_setup_city])
                        st.session_state["city_tehsils"] = city_tehsil_data
                        st.success(f"{tehsil_clean} add ho gayi.")
                        st.rerun()

            tehsils_of_city = city_tehsil_data.get(selected_setup_city, [])
            if tehsils_of_city:
                tehsil_to_remove = st.selectbox(
                    "Remove Tehsil",
                    options=["-- Select Tehsil --"] + tehsils_of_city,
                    key="setup_remove_tehsil_selector",
                )
                if tehsil_to_remove != "-- Select Tehsil --":
                    if st.button("Delete Selected Tehsil", key="setup_delete_tehsil_btn"):
                        city_tehsil_data[selected_setup_city] = [t for t in tehsils_of_city if t != tehsil_to_remove]
                        st.session_state["city_tehsils"] = city_tehsil_data
                        st.success(f"{tehsil_to_remove} remove ho gaya.")
                        st.rerun()
            else:
                st.info("Is city mein abhi koi tehsil add nahi hui.")

        # =============================================
        # TEACHER MANAGEMENT (Setup — actual teachers table)
        # =============================================
        st.markdown("---")
        st.markdown("<h4 style='color:#ffffff;'>👨‍🏫 Teacher Management</h4>", unsafe_allow_html=True)
        st.caption("Yahan se teachers export / edit / delete / block kar sakte hain (database fields ke mutabiq).")

        c.execute(
            """
            SELECT id, teacher_name, father_name, cnic, home_address, experiences, teacher_location,
                   whatsapp_number, blocked, engagement_status, teacher_partition, amount_status
            FROM teachers ORDER BY id DESC
            """
        )
        setup_all_teachers = c.fetchall()

        if setup_all_teachers:
            try:
                import pandas as pd

                df = pd.DataFrame(
                    setup_all_teachers,
                    columns=[
                        "ID",
                        "Name",
                        "Father Name",
                        "CNIC",
                        "Address",
                        "Experiences JSON",
                        "Map / Location",
                        "WhatsApp",
                        "Blocked",
                        "Engagement",
                        "Partition",
                        "Payment Status",
                    ],
                )
                excel_buf = BytesIO()
                with pd.ExcelWriter(excel_buf, engine="openpyxl") as writer:
                    df.to_excel(writer, index=False, sheet_name="Teachers")
                excel_buf.seek(0)
                st.download_button(
                    label="📥 Download All Teachers (Excel)",
                    data=excel_buf.getvalue(),
                    file_name="teachers_list.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="setup_tm_bulk_xlsx",
                    width='stretch',
                )
            except Exception:
                header = [
                    "ID",
                    "Name",
                    "Father Name",
                    "CNIC",
                    "Address",
                    "Experiences JSON",
                    "Map / Location",
                    "WhatsApp",
                    "Blocked",
                    "Engagement",
                    "Partition",
                    "Payment Status",
                ]
                lines = [",".join(header)]
                for row in setup_all_teachers:
                    esc = []
                    for cell in row:
                        s = "" if cell is None else str(cell)
                        if "," in s or '"' in s or "\n" in s:
                            s = '"' + s.replace('"', '""') + '"'
                        esc.append(s)
                    lines.append(",".join(esc))
                data_csv = "\n".join(lines).encode("utf-8-sig")
                st.download_button(
                    label="📥 Download All Teachers (CSV — pip install pandas openpyxl for Excel)",
                    data=data_csv,
                    file_name="teachers_list.csv",
                    mime="text/csv",
                    key="setup_tm_bulk_csv",
                    width='stretch',
                )

        st.markdown("---")

        if not setup_all_teachers:
            st.info("Koi teacher record nahi mila.")
        else:
            for tm_row in setup_all_teachers:
                (
                    t_id,
                    t_name,
                    t_father,
                    t_cnic,
                    t_address,
                    t_exp_raw,
                    t_map_link,
                    t_phone,
                    t_blocked,
                    t_engagement,
                    t_partition,
                    t_amt_status,
                ) = tm_row
                block_badge = "🚫 BLOCKED | " if t_blocked else ""
                with st.expander(f"{block_badge}👤 {t_name or 'N/A'} | {t_phone or '—'} | CNIC: {t_cnic or '—'}", expanded=False):
                    st.markdown(
                        f"<p style='color:#cccccc;font-size:12px;'>Partition: {t_partition or '—'} | "
                        f"Status: {t_engagement or '—'} | Fee: {t_amt_status or '—'}</p>",
                        unsafe_allow_html=True,
                    )
                    tm_col1, tm_col2, tm_col3, tm_col4 = st.columns(4)

                    with tm_col1:
                        if st.button("✏️ Edit", key=f"setup_tm_edit_{t_id}"):
                            st.session_state[f"setup_tm_edit_mode_{t_id}"] = True

                    with tm_col2:
                        if st.button("🗑️ Delete", key=f"setup_tm_delete_{t_id}"):
                            st.session_state[f"setup_tm_confirm_delete_{t_id}"] = True

                    with tm_col3:
                        if st.button("📄 Download", key=f"setup_tm_download_{t_id}"):
                            st.session_state[f"setup_tm_download_mode_{t_id}"] = True

                    with tm_col4:
                        if t_blocked:
                            if st.button("✅ Unblock", key=f"setup_tm_unblock_{t_id}"):
                                c.execute("UPDATE teachers SET blocked = 0 WHERE id = ?", (t_id,))
                                conn.commit()
                                st.success(f"{t_name or t_id} unblock ho gaya.")
                                st.rerun()
                        else:
                            if st.button("🚫 Block", key=f"setup_tm_block_{t_id}"):
                                c.execute("UPDATE teachers SET blocked = 1 WHERE id = ?", (t_id,))
                                conn.commit()
                                st.warning(f"{t_name or t_id} ko block kar diya gaya.")
                                st.rerun()

                    exp_display = format_teacher_experiences_text(t_exp_raw)
                    exp_classes = []
                    exp_subjects = []
                    try:
                        parsed_exp_setup = json.loads(t_exp_raw) if t_exp_raw else []
                    except json.JSONDecodeError:
                        parsed_exp_setup = []
                    if isinstance(parsed_exp_setup, list):
                        for item in parsed_exp_setup:
                            if isinstance(item, dict):
                                cls_val = str(item.get("class_level", "")).strip()
                                sub_val = normalize_subject_name(str(item.get("subject", "")).strip())
                                if cls_val:
                                    exp_classes.append(cls_val)
                                if sub_val:
                                    exp_subjects.append(sub_val)
                    exp_classes = sorted(set(exp_classes))
                    exp_subjects = sorted(set(exp_subjects))

                    st.markdown(
                        f"<p style='color:#ffffff; margin:6px 0 0 0;'><b>Classes:</b> {', '.join(exp_classes) if exp_classes else 'N/A'}</p>",
                        unsafe_allow_html=True,
                    )
                    st.markdown(
                        f"<p style='color:#ffffff; margin:2px 0 8px 0;'><b>Subjects:</b> {', '.join(exp_subjects) if exp_subjects else 'N/A'}</p>",
                        unsafe_allow_html=True,
                    )
                    with st.expander("View Detailed Experience", expanded=False):
                        st.text(exp_display)

                    if st.session_state.get(f"setup_tm_edit_mode_{t_id}"):
                        st.markdown("#### ✏️ Edit Teacher Info")
                        new_name = st.text_input("Teacher Name", value=t_name or "", key=f"setup_tm_ename_{t_id}")
                        new_father = st.text_input("Father Name", value=t_father or "", key=f"setup_tm_efather_{t_id}")
                        new_cnic = st.text_input("CNIC", value=t_cnic or "", key=f"setup_tm_ecnic_{t_id}")
                        new_phone = st.text_input("WhatsApp / Phone", value=t_phone or "", key=f"setup_tm_ephone_{t_id}")
                        new_address = st.text_area("Home Address", value=t_address or "", key=f"setup_tm_eaddress_{t_id}")
                        default_exp = t_exp_raw if (t_exp_raw or "").strip() else "[]"
                        try:
                            pretty_exp = json.dumps(json.loads(default_exp), indent=2, ensure_ascii=False)
                        except json.JSONDecodeError:
                            pretty_exp = default_exp
                        new_exp = st.text_area("Experiences (JSON array)", value=pretty_exp, height=220, key=f"setup_tm_eexp_{t_id}")
                        st.caption(f"Map link (read-only): {t_map_link or '—'}")

                        if st.button("💾 Save Changes", key=f"setup_tm_save_{t_id}"):
                            try:
                                json.loads(new_exp)
                            except json.JSONDecodeError:
                                st.error("Experiences JSON valid nahi hai.")
                            else:
                                c.execute(
                                    """
                                    UPDATE teachers SET teacher_name=?, father_name=?, cnic=?, home_address=?,
                                        experiences=?, whatsapp_number=?
                                    WHERE id=?
                                    """,
                                    (
                                        new_name.strip(),
                                        new_father.strip(),
                                        new_cnic.strip(),
                                        new_address.strip(),
                                        new_exp.strip(),
                                        new_phone.strip(),
                                        t_id,
                                    ),
                                )
                                conn.commit()
                                st.success("Changes save ho gaye!")
                                st.session_state[f"setup_tm_edit_mode_{t_id}"] = False
                                st.rerun()

                        if st.button("❌ Cancel Edit", key=f"setup_tm_cancel_{t_id}"):
                            st.session_state[f"setup_tm_edit_mode_{t_id}"] = False
                            st.rerun()

                    if st.session_state.get(f"setup_tm_confirm_delete_{t_id}"):
                        st.error(f"⚠️ Are you sure? '{t_name}' permanently delete ho jaega!")
                        dcol1, dcol2 = st.columns(2)
                        with dcol1:
                            if st.button("✅ Haan, Delete Karo", key=f"setup_tm_yes_del_{t_id}"):
                                c.execute("DELETE FROM admin_teacher_chat WHERE teacher_id = ?", (t_id,))
                                c.execute("DELETE FROM teacher_service_records WHERE teacher_id = ?", (t_id,))
                                c.execute("DELETE FROM teachers WHERE id = ?", (t_id,))
                                conn.commit()
                                st.session_state[f"setup_tm_confirm_delete_{t_id}"] = False
                                st.success(f"🗑️ {t_name} delete ho gaya.")
                                st.rerun()
                        with dcol2:
                            if st.button("❌ Nahi", key=f"setup_tm_no_del_{t_id}"):
                                st.session_state[f"setup_tm_confirm_delete_{t_id}"] = False
                                st.rerun()

                    if st.session_state.get(f"setup_tm_download_mode_{t_id}"):
                        st.markdown("#### 📥 Download Format")
                        teacher_text = f"""EDU-BRIDGE - Teacher Profile
==============================
Name:           {t_name or ''}
Father Name:    {t_father or ''}
CNIC:           {t_cnic or ''}
WhatsApp:       {t_phone or ''}
Address:        {t_address or ''}
Map Link:       {t_map_link or ''}
Partition:      {t_partition or ''}
Engagement:     {t_engagement or ''}
Payment:        {t_amt_status or ''}
Blocked:        {'Yes' if t_blocked else 'No'}
------------------------------
Experience:
{exp_display}
==============================
"""

                        def _ascii_safe_pdf_line(line):
                            return line.encode("latin-1", "replace").decode("latin-1")

                        with st.columns(3) as cols:
                            for col in cols:
                                if st.button("📄 Download", key=f"setup_tm_download_{t_id}_{col}"):
                                    st.session_state[f"setup_tm_download_mode_{t_id}"] = True
                                    st.rerun()
                        with st.column(0):
                            try:
                                from fpdf import FPDF

                                pdf = FPDF()
                                pdf.add_page()
                                pdf.set_font("Helvetica", size=11)
                                for line in teacher_text.strip().split("\n"):
                                    pdf.cell(0, 8, txt=_ascii_safe_pdf_line(line.strip()), ln=1)
                                pdf_bytes = pdf.output(dest="S")
                                if isinstance(pdf_bytes, str):
                                    pdf_bytes = pdf_bytes.encode("latin-1", errors="replace")
                                st.download_button(
                                    "📄 PDF",
                                    data=pdf_bytes,
                                    file_name=f"teacher_{t_id}_profile.pdf",
                                    mime="application/pdf",
                                    key=f"setup_tm_pdf_{t_id}",
                                )
                            except Exception as e:
                                st.error(f"PDF error: {e}")

                        with st.column(1):
                            try:
                                from PIL import Image, ImageDraw, ImageFont

                                img = Image.new("RGB", (720, 520), color=(255, 255, 255))
                                draw = ImageDraw.Draw(img)
                                draw.rectangle([8, 8, 712, 512], outline="#003366", width=3)
                                y = 20
                                for line in teacher_text.strip().split("\n"):
                                    draw.text((16, y), line.strip()[:95], fill="#000000")
                                    y += 22
                                    if y > 500:
                                        break
                                img_buf = BytesIO()
                                img.save(img_buf, format="PNG")
                                img_buf.seek(0)
                                st.download_button(
                                    "🖼️ Image",
                                    data=img_buf.getvalue(),
                                    file_name=f"teacher_{t_id}_profile.png",
                                    mime="image/png",
                                    key=f"setup_tm_img_{t_id}",
                                )
                            except Exception as e:
                                st.error(f"Image error: {e}")

                        with st.column(2):
                            try:
                                from docx import Document

                                doc = Document()
                                doc.add_heading("EDU-BRIDGE - Teacher Profile", 0)
                                for line in teacher_text.strip().split("\n"):
                                    if line.strip():
                                        doc.add_paragraph(line.strip())
                                word_buf = BytesIO()
                                doc.save(word_buf)
                                word_buf.seek(0)
                                st.download_button(
                                    "📝 Word",
                                    data=word_buf.getvalue(),
                                    file_name=f"teacher_{t_id}_profile.docx",
                                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                    key=f"setup_tm_word_{t_id}",
                                )
                            except Exception as e:
                                st.error(f"Word error: {e}")

                        if st.button("❌ Close Download Panel", key=f"setup_tm_close_dl_{t_id}"):
                            st.session_state[f"setup_tm_download_mode_{t_id}"] = False
                            st.rerun()

        # =============================================
        # STUDENT MANAGEMENT (Setup — actual students table)
        # =============================================
        st.markdown("---")
        st.markdown("<h4 style='color:#ffffff;'>👩‍🎓 Student Management</h4>", unsafe_allow_html=True)
        st.caption("Filter / export / edit students. City filter = Home_Address ka 2nd part (District, City, Tehsil, …).")

        c.execute(
            """
            SELECT id, Student_Name, Father_Name, Contact, WhatsApp_Number, Home_Address, Map_Location,
                   Selected_Class, Selected_Group, Subjects_List, Subjects_Count, Base_Fee, Final_Fee, Admission_Status
            FROM students ORDER BY id DESC
            """
        )
        setup_all_students = c.fetchall()

        st.markdown("### 🔍 Search & Filter")
        sf1, sf2, sf3, sf4 = st.columns(4)

        city_hints = sorted(
            {city_hint_from_home_address(s[5]) for s in setup_all_students if city_hint_from_home_address(s[5])}
        )
        with sf1:
            setup_sm_city = st.selectbox("🏙️ City (parsed)", ["All"] + city_hints, key="setup_sm_city")

        class_bucket_options = [
            "All",
            "Junior",
            "Middle",
            "Matric",
            "Inter Part 1",
            "Inter Part 2",
            "O-Levels",
            "A-Levels",
            "Other",
        ]
        with sf2:
            setup_sm_class = st.selectbox("🎓 Class", class_bucket_options, key="setup_sm_class")

        all_subj = set()
        for s in setup_all_students:
            for sub in (s[9] or "").split(","):
                t = sub.strip()
                if t:
                    all_subj.add(t)
        with sf3:
            setup_sm_subject = st.selectbox("📚 Subject", ["All"] + sorted(all_subj), key="setup_sm_subject")

        with sf4:
            setup_sm_search = st.text_input("🔎 Name Search", key="setup_sm_search")

        setup_sm_filtered = list(setup_all_students)
        if setup_sm_city != "All":
            setup_sm_filtered = [
                s for s in setup_sm_filtered if city_hint_from_home_address(s[5]) == setup_sm_city
            ]
        if setup_sm_class != "All":
            setup_sm_filtered = [
                s
                for s in setup_sm_filtered
                if setup_student_class_bucket(s[7], s[8]) == setup_sm_class
            ]
        if setup_sm_subject != "All":
            setup_sm_filtered = [
                s
                for s in setup_sm_filtered
                if setup_sm_subject in [x.strip() for x in (s[9] or "").split(",") if x.strip()]
            ]
        if setup_sm_search.strip():
            q = setup_sm_search.strip().lower()
            setup_sm_filtered = [s for s in setup_sm_filtered if q in (s[1] or "").lower()]

        st.markdown(f"**Total Records: {len(setup_sm_filtered)}**")
        st.markdown("---")

        if setup_sm_filtered:
            try:
                import pandas as pd

                export_rows = []
                for s in setup_sm_filtered:
                    ch = city_hint_from_home_address(s[5])
                    tl, gl = admin_student_tier_and_group(s[7], s[8])
                    export_rows.append(
                        (
                            s[0],
                            s[1],
                            s[2],
                            s[3],
                            s[4],
                            s[5],
                            ch,
                            tl,
                            gl,
                            s[9],
                            s[12],
                            s[13],
                        )
                    )
                df_st = pd.DataFrame(
                    export_rows,
                    columns=[
                        "ID",
                        "Student Name",
                        "Father Name",
                        "Contact",
                        "WhatsApp",
                        "Home Address",
                        "City (parsed)",
                        "Class (display)",
                        "Group (display)",
                        "Subjects",
                        "Final Fee",
                        "Admission Status",
                    ],
                )
                sm_excel_buf = BytesIO()
                with pd.ExcelWriter(sm_excel_buf, engine="openpyxl") as writer:
                    df_st.to_excel(writer, index=False, sheet_name="Students")
                sm_excel_buf.seek(0)
                st.download_button(
                    label="📥 Download Filtered Students (Excel)",
                    data=sm_excel_buf.getvalue(),
                    file_name="students_list.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="setup_sm_bulk_xlsx",
                    width='stretch',
                )
            except Exception:
                sm_header = [
                    "ID",
                    "Student Name",
                    "Father Name",
                    "Contact",
                    "WhatsApp",
                    "Home Address",
                    "City (parsed)",
                    "Class (display)",
                    "Group (display)",
                    "Subjects",
                    "Final Fee",
                    "Admission Status",
                ]
                sm_lines = [",".join(sm_header)]
                for s in setup_sm_filtered:
                    ch = city_hint_from_home_address(s[5])
                    tl, gl = admin_student_tier_and_group(s[7], s[8])
                    row_cells = [
                        s[0],
                        s[1],
                        s[2],
                        s[3],
                        s[4],
                        s[5],
                        ch,
                        tl,
                        gl,
                        s[9],
                        s[12],
                        s[13],
                    ]
                    esc = []
                    for cell in row_cells:
                        st_cell = "" if cell is None else str(cell)
                        if "," in st_cell or '"' in st_cell or "\n" in st_cell:
                            st_cell = '"' + st_cell.replace('"', '""') + '"'
                        esc.append(st_cell)
                    sm_lines.append(",".join(esc))
                sm_csv = "\n".join(sm_lines).encode("utf-8-sig")
                st.download_button(
                    label="📥 Download Filtered Students (CSV — pip install pandas openpyxl for Excel)",
                    data=sm_csv,
                    file_name="students_list.csv",
                    mime="text/csv",
                    key="setup_sm_bulk_csv",
                    width='stretch',
                )

        st.markdown("---")

        if not setup_sm_filtered:
            st.info("Koi student record filter ke mutabiq nahi mila.")
        else:
            for sm_row in setup_sm_filtered:
                (
                    s_id,
                    s_name,
                    s_father,
                    s_contact,
                    s_whatsapp,
                    s_home,
                    s_map,
                    s_class,
                    s_group,
                    s_subjects,
                    s_subj_count,
                    s_base_fee,
                    s_final_fee,
                    s_status,
                ) = sm_row
                tier_lbl, grp_lbl = admin_student_tier_and_group(s_class, s_group)
                city_disp = city_hint_from_home_address(s_home) or "—"
                with st.expander(f"👤 {s_name or 'N/A'} | {tier_lbl} | {grp_lbl} | {city_disp}", expanded=False):
                    st.caption(f"DB: Selected_Class={s_class or '—'} | Selected_Group={s_group or '—'} | Map: {s_map or '—'}")

                    sm_c1, sm_c2, sm_c3, sm_c4 = st.columns(4)
                    with sm_c1:
                        if st.button("✏️ Edit", key=f"setup_sm_edit_{s_id}"):
                            st.session_state[f"setup_sm_edit_mode_{s_id}"] = True
                    with sm_c2:
                        if st.button("🗑️ Delete", key=f"setup_sm_delete_{s_id}"):
                            st.session_state[f"setup_sm_confirm_delete_{s_id}"] = True
                    with sm_c3:
                        if st.button("📄 Download", key=f"setup_sm_download_{s_id}"):
                            st.session_state[f"setup_sm_download_mode_{s_id}"] = True
                    with sm_c4:
                        new_stat = "Enrolled" if (s_status or "") == "Pending" else "Pending"
                        st_icon = "✅" if (s_status or "") == "Pending" else "🔄"
                        if st.button(f"{st_icon} {s_status or 'Pending'}", key=f"setup_sm_status_{s_id}"):
                            c.execute(
                                "UPDATE students SET Admission_Status=? WHERE id=?",
                                (new_stat, s_id),
                            )
                            conn.commit()
                            st.success(f"Status update: {new_stat}")
                            st.rerun()

                    if st.session_state.get(f"setup_sm_edit_mode_{s_id}"):
                        st.markdown("#### ✏️ Edit Student Info")
                        se1, se2 = st.columns(2)
                        with se1:
                            new_sname = st.text_input("Student Name", value=s_name or "", key=f"setup_sm_se_name_{s_id}")
                            new_father = st.text_input("Father Name", value=s_father or "", key=f"setup_sm_se_father_{s_id}")
                            new_contact = st.text_input("Contact", value=s_contact or "", key=f"setup_sm_se_contact_{s_id}")
                            new_whatsapp = st.text_input("WhatsApp", value=s_whatsapp or "", key=f"setup_sm_se_wp_{s_id}")
                            new_home = st.text_area("Home Address (full)", value=s_home or "", key=f"setup_sm_se_home_{s_id}")
                            st.caption(f"Map link (read-only): {s_map or '—'}")
                        with se2:
                            ic = (
                                ADMISSION_CLASS_OPTIONS.index(s_class)
                                if s_class in ADMISSION_CLASS_OPTIONS
                                else 0
                            )
                            new_class = st.selectbox(
                                "Selected Class (tier)",
                                ADMISSION_CLASS_OPTIONS,
                                index=ic,
                                key=f"setup_sm_se_class_{s_id}",
                            )
                            ig = (
                                ADMISSION_GROUP_OPTIONS.index(s_group)
                                if s_group in ADMISSION_GROUP_OPTIONS
                                else 0
                            )
                            new_group = st.selectbox(
                                "Selected Group",
                                ADMISSION_GROUP_OPTIONS,
                                index=ig,
                                key=f"setup_sm_se_group_{s_id}",
                            )
                            new_subjects = st.text_input(
                                "Subjects (comma separated)",
                                value=s_subjects or "",
                                key=f"setup_sm_se_subjects_{s_id}",
                            )
                            new_base = st.number_input(
                                "Base Fee",
                                min_value=0,
                                value=int(s_base_fee or 0),
                                key=f"setup_sm_se_base_{s_id}",
                            )
                            new_final = st.number_input(
                                "Final Fee",
                                min_value=0,
                                value=int(s_final_fee or 0),
                                key=f"setup_sm_se_final_{s_id}",
                            )
                            si = 0 if (s_status or "") == "Pending" else 1
                            new_adm_status = st.selectbox(
                                "Admission Status",
                                ["Pending", "Enrolled"],
                                index=si,
                                key=f"setup_sm_se_status_{s_id}",
                            )

                        sv1, sv2 = st.columns(2)
                        with sv1:
                            if st.button("💾 Save Changes", key=f"setup_sm_save_{s_id}"):
                                subj_list = [normalize_subject_name(x) for x in new_subjects.split(",") if x.strip()]
                                new_count = len(subj_list)
                                c.execute(
                                    """
                                    UPDATE students
                                    SET Student_Name=?, Father_Name=?, Contact=?, WhatsApp_Number=?,
                                        Home_Address=?, Selected_Class=?, Selected_Group=?,
                                        Subjects_List=?, Subjects_Count=?, Base_Fee=?, Final_Fee=?, Admission_Status=?
                                    WHERE id=?
                                    """,
                                    (
                                        new_sname.strip(),
                                        new_father.strip(),
                                        new_contact.strip(),
                                        new_whatsapp.strip(),
                                        new_home.strip(),
                                        new_class,
                                        new_group,
                                        ", ".join(subj_list),
                                        new_count,
                                        int(new_base),
                                        int(new_final),
                                        new_adm_status,
                                        s_id,
                                    ),
                                )
                                conn.commit()
                                st.success("Student info update ho gai!")
                                st.session_state[f"setup_sm_edit_mode_{s_id}"] = False
                                st.rerun()
                        with sv2:
                            if st.button("❌ Cancel Edit", key=f"setup_sm_cancel_{s_id}"):
                                st.session_state[f"setup_sm_edit_mode_{s_id}"] = False
                                st.rerun()

                    if st.session_state.get(f"setup_sm_confirm_delete_{s_id}"):
                        st.error(f"⚠️ Are you sure? '{s_name}' permanently delete ho jaega!")
                        sd1, sd2 = st.columns(2)
                        with sd1:
                            if st.button("✅ Haan, Delete Karo", key=f"setup_sm_yes_del_{s_id}"):
                                c.execute("DELETE FROM admin_student_chat WHERE student_id = ?", (s_id,))
                                c.execute("DELETE FROM students WHERE id = ?", (s_id,))
                                conn.commit()
                                st.session_state[f"setup_sm_confirm_delete_{s_id}"] = False
                                st.success(f"🗑️ {s_name} delete ho gaya.")
                                st.rerun()
                        with sd2:
                            if st.button("❌ Nahi", key=f"setup_sm_no_del_{s_id}"):
                                st.session_state[f"setup_sm_confirm_delete_{s_id}"] = False
                                st.rerun()

                    if st.session_state.get(f"setup_sm_download_mode_{s_id}"):

                        def _sm_pdf_line(line):
                            return (line or "").encode("latin-1", "replace").decode("latin-1")

                        st.markdown("#### 📥 Download Format")
                        student_text = f"""EDU-BRIDGE - Student Profile
==============================
Student Name:     {s_name or ''}
Father Name:      {s_father or ''}
Contact:          {s_contact or ''}
WhatsApp:         {s_whatsapp or ''}
City (parsed):    {city_disp}
Home Address:     {s_home or ''}
Map Link:         {s_map or ''}
Class (display):  {tier_lbl}
Group (display):  {grp_lbl}
DB Class:         {s_class or ''}
DB Group:         {s_group or ''}
Subjects:         {s_subjects or ''}
Base Fee:         {s_base_fee}
Final Fee:        {s_final_fee}
Status:           {s_status or ''}
==============================
"""
                        dl1, dl2, dl3 = st.columns(3)
                        with dl1:
                            try:
                                from fpdf import FPDF

                                pdf = FPDF()
                                pdf.add_page()
                                pdf.set_font("Helvetica", size=11)
                                for line in student_text.strip().split("\n"):
                                    pdf.cell(0, 8, txt=_sm_pdf_line(line.strip()), ln=1)
                                pdf_bytes = pdf.output(dest="S")
                                if isinstance(pdf_bytes, str):
                                    pdf_bytes = pdf_bytes.encode("latin-1", errors="replace")
                                st.download_button(
                                    "📄 PDF",
                                    data=pdf_bytes,
                                    file_name=f"student_{s_id}_profile.pdf",
                                    mime="application/pdf",
                                    key=f"setup_sm_pdf_{s_id}",
                                )
                            except Exception as e:
                                st.error(f"PDF error: {e}")
                        with dl2:
                            try:
                                from PIL import Image, ImageDraw

                                img = Image.new("RGB", (720, 520), color=(255, 255, 255))
                                draw = ImageDraw.Draw(img)
                                draw.rectangle([8, 8, 712, 512], outline="#003366", width=3)
                                y = 20
                                for line in student_text.strip().split("\n"):
                                    draw.text((16, y), line.strip()[:100], fill="#000000")
                                    y += 22
                                    if y > 500:
                                        break
                                img_buf = BytesIO()
                                img.save(img_buf, format="PNG")
                                img_buf.seek(0)
                                st.download_button(
                                    "🖼️ Image",
                                    data=img_buf.getvalue(),
                                    file_name=f"student_{s_id}_profile.png",
                                    mime="image/png",
                                    key=f"setup_sm_img_{s_id}",
                                )
                            except Exception as e:
                                st.error(f"Image error: {e}")
                        with dl3:
                            try:
                                from docx import Document

                                doc = Document()
                                doc.add_heading("EDU-BRIDGE - Student Profile", 0)
                                for line in student_text.strip().split("\n"):
                                    if line.strip():
                                        doc.add_paragraph(line.strip())
                                word_buf = BytesIO()
                                doc.save(word_buf)
                                word_buf.seek(0)
                                st.download_button(
                                    "📝 Word",
                                    data=word_buf.getvalue(),
                                    file_name=f"student_{s_id}_profile.docx",
                                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                    key=f"setup_sm_word_{s_id}",
                                )
                            except Exception as e:
                                st.error(f"Word error: {e}")
                        if st.button("❌ Close Download Panel", key=f"setup_sm_close_dl_{s_id}"):
                            st.session_state[f"setup_sm_download_mode_{s_id}"] = False
                            st.rerun()

        st.markdown("---")
        st.markdown("<h4 style='color:#ffffff;'>📍 Location Match Analyzer</h4>", unsafe_allow_html=True)
        st.caption("Student home location aur teacher locations ke darmiyan nearest top 5 options.")

        c.execute(
            """
            SELECT id, Student_Name, Selected_Class, Selected_Group, Subjects_List, Map_Location, Home_Address
            FROM students ORDER BY id DESC
            """
        )
        setup_loc_students = c.fetchall()
        c.execute(
            """
            SELECT id, teacher_name, experiences, teacher_location, whatsapp_number, engagement_status, blocked
            FROM teachers
            WHERE record_bucket = 'Active'
            ORDER BY id DESC
            """
        )
        setup_loc_teachers = c.fetchall()

        if not setup_loc_students:
            st.info("Koi student admission record available nahi.")
        elif not setup_loc_teachers:
            st.info("Teacher records available nahi hain.")
        else:
            selected_student = st.selectbox(
                "Student select karein (sab admissions)",
                options=setup_loc_students,
                format_func=lambda x: f"{x[1]} | {x[6] or 'No Address'}",
                key="setup_loc_student_selector",
            )

            _, st_name, _, _, st_subs_text, st_map_raw, _, = selected_student
            s_lat, s_lng = extract_lat_lng(st_map_raw)
            student_subs = [normalize_subject_name(x).lower() for x in (st_subs_text or "").split(",") if x.strip()]
            unique_student_subs = sorted(set(student_subs))

            subject_col, teacher_col = st.columns(2)
            with subject_col:
                if unique_student_subs:
                    subject_choices = ["All Student Subjects"] + unique_student_subs
                else:
                    subject_choices = ["No subject found"]
                selected_subject = st.selectbox(
                    "Subject select karein",
                    options=subject_choices,
                    key="setup_loc_subject_pick",
                )

            teacher_pool = []
            for trow in setup_loc_teachers:
                t_id, t_name, t_exp_raw, t_loc_raw, t_wp, t_status, t_blocked = trow
                if t_blocked:
                    continue
                t_lat, t_lng = extract_lat_lng(t_loc_raw)
                t_subs = []
                try:
                    parsed = json.loads(t_exp_raw) if t_exp_raw else []
                except json.JSONDecodeError:
                    parsed = []
                if isinstance(parsed, list):
                    for item in parsed:
                        if isinstance(item, dict):
                            sub = normalize_subject_name(str(item.get("subject", "")).strip()).lower()
                            if sub:
                                t_subs.append(sub)
                teacher_pool.append(
                    {
                        "id": t_id,
                        "name": t_name or f"Teacher #{t_id}",
                        "subjects": sorted(set(t_subs)),
                        "lat": t_lat,
                        "lng": t_lng,
                        "map": t_loc_raw or "",
                        "wp": t_wp or "N/A",
                        "status": t_status or "N/A",
                    }
                )

            filtered_teacher_pool = teacher_pool
            if selected_subject not in ("All Student Subjects", "No subject found"):
                filtered_teacher_pool = [
                    t for t in teacher_pool if selected_subject in t["subjects"]
                ]
            elif selected_subject == "All Student Subjects" and unique_student_subs:
                filtered_teacher_pool = [
                    t for t in teacher_pool if any(s in t["subjects"] for s in unique_student_subs)
                ]

            with teacher_col:
                teacher_options = [t["id"] for t in filtered_teacher_pool]
                selected_teacher_ids = st.multiselect(
                    "Teacher select karein (subject ke mutabiq)",
                    options=teacher_options,
                    default=teacher_options,
                    format_func=lambda tid: next(
                        (
                            f"{t['name']} | {', '.join(t['subjects']) if t['subjects'] else 'N/A'}"
                            f" | {'Coords OK' if (t['lat'] is not None and t['lng'] is not None) else 'Coords Missing'}"
                            for t in filtered_teacher_pool if t["id"] == tid
                        ),
                        str(tid),
                    ),
                    key="setup_loc_teacher_pick",
                )

            if st.button("🔍 Qareeb ki Top 5", key="setup_loc_find_btn", width='stretch'):
                if s_lat is None or s_lng is None:
                    st.warning("Selected student ka valid Map_Location nahi mila. Admission form ka map link/coords check karein.")
                elif not selected_teacher_ids:
                    st.warning("Kam az kam aik teacher select karein.")
                else:
                    ranked = []
                    skipped_no_coords = 0
                    for t in filtered_teacher_pool:
                        if t["id"] not in selected_teacher_ids:
                            continue
                        if t["lat"] is None or t["lng"] is None:
                            skipped_no_coords += 1
                            continue
                        dist_km = calculate_distance_km(s_lat, s_lng, t["lat"], t["lng"])
                        if dist_km <= 3:
                            cat = "Most Recommended (0-3 KM)"
                        elif dist_km <= 6:
                            cat = "Good Option (3-6 KM)"
                        elif dist_km <= 10:
                            cat = "Average (6-10 KM)"
                        else:
                            cat = "Far (10+ KM)"
                        ranked.append(
                            {
                                "Teacher": t["name"],
                                "Distance (KM)": dist_km,
                                "Category": cat,
                                "WhatsApp": t["wp"],
                                "Subjects": ", ".join(t["subjects"]) if t["subjects"] else "N/A",
                                "Map Link": t["map"],
                                "Status": t["status"],
                            }
                        )

                    ranked = sorted(ranked, key=lambda x: x["Distance (KM)"])
                    top5 = ranked[:5]
                    if not top5:
                        st.warning("Selected teachers mein se kisi ke valid coordinates nahi mile, is liye distance calculate nahi ho saka.")
                    else:
                        st.success(f"{st_name} ke liye qareeb ki top {len(top5)} options mil gayin.")
                        if skipped_no_coords:
                            st.info(f"{skipped_no_coords} selected teacher(s) skip huay kyun ke unke map link se coordinates parse nahi huay.")
                        st.dataframe(top5, width='stretch')
                        st.markdown("#### Quick Map Links")
                        for i, row in enumerate(top5, 1):
                            st.markdown(
                                f"{i}. **{row['Teacher']}** - {row['Distance (KM)']} KM - [Maps Link]({row['Map Link']})"
                            )

        st.markdown("---")
        st.markdown("<h4 style='color:#ffffff;'>🔑 Change Password</h4>", unsafe_allow_html=True)

        # Yahan protected sections add karte rahain
        password_sections = [
            "Setup",
            "Admin Control",
        ]

        selected_section = st.selectbox(
            "Select section to change password:",
            options=["-- Select --"] + password_sections
        )

        if selected_section != "-- Select --":
            st.markdown(
                f"<p style='color:#ffffffaa;font-size:13px;'>Changing password for: <b style='color:#ffffff;'>{selected_section}</b></p>",
                unsafe_allow_html=True
            )

            col1, col2 = st.columns(2)
            with col1:
                old_pw = st.text_input(
                    "Old Password",
                    type="password",
                    key=f"old_pw_{selected_section}"
                )
            with col2:
                new_pw = st.text_input(
                    "New Password (4 chars)",
                    type="password",
                    max_chars=4,
                    key=f"new_pw_{selected_section}"
                )

            new_pw_confirm = st.text_input(
                "Confirm New Password",
                type="password",
                max_chars=4,
                key=f"confirm_pw_{selected_section}"
            )

            st.markdown(
                "<p style='color:#aaddff;font-size:12px;cursor:pointer;'>🔗 Forgot Password? Use OTP (Email/SMS)</p>",
                unsafe_allow_html=True
            )

            forgot_otp = st.checkbox("Send OTP to reset password", key=f"forgot_{selected_section}")
            if forgot_otp:
                otp_method = st.radio(
                    "Receive OTP via:",
                    ["Email", "SMS"],
                    horizontal=True,
                    key=f"otp_method_{selected_section}"
                )
                if otp_method == "Email":
                    st.text_input("Enter Email Address", key=f"otp_email_{selected_section}")
                else:
                    st.text_input("Enter Mobile Number", key=f"otp_phone_{selected_section}")

                if st.button("Send OTP", key=f"send_otp_{selected_section}"):
                    st.info("OTP sent! (Demo mode — check your input)")

            if st.button(f"✅ Apply — Change {selected_section} Password", key=f"apply_{selected_section}"):
                current_passwords = {
                    "Setup": "1999",
                    "Admin Control": "3800",
                }
                effective_passwords = {**current_passwords, **st.session_state.get("passwords", {})}
                correct_old = effective_passwords.get(selected_section, "1999")

                if not old_pw:
                    st.error("Please enter the old password.")
                elif old_pw != correct_old:
                    st.error("❌ Old password is incorrect.")
                elif len(new_pw) != 4:
                    st.error("❌ New password must be exactly 4 characters.")
                elif new_pw != new_pw_confirm:
                    st.error("❌ New password and confirm password do not match.")
                elif new_pw == old_pw:
                    st.error("❌ New password must be different from the old one.")
                else:
                    st.session_state["passwords"][selected_section] = new_pw
                    st.success(f"✅ Password for '{selected_section}' changed successfully!")
                    st.balloons()
elif choice == "Admin Control":
    st.markdown("<h2 style='color:#ffffff;'>Admin Control</h2>", unsafe_allow_html=True)
    admin_password = st.text_input("4-digit admin password", type="password", max_chars=4)

    if admin_password != st.session_state["passwords"]["Admin Control"]:
        if admin_password:
            st.error("Ghalat password. Access denied.")
        else:
            st.info("Access ke liye 4-digit password darj karein.")
    else:
        st.markdown(
            "<p style='color:#ffffff; background:rgba(40,167,69,0.25); border:1px solid rgba(40,167,69,0.55); border-radius:8px; padding:10px 12px;'>Admin access granted.</p>",
            unsafe_allow_html=True,
        )
        st.info("Admin WhatsApp (fixed): 03417503800")
        admin_view = st.radio(
            "Select Section",
            ["Teacher Partitioning", "Student Inquiry Management", "EasyPaisa Verification", "Fee Dashboard", "Inbox & Notifications", "Notice / Advertisement"],
            horizontal=True,
        )

        c.execute("SELECT message, created_at FROM payment_notifications ORDER BY id DESC LIMIT 5")
        payment_logs = c.fetchall()
        if payment_logs:
            with st.expander("Recent Fee Notifications"):
                for msg, c_at in payment_logs:
                    st.write(f"[{c_at}] {msg}")

        if admin_view == "Teacher Partitioning":
            st.markdown("<h3 style='color:#ffffff;'>Teacher Partitioning (Auto Set)</h3>", unsafe_allow_html=True)
            partition_filter = st.radio(
                "Filter by Class",
                ["Matric", "Intermediate", "O Levels", "A Levels", "Junior Classes", "Middle"],
                horizontal=True,
            )
            search_class = partition_filter
            if partition_filter == "Junior Classes":
                search_class = "Primary"
            c.execute(
                """
                SELECT id, teacher_name, father_name, cnic, experiences, whatsapp_number, teacher_partition, engagement_status, amount_status
                FROM teachers
                WHERE record_bucket = 'Active' AND experiences LIKE ?
                ORDER BY id DESC
                """,
                (f"%{search_class}%",),
            )
            teacher_rows = c.fetchall()
            if not teacher_rows:
                st.markdown(
                    "<p style='color:#ffffff; background:rgba(255,193,7,0.18); border:1px solid rgba(255,193,7,0.45); border-radius:8px; padding:10px 12px;'>No teacher records are available in this filter yet.</p>",
                    unsafe_allow_html=True,
                )
            else:
                for row in teacher_rows:
                    t_id, t_name_db, t_father_db, t_cnic_db, t_exp, t_whatsapp, t_part, t_status, t_amt = row
                    signal = "🟢" if t_amt == "paid" else ("🟡" if t_amt == "pending" else "🔴")
                    with st.expander(f"{signal} {t_name_db} ({t_cnic_db})", expanded=False):
                        st.write(f"Partition: {t_part} | Status: {t_status} | WhatsApp: {t_whatsapp}")
                        st.write(f"Father: {t_father_db}")
                        try:
                            parsed_exp = json.loads(t_exp) if t_exp else []
                        except json.JSONDecodeError:
                            parsed_exp = []
                        for i, item in enumerate(parsed_exp, start=1):
                            st.write(f"{i}. {item.get('institute', 'N/A')} | {item.get('class_level', 'N/A')} | {item.get('subject', 'N/A')} | {item.get('year', 'N/A')}")

                        c1, c2, c3 = st.columns(3)
                        with c1:
                            if st.button("Mark as Joined", key=f"joined_{t_id}"):
                                c.execute("UPDATE teachers SET engagement_status = 'Joined', record_bucket = 'Active' WHERE id = ?", (t_id,))
                                conn.commit()
                                st.rerun()
                        with c2:
                            if st.button("Mark as Left", key=f"left_{t_id}"):
                                c.execute("UPDATE teachers SET engagement_status = 'Left', record_bucket = 'History' WHERE id = ?", (t_id,))
                                conn.commit()
                                st.rerun()
                        with c3:
                            if st.button("Completed", key=f"completed_{t_id}"):
                                c.execute("UPDATE teachers SET engagement_status = 'Completed', record_bucket = 'History' WHERE id = ?", (t_id,))
                                conn.commit()
                                st.rerun()

                        p1, p2, p3 = st.columns(3)
                        with p1:
                            if st.button("Set Paid", key=f"set_paid_{t_id}"):
                                c.execute("UPDATE teachers SET amount_status = 'paid' WHERE id = ?", (t_id,))
                                c.execute(
                                    "INSERT INTO payment_notifications (message, created_at) VALUES (?, ?)",
                                    (f"{t_name_db} ne apni percentage pay kar di hai.", str(datetime.datetime.now())),
                                )
                                conn.commit()
                                st.rerun()
                        with p2:
                            if st.button("Set Pending", key=f"set_pending_{t_id}"):
                                c.execute("UPDATE teachers SET amount_status = 'pending' WHERE id = ?", (t_id,))
                                conn.commit()
                                st.rerun()
                        with p3:
                            if st.button("Set Unpaid", key=f"set_unpaid_{t_id}"):
                                c.execute("UPDATE teachers SET amount_status = 'unpaid' WHERE id = ?", (t_id,))
                                conn.commit()
                                st.rerun()

                        st.markdown("### Admin Service Charges Record")
                        svc_col1, svc_col2, svc_col3 = st.columns(3)
                        with svc_col1:
                            first_fee_amount = st.number_input(
                                "First Fee (Parent -> Teacher)",
                                min_value=0,
                                step=500,
                                key=f"first_fee_{t_id}",
                            )
                        with svc_col2:
                            service_percentage = st.selectbox(
                                "Admin Percentage",
                                [25, 30, 35, 40],
                                index=3,
                                key=f"service_pct_{t_id}",
                            )
                        service_due = int((first_fee_amount * service_percentage) / 100)
                        with svc_col3:
                            paid_to_admin = st.number_input(
                                "Teacher Paid to Admin",
                                min_value=0,
                                step=500,
                                key=f"paid_admin_{t_id}",
                            )
                        st.write(f"Service Due: {service_due} PKR")

                        if st.button("Save Service Record", key=f"save_service_{t_id}"):
                            c.execute(
                                """
                                INSERT INTO teacher_service_records
                                (teacher_id, teacher_name, first_fee_amount, service_percentage, service_due, paid_to_admin, created_at)
                                VALUES (?, ?, ?, ?, ?, ?, ?)
                                """,
                                (
                                    t_id,
                                    t_name_db,
                                    int(first_fee_amount),
                                    int(service_percentage),
                                    int(service_due),
                                    int(paid_to_admin),
                                    str(datetime.datetime.now()),
                                ),
                            )
                            c.execute(
                                "UPDATE teachers SET commission_percentage = ?, paid_amount = ? WHERE id = ?",
                                (int(service_percentage), int(paid_to_admin), t_id),
                            )
                            conn.commit()
                            st.success("Service charge record save ho gaya.")
                            st.rerun()

                        c.execute(
                            """
                            SELECT first_fee_amount, service_percentage, service_due, paid_to_admin, created_at
                            FROM teacher_service_records
                            WHERE teacher_id = ?
                            ORDER BY id DESC
                            LIMIT 5
                            """,
                            (t_id,),
                        )
                        service_history = c.fetchall()
                        if service_history:
                            st.write("Recent Service Records:")
                            for ff, pct, due, paid, c_at in service_history:
                                st.caption(f"[{c_at}] First Fee: {ff} | {pct}% => Due: {due} | Paid: {paid}")

        if admin_view == "Student Inquiry Management":
            st.markdown("<h3 style='color:#ffffff;'>Student Inquiry Management</h3>", unsafe_allow_html=True)
            c.execute("SELECT Subjects_List FROM students")
            subject_rows = c.fetchall()
            subject_counts = {}
            for (sub_list,) in subject_rows:
                for sub in [s.strip() for s in (sub_list or "").split(",") if s.strip()]:
                    subject_counts[sub] = subject_counts.get(sub, 0) + 1
            if subject_counts:
                st.write("### Subject-wise Demand")
                for sub, cnt in sorted(subject_counts.items(), key=lambda x: x[1], reverse=True):
                    st.write(f"{sub}: {cnt}")

            c.execute(
                """
                SELECT id, Student_Name, Selected_Class, Selected_Group, Subjects_List, Final_Fee, Admission_Status, Contact, WhatsApp_Number
                FROM students ORDER BY id DESC
                """
            )
            student_rows = c.fetchall()
            pending_rows = [r for r in student_rows if r[6] == "Pending"]
            enrolled_rows = [r for r in student_rows if r[6] == "Enrolled"]

            st.write("### Pending Students")
            for row in pending_rows:
                sid, sname, sclass, sgroup, ssubs, sfee, sstatus, scontact, swhatsapp = row
                tier_lbl, grp_lbl = admin_student_tier_and_group(sclass, sgroup)
                st.markdown(
                    f"<p style='color:#ffffff;'>{sname} | Class: {tier_lbl} | Group: {grp_lbl} | Subjects: {ssubs} | Fee: {sfee} | WhatsApp: {swhatsapp}</p>",
                    unsafe_allow_html=True,
                )
                if st.button("Move to Enrolled", key=f"to_enrolled_{sid}"):
                    c.execute("UPDATE students SET Admission_Status = 'Enrolled' WHERE id = ?", (sid,))
                    conn.commit()
                    st.rerun()

            st.write("### Enrolled Students")
            for row in enrolled_rows:
                sid, sname, sclass, sgroup, ssubs, sfee, sstatus, scontact, swhatsapp = row
                tier_lbl, grp_lbl = admin_student_tier_and_group(sclass, sgroup)
                st.markdown(
                    f"<p style='color:#ffffff;'>{sname} | Class: {tier_lbl} | Group: {grp_lbl} | Subjects: {ssubs} | Fee: {sfee} | WhatsApp: {swhatsapp}</p>",
                    unsafe_allow_html=True,
                )
                if st.button("Move to Pending", key=f"to_pending_{sid}"):
                    c.execute("UPDATE students SET Admission_Status = 'Pending' WHERE id = ?", (sid,))
                    conn.commit()
                    st.rerun()

        if admin_view == "EasyPaisa Verification":
            st.markdown("<h3 style='color:#ffffff;'>EasyPaisa Verification</h3>", unsafe_allow_html=True)
            c.execute(
                """
                SELECT id, Student_Name, Transaction_ID, Final_Fee, Payment_Verified, Easypaisa_Receipt
                FROM students ORDER BY id DESC
                """
            )
            rows = c.fetchall()
            for sid, sname, txn, amt, verified, receipt in rows:
                badge = "✅ Paid" if verified else "❌ Unverified"
                st.write(f"{sname} | Transaction: {txn if txn else 'N/A'} | Amount: {amt} PKR | {badge}")
                st.caption(f"Receipt: {receipt if receipt else 'Not uploaded'}")
                if not verified and st.button("Verify", key=f"verify_{sid}"):
                    c.execute("UPDATE students SET Payment_Verified = 1 WHERE id = ?", (sid,))
                    conn.commit()
                    st.rerun()

        if admin_view == "Fee Dashboard":
            st.markdown("<h3 style='color:#ffffff;'>Student Fee Settings</h3>", unsafe_allow_html=True)
            c.execute(
                """
                SELECT id, Student_Name, Selected_Class, Selected_Group, Base_Fee, Final_Fee, Concession_Type, Concession_Mode, Concession_Value, Concession_Reason
                FROM students ORDER BY id DESC
                """
            )
            students_fee_rows = c.fetchall()
            total_expected = sum([(r[4] or 0) for r in students_fee_rows])
            total_collectible = sum([(r[5] or 0) for r in students_fee_rows])
            total_concession = total_expected - total_collectible

            c1, c2, c3 = st.columns(3)
            with c1:
                st.metric("Total Expected Revenue", f"{total_expected} PKR")
            with c2:
                st.metric("Total Concession Given", f"{total_concession} PKR")
            with c3:
                st.metric("Actual Collectible Fee", f"{total_collectible} PKR")

            inc_target = st.selectbox("Fee Increment Target", ["Matric", "Intermediate/O-Level"], key="fee_inc_target")
            if st.button("Increase Fee 10%"):
                if inc_target == "Matric":
                    c.execute(
                        """
                        UPDATE students
                        SET Base_Fee = CAST(Base_Fee * 1.10 AS INTEGER),
                            Final_Fee = CAST(Final_Fee * 1.10 AS INTEGER)
                        WHERE Selected_Class IN ('Primary', 'Junior Classes', 'Middle', '9th', '10th')
                        """
                    )
                else:
                    c.execute(
                        """
                        UPDATE students
                        SET Base_Fee = CAST(Base_Fee * 1.10 AS INTEGER),
                            Final_Fee = CAST(Final_Fee * 1.10 AS INTEGER)
                        WHERE Selected_Class NOT IN ('Primary', 'Junior Classes', 'Middle', '9th', '10th')
                        """
                    )
                conn.commit()
                st.success("10% increment apply ho gaya.")
                st.rerun()

            for sid, sname, sclass, sgroup, base_fee_db, final_fee_db, ctype, cmode, cval, creason in students_fee_rows:
                tier_lbl, grp_lbl = admin_student_tier_and_group(sclass, sgroup)
                cg = f"{tier_lbl}"
                if grp_lbl != "—":
                    cg = f"{tier_lbl} | {grp_lbl}"
                with st.expander(f"{sname} | {cg} | Final Fee: {final_fee_db} PKR", expanded=False):
                    st.markdown(
                        f"<p style='color:#ffffff;'>Current Concession: {ctype} | {cmode} | {cval} | Reason: {creason}</p>",
                        unsafe_allow_html=True,
                    )
                    st.markdown(
                        f"<p style='color:#ffffff;'>EasyPaisa Payable Amount: {final_fee_db} PKR</p>",
                        unsafe_allow_html=True,
                    )
                    fee_base = st.number_input("Total Base Fee", min_value=0, value=int(base_fee_db or 0), key=f"base_{sid}")
                    fee_type = st.selectbox(
                        "Discount/Concession Type",
                        ["Sibling Discount", "Need-Based", "Scholarship/Merit", "Special Case"],
                        key=f"ctype_{sid}",
                    )
                    fee_mode = st.selectbox("Concession Mode", ["Amount", "Percentage"], key=f"cmode_{sid}")
                    fee_value = st.number_input("Concession Value", min_value=0.0, value=float(cval or 0), key=f"cval_{sid}")
                    fee_reason = st.text_input("Reason for Concession", value=creason or "", key=f"creason_{sid}")
                    if st.button("Update Fee", key=f"update_fee_{sid}"):
                        if fee_mode == "Percentage":
                            discount_amt = int((fee_base * fee_value) / 100)
                        else:
                            discount_amt = int(fee_value)
                        new_final = max(int(fee_base) - discount_amt, 0)
                        c.execute(
                            """
                            UPDATE students
                            SET Base_Fee = ?, Final_Fee = ?, Concession_Type = ?, Concession_Mode = ?, Concession_Value = ?, Concession_Reason = ?
                            WHERE id = ?
                            """,
                            (int(fee_base), int(new_final), fee_type, fee_mode, float(fee_value), fee_reason.strip(), sid),
                        )
                        conn.commit()
                        st.success(f"Fee updated. New Final Fee: {new_final} PKR")
                        st.rerun()

        if admin_view == "Inbox & Notifications":
            st.markdown("<h3 style='color:#ffffff;'>Private Admin Inbox</h3>", unsafe_allow_html=True)
            st.markdown("<p style='color:#ffffff;'>Only admin can see these notifications.</p>", unsafe_allow_html=True)
            c.execute(
                """
                SELECT t.id, t.teacher_name, COUNT(ca.id)
                FROM teachers t
                LEFT JOIN admin_teacher_chat ca ON ca.teacher_id = t.id AND ca.unread_admin = 1 AND ca.sender_role != 'admin'
                GROUP BY t.id, t.teacher_name
                HAVING COUNT(ca.id) > 0
                """
            )
            teacher_alerts = c.fetchall()
            c.execute(
                """
                SELECT s.id, s.Student_Name, COUNT(ca.id)
                FROM students s
                LEFT JOIN admin_student_chat ca ON ca.student_id = s.id AND ca.unread_admin = 1 AND ca.sender_role != 'admin'
                GROUP BY s.id, s.Student_Name
                HAVING COUNT(ca.id) > 0
                """
            )
            student_alerts = c.fetchall()

            for t_id, t_name_db, t_count in teacher_alerts:
                if st.button(f"🔔 Teacher: {t_name_db} ({t_count})", key=f"notif_t_{t_id}"):
                    st.session_state["active_chat_type"] = "teacher"
                    st.session_state["active_chat_id"] = t_id
            for s_id, s_name_db, s_count in student_alerts:
                if st.button(f"🔔 Parent/Student: {s_name_db} ({s_count})", key=f"notif_s_{s_id}"):
                    st.session_state["active_chat_type"] = "student"
                    st.session_state["active_chat_id"] = s_id

            if "active_chat_type" in st.session_state and "active_chat_id" in st.session_state:
                chat_type = st.session_state["active_chat_type"]
                chat_id = st.session_state["active_chat_id"]
                if chat_type == "teacher":
                    c.execute("UPDATE admin_teacher_chat SET unread_admin = 0 WHERE teacher_id = ? AND sender_role != 'admin'", (chat_id,))
                    c.execute("SELECT sender_name, sender_role, message, created_at FROM admin_teacher_chat WHERE teacher_id = ? ORDER BY id ASC", (chat_id,))
                    thread = c.fetchall()
                    st.markdown("<h3 style='color:#ffffff;'>Teacher Chat Thread</h3>", unsafe_allow_html=True)
                    for s_name, s_role, msg, c_at in thread:
                        st.markdown(
                            f"<p style='color:#ffffff;'>[{c_at}] {s_role.upper()} ({s_name}): {msg}</p>",
                            unsafe_allow_html=True,
                        )
                    admin_reply = st.text_input("Reply to teacher", key=f"reply_teacher_{chat_id}")
                    if st.button("Send Reply", key=f"send_reply_t_{chat_id}") and admin_reply.strip():
                        c.execute(
                            "INSERT INTO admin_teacher_chat (teacher_id, sender_role, sender_name, message, created_at, unread_admin) VALUES (?, 'admin', 'Admin', ?, ?, 0)",
                            (chat_id, admin_reply.strip(), str(datetime.datetime.now())),
                        )
                        conn.commit()
                        st.rerun()
                if chat_type == "student":
                    c.execute("UPDATE admin_student_chat SET unread_admin = 0 WHERE student_id = ? AND sender_role != 'admin'", (chat_id,))
                    c.execute("SELECT sender_name, sender_role, message, created_at FROM admin_student_chat WHERE student_id = ? ORDER BY id ASC", (chat_id,))
                    thread = c.fetchall()
                    st.markdown("<h3 style='color:#ffffff;'>Parent/Student Chat Thread</h3>", unsafe_allow_html=True)
                    for s_name, s_role, msg, c_at in thread:
                        st.markdown(
                            f"<p style='color:#ffffff;'>[{c_at}] {s_role.upper()} ({s_name}): {msg}</p>",
                            unsafe_allow_html=True,
                        )
                    admin_reply = st.text_input("Reply to parent/student", key=f"reply_student_{chat_id}")
                    if st.button("Send Reply", key=f"send_reply_s_{chat_id}") and admin_reply.strip():
                        c.execute(
                            "INSERT INTO admin_student_chat (student_id, sender_role, sender_name, message, created_at, unread_admin) VALUES (?, 'admin', 'Admin', ?, ?, 0)",
                            (chat_id, admin_reply.strip(), str(datetime.datetime.now())),
                        )
                        conn.commit()
                        st.rerun()
                conn.commit()

        if admin_view == "Notice / Advertisement":
            st.markdown("<h3 style='color:#ffffff;'>Send Notice / Advertisement</h3>", unsafe_allow_html=True)
            audience = st.radio("Audience", ["teachers", "parents"], horizontal=True)
            notice_text = st.text_area("Write notice/advertisement")
            notice_media = st.file_uploader("Upload image/pdf", type=["png", "jpg", "jpeg", "pdf"], key="notice_media")
            if st.button("Submit Notice"):
                media_path = ""
                if notice_media is not None:
                    media_path = os.path.join("notices", f"{audience}_{notice_media.name}".replace(" ", "_"))
                    with open(media_path, "wb") as file_out:
                        file_out.write(notice_media.getbuffer())
                c.execute(
                    "INSERT INTO notices (audience, notice_text, media_path, created_at) VALUES (?, ?, ?, ?)",
                    (audience, notice_text.strip(), media_path, str(datetime.datetime.now())),
                )
                conn.commit()
                st.success(f"Notice {audience} ko send ho gaya.")





