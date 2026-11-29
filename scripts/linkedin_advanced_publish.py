#!/usr/bin/env python3
"""Advanced LinkedIn research infographic publisher (personal profile; no Meta fallback)."""
import argparse
import datetime as dt
import json
import os
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from linkedin_media_publish import API, LEDGER, PKT, ROOT, auth, request, save_ledger, upload_image

QUEUE = ROOT / "linkedin-advanced-queue.json"
PALETTES = {
    "wine": ((31, 14, 23), (92, 27, 43), (248, 202, 119), (248, 240, 222), (190, 155, 148)),
    "ivory": ((244, 238, 222), (216, 219, 210), (28, 83, 64), (27, 40, 36), (78, 94, 87)),
    "forest": ((12, 42, 31), (28, 92, 65), (236, 191, 113), (239, 240, 222), (165, 201, 184)),
    "graphite": ((28, 30, 32), (67, 73, 73), (244, 155, 88), (247, 245, 238), (192, 197, 195)),
    "copper": ((48, 30, 30), (99, 52, 41), (239, 166, 100), (255, 242, 222), (215, 178, 156)),
    "olive": ((42, 49, 28), (89, 100, 53), (230, 205, 112), (247, 246, 231), (200, 205, 165)),
    "plum": ((42, 27, 50), (90, 56, 103), (239, 174, 179), (252, 244, 242), (213, 186, 215)),
    "sand": ((242, 233, 213), (208, 198, 174), (151, 75, 43), (46, 40, 38), (115, 95, 83)),
}

