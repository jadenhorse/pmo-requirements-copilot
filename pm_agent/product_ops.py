"""Deterministic product operations: decision support, metrics and regression.
No targets or inputs are inferred. These are working specifications, not approvals.
"""
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re


def _text(value, field):
    if not isinstance(value,str) or not value.strip() or len(value)>4000:
        raise ValueError(f"{field}: required nonempty text <=4000 characters")
    return value.strip()


def _decimal(value, field, minimum=0, maximum=None, strict_min=False):
    if isinstance(value,bool): raise ValueError(f"{field}: numeric input required")
    try:
        number=Decimal(str(value))
    except (InvalidOperation,ValueError,TypeError):
        raise ValueError(f"{field}: numeric input required") from None
    if not number.is_finite() or (number and abs(number) < Decimal("0.000001")) or number > Decimal("1e12") or number < minimum or (strict_min and number == minimum) or (maximum is not None and number>maximum):
        raise ValueError(f"{field}: out of range")
    return number


def rice(candidates, *, period, reach_unit, effort_unit):
    """Comparable RICE scores only if common units and explicit assumptions exist."""
    for value, field in [(period,"period"),(reach_unit,"reach_unit"),(effort_unit,"effort_unit")]:
        _text(value,field)
    if not isinstance(candidates,list) or not 1<=len(candidates)<=100:
        raise ValueError("candidates must be 1-100 objects")
    fields=("reach","impact","confidence_pct","effort","reach_basis","impact_basis","confidence_basis","effort_basis")
    scores=[]; pending=[]; seen=set()
    for row in candidates:
        if not isinstance(row,dict): raise ValueError("candidate must be an object")
        rid=_text(row.get("id"),"id"); title=_text(row.get("title"),"title")
        if rid in seen: raise ValueError("duplicate candidate ID")
        seen.add(rid)
        missing=[key for key in fields if row.get(key) is None or row.get(key)==""]
        if missing:
            pending.append({"id":rid,"title":title,"status":"UNSCORED","missing":missing});continue
        try:
            r=_decimal(row["reach"],"reach")
            i=_decimal(row["impact"],"impact")
            if i not in {Decimal(x) for x in ("0.25","0.5","1","2","3")}:
                raise ValueError("impact must be 0.25, 0.5, 1, 2 or 3")
            c=_decimal(row["confidence_pct"],"confidence_pct",maximum=100)
            e=_decimal(row["effort"],"effort",strict_min=True)
            basis={k:_text(row[k],k) for k in fields[4:]}
        except ValueError as exc:
            pending.append({"id":rid,"title":title,"status":"UNSCORED","reason":str(exc)});continue
        score=r*i*(c/100)/e
        scores.append((score,{"id":rid,"title":title,"status":"PROPOSED",
                            "inputs":{"reach":str(r),"impact":str(i),"confidence_pct":str(c),"effort":str(e)},
                            "basis":basis,"score":str(score.quantize(Decimal("0.0001"))),
                            "formula":f"{r} × {i} × ({c}/100) ÷ {e}"}))
    scores.sort(key=lambda x:(-x[0],x[1]["id"]))
    ranked=[]
    for pos,(raw,row) in enumerate(scores):
        rank=next((p+1 for p,(v,_) in enumerate(scores) if raw==v),pos+1)
        ranked.append({**row,"rank":rank})
    return {"workflow":"rice_prioritization","status":"HUMAN_REVIEW_REQUIRED",
            "units":{"period":period,"reach_unit":reach_unit,"effort_unit":effort_unit},
            "ranked":ranked,"unscored":pending,
            "note":"Scores are based solely on supplied assumptions; ties remain ties. Dependencies, compliance and strategy may override rank."}


