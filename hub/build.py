"""Build hub.json for the «اقتصاد اليوم» app.

Usage: python hub/build.py <previous hub.json or ""> <out dir>

Every block (ticker, fx, local, calendar) is refreshed on its own schedule
and, if its sources fail, the previous value is kept with its own time, so
the app always gets the last good data.
"""
import datetime as dt
import json
import os
import shutil
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(__file__))
import sources  # noqa: E402
from calendar_ar import COUNTRY, IMPACT, translate  # noqa: E402

UA = sources.UA
NOW = dt.datetime.now(dt.timezone.utc)
NOW_S = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
TODAY = NOW.strftime("%Y-%m-%d")


def get_json(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def age_min(block):
    try:
        t = dt.datetime.strptime(block["t"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        return (NOW - t).total_seconds() / 60
    except Exception:
        return 1e9


# ------------------------------------------------------------------ ticker
# code, Arabic name, unit, group, gold-api symbol, yahoo symbol, yahoo factor
TICKER = [
    ("XAU", "الذهب", "أونصة", "metal", "XAU", "GC=F", 1),
    ("XAG", "الفضة", "أونصة", "metal", "XAG", "SI=F", 1),
    ("XPT", "البلاتين", "أونصة", "metal", "XPT", "PL=F", 1),
    ("XPD", "البلاديوم", "أونصة", "metal", "XPD", "PA=F", 1),
    ("HG", "النحاس", "رطل", "metal", "HG", "HG=F", 1),
    ("ALI", "الألمنيوم", "طن", "metal", None, "ALI=F", 1),
    ("TIO", "خام الحديد", "طن", "metal", None, "TIO=F", 1),
    ("HRC", "حديد الصلب (لفائف)", "طن قصير", "metal", None, "HRC=F", 1),
    ("BRENT", "نفط برنت", "برميل", "energy", None, "BZ=F", 1),
    ("WTI", "نفط تكساس", "برميل", "energy", None, "CL=F", 1),
    ("NG", "الغاز الطبيعي", "مليون وحدة حرارية", "energy", None, "NG=F", 1),
    ("RB", "البنزين", "جالون", "energy", None, "RB=F", 1),
    ("BTC", "بيتكوين", "", "crypto", "BTC", "BTC-USD", 1),
    ("ETH", "إيثريوم", "", "crypto", "ETH", "ETH-USD", 1),
    ("WHEAT", "القمح", "بوشل", "agri", None, "ZW=F", 0.01),
]
GECKO = {"BTC": "bitcoin", "ETH": "ethereum"}
MAX_TICK_JUMP = 0.25  # vs last good price, else keep the last one


def yahoo(sym):
    """(price, previous close). Thin futures (iron ore, steel) often carry a
    stale or wrong regularMarketPrice, so the daily closes are the reference:
    the live price is used only when it is within 5% of the last close."""
    r = get_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=5d&interval=1d")["chart"]["result"][0]
    m = r["meta"]
    bars = [(t, c) for t, c in zip(r.get("timestamp") or [], r["indicators"]["quote"][0].get("close") or []) if c]
    live = m.get("regularMarketPrice")
    if not bars:
        if not live:
            raise ValueError("no price")
        return float(live), None
    day = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).date()
    rmt = m.get("regularMarketTime")
    today_bar = rmt and day(bars[-1][0]) == day(rmt)
    last, prevc = bars[-1][1], (bars[-2][1] if len(bars) > 1 else None)
    if live and abs(live / last - 1) < 0.05:
        return float(live), (prevc if today_bar else last)
    return float(last), prevc


def build_ticker(prev):
    old = {x["code"]: x for x in (prev.get("ticker") or {}).get("items", [])}
    base = (prev.get("ticker") or {}).get("base") or {}
    if base.get("day") != TODAY:  # new UTC day: yesterday's last prices become the reference
        base = {"day": TODAY, "ref": {c: x["price"] for c, x in old.items() if x.get("price")}}
    gecko = {}
    try:
        gecko = get_json("https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum&vs_currencies=usd&include_24hr_change=true")
    except Exception as e:
        print("coingecko:", str(e)[:80])
    items = []
    for code, ar, unit, group, gsym, ysym, factor in TICKER:
        price = prevclose = None
        chg = None
        src = ""
        if gsym:
            try:
                price = float(get_json(f"https://api.gold-api.com/price/{gsym}")["price"])
                src = "gold-api"
            except Exception as e:
                print(code, "gold-api:", str(e)[:80])
        if price is None and code in GECKO and GECKO[code] in gecko:
            g = gecko[GECKO[code]]
            price, chg, src = float(g["usd"]), g.get("usd_24h_change"), "coingecko"
        if price is None:
            try:
                yp, yprev = yahoo(ysym)
                price, src = yp * factor, "yahoo"
                if yprev and chg is None:
                    prevclose = yprev * factor
            except Exception as e:
                print(code, "yahoo:", str(e)[:80])
        o = old.get(code)
        if price is not None and o and o.get("price") and abs(price / o["price"] - 1) > MAX_TICK_JUMP and age_min(o) < 36 * 60:
            print(code, "jump rejected", o["price"], "->", price)
            price = None
        if price is None:
            if o:
                items.append(o)  # keep the last good one with its own time
            continue
        if chg is None:
            ref = prevclose or base["ref"].get(code)
            if not ref and ysym:  # first run of the day without a reference
                try:
                    yp, yprev = yahoo(ysym)
                    if yprev and abs(yp * factor / price - 1) < 0.05:
                        ref = price * yprev / yp
                        base["ref"][code] = ref
                except Exception:
                    pass
            if ref:
                chg = (price / ref - 1) * 100
            elif o and o.get("chg") is not None:
                chg = o["chg"]
        spark = list((o or {}).get("spark") or [])
        if not spark or spark[-1][0] != TODAY:
            spark.append([TODAY, price])
        else:
            spark[-1] = [TODAY, price]
        items.append({"code": code, "ar": ar, "unit": unit, "group": group, "price": round(price, 4),
                      "chg": None if chg is None else round(chg, 2), "src": src, "t": NOW_S, "spark": spark[-30:]})
    return {"t": NOW_S, "base": base, "items": items}


# ------------------------------------------------------------------ world fx
def build_fx(prev):
    old = prev.get("fx")
    if old and age_min(old) < 6 * 60:
        return old
    try:
        d = get_json("https://open.er-api.com/v6/latest/USD")
        if d.get("result") == "success" and d["rates"].get("EUR"):
            return {"t": NOW_S, "base": "USD", "src": "ExchangeRate-API", "src_url": "https://www.exchangerate-api.com",
                    "as_of": d.get("time_last_update_utc"), "rates": d["rates"]}
    except Exception as e:
        print("er-api:", str(e)[:80])
    for url in ("https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.min.json",
                "https://latest.currency-api.pages.dev/v1/currencies/usd.min.json"):
        try:
            d = get_json(url)
            rates = {k.upper(): v for k, v in d["usd"].items() if len(k) == 3 and isinstance(v, (int, float))}
            if rates.get("EUR"):
                return {"t": NOW_S, "base": "USD", "src": "Currency API", "src_url": "https://github.com/fawazahmed0/exchange-api",
                        "as_of": d.get("date"), "rates": rates}
        except Exception as e:
            print("fawaz:", str(e)[:80])
    return old


# ------------------------------------------------------------------ local (parallel / official)
LOCAL_MAX_JUMP = {"YER": 0.08, "TRY": 0.05, "SYP": 0.08, "EGP": 0.06, "SDG": 0.12,
                  "IQD": 0.25, "LYD": 0.15, "TND": 0.06, "DZD": 0.06, "MAD": 0.06}
LOCAL_EVERY_MIN = 120


def usd_of(block):
    for r in block.get("rows", []):
        if r.get("code") == "USD":
            return r.get("sell") or r.get("mid") or r.get("buy")
    return None


def usd_series(d):
    """USD price per market: "USD", "USD@<city>" (Yemen), "USD@par" (Syria market)."""
    out = {}
    for r in d.get("rows", []):
        if r.get("code") == "USD":
            v = r.get("sell") or r.get("mid") or r.get("buy")
            out["USD@" + r["city"] if r.get("city") else "USD"] = v
    for r in (d.get("extra") or {}).get("parallel") or []:
        if r.get("code") == "USD":
            out["USD@par"] = r.get("sell") or r.get("buy")
    return {k: v for k, v in out.items() if v}


def build_local(prev):
    old = prev.get("local") or {}
    out = {}
    for code in LOCAL_MAX_JUMP:
        o = old.get(code)
        if o and age_min(o) < LOCAL_EVERY_MIN:
            out[code] = o
            continue
        try:
            d = sources.FETCHERS[code]()
            nu, ou = usd_of(d), (usd_of(o) if o else None)
            if nu and ou and abs(nu / ou - 1) > LOCAL_MAX_JUMP[code] and age_min(o) < 3 * 24 * 60:
                raise ValueError(f"jump {ou} -> {nu}")
            ohist = (o or {}).get("hist")
            ohist = ohist if isinstance(ohist, dict) else {}
            hist = {}
            for key, val in usd_series(d).items():
                h = list(ohist.get(key) or [])
                if h and h[-1][0] == TODAY:
                    h[-1] = [TODAY, val]
                else:
                    h.append([TODAY, val])
                hist[key] = h[-30:]
            d["hist"] = hist
            d["t"] = NOW_S
            out[code] = d
        except Exception as e:
            print(code, "local:", str(e)[:120])
            if o:
                out[code] = o
    return out


# ------------------------------------------------------------------ calendar
def build_calendar(prev):
    old = prev.get("cal")
    if old and age_min(old) < 55:
        return old
    events = []
    ok = False
    for wk in ("thisweek",):
        try:
            for e in get_json(f"https://nfs.faireconomy.media/ff_calendar_{wk}.json"):
                ok = True
                when = dt.datetime.fromisoformat(e["date"]).astimezone(dt.timezone.utc)
                events.append({"t": when.strftime("%Y-%m-%dT%H:%M:%SZ"), "cur": e.get("country", ""),
                               "country": COUNTRY.get(e.get("country", ""), e.get("country", "")),
                               "ar": translate(e.get("title", ""), e.get("country", "")), "en": e.get("title", ""),
                               "imp": IMPACT.get(e.get("impact"), 1), "f": e.get("forecast") or "", "p": e.get("previous") or ""})
        except Exception as e:
            print("calendar", wk, str(e)[:80])
    if not ok:
        return old
    seen, uniq = set(), []
    for e in sorted(events, key=lambda x: x["t"]):
        k = (e["t"], e["en"], e["cur"])
        if k not in seen:
            seen.add(k)
            uniq.append(e)
    return {"t": NOW_S, "src": "Forex Factory", "src_url": "https://www.forexfactory.com/calendar", "events": uniq}


# ------------------------------------------------------------------ main
def main():
    prev_path, out_dir = sys.argv[1], sys.argv[2]
    prev = {}
    if prev_path and os.path.exists(prev_path):
        try:
            prev = json.load(open(prev_path, encoding="utf-8"))
        except Exception as e:
            print("prev unreadable:", e)
    t0 = time.time()
    hub = {"v": 1, "updated": NOW_S}
    hub["ticker"] = build_ticker(prev)
    hub["fx"] = build_fx(prev)
    hub["local"] = build_local(prev)
    hub["cal"] = build_calendar(prev)
    cfg_path = os.path.join(os.path.dirname(__file__), "..", "static", "config.json")
    hub["config"] = json.load(open(cfg_path, encoding="utf-8")) if os.path.exists(cfg_path) else {}
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "hub.json"), "w", encoding="utf-8") as f:
        json.dump(hub, f, ensure_ascii=False, separators=(",", ":"))
    static = os.path.join(os.path.dirname(__file__), "..", "static")
    for name in os.listdir(static):
        shutil.copy(os.path.join(static, name), out_dir)
    print(f"ok in {time.time() - t0:.1f}s: ticker {len(hub['ticker']['items'])}, local {list(hub['local'])}, "
          f"fx {len((hub['fx'] or {}).get('rates', {}))}, cal {len((hub['cal'] or {}).get('events', []))}")


if __name__ == "__main__":
    main()