def fnt(size, bold=True):
    root="/usr/share/fonts/truetype/dejavu/"
    return ImageFont.truetype(root+("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),size)

def wrap(draw, text, font, max_width):
    lines=[]
    for raw in text.split("\n"):
        cur=""
        for word in raw.split():
            candidate=(cur+" "+word).strip()
            if cur and draw.textbbox((0,0),candidate,font=font)[2]>max_width:
                lines.append(cur);cur=word
            else:cur=candidate
        if cur:lines.append(cur)
    return lines

def render(post, output):
    w,h=1200,1350
    bg,panel,accent,white,soft=PALETTES.get(post["palette"],PALETTES["graphite"])
    img=Image.new("RGB",(w,h),bg)
    d=ImageDraw.Draw(img)
    for y in range(h):
        t=y/h
        d.line(((0,y),(w,y)),fill=tuple(round(bg[i]*(1-0.26*t)+panel[i]*0.26*t) for i in range(3)))
    d.rectangle((0,0,22,h),fill=accent)
    d.text((75,60),"THETECHNOZ  /  RESEARCH BRIEF",font=fnt(27),fill=accent)
    d.line((76,112,1120,112),fill=soft,width=2)
    d.text((76,148),post["theme"].upper()+"  •  AI ENGINEERING",font=fnt(26),fill=soft)
    y=212
    headline=post["headline"]
    for line in wrap(d,headline,fnt(59),1020):
        d.text((74,y),line,font=fnt(59),fill=white);y+=83
    y+=16
    d.line((78,y,350,y),fill=accent,width=8)
    y+=40
    for line in wrap(d,post["subhead"],fnt(31,False),1000):
        d.text((76,y),line,font=fnt(31,False),fill=soft);y+=49
    y=max(y+55,510)
    d.text((78,y),"SYSTEM DESIGN: FOUR DECISIONS",font=fnt(27),fill=accent)
    y+=63
    cards=post["cards"]
    # Alternating rows; distinct architectural components and directional flow.
    for index,label in enumerate(cards):
        yy=y+index*142
        d.rounded_rectangle((74,yy,1122,yy+120),radius=24,fill=panel,outline=accent,width=3)
        d.ellipse((100,yy+29,159,yy+88),outline=accent,width=4)
        number=str(index+1)
        bbox=d.textbbox((0,0),number,font=fnt(27))
        d.text((130-(bbox[2]-bbox[0])/2,yy+38),number,font=fnt(27),fill=white)
        d.text((197,yy+35),label,font=fnt(32),fill=white)
        if index<3:
            d.line((598,yy+120,598,yy+141),fill=accent,width=4)
    callout_y=1160
    d.rounded_rectangle((74,callout_y,1122,callout_y+102),radius=22,outline=accent,width=4)
    for n,line in enumerate(wrap(d,post["takeaway"],fnt(26),970)[:2]):
        d.text((109,callout_y+19+n*36),line,font=fnt(26),fill=white)
    d.text((76,1300),"REASONING  /  SYSTEMS  /  VERIFIED OUTCOMES",font=fnt(22),fill=soft)
    output.parent.mkdir(parents=True,exist_ok=True)
    img.save(output,format="PNG",optimize=True)
    if output.stat().st_size<10000:raise RuntimeError("Infographic rendering appears incomplete")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--now",action="store_true",help="One-off explicit advanced post")
    parser.add_argument("--dry-run",action="store_true")
    args=parser.parse_args()
    now=dt.datetime.now(PKT)
    day=now.date().isoformat()
    slot=dt.datetime.combine(now.date(),dt.time(12,0),PKT)
    if now<slot:print("Advanced LinkedIn image not due yet");return
    key="advanced-"+day+"-image"
    queued=json.loads(QUEUE.read_text())["posts"]
    found=[p for p in queued if p.get("id")==key and p.get("status")=="approved"]
    if len(found)!=1:
        raise RuntimeError("No uniquely approved advanced LinkedIn post for "+day+"; no generic fallback")
    post=found[0]
    if args.now:
        marker=json.loads((ROOT/"linkedin-post-now.json").read_text())
        if not (marker.get("id")==key and marker.get("date")==day and marker.get("approved") is True and marker.get("kind")=="image"):
            raise RuntimeError("Immediate advanced posting lacks item-specific user authorization")
    caption=post["text"].strip()
    if not 200<=len(caption)<=3000:raise RuntimeError("Advanced copy length invalid")
    if len(post.get("cards",[]))!=4 or post["palette"] not in PALETTES:raise RuntimeError("Design data invalid")
    # A prior queued workflow may have already committed a claim after checkout.
    # Refresh before any attempt so duplicate manual and scheduled runs fail closed.
    if not args.dry_run:
        subprocess.run(["git","pull","--ff-only","origin","main"],cwd=ROOT,check=True)
    ledger=json.loads(LEDGER.read_text())
    if key in ledger.get("posts",{}):
        print("Advanced item already attempted/published; never retry: "+key)
        return
    out=Path("/tmp")/("linkedin-advanced-"+day+".png")
    render(post,out)
    if args.dry_run:
        print("Advanced infographic ready",key,"bytes",out.stat().st_size)
        return
    if os.getenv("LINKEDIN_DIRECT_ENABLED","").lower()!="true":
        raise RuntimeError("LinkedIn direct publishing disabled")
    token,owner=auth()
    ledger["posts"][key]={"personal":{"status":"attempted","kind":"image","at":dt.datetime.now(dt.timezone.utc).isoformat(),"editorial":"advanced"}}
    save_ledger(ledger,"chore: claim advanced LinkedIn post "+key)
    media=upload_image(out,token,owner)
    payload={"author":owner,"commentary":caption,"visibility":"PUBLIC",
      "distribution":{"feedDistribution":"MAIN_FEED","targetEntities":[],"thirdPartyDistributionChannels":[]},
      "lifecycleState":"PUBLISHED","isReshareDisabledByAuthor":False,"content":{"media":{"id":media}}}
    status,headers,_=request(API+"/posts",token,"POST",payload)
    post_id=headers.get("x-restli-id") or headers.get("X-RestLi-Id")
    if status not in (200,201) or not post_id:
        raise RuntimeError("Advanced upload ambiguous; inspect LinkedIn feed manually before retry")
    ledger=json.loads(LEDGER.read_text())
    ledger["posts"][key]={"personal":{"status":"published","post_id":post_id,"kind":"image",
        "at":dt.datetime.now(dt.timezone.utc).isoformat(),"editorial":"advanced"}}
    save_ledger(ledger,"chore: confirm advanced LinkedIn post "+key)
    print("ADVANCED LINKEDIN PUBLISHED",key,post_id)

if __name__=="__main__":main()
