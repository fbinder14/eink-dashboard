import json, requests
def zeig(name, url, params):
    try:
        r = requests.get(url, params=params, timeout=30, headers={"accept": "application/json"})
        print("==", name, r.status_code, r.headers.get("content-type"), len(r.content))
        try:
            d = r.json()
        except Exception:
            print(r.text[:600]); return None
        return d
    except Exception as e:
        print("==", name, "FEHLER", type(e).__name__, str(e)[:200]); return None
for basis in ("https://efa.avv-augsburg.de/avv", "https://www.bayern-fahrplan.de/efa"):
    d = zeig("stopfinder " + basis, basis + "/XML_STOPFINDER_REQUEST", {"outputFormat": "rapidJSON", "type_sf": "any", "name_sf": "Stadtbergen", "anyObjFilter_sf": 2, "version": "10.4.18.18"})
    if d:
        for l in (d.get("locations") or [])[:15]:
            print("  ", l.get("id"), "|", l.get("name"), "|", l.get("type"), l.get("matchQuality"), [m for m in l.get("productClasses", [])])
        if not d.get("locations"): print(json.dumps(d)[:800])
    d = zeig("dm rapid " + basis, basis + "/XML_DM_REQUEST", {"outputFormat": "rapidJSON", "type_dm": "any", "name_dm": "Stadtbergen, Stadtbergen", "mode": "direct", "useRealtime": 1, "itdDate": "20261207", "itdTime": "0600", "limit": 40, "version": "10.4.18.18", "depType": "stopEvents"})
    if d:
        print("  keys", list(d)[:10], "events", len(d.get("stopEvents") or []))
        for e in (d.get("stopEvents") or [])[:12]:
            t = e.get("transportation", {})
            print("  ", e.get("departureTimePlanned"), e.get("departureTimeEstimated"), t.get("number"), t.get("disassembledName"), "->", (t.get("destination") or {}).get("name"), "|", (e.get("location") or {}).get("name"), (e.get("location") or {}).get("id"), e.get("isCancelled"), e.get("realtimeStatus"))
        if not d.get("stopEvents"): print(json.dumps(d)[:1200])
    d = zeig("dm alt " + basis, basis + "/XML_DM_REQUEST", {"outputFormat": "JSON", "type_dm": "stop", "name_dm": "Stadtbergen", "place_dm": "Stadtbergen", "mode": "direct", "useRealtime": 1, "itdDate": "20261207", "itdTime": "0600", "limit": 12})
    if d:
        print("  keys", list(d)[:10])
        for e in (d.get("departureList") or [])[:8]:
            print("  ", e.get("dateTime"), e.get("realDateTime"), e.get("servingLine", {}).get("number"), e.get("servingLine", {}).get("direction"), e.get("stopName"), e.get("stopID"))
        if not d.get("departureList"): print(json.dumps(d.get("dm", d))[:800])
for art in ("SchoolHolidays", "PublicHolidays"):
    d = zeig(art, "https://openholidaysapi.org/" + art, {"countryIsoCode": "DE", "subdivisionCode": "DE-BY", "languageIsoCode": "DE", "validFrom": "2026-12-01", "validTo": "2027-06-30"})
    if d: print(json.dumps(d, ensure_ascii=False)[:1500])
