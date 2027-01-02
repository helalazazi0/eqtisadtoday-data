"""Fetch exchange rates from official / published sources.

Each fetcher returns a dict:
  {"source": str, "source_url": str, "as_of": str, "rows": [ {label, code, buy, sell} ... ], "extra": {...}}
Numbers are floats. A fetcher raises on failure; run.py skips that currency.
"""
import html
import json
import re
import ssl
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"


def get(url, timeout=30, tries=2, context=None):
    import time
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ar,en;q=0.8"})
            with urllib.request.urlopen(req, timeout=timeout, context=context) as r:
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
    for code, buy, sell in re.findall(r"([A-Z]{3}) [A-Z]{3} [\u0600-\u06FF ]+? ([\d.,]+) ([\d.,]+) [+-]?[\d.]+%", seg):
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
        # The site shows "الدولار شراء 12,405 بيع 13,081 ▲0.3٪"; until December 2026 it showed one price.
        m = re.search(r"(?<![\u0600-\u06FF])" + re.escape(key) + r"\s+شراء\s+([\d.,]+)\s+بيع\s+([\d.,]+)", t)
        if m:
            rows.append({"label": lab, "code": code, "buy": num(m.group(1)), "sell": num(m.group(2))})
            continue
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


# ---------------- Iraq: CBI official price + Baghdad market (Shafaq News) ----------------
# The CBI price is a fixed decision, not a daily bulletin, and the auction page on cbi.iq
# stopped updating in 2025. Change the two values below when the CBI announces a new price.
IQD_OFFICIAL = 1520.0            # selling price to the public
IQD_OFFICIAL_SINCE = "2026-10-07"


def iraq():
    out = {"source": "البنك المركزي العراقي (سعر البيع للجمهور)", "source_url": "https://cbi.iq/", "as_of": IQD_OFFICIAL_SINCE,
           "rows": [{"label": "الدولار الأمريكي", "code": "USD", "mid": IQD_OFFICIAL}]}
    try:
        rows, day = iraq_market()
        out["extra"] = {"parallel": rows, "parallel_source": "أسواق بغداد، وكالة شفق نيوز", "parallel_url": "https://shafaq.com/ar", "parallel_as_of": day}
    except Exception as e:
        print("iraq market failed:", str(e)[:150])
    return out


def iraq_market():
    """Exchange shops in Baghdad, from the newest Shafaq News report (prices are per 100 dollars)."""
    import datetime as dt
    page = get("https://shafaq.com/ar/" + urllib.parse.quote("اقتصـاد"))
    links = [x for x in dict.fromkeys(urllib.parse.unquote(h) for h in re.findall(r'href="(/ar/[^"]+)"', page))
             if "الدولار" in x and "بغداد" in x]
    for link in links[:5]:
        raw = get("https://shafaq.com" + urllib.parse.quote(link))
        m = re.search(r"(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}", raw)
        t = text_of(raw).split("أخبار ذات صلة", 1)[0]
        if not m or "الكفاح" not in t:
            continue
        if (dt.datetime.now(dt.timezone.utc).date() - dt.date.fromisoformat(m.group(1))).days > 7:
            continue
        seg = t[t.rindex("الكفاح"):]
        seg = re.split(r"(?:وفي|في|أما في) أربيل", seg, maxsplit=1)[0]
        sell = re.search(r"البيع\D{0,90}?(\d{3}[,.]?\d{3})", seg)
        buy = re.search(r"الشراء\D{0,60}?(\d{3}[,.]?\d{3})", seg)
        if not sell or not buy:
            continue
        b, s = (float(re.sub(r"\D", "", x.group(1))) / 100 for x in (buy, sell))
        if 1200 < b <= s < 3000 and s / b < 1.03:
            return [{"label": "الدولار الأمريكي", "code": "USD", "buy": b, "sell": s}], m.group(1)
    raise ValueError("no recent Baghdad report")


# ---------------- Libya: Central Bank of Libya ----------------
def libya():
    url = "https://cbl.gov.ly/currency-exchange-rates/"
    t = text_of(get(url, timeout=60))
    want = {"الدولار الأمريكي": "USD", "اليورو": "EUR", "الجنيه الاسترليني": "GBP", "الريال السعودي": "SAR", "الدرهم الاماراتي": "AED", "الدينار التونسي": "TND"}
    names = {"USD": "الدولار الأمريكي", "EUR": "اليورو", "GBP": "الجنيه الإسترليني", "SAR": "الريال السعودي", "AED": "الدرهم الإماراتي", "TND": "الدينار التونسي"}
    rows, day = [], None
    for d, cur, unit, sell, buy in re.findall(
            r"التاريخ: (\S+) العملة: (.+?) الوحدة: (.+?) المتوسط: [\d.,]+ د\.ل بيع: ([\d.,]+) د\.ل شراء: ([\d.,]+)", t):
        code = want.get(cur)
        if code and "واحد" in unit and not any(r["code"] == code for r in rows):
            day = day or d
            rows.append({"label": names[code], "code": code, "buy": num(buy), "sell": num(sell)})
    return _checked({"source": "مصرف ليبيا المركزي", "source_url": url, "as_of": day, "rows": rows}, 3, 20)


