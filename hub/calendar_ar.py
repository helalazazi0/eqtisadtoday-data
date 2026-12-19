"""Arabic names for Forex Factory calendar events.

translate(title, currency) -> Arabic title. Known titles come from BASE;
qualifiers (Flash, Final, Core, m/m ...) are peeled off first and added back
in Arabic order. Anything unknown keeps its English base, so nothing is lost.
"""
import re

COUNTRY = {
    "USD": "الولايات المتحدة", "EUR": "منطقة اليورو", "GBP": "بريطانيا", "JPY": "اليابان",
    "CNY": "الصين", "CAD": "كندا", "AUD": "أستراليا", "NZD": "نيوزيلندا", "CHF": "سويسرا",
    "All": "عالمي",
}
# Country prefixes inside the title (German Flash PMI ...)
PREFIX = {
    "German": "ألمانيا", "French": "فرنسا", "Italian": "إيطاليا", "Spanish": "إسبانيا",
    "Belgian": "بلجيكا", "Irish": "أيرلندا", "Swiss": "سويسرا", "Chinese": "الصين",
    "Tokyo": "طوكيو",
}
PERIOD = [
    ("ytd/y", "منذ بداية العام سنوياً"), ("3m/y", "3 أشهر سنوياً"), ("m/m", "شهري"),
    ("q/q", "ربع سنوي"), ("y/y", "سنوي"), ("w/w", "أسبوعي"),
]
QUAL = [
    ("Flash", "قراءة أولية"), ("Prelim", "قراءة أولية"), ("Preliminary", "قراءة أولية"),
    ("Final", "قراءة نهائية"), ("Revised", "معدّل"), ("Advance", "قراءة مسبقة"),
]