def instrumentation(spec):
    """Validate event/metric contracts; never invent a baseline or threshold."""
    if not isinstance(spec,dict): raise ValueError("spec must be object")
    events=spec.get("events",[]); metrics=spec.get("metrics",[])
    if not isinstance(events,list) or not isinstance(metrics,list) or not 1<=len(events)<=50 or not 1<=len(metrics)<=50:
        raise ValueError("provide 1-50 events and metrics")
    gaps=[]; eids={}; event_gaps=set(); mids=set(); out=[]
    for event in events:
        if not isinstance(event,dict):raise ValueError("event must be object")
        name=_text(event.get("event"),"event")
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,63}",name) or name in eids:
            raise ValueError("unique lowercase snake_case event required")
        gap_count=len(gaps)
        props=event.get("properties",[])
        if not isinstance(props,list): raise ValueError("properties must be list")
        prop_ids=set()
        for prop in props:
            if not isinstance(prop,dict):raise ValueError("property must be object")
            pname=_text(prop.get("name"),"property name")
            if pname in prop_ids: raise ValueError("duplicate event property")
            prop_ids.add(pname)
            if prop.get("type") not in {"string","integer","number","boolean","timestamp"}:
                gaps.append(f"{name}.{pname}: type missing or invalid")
            if prop.get("classification") not in {"non_sensitive","internal","personal","restricted"}:
                gaps.append(f"{name}.{pname}: classify data")
            if prop.get("classification") in {"personal","restricted"}:
                gaps.append(f"{name}.{pname}: privacy/access approval required")
            if not isinstance(prop.get("required"),bool):gaps.append(f"{name}.{pname}: mark required explicitly")
        for key in ("trigger","source","identity","dedupe_key","validation"):
            if not isinstance(event.get(key),str) or not event[key].strip(): gaps.append(f"{name}: {key} missing")
        if len(gaps)>gap_count:event_gaps.add(name)
        eids[name]=event
    for m in metrics:
        if not isinstance(m,dict): raise ValueError("metric must be object")
        mid=_text(m.get("id"),"metric ID")
        if mid in mids: raise ValueError("duplicate metric ID")
        mids.add(mid)
        before=len(gaps)
        for key in ("name","numerator","denominator","population","window","unit","source","validation","guardrail","owner"):
            if not isinstance(m.get(key),str) or not m[key].strip(): gaps.append(f"{mid}: {key} missing")
        refs=m.get("events")
        if not isinstance(refs,list) or not refs or any(not isinstance(x,str) or x not in eids for x in refs):
            gaps.append(f"{mid}: events missing or unknown")
        elif any(x in event_gaps for x in refs):
            gaps.append(f"{mid}: referenced event contract incomplete")
        target=m.get("target")
        if target is None or target=="": gaps.append(f"{mid}: target not provided")
        elif not isinstance(m.get("target_basis"),str) or not m["target_basis"].strip():
            gaps.append(f"{mid}: target basis missing")
        # Confirmed is never inferred from supplied draft. Human sign-off metadata
        # may be recorded, but this tool cannot authenticate that signature.
        approval=m.get("approval")
        declared=bool(isinstance(approval,dict) and all(isinstance(approval.get(k),str) and approval[k].strip()
                                              for k in ("by","at","reference")))
        status="DECLARED_CONFIRMED" if declared and len(gaps)==before else "PROPOSED"
        out.append({**m,"status":status,"target":target,"approval_verified":False})
    return {"workflow":"metric_instrumentation","status":"HUMAN_REVIEW_REQUIRED",
            "events":events,"metrics":out,"gaps":gaps,
            "acceptance_checks":[
                "Verify event firing on expected path and absence on cancelled/error path.",
                "Validate required properties, type, identity and duplicate suppression.",
                "Reconcile numerator/denominator with source records over the stated window.",
                "Test permission filtering, late events, zero denominator and missing data.",
                "Validate the explicit target and guardrail with owner before release."
            ],"note":"Missing targets remain unknown. Declared confirmations are supplied metadata, not independently authenticated."}


def _canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":"))


def _sha(value):
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


def _map(rows, label):
    if not isinstance(rows,list):raise ValueError(f"{label} must be list")
    out={}
    for item in rows:
        if not isinstance(item,dict):raise ValueError("version item must be object")
        rid=_text(item.get("id"),"ID")
        if rid in out:raise ValueError(f"duplicate {label} ID")
        out[rid]=item
    return out