# ---------------- Tunisia, Algeria, Morocco: central bank reference rates ----------------
_NAMES = {"USD": "الدولار الأمريكي", "EUR": "اليورو", "GBP": "الجنيه الإسترليني", "SAR": "الريال السعودي",
          "AED": "الدرهم الإماراتي", "KWD": "الدينار الكويتي", "QAR": "الريال القطري"}


def _comma(s):
    return float(s.replace(" ", "").replace(",", "."))


def _checked(d, lo, hi):
    """Reject a page whose layout changed: the dollar must be present and in a sane range."""
    usd = next((r.get("sell") or r.get("mid") for r in d["rows"] if r["code"] == "USD"), None)
    if not usd or not lo < usd < hi:
        raise ValueError(f"bad USD {usd} from {d['source_url']}")
    return d


def tunisia():
    url = "https://www.bct.gov.tn/bct/siteprod/cours.jsp"
    seg = text_of(get(url, timeout=60)).split("Monnaie Sigle", 1)
    day = re.findall(r"(\d{2})/(\d{2})/(\d{4})", seg[0])
    body = seg[1].split("Monnaie Sigle", 1)[0]
    rows = []
    for code, lab in _NAMES.items():
        m = re.search(rf"\b{code} (\d+) (\d+,\d+)", body)
        if m:
            rows.append({"label": lab, "code": code, "mid": round(_comma(m.group(2)) / int(m.group(1)), 5)})
    return _checked({"source": "البنك المركزي التونسي", "source_url": url, "as_of": "-".join(reversed(day[-1])) if day else None, "rows": rows}, 1.5, 8)


def algeria():
    url = "https://www.bank-of-algeria.dz/taux-de-change-journalier/"
    # The bank's server leaves out its intermediate certificate (DigiCert, valid until 2031-03-29),
    # so it is added here. The chain is still verified up to the trusted root.
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(Path(__file__).with_name("digicert_g2_ca1.pem"))
    t = text_of(get(url, timeout=60, context=ctx))
    m = re.search(r"(\d{2})-(\d{2})-(\d{4}) ((?:[A-Z]{3} [\d.]+ ){5,})", t)
    rates = dict(re.findall(r"([A-Z]{3}) ([\d.]+)", m.group(4)))
    if float(rates["JPY"]) < 10:
        raise ValueError("units changed")
    rows = [{"label": lab, "code": c, "mid": float(rates[c])} for c, lab in _NAMES.items() if c in rates]
    return _checked({"source": "بنك الجزائر", "source_url": url, "as_of": f"{m.group(3)}-{m.group(2)}-{m.group(1)}", "rows": rows}, 80, 300)


def morocco():
    url = "https://www.bkam.ma/Marches/Principaux-indicateurs/Marche-des-changes/Cours-de-change/Cours-de-reference"
    seg = text_of(get(url, timeout=60)).split("Moyen Moyen", 1)
    day = re.findall(r"(\d{2})/(\d{2})/(\d{4})", seg[0][-60:])
    keys = {"USD": "DOLLAR U.S.A.", "EUR": "EURO", "GBP": "LIVRE STERLING", "SAR": "RIYAL SAOUDIEN", "AED": "DIRHAM E.A.U.",
            "KWD": "DINAR KOWEITIEN", "QAR": "RIYAL QATARI"}
    rows = []
    for code, key in keys.items():
        m = re.search(r"\b(\d+) " + re.escape(key) + r" (\d+,\d+)", seg[1])
        if m:
            rows.append({"label": _NAMES[code], "code": code, "mid": round(_comma(m.group(2)) / int(m.group(1)), 5)})
    return _checked({"source": "بنك المغرب", "source_url": url, "as_of": "-".join(reversed(day[0])) if day else None, "rows": rows}, 5, 20)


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


FETCHERS = {"YER": yemen, "TRY": turkey, "SYP": syria, "EGP": egypt, "SDG": sudan, "IQD": iraq, "LYD": libya,
            "TND": tunisia, "DZD": algeria, "MAD": morocco, "GOLD": gold, "OIL": oil}
