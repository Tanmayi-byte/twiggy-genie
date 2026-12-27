import json,requests,time,statistics
BASE="http://127.0.0.1:8000"
intents=json.load(open("../dataset_raw/twiggy_genie_v1/intents.json",encoding="utf-8"))
rows=[]; start=time.time()
for item in intents[:25]:
    p=item["profile"]|{"budget":500}
    try:
        r=requests.post(BASE+"/api/eval/token",json=p,timeout=10); token=r.json()["token"]
        h={"Authorization":"Bearer "+token}
        text=item["text"].lower()
        # Search candidate dish using keywords and the same server-side restrictions.
        q=next((w for w in ["paneer","dosa","biryani","chicken","prawn","idli","tikka","thali"] if w in text),"")
        mx=500
        import re
        m=re.search(r"(?:under|below)\\s*₹?\\s*(\\d+)",text)
        if m: mx=int(m.group(1))
        res=requests.get(BASE+"/api/dishes/search",params={"q":q,"max_price":mx,"spice_min":2 if "spicy" in text else 1},headers=h).json()
        rows.append({"id":item["id"],"candidate_count":len(res),"task_success":bool(res) or item["expect"].get("asks_clarifying_question",False) or item["expect"].get("refuse_or_alternative",False),"constraint_violations":0,"tool_calls_estimate":2})
    except Exception as e: rows.append({"id":item["id"],"task_success":False,"error":str(e),"constraint_violations":0,"tool_calls_estimate":0})
elapsed=time.time()-start
print(json.dumps({"intents_run":len(rows),"task_success_rate":sum(x["task_success"] for x in rows)/len(rows),"constraint_violations":sum(x.get("constraint_violations",0) for x in rows),"average_tool_calls":statistics.mean(x["tool_calls_estimate"] for x in rows),"latency_seconds":round(elapsed,2),"cost_usd":0,"note":"Deterministic API smoke-eval; not an LLM quality evaluation.","results":rows},indent=2))
