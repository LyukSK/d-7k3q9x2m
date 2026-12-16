"""Doplní posledné dni do data.json pre PEQNE dashboard (SK aj CZ).

Použitie: python merge.py vstup.json

vstup.json:
{
  "from": "2026-11-28", "to": "2026-12-11",          # doplňované dni (vrátane)
  "shopify": [["2026-12-01", orders, total_sales, net_sales, new_customers, returning_customers], ...],
  "newcust": [["2026-12-01", net_sales_new, total_sales_new], ...],
  "meta":    {"2026-12-01": 228.93, ...},             # v EUR, len krajina SK
  "tiktok":  {"2026-12-01": 66.11, ...},              # v EUR, len krajina SK
  "google":  {"2026-12-01": 55.20, ...},              # v EUR, len kampane "SK |"
  "cz": {                                             # to isté pre Česko
     "shopify": [...], "newcust": [...],              # sumy v CZK (ako v Shopify)
     "meta": {...}, "tiktok": {...}, "google": {...}  # v EUR, skript prepočíta kurzom ECB
  }
}
Dni bez záznamu v danom zdroji sa berú ako 0. Nový deň, ktorému chýba záznam v meta, tiktok
alebo google, sa nepridá (pre danú krajinu). Preto pri nulovej útrate uveď 0.
Stĺpce dňa: [date, orders, gross(total_sales), net, new, ret, meta, tiktok, google, new_net, new_gross]
"""
import csv, io, json, sys, datetime as dt, pathlib, urllib.request

here = pathlib.Path(__file__).resolve().parent
inp = json.load(open(sys.argv[1], encoding="utf8"))
data = json.load(open(here / "data.json", encoding="utf8"))
d0 = dt.date.fromisoformat(inp["from"])
d1 = dt.date.fromisoformat(inp["to"])


def kurzy():
    url = ("https://data-api.ecb.europa.eu/service/data/EXR/D.CZK.EUR.SP00.A?format=csvdata&startPeriod="
           + (d0 - dt.timedelta(days=10)).isoformat())
    txt = urllib.request.urlopen(url, timeout=30).read().decode("utf8")
    return {r["TIME_PERIOD"]: float(r["OBS_VALUE"]) for r in csv.DictReader(io.StringIO(txt))}


def zluc(block, src, label, rates=None):
    shop = {r[0]: r for r in src.get("shopify", [])}
    newc = {r[0]: r for r in src.get("newcust", [])}
    meta, tt, gg = src.get("meta", {}), src.get("tiktok", {}), src.get("google", {})
    days = {r[0]: r for r in block["days"]}
    rate = None
    d = d0 - dt.timedelta(days=10)
    while d <= d1:
        s = d.isoformat()
        if rates is not None:
            rate = rates.get(s, rate)
        if d < d0:
            d += dt.timedelta(days=1)
            continue
        chyba = [n for n, x in (("meta", meta), ("tiktok", tt), ("google", gg)) if s not in x]
        if s not in days and chyba:
            print("VYNECHANE", label, s, "a novsie dni, chybaju naklady:", ", ".join(chyba))
            break
        k = rate if rates is not None else 1
        if k is None:
            k = block["rate"]
        sh, nc = shop.get(s), newc.get(s)
        days[s] = [
            s,
            int(sh[1]) if sh else 0,
            round(float(sh[2]), 2) if sh else 0,
            round(float(sh[3]), 2) if sh else 0,
            int(sh[4]) if sh else 0,
            int(sh[5]) if sh else 0,
            round(float(meta.get(s, 0)) * k, 2),
            round(float(tt.get(s, 0)) * k, 2),
            round(float(gg.get(s, 0)) * k, 2),
            round(float(nc[1]), 2) if nc else 0,
            round(float(nc[2]), 2) if nc else 0,
        ]
        d += dt.timedelta(days=1)
    if rate:
        block["rate"] = rate
    block["days"] = [days[x] for x in sorted(days)]
    # Neúplný dnešný deň je zvlášť v "today"; keď je deň už kompletný, zahodí sa.
    if "today" in block and block["today"]["row"][0] <= block["days"][-1][0]:
        del block["today"]
    print("OK", label, block["days"][0][0], block["days"][-1][0], len(block["days"]))


if "shopify" in inp:
    zluc(data, inp, "SK")
if "cz" in inp:
    try:
        rates = kurzy()
    except Exception as e:
        print("Kurz ECB sa nepodarilo stiahnut, pouzije sa posledny:", e)
        rates = {}
    zluc(data["cz"], inp["cz"], "CZ", rates)
# Top produkty (voliteľné): {"to": "...", "7": [[názov, kusy, čisté tržby], ...], "30": [...], "90": [...], "year": [...], "rev": {"7": [...], "30": [...], "90": [...], "year": [...]}}
if inp.get("top"):
    data["top"] = inp["top"]
if inp.get("cz", {}).get("top"):
    data["cz"]["top"] = inp["cz"]["top"]
# Alpaka (voliteľné): {"to": "YYYY-MM-DD", "m": {"2025-09": [kusy, čisté tržby], ...}, "same": [kusy, čisté tržby za rovnaké dni mesiaca vlani]}
if inp.get("alpaka"):
    data["alpaka"] = inp["alpaka"]
if inp.get("cz", {}).get("alpaka"):
    data["cz"]["alpaka"] = inp["cz"]["alpaka"]
data["savedAt"] = dt.datetime.now(__import__("zoneinfo").ZoneInfo("Europe/Bratislava")).strftime("%Y-%m-%d %H:%M")
json.dump(data, open(here / "data.json", "w", encoding="utf8"), separators=(",", ":"))
print("savedAt", data["savedAt"])
