#!/usr/bin/env python3
"""Publish only approved uploaded LinkedIn PNGs, never generated substitutes."""
import argparse, datetime as dt, json, os, subprocess
from PIL import Image
from linkedin_media_publish import API, LEDGER, PKT, ROOT, auth, request, save_ledger, upload_image
QUEUE=ROOT/"linkedin-advanced-queue.json"
def validate(post):
    day=post["date"]
    cat=post["category"]
    assert cat in ("AI","Amazon")
    suffix="image" if cat=="AI" else "amazon"
    assert post["id"]=="advanced-"+day+"-"+suffix
    assert post["kind"]=="image" and post["status"]=="approved"
    assert post["scheduled_at"]==day+("T12:00:00+05:00" if cat=="AI" else "T19:00:00+05:00")
    expected="Dec-"+day[-2:]+"-"+cat+".png"
    assert post["path"]==expected
    path=ROOT/expected
    assert path.is_file() and path.stat().st_size>10000
    with Image.open(path) as img:
        assert img.format=="PNG"
        img.verify()
    assert 80<=len(post["text"].strip())<=3000
    return path
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--slot",choices=["image","amazon"],default="image")
    p.add_argument("--dry-run",action="store_true")
    p.add_argument("--now",action="store_true")
    a=p.parse_args()
    if not a.dry_run:
        subprocess.run(["git","pull","--ff-only","origin","main"],cwd=ROOT,check=True)
    queued=json.loads(QUEUE.read_text())["posts"]
    if a.dry_run:
        approved=[x for x in queued if x.get("category") in ("AI","Amazon")]
        assert len(approved)==len({x["id"] for x in approved}) and approved
        for x in approved: validate(x)
        print("Validated approved PNG posts:",len(approved))
        return
    now=dt.datetime.now(PKT); day=now.date().isoformat()
    if now.date() >= dt.date(2026, 12, 7):
        print("Scheduled LinkedIn publishing is handled by TheTechnoz Publisher in Supabase.")
        return
    key="advanced-"+day+"-"+a.slot
    found=[x for x in queued if x.get("id")==key and x.get("status")=="approved"]
    if len(found)!=1: raise RuntimeError("No uniquely approved post; no fallback")
    post=found[0]; path=validate(post)
    if now<dt.datetime.fromisoformat(post["scheduled_at"]): return
    if a.now:
        marker=json.loads((ROOT/"linkedin-post-now.json").read_text())
        assert marker.get("id")==key and marker.get("date")==day and marker.get("approved") is True and marker.get("kind")=="image"
    ledger=json.loads(LEDGER.read_text())
    keys=[key,day+"-image"] if a.slot=="image" else [key]
    if any(k in ledger["posts"] for k in keys):
        print("Already attempted/published; no retry",key);return
    if os.getenv("LINKEDIN_DIRECT_ENABLED","").lower()!="true": raise RuntimeError("Publishing disabled")
    token,owner=auth()
    ledger["posts"][key]={"personal":{"status":"attempted","kind":"image","at":dt.datetime.now(dt.timezone.utc).isoformat(),"editorial":"approved-png"}}
    save_ledger(ledger,"chore: claim approved LinkedIn "+key)
    media=upload_image(path,token,owner)
    payload={"author":owner,"commentary":post["text"].strip(),"visibility":"PUBLIC","distribution":{"feedDistribution":"MAIN_FEED","targetEntities":[],"thirdPartyDistributionChannels":[]},"lifecycleState":"PUBLISHED","isReshareDisabledByAuthor":False,"content":{"media":{"id":media}}}
    status,headers,_=request(API+"/posts",token,"POST",payload)
    post_id=headers.get("x-restli-id") or headers.get("X-RestLi-Id")
    if status not in (200,201) or not post_id: raise RuntimeError("Ambiguous upload; verify manually")
    ledger=json.loads(LEDGER.read_text())
    ledger["posts"][key]={"personal":{"status":"published","post_id":post_id,"kind":"image","at":dt.datetime.now(dt.timezone.utc).isoformat(),"editorial":"approved-png"}}
    save_ledger(ledger,"chore: confirm approved LinkedIn "+key)
    print("Published",key,post_id)
if __name__=="__main__":main()
