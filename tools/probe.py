import json, requests
K = {"User-Agent": "eink-dashboard/1.0 (privat)", "accept": "application/json"}
def hole(url, params, t=20):
    try:
        r = requests.get(url, params=params, timeout=t, headers=K)
        try:
            return r.status_code, r.json()
        except Exception:
            return r.status_code, None
    except Exception as e:
        return type(e).__name__, None
for basis in ("https://bahnland-bayern.de/efa", "https://mobile.defas-fgi.de/beg", "https://efa.mvv-muenchen.de/ng",
              "https://www.efa-bw.de/nvbw", "http://efa.avv-augsburg.de/avv", "https://www.vrn.de/mngvrn", "https://efa.vrr.de/vrr"):
    st, d = hole(basis + "/XML_STOPFINDER_REQUEST", {"outputFormat": "rapidJSON", "type_sf": "any", "name_sf": "Stadtbergen", "anyObjFilter_sf": 2})
    orte = [l for l in ((d or {}).get("locations") or []) if l.get("type") == "stop"]
    print("==", basis, "stopfinder", st, len(orte))
    for l in orte[:12]:
        print("   ", l.get("id"), "|", l.get("name"), "|", l.get("matchQuality"), l.get("productClasses"))
    genau = [l for l in orte if l.get("name", "").replace("Stadtbergen", "").strip(" ,") == ""] or orte[:1]
    for l in genau[:1]:
        st, d = hole(basis + "/XML_DM_REQUEST", {"outputFormat": "rapidJSON", "type_dm": "any", "name_dm": l["id"], "mode": "direct", "useRealtime": 1, "itdDate": "20261207", "itdTime": "0600", "limit": 60, "depType": "stopEvents"})
        ev = (d or {}).get("stopEvents") or []
        print("   DM", l["id"], st, len(ev))
        for e in ev[:60]:
            t = e.get("transportation", {})
            if str(t.get("number", t.get("disassembledName"))).split()[-1] != "6" and len(ev) > 14:
                continue
            print("     ", e.get("departureTimePlanned"), e.get("departureTimeEstimated"), "|", t.get("number"), "|", t.get("disassembledName"), "|", (t.get("product") or {}).get("name"), "->", (t.get("destination") or {}).get("name"), "|", (e.get("location") or {}).get("name"), "|", e.get("isCancelled"), e.get("realtimeStatus"))
        st, d = hole(basis + "/XML_DM_REQUEST", {"outputFormat": "rapidJSON", "type_dm": "any", "name_dm": l["id"], "mode": "direct", "useRealtime": 1, "limit": 8, "depType": "stopEvents"})
        for e in ((d or {}).get("stopEvents") or [])[:8]:
            t = e.get("transportation", {})
            print("   jetzt", e.get("departureTimePlanned"), e.get("departureTimeEstimated"), t.get("number"), "->", (t.get("destination") or {}).get("name"), e.get("realtimeStatus"), e.get("isRealtimeControlled"))
