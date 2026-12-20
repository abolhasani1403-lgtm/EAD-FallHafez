import json
import os
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

OUT_PATH = os.path.join("app", "src", "main", "assets", "ghazals.json")
CDN_BASE = "https://cdn.jsdelivr.net/gh/ganjoor/ganjoor-data@main"
CAT_URL = f"{CDN_BASE}/poets/hafez/ghazal/_cat.json"

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

def to_fa(n):
    return str(n).translate(FA_DIGITS)

def fetch_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "FalHafezBuilder/1.3"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))

def extract_couplets(poem_obj):
    # Support official Ganjoor `verses` list format
    verses = poem_obj.get("verses") or poem_obj.get("v") or []
    texts = []
    if isinstance(verses, list):
        for item in verses:
            if isinstance(item, dict):
                t = (item.get("text") or item.get("t") or "").strip()
                if t:
                    texts.append(t)
            elif isinstance(item, str) and item.strip():
                texts.append(item.strip())
    if not texts and isinstance(poem_obj.get("plainText"), str):
        texts = [ln.strip() for ln in poem_obj["plainText"].splitlines() if ln.strip()]
    if not texts and isinstance(poem_obj.get("text"), str):
        texts = [ln.strip() for ln in poem_obj["text"].splitlines() if ln.strip()]

    couplets = []
    for i in range(0, len(texts) - 1, 2):
        couplets.append([texts[i], texts[i + 1]])
    return couplets

def extract_ghazal_number(entry, fallback_idx):
    slug = str(entry.get("url") or entry.get("fullUrl") or entry.get("slug") or "")
    m = re.search(r"sh(\d+)", slug)
    if m:
        return int(m.group(1))
    num = entry.get("number") or entry.get("id")
    if isinstance(num, int) and 1 <= num <= 600:
        return num
    return fallback_idx

def main():
    existing = {}
    if os.path.exists(OUT_PATH):
        with open(OUT_PATH, "r", encoding="utf-8") as f:
            for g in json.load(f):
                existing[int(g["id"])] = g
    print(f"Loaded {len(existing)} curated offline ghazals.")

    try:
        cat = fetch_json(CAT_URL)
    except Exception as e:
        print(f"Could not reach Ganjoor CDN ({e}); keeping offline bundled ghazals.json.")
        return

    entries = []
    if isinstance(cat, dict):
        entries = cat.get("poems") or cat.get("items") or cat.get("children") or []
    elif isinstance(cat, list):
        entries = cat

    print(f"Found {len(entries)} entries in official Hafez ghazal catalog.")
    if not entries:
        return

    def load_one(idx, entry):
        num = extract_ghazal_number(entry, idx)
        # Strict Hafez ghazal path only (no other poets or forms)
        slug = str(entry.get("fullUrl") or entry.get("url") or f"/hafez/ghazal/sh{num}")
        if "/hafez/ghazal/" not in slug:
            return None
        file_name = slug.rstrip("/").split("/")[-1]
        if not file_name.endswith(".json"):
            file_name = file_name + ".json"
        poem_url = f"{CDN_BASE}/poets/hafez/ghazal/{file_name}"
        poem = fetch_json(poem_url, timeout=15)
        couplets = extract_couplets(poem)
        if not couplets:
            return None
        cur = existing.get(num)
        if cur:
            return {
                "id": num,
                "num": to_fa(num),
                "title": cur.get("title") or couplets[0][0],
                "couplets": cur.get("couplets") or couplets,
                "interpretation": cur.get("interpretation"),
                "tafsir": cur.get("tafsir"),
                "source": cur.get("source"),
            }
        return {
            "id": num,
            "num": to_fa(num),
            "title": couplets[0][0],
            "couplets": couplets,
            "interpretation": "در این فال، حافظ شما را به آرامش، صداقت با دل خود و پرهیز از شتاب‌زدگی فرا می‌خواند. با امید و توکل گام بردارید و نشانه‌های مثبت پیشِ رو را به فال نیک بگیرید.",
            "tafsir": f"این غزل از مجموعه اصیل غزلیات دیوان حافظ (تصحیح قزوینی–غنی) است. مطالعه ابیات آن همراه با تأمل در مطلع و مقطع غزل، کلید دریافت پیام اصلی آن خواهد بود.",
            "source": "متن اصیل از آرشیو رسمی گنجور (دیوان حافظ، تصحیح قزوینی–غنی)",
        }

    results = []
    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = [ex.submit(load_one, i + 1, e) for i, e in enumerate(entries)]
        for fut in as_completed(futs):
            try:
                res = fut.result()
                if res:
                    results.append(res)
            except Exception:
                pass

    if len(results) >= max(100, len(existing)):
        results.sort(key=lambda x: x["id"])
        with open(OUT_PATH, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, separators=(",", ":"))
        print(f"SUCCESS: Wrote {len(results)} authentic Hafez ghazals to {OUT_PATH}.")
    else:
        print(f"Only fetched {len(results)} ghazals; keeping existing {len(existing)} bundled ghazals.")

if __name__ == "__main__":
    main()
