"""Literature search helper: download every OpenAlex work matching a filter.

Used for the structured search in docs/literature_search.md. Anonymous access; page-number
paging (cursor paging needs an API key).

python scripts/litsearch_openalex.py "title_and_abstract.search:<query>" out.json
python scripts/litsearch_openalex.py "cites:W2838566359|W1967452110|W2790247697" out.json
"""
import json, sys, time, urllib.parse, urllib.request
def get(params):
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for _ in range(4):
        try:
            return json.load(urllib.request.urlopen(req, timeout=60))
        except Exception as e:
            print('retry', getattr(e,'code',''), str(e)[:120], file=sys.stderr); time.sleep(10)
    raise SystemExit("failed " + url)
def inv(ab):
    if not ab: return ""
    pos = [(i, w) for w, ii in ab.items() for i in ii]
    return " ".join(w for _, w in sorted(pos))
def fetch(filt, out):
    page, rows = 1, []
    while True:
        d = get({"filter": filt, "per-page": 100, "page": page,
                 "select": "id,doi,title,publication_year,primary_location,abstract_inverted_index,cited_by_count,type"})
        for w in d["results"]:
            src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name")
            rows.append({"id": w["id"], "doi": w.get("doi"), "title": w.get("title"), "year": w.get("publication_year"),
                         "venue": src, "type": w.get("type"), "cites": w.get("cited_by_count"),
                         "abstract": inv(w.get("abstract_inverted_index"))})
        page += 1
        if not d["results"] or len(rows) >= d["meta"]["count"]: break
    json.dump(rows, open(out, "w", encoding="utf-8"))
    print(out, len(rows), "meta count", d["meta"]["count"])
if __name__ == "__main__":
    fetch(sys.argv[1], sys.argv[2])