def impact(before, after):
    """Diff two snapshots, preserving old and new dependency edges."""
    if not isinstance(before,dict) or not isinstance(after,dict):raise ValueError("snapshots must be objects")
    old,_new=before,after
    if not isinstance(old.get("workspace"),str) or not old["workspace"] or old.get("workspace") != _new.get("workspace"):
        raise ValueError("snapshot workspace mismatch")
    groups=("requirements","ui_recommendations","acceptance_tests")
    mapped=[]
    for obj in (old,_new):
        maps={g:_map(obj.get(g,[]),g) for g in groups}
        for item in maps["ui_recommendations"].values():
            if not isinstance(item.get("depends_on"),list) or any(not isinstance(x,str) or x not in maps["requirements"] for x in item["depends_on"]):
                raise ValueError("dangling UI dependency")
        valid=set(maps["requirements"])|set(maps["ui_recommendations"])
        if set(maps["requirements"]) & set(maps["ui_recommendations"]):raise ValueError("overlapping IDs")
        for item in maps["acceptance_tests"].values():
            if not isinstance(item.get("covers"),list) or any(not isinstance(x,str) or x not in valid for x in item["covers"]):
                raise ValueError("dangling acceptance dependency")
        mapped.append(maps)
    prior,current=mapped
    def diff(g):
        a,b=prior[g],current[g]
        return {"added":sorted(set(b)-set(a)),"removed":sorted(set(a)-set(b)),
            "modified":[{"id":key,"fields":sorted(k for k in set(a[key])|set(b[key]) if a[key].get(k)!=b[key].get(k))}
                        for key in sorted(set(a)&set(b)) if a[key]!=b[key]]}
    changes={g:diff(g) for g in groups}
    def ids(g):
        d=changes[g]; return set(d["added"]+d["removed"]+[i["id"] for i in d["modified"]])
    req=ids("requirements"); impacted_ui=ids("ui_recommendations")
    for maps in mapped:
        for k,v in maps["ui_recommendations"].items():
            if req.intersection(v["depends_on"]): impacted_ui.add(k)
    impacted_tests=ids("acceptance_tests")
    for maps in mapped:
        for k,v in maps["acceptance_tests"].items():
            if (req|impacted_ui).intersection(v["covers"]):impacted_tests.add(k)
    current_covered={x for row in current["acceptance_tests"].values() for x in row["covers"]}
    return {"workflow":"change_impact","status":"HUMAN_REVIEW_REQUIRED" if any(ids(g) for g in groups) else "NO_STRUCTURAL_CHANGE",
            "workspace":old["workspace"],"baseline_sha256":_sha(old),"new_sha256":_sha(_new),
            "changes":changes,"impacted_requirements":sorted(req),"impacted_ui":sorted(impacted_ui),
            "regression_cases":[{"id":k,"status":"RERUN_REQUIRED" if k in current["acceptance_tests"] else "REMOVED_REVIEW_REQUIRED"} for k in sorted(impacted_tests)],
            "requirements_without_direct_acceptance":sorted(set(current["requirements"])-current_covered),
            "note":"Structural diff, not semantic equivalence or test execution. Human review and regression execution remain pending."}


def decisions(records):
    if not isinstance(records,list) or not 1<=len(records)<=100:raise ValueError("provide 1-100 decision records")
    seen=set(); topics={}; unresolved=[]
    for r in records:
        if not isinstance(r,dict):raise ValueError("decision must be object")
        rid=_text(r.get("id"),"id")
        if rid in seen:raise ValueError("duplicate decision ID")
        seen.add(rid)
        topic=_text(r.get("topic"),"topic")
        value=_text(r.get("value"),"value")
        status=r.get("status")
        if status not in {"PROPOSED","DECIDED","SUPERSEDED"}:raise ValueError("invalid status")
        if status=="DECIDED" and not all(isinstance(r.get(k),str) and r[k].strip() for k in ("owner","reference","date")):
            unresolved.append({"id":rid,"reason":"declared decision missing owner, date or reference"})
        if status=="PROPOSED":
            unresolved.append({"id":rid,"reason":"awaiting decision"})
        if status!="SUPERSEDED":topics.setdefault(topic,[]).append((rid,value))
    conflicts=[{"topic":topic,"ids":[x[0] for x in rows],"values":sorted({x[1] for x in rows})}
               for topic,rows in sorted(topics.items()) if len({x[1] for x in rows})>1]
    return {"workflow":"decision_log","status":"HUMAN_REVIEW_REQUIRED","records":records,
            "conflicts":conflicts,"unresolved":unresolved,
            "note":"Exact topic/value conflict detection only; semantic contradictions require human review."}


def run_product_ops(payload):
    if not isinstance(payload,dict):raise ValueError("expected JSON object")
    mode=payload.get("mode")
    if mode=="rice":return rice(payload.get("candidates"),period=payload.get("period"),reach_unit=payload.get("reach_unit"),effort_unit=payload.get("effort_unit"))
    if mode=="metrics":return instrumentation(payload.get("spec"))
    if mode=="impact":return impact(payload.get("before"),payload.get("after"))
    if mode=="decisions":return decisions(payload.get("records"))
    raise ValueError("unknown product ops mode")
