"""Fetch exchange rates from official / published sources.

Each fetcher returns a dict:
  {"source": str, "source_url": str, "as_of": str, "rows": [ {label, code, buy, sell} ... ], "extra": {...}}
Numbers are floats. A fetcher raises on failure; run.py skips that currency.
"""
import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"


def get(url, timeout=30, tries=2):
    import time
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ar,en;q=0.8"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            if i == tries - 1 or getattr(e, "code", 0) in (403, 404):
                raise
            print(f"retry {i + 1} {url[:60]}: {str(e)[:80]}")
            time.sleep(5 * (i + 1))


def num(s):
    s = str(s).strip().replace("٬", "").replace(",", "")
    s = s.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩٫", "0123456789."))
    return float(re.findall(r"-?\d+(?:\.\d+)?", s)[0])


def text_of(b):
    b = re.sub(r"<script.*?</script>|<style.*?</style>", " ", b, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", b)))


# ---------------- Yemen: Kuraimi bank official API ----------------
def yemen():
    url = "https://kuraimibank.com/api/ar/home"
    d = json.loads(get(url))["data"]["exchange_rates"]
    names = {"دولار امريكي": ("الدولار الأمريكي", "USD"), "ريال سعودي": ("الريال السعودي", "SAR"), "درهم اماراتي": ("الدرهم الإماراتي", "AED")}
    rows = []
    for city in d:
        if city["name"] not in ("صنعاء", "عدن"):
            continue
        for r in city["exchange_rate"]:
            if r["name"] in names:
                lab, code = names[r["name"]]
                rows.append({"city": city["name"], "label": lab, "code": code, "buy": num(r["buy"]), "sell": num(r["sale"])})
    if not any(r["code"] == "USD" for r in rows):
        raise ValueError("no USD in kuraimi")
    return {"source": "بنك الكريمي للتمويل الأصغر الإسلامي", "source_url": "https://kuraimibank.com/", "rows": rows}


# ---------------- Turkey: TCMB official XML ----------------
def turkey():
    url = "https://www.tcmb.gov.tr/kurlar/today.xml"
    root = ET.fromstring(get(url).encode("utf-8"))
    want = {"USD": "الدولار الأمريكي", "EUR": "اليورو", "GBP": "الجنيه الإسترليني", "SAR": "الريال السعودي", "AED": "الدرهم الإماراتي", "KWD": "الدينار الكويتي", "QAR": "الريال القطري"}
    rows = []
    for c in root.findall("Currency"):
        code = c.get("CurrencyCode")
        if code in want:
            unit = num(c.findtext("Unit") or 1)
            b, s = c.findtext("ForexBuying"), c.findtext("ForexSelling")
            if not b or not s:
                continue
            rows.append({"label": want[code], "code": code, "buy": num(b) / unit, "sell": num(s) / unit})
    rows.sort(key=lambda r: list(want).index(r["code"]))
    return {"source": "البنك المركزي التركي (TCMB)", "source_url": "https://www.tcmb.gov.tr/", "as_of": root.get("Date"), "rows": rows}


# ---------------- Syria: Central Bank of Syria bulletin (new lira) ----------------
def syria():
    url = "https://cb.gov.sy/"
    b = get(url, timeout=60)
    want = {"USD": "الدولار الأمريكي", "EUR": "اليورو", "SAR": "الريال السعودي", "AED": "الدرهم الإماراتي", "TRY": "الليرة التركية", "GBP": "الجنيه الإسترليني", "KWD": "الدينار الكويتي"}
    rows, seen = [], set()
    for code, val in re.findall(r'r-code-box">([A-Z]{3})</span>.*?r-val">([\d.,]+)<', b, flags=re.S):
        if code in want and code not in seen:
            seen.add(code)
            rows.append({"label": want[code], "code": code, "mid": num(val)})
    m = re.search(r"النشرة الرسمية[^<]*?(\d{4}-\d{2}-\d{2})", b)
    if not rows:
        raise ValueError("no rows syria")
    rows.sort(key=lambda r: list(want).index(r["code"]))
    out = {"source": "مصرف سورية المركزي (النشرة الرسمية بالليرة الجديدة)", "source_url": "https://cb.gov.sy/", "as_of": m.group(1) if m else None, "rows": rows}
    try:
        out["extra"] = {"parallel": syria_parallel(), "parallel_source": "موقع الليرة اليوم (sp-today.com)", "parallel_url": "https://sp-today.com/"}
    except Exception as e:
        print("syria parallel failed:", str(e)[:150])
    return out


def syria_parallel():
    """Damascus market buy/sell (new lira) from sp-today.com home page table."""
    t = text_of(get("https://sp-today.com/"))
    seg = t.split("العملة شراء مبيع التغير", 1)[1][:900]
    names = {"USD": "الدولار الأمريكي", "EUR": "اليورو", "TRY": "الليرة التركية", "SAR": "الريال السعودي", "AED": "الدرهم الإماراتي", "EGP": "الجنيه المصري"}
    rows = []
    for code, buy, sell in re.findall(r"([A-Z]{3}) [A-Z]{3} [\u0600-\u06FF ]+? ([\d.,]+) ([\d.,]+) -?[\d.]+%", seg):
        if code in names:
            rows.append({"label": names[code], "code": code, "buy": num(buy), "sell": num(sell)})
    if not any(r["code"] == "USD" for r in rows):
        raise ValueError("no USD parallel")
    return rows


# ---------------- Egypt: Central Bank of Egypt ----------------
def egypt():
    url = "https://www.cbe.org.eg/ar/economic-research/statistics/exchange-rates"
    b = get(url, timeout=60)
    def norm(x):
        return x.replace("ى", "ي").replace("أ", "ا").replace("إ", "ا").replace("ة", "ه")
    t = norm(text_of(b))
    seg = t.split("العمله شراء بيع", 1)[-1][:1500]
    want = [("دولار امريكي", "الدولار الأمريكي", "USD"), ("يورو", "اليورو", "EUR"), ("جنيه استرليني", "الجنيه الإسترليني", "GBP"),
            ("ريال سعودي", "الريال السعودي", "SAR"), ("درهم اماراتي", "الدرهم الإماراتي", "AED"), ("دينار كويتي", "الدينار الكويتي", "KWD")]
    rows = []
    for key, lab, code in want:
        m = re.search(re.escape(key) + r"\s+([\d.,]+)\s+([\d.,]+)", seg)
        if m:
            rows.append({"label": lab, "code": code, "buy": num(m.group(1)), "sell": num(m.group(2))})
    d = re.search(r"متوسط اسعار السوق بالجنيه المصري (\d{1,2} \S+ \d{4})", t)
    if not any(r["code"] == "USD" for r in rows):
        raise ValueError("no USD egypt")
    return {"source": "البنك المركزي المصري", "source_url": "https://www.cbe.org.eg/ar/economic-research/statistics/exchange-rates",
            "as_of": d.group(1) if d else None, "rows": rows}


# ---------------- Sudan: Rate Sudan (parallel market + bank rates) ----------------
def sudan():
    t = text_of(get("https://www.ratesudan.com/"))
    want = [("الدولار", "الدولار الأمريكي", "USD"), ("الريال السعودي", "الريال السعودي", "SAR"), ("الدرهم", "الدرهم الإماراتي", "AED"),
            ("اليورو", "اليورو", "EUR"), ("الإسترليني", "الجنيه الإسترليني", "GBP"), ("الجنيه المصري", "الجنيه المصري", "EGP")]
    rows = []
    for key, lab, code in want:
        m = re.search(r"(?<![\u0600-\u06FF])" + re.escape(key) + r"\s+([\d.,]+)\s+[▲▼]", t)
        if m:
            rows.append({"label": lab, "code": code, "mid": num(m.group(1))})
    if not any(r["code"] == "USD" for r in rows):
        raise ValueError("no USD sudan")
    banks = []
    try:
        tb = text_of(get("https://www.ratesudan.com/banks"))
        seg = tb.split("# البنك شراء بيع", 1)[1].split("الخط الذهبي", 1)[0]
        for name, buy, sell in re.findall(r"\d+\s+(بنك [\u0600-\u06FF ]+?|مصرف [\u0600-\u06FF ]+?)\s+([\d,\.]+)\s+([\d,\.]+)", seg):
            banks.append({"bank": name.strip(), "buy": num(buy), "sell": num(sell)})
    except Exception:
        pass
    return {"source": "Rate Sudan (السوق الموازي وأسعار البنوك المنشورة)", "source_url": "https://www.ratesudan.com/", "rows": rows, "extra": {"banks": banks}}


# ---------------- Gold & silver: global spot (gold-api.com, free) ----------------
def gold():
    rows = []
    for sym, lab, code in (("XAU", "أونصة الذهب", "XAU"), ("XAG", "أونصة الفضة", "XAG")):
        d = json.loads(get(f"https://api.gold-api.com/price/{sym}"))
        rows.append({"label": lab, "code": code, "price": float(d["price"]), "updated": d.get("updatedAt")})
    if not rows[0]["price"] > 0:
        raise ValueError("bad gold price")
    return {"source": "السعر العالمي الفوري (Gold API)", "source_url": "https://gold-api.com/", "rows": rows}


# ---------------- Oil & gas: NYMEX/ICE futures via Yahoo Finance (unofficial) ----------------
def oil():
    rows = []
    for sym, lab, code, unit in (("BZ=F", "خام برنت", "BRENT", "للبرميل"), ("CL=F", "خام غرب تكساس الوسيط", "WTI", "للبرميل"),
                                 ("NG=F", "الغاز الطبيعي (هنري هب)", "NG", "لكل مليون وحدة حرارية")):
        m = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=1d&interval=1d"))["chart"]["result"][0]["meta"]
        if m.get("currency") != "USD" or not m.get("regularMarketPrice"):
            raise ValueError(f"bad yahoo data {sym}")
        rows.append({"label": lab, "code": code, "price": float(m["regularMarketPrice"]), "unit": unit, "time": m.get("regularMarketTime")})
    return {"source": "عقود النفط والغاز الآجلة (بيانات Yahoo Finance)", "source_url": "https://finance.yahoo.com/commodities/", "rows": rows}


FETCHERS = {"YER": yemen, "TRY": turkey, "SYP": syria, "EGP": egypt, "SDG": sudan, "GOLD": gold, "OIL": oil}