BASE = {
    # Prices
    "CPI": "مؤشر أسعار المستهلك", "Core CPI": "مؤشر أسعار المستهلك الأساسي",
    "National Core CPI": "مؤشر أسعار المستهلك الأساسي الوطني", "Median CPI": "مؤشر أسعار المستهلك الوسيط", "Trimmed CPI": "مؤشر أسعار المستهلك المشذّب",
    "Common CPI": "مؤشر أسعار المستهلك المشترك", "Trimmed Mean CPI": "مؤشر أسعار المستهلك المشذّب",
    "PPI": "مؤشر أسعار المنتجين", "Core PPI": "مؤشر أسعار المنتجين الأساسي",
    "PPI Input": "أسعار مدخلات المنتجين", "PPI Output": "أسعار مخرجات المنتجين",
    "PCE Price Index": "مؤشر أسعار نفقات الاستهلاك الشخصي", "Core PCE Price Index": "مؤشر نفقات الاستهلاك الشخصي الأساسي",
    "HICP": "مؤشر أسعار المستهلك المنسّق", "Import Prices": "أسعار الواردات", "Export Prices": "أسعار الصادرات",
    "RPI": "مؤشر أسعار التجزئة", "IPPI": "مؤشر أسعار المنتجات الصناعية", "RMPI": "مؤشر أسعار المواد الخام",
    "GDP Price Index": "مؤشر أسعار الناتج المحلي", "Employment Cost Index": "مؤشر تكلفة التوظيف",
    "WPI": "مؤشر أسعار الجملة",
    "Inflation Expectations": "توقعات التضخم", "MI Inflation Expectations": "توقعات التضخم (معهد ملبورن)",
    "UoM Inflation Expectations": "توقعات التضخم (جامعة ميشيغان)",
    # Growth & activity
    "GDP": "الناتج المحلي الإجمالي", 
    "Retail Sales": "مبيعات التجزئة", "Core Retail Sales": "مبيعات التجزئة الأساسية",
    "Industrial Production": "الإنتاج الصناعي", 
    "Manufacturing Production": "الإنتاج التصنيعي", "Capacity Utilization Rate": "معدل استغلال الطاقة الإنتاجية",
    "Durable Goods Orders": "طلبيات السلع المعمّرة", "Core Durable Goods Orders": "طلبيات السلع المعمّرة الأساسية",
    "Factory Orders": "طلبيات المصانع", "Core Machinery Orders": "طلبيات الآلات الأساسية",
    "Business Inventories": "مخزونات الشركات", "Wholesale Inventories": "مخزونات الجملة", "Wholesale Sales": "مبيعات الجملة",
    "Manufacturing Sales": "مبيعات التصنيع", "Tertiary Industry Activity": "نشاط قطاع الخدمات",
    "Fixed Asset Investment": "الاستثمار في الأصول الثابتة", "Trade Balance": "الميزان التجاري",
    "Current Account": "الحساب الجاري", "Goods Trade Balance": "الميزان التجاري للسلع",
    "Personal Spending": "الإنفاق الشخصي", "Personal Income": "الدخل الشخصي", "Household Spending": "إنفاق الأسر",
    "New Loans": "القروض الجديدة", "M2 Money Supply": "المعروض النقدي M2", "M3 Money Supply": "المعروض النقدي M3",
    "Private Loans": "القروض الخاصة", "Federal Budget Balance": "رصيد الموازنة الفيدرالية",
    "CB Leading Index": "المؤشر الاقتصادي القيادي", "MI Leading Index": "المؤشر القيادي (معهد ملبورن)",
    "Leading Index": "المؤشر الاقتصادي القيادي",
    # PMIs & surveys
    "Manufacturing PMI": "مؤشر مديري المشتريات الصناعي", "Services PMI": "مؤشر مديري المشتريات الخدمي",
    "Composite PMI": "مؤشر مديري المشتريات المركّب", "Construction PMI": "مؤشر مديري المشتريات للبناء",
    "ISM Manufacturing PMI": "مؤشر ISM الصناعي", "ISM Services PMI": "مؤشر ISM الخدمي",
    "Caixin Manufacturing PMI": "مؤشر كايشين الصناعي", "Caixin Services PMI": "مؤشر كايشين الخدمي",
    "Ivey PMI": "مؤشر آيفي لمديري المشتريات", "Chicago PMI": "مؤشر شيكاغو لمديري المشتريات",
    "Empire State Manufacturing Index": "مؤشر إمباير ستيت الصناعي", "Philly Fed Manufacturing Index": "مؤشر فيلادلفيا الصناعي",
    "Richmond Manufacturing Index": "مؤشر ريتشموند الصناعي",
    "ZEW Economic Sentiment": "مؤشر ZEW للثقة الاقتصادية", 
     "ifo Business Climate": "مؤشر Ifo لمناخ الأعمال",
    "GfK Consumer Climate": "مؤشر GfK لثقة المستهلك", "GfK Consumer Confidence": "مؤشر GfK لثقة المستهلك",
    "NBB Business Climate": "مؤشر مناخ الأعمال", "SECO Consumer Climate": "مؤشر مناخ المستهلك",
    "CB Consumer Confidence": "ثقة المستهلك (كونفرنس بورد)", "Consumer Confidence": "ثقة المستهلك",
    "UoM Consumer Sentiment": "ثقة المستهلك (جامعة ميشيغان)", "Westpac Consumer Sentiment": "ثقة المستهلك (ويستباك)", "ANZ Business Confidence": "ثقة الأعمال (ANZ)",
    "NAB Business Confidence": "ثقة الأعمال (NAB)", "BusinessNZ Services Index": "مؤشر الخدمات في نيوزيلندا",
    "BusinessNZ Manufacturing Index": "مؤشر التصنيع في نيوزيلندا",
    "CBI Industrial Order Expectations": "توقعات الطلبيات الصناعية (CBI)", "CBI Realized Sales": "المبيعات المحققة (CBI)",
    "Tankan Manufacturing Index": "مؤشر تانكان الصناعي", "Tankan Non-Manufacturing Index": "مؤشر تانكان غير الصناعي",
    "Economy Watchers Sentiment": "مؤشر مراقبي الاقتصاد", "NAHB Housing Market Index": "مؤشر سوق الإسكان NAHB",
    "SECO Economic Forecasts": "التوقعات الاقتصادية السويسرية", "GDT Price Index": "مؤشر أسعار منتجات الألبان العالمية",
    # Jobs
    "Non-Farm Employment Change": "الوظائف غير الزراعية", "Unemployment Rate": "معدل البطالة",
    "Unemployment Claims": "طلبات إعانة البطالة", "ADP Non-Farm Employment Change": "وظائف القطاع الخاص ADP",
    "ADP Weekly Employment Change": "تغير الوظائف الأسبوعي ADP", "Average Hourly Earnings": "متوسط الأجر بالساعة",
    "Average Earnings Index": "مؤشر متوسط الأجور", "Claimant Count Change": "طلبات إعانة البطالة",
    "Employment Change": "التغير في عدد الوظائف", "JOLTS Job Openings": "الوظائف الشاغرة JOLTS",
    "HMRC Payrolls Change": "التغير في كشوف الرواتب", "Challenger Job Cuts": "تسريحات الوظائف (تشالنجر)",
    "Unemployment Change": "التغير في عدد العاطلين",
    "Wage Price Index": "مؤشر أسعار الأجور", "Labor Productivity": "إنتاجية العمل",
    # Housing
    "Building Permits": "تصاريح البناء", "Housing Starts": "بدايات المساكن الجديدة", "New Home Sales": "مبيعات المنازل الجديدة",
    "Existing Home Sales": "مبيعات المنازل القائمة", "Pending Home Sales": "مبيعات المنازل المعلّقة",
    "HPI": "مؤشر أسعار المنازل", "House Price Index": "مؤشر أسعار المنازل", "Rightmove HPI": "مؤشر أسعار المنازل (رايت موف)",
    "New Home Prices": "أسعار المنازل الجديدة", "S&P/CS Composite-20 HPI": "مؤشر أسعار المنازل كيس-شيلر",
    "Halifax HPI": "مؤشر أسعار المنازل (هاليفاكس)", "Nationwide HPI": "مؤشر أسعار المنازل (نيشن وايد)",
    # Energy
    "Crude Oil Inventories": "مخزونات النفط الخام", "Natural Gas Storage": "مخزونات الغاز الطبيعي",
    "API Weekly Statistical Bulletin": "مخزونات النفط الأسبوعية (API)",
    # Central banks
    "Federal Funds Rate": "قرار الفائدة الأمريكية", "FOMC Statement": "بيان لجنة السوق المفتوحة (الفيدرالي)",
    "FOMC Press Conference": "المؤتمر الصحفي للفيدرالي", "FOMC Meeting Minutes": "محضر اجتماع الفيدرالي",
    "FOMC Economic Projections": "التوقعات الاقتصادية للفيدرالي",
    "Main Refinancing Rate": "قرار الفائدة الأوروبية", "ECB Press Conference": "المؤتمر الصحفي للمركزي الأوروبي",
    "Monetary Policy Statement": "بيان السياسة النقدية", "Monetary Policy Summary": "ملخص السياسة النقدية",
    "Official Bank Rate": "قرار الفائدة البريطانية", "MPC Official Bank Rate Votes": "تصويت لجنة السياسة النقدية على الفائدة",
    "BOJ Policy Rate": "قرار الفائدة اليابانية", "BOJ Press Conference": "المؤتمر الصحفي لبنك اليابان",
    "Overnight Rate": "قرار الفائدة الكندية", "BOC Press Conference": "المؤتمر الصحفي لبنك كندا",
    "Cash Rate": "قرار الفائدة الأسترالية", "RBA Rate Statement": "بيان الاحتياطي الأسترالي",
    "Official Cash Rate": "قرار الفائدة النيوزيلندية", "RBNZ Rate Statement": "بيان الاحتياطي النيوزيلندي",
    "SNB Policy Rate": "قرار الفائدة السويسرية", "SNB Monetary Policy Assessment": "تقييم السياسة النقدية السويسرية",
    "SNB Quarterly Bulletin": "النشرة الفصلية للمركزي السويسري", "BOE Inflation Letter": "رسالة التضخم من بنك إنجلترا",
    "1-y Loan Prime Rate": "سعر الفائدة الأساسي على القروض لعام", "5-y Loan Prime Rate": "سعر الفائدة الأساسي على القروض لـ5 أعوام",
    "Bank Holiday": "عطلة رسمية", "NBS Press Conference": "مؤتمر المكتب الوطني للإحصاء الصيني",
    "TIC Long-Term Purchases": "صافي مشتريات الأوراق المالية طويلة الأجل", "Foreign Securities Purchases": "مشتريات الأوراق المالية الأجنبية",
    "FPI": "مؤشر أسعار الغذاء", "EU Economic Summit": "قمة الاتحاد الأوروبي الاقتصادية", "G20 Meetings": "اجتماعات مجموعة العشرين",
    "G7 Meetings": "اجتماعات مجموعة السبع", "OPEC Meetings": "اجتماعات أوبك", "OPEC-JMMC Meetings": "اجتماع لجنة المراقبة في أوبك+",
    "Jackson Hole Symposium": "ندوة جاكسون هول", "ECB Monetary Policy Meeting Accounts": "محضر اجتماع المركزي الأوروبي",
    "Treasury Currency Report": "تقرير الخزانة الأمريكية للعملات", "Beige Book": "الكتاب البيج للفيدرالي",
    "Sentix Investor Confidence": "مؤشر سنتكس لثقة المستثمرين",
}

