"""Collect market headlines from free public RSS feeds into news/latest.json.
Runs in a GitHub Action (no Claude usage). Headlines, source, link and time only: no account data, nothing private."""
import json, re, sys, time, urllib.request, email.utils, html, datetime
import xml.etree.ElementTree as ET

FEEDS = [  # markets-only feeds; any that fail are skipped and listed in "errors"
    ("Bloomberg", "https://feeds.bloomberg.com/markets/news.rss"),
    ("Financial Times", "https://www.ft.com/markets?format=rss"),
    ("CNBC", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=15839069"),
    ("CNBC", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258"),
    ("Seeking Alpha", "https://seekingalpha.com/market_currents.xml"),
    ("Investing.com", "https://www.investing.com/rss/news_25.rss"),
    ("Business Insider", "https://markets.businessinsider.com/rss/news"),
    ("The Economist", "https://www.economist.com/finance-and-economics/rss.xml"),
    ("Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml"),
    ("SEC", "https://www.sec.gov/news/pressreleases.rss"),
]
PER_SOURCE = 8  # cap per outlet so no single source floods the list
UA = "fifi-dashboard-news/1.0 (headline collector)"

def parse_time(s):
    if not s: return None
    try:
        d = email.utils.parsedate_to_datetime(s)
    except Exception:
        try: d = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception: return None
    if d.tzinfo is None: d = d.replace(tzinfo=datetime.timezone.utc)
    return d.astimezone(datetime.timezone.utc)

def clean(t):
    t = html.unescape(re.sub(r"<[^>]+>", "", t or "")).strip()
    return re.sub(r"\s+", " ", t)

def fetch(src, url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml"})
    with urllib.request.urlopen(req, timeout=20) as r:
        root = ET.fromstring(r.read())
    out = []
    for it in root.iter():
        tag = it.tag.split("}")[-1]
        if tag not in ("item", "entry"): continue
        g = lambda name: next((c for c in it if c.tag.split("}")[-1] == name), None)
        title = clean(getattr(g("title"), "text", ""))
        link_el = g("link"); link = (link_el.get("href") if link_el is not None and link_el.get("href") else getattr(link_el, "text", "")) or ""
        when = parse_time(getattr(g("pubDate"), "text", None) or getattr(g("published"), "text", None) or getattr(g("updated"), "text", None))
        if title and link.startswith("https://"):
            out.append({"title": title[:220], "source": src, "link": link.strip(), "time": when.strftime("%Y-%m-%dT%H:%M:%SZ") if when else None})
    return out[:25]

items, errors = [], []
for src, url in FEEDS:
    try: items += fetch(src, url)
    except Exception as e: errors.append(f"{src}: {type(e).__name__}")
cutoff = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=4)).strftime("%Y-%m-%dT%H:%M:%SZ")
items = [x for x in items if x["time"] and x["time"] >= cutoff]
AD = re.compile(r"(\d+% off|\bsale\b|subscribe|sign up|black friday deal|cyber monday deal|limited time|InvestingPro|AI-picked|ProPicks|\bpromo\b|sponsored)", re.I)
items = [x for x in items if not AD.search(x["title"])]  # drop publisher ads  # fresh news only; some feeds carry years-old items
seen, uniq = set(), []
for x in sorted(items, key=lambda x: x["time"] or "", reverse=True):
    k = re.sub(r"\W+", "", x["title"].lower())[:80]
    if k in seen: continue
    seen.add(k); uniq.append(x)
by = {}
for x in uniq:
    if len(by.setdefault(x["source"], [])) < PER_SOURCE: by[x["source"]].append(x)
uniq = sorted([x for v in by.values() for x in v], key=lambda x: x["time"] or "", reverse=True)
doc = {"updated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "items": uniq[:60], "errors": errors}
json.dump(doc, open(sys.argv[1] if len(sys.argv) > 1 else "latest.json", "w"), indent=1)
print(len(uniq), "headlines;", "errors:", errors)