SPEAKERS = [
    (r"^FOMC Member (\S+)", "عضو الفيدرالي {}"), (r"^Fed Chair (\S+)", "رئيس الفيدرالي {}"),
    (r"^ECB President (\S+)", "رئيسة المركزي الأوروبي {}"), (r"^ECB (?:Member|Vice President) (\S+)", "عضو المركزي الأوروبي {}"),
    (r"^BOE Gov (\S+)", "محافظ بنك إنجلترا {}"), (r"^MPC Member (\S+)", "عضو لجنة السياسة النقدية البريطانية {}"),
    (r"^BOJ Gov (\S+)", "محافظ بنك اليابان {}"), (r"^BOC Gov (\S+)", "محافظ بنك كندا {}"),
    (r"^RBA Gov (\S+)", "محافظة الاحتياطي الأسترالي {}"), (r"^RBA Assist Gov (\S+)", "مساعد محافظ الاحتياطي الأسترالي {}"),
    (r"^RBNZ Gov (\S+)", "محافظ الاحتياطي النيوزيلندي {}"), (r"^SNB Chairman (\S+)", "رئيس المركزي السويسري {}"),
    (r"^Treasury Sec (\S+)", "وزير الخزانة الأمريكي {}"), (r"^President (\S+)", "الرئيس {}"),
]


def translate(title, currency=""):
    t = (title or "").strip()
    if not t:
        return t
    if t.endswith(" Speaks"):
        who = t[:-7]
        for pat, ar in SPEAKERS:
            m = re.match(pat, who)
            if m:
                return "كلمة " + ar.format(m.group(1))
        return "كلمة " + who
    if t in BASE:
        return BASE[t]
    period = qual = ""
    for en, ar in PERIOD:
        if t.endswith(" " + en):
            t, period = t[: -len(en) - 1], ar
            break
    country = ""
    first = t.split(" ", 1)
    if len(first) == 2 and first[0] in PREFIX and t not in BASE:
        country, t = PREFIX[first[0]], first[1]
    for en, ar in QUAL:
        if t.startswith(en + " ") and t not in BASE:
            t, qual = t[len(en) + 1:], ar
            break
    base = BASE.get(t)
    if base is None:
        return title  # unknown: keep the original English
    out = base
    if period:
        out += " " + period
    if country:
        out += " - " + country
    if qual:
        out += " (" + qual + ")"
    return out


IMPACT = {"High": 3, "Medium": 2, "Low": 1, "Holiday": 0, "Non-Economic": 0}
