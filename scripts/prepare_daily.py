#!/usr/bin/env python3
"""Prepare one nonrepeating educational IMAGE for Meta at 11:00 PKT.
Animated videos are created separately by prepare_animated_reels.py.
Curated evergreen copy; no repeated topic is permitted.
"""
import argparse
import json
import subprocess
import tempfile
from original_audio import build as build_original_audio
from meta_uniqueness import check_queue, validate_unique, normalized, headline
from meta_discovery import decorate
from datetime import datetime, timedelta, date, time as daytime, timezone
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
QUEUE = ROOT / "posts-queue.json"
PKT = timezone(timedelta(hours=5))
RAW = "https://raw.githubusercontent.com/hassan274-max/thetechnoz-social-media/main/"

TOPICS = [
 ("AI", "AUTOMATE THE BORING WORK", "Spend less time copying data, more time making decisions.", "AI automation works best when a process is clearly defined. Start with one repetitive task, measure the time saved, and expand only when results are reliable."),
 ("Amazon PL", "CLICKS ARE NOT SALES", "Improve conversion before increasing bids.", "High traffic with low conversion? Check search-term relevance, pricing, reviews, delivery promise and listing quality before increasing your PPC budget."),
 ("AI", "YOUR DATA NEEDS CONTEXT", "Reliable AI starts with good business evidence.", "Before adding an AI assistant, clarify what data it can access, which decisions need human review and how accuracy will be measured."),
 ("Amazon PL", "RANKING STARTS WITH RELEVANCE", "Target keywords shoppers actually use.", "Organic keyword ranking isn't simply a function of ad spend. Relevance, conversion and consistent customer demand matter."),
 ("AI", "SMALL WORKFLOWS. BIG IMPACT.", "Automate one repeatable decision at a time.", "A useful AI workflow should have a clear input, a defined output, a human escalation path and measurable business impact."),
 ("Amazon PL", "WATCH UNIT SALES", "Orders alone can hide important trends.", "When reviewing Amazon campaigns, compare units sold, ad spend, conversion rate and profit—not just order count."),
 ("AI", "AI IS NOT A MAGIC BUTTON", "Good processes make better automations.", "An AI tool cannot fix an unclear workflow. Map the process, identify the bottleneck and automate the highest-value step first."),
 ("Amazon PL", "CHECK THE SEARCH TERMS", "Your targeting and shopper intent may differ.", "A keyword can look relevant but send low-quality traffic. Review actual search terms before deciding which bids to raise or reduce."),
 ("AI", "FROM REPORTS TO ACTIONS", "Turn analytics into repeatable business decisions.", "The goal of AI analytics isn't more dashboards. It's identifying what changed, why it matters and what action to test."),
 ("Amazon PL", "STOCKOUTS HURT GROWTH", "Inventory planning is a marketing decision too.", "A profitable Amazon campaign loses momentum when inventory runs out. Coordinate PPC pacing with stock and replenishment plans."),
 ("AI", "AUTOMATE WITH GUARDRAILS", "Speed matters. Accuracy matters more.", "For business automation, define limits, logging and manual approval for high-impact actions. Fast mistakes aren't efficiency."),
 ("Amazon PL", "LISTING IMAGES SELL", "Make the first image clear, not crowded.", "When your Amazon listing isn't converting, compare the value proposition, main image and competitor offer before rewriting every keyword."),
 ("AI", "AI + HUMAN JUDGMENT", "Better decisions come from both.", "Use AI to surface patterns and prepare recommendations, then verify them against real data and business constraints."),
 ("Amazon PL", "OPTIMIZE FOR PROFIT", "More sales are useful only when margins work.", "Measure advertising against contribution margins and business goals. TACOS, ad-attributed sales and unit velocity each tell part of the story.")
]

TOPICS += [
 ("AI", "KV CACHE IS A MEMORY BUDGET", "Context length changes inference economics.", "KV cache memory grows with sequence length, batch size and model architecture. Compare grouped-query attention, cache quantization and prefix reuse under realistic latency constraints."),
 ("Amazon PL", "BID ON MARGINAL PROFIT", "Separate incremental demand from attributed sales.", "Estimate incremental contribution after advertising, fees and fulfillment. A high ROAS can still conceal cannibalized organic demand; test bid changes against matched product baselines."),
 ("AI", "ROUTING BEFORE REASONING", "Match model capacity to task complexity.", "A calibrated router can allocate routine requests to smaller models and difficult requests to stronger models. Evaluate routing errors, tail latency and total cost together."),
 ("Amazon PL", "INVENTORY SETS THE PPC CEILING", "Align acquisition with replenishment risk.", "Use lead-time uncertainty, available inventory and contribution margin to constrain campaign pacing. Avoid optimizing attributed revenue independently of stock coverage."),
]

def font(size, bold=True):
    names = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    return ImageFont.truetype(names[0 if bold else 1], size)

def wrapped(draw, text, max_width, fnt):
    words, lines, line = text.split(), [], ""
    for word in words:
        candidate = (line + " " + word).strip()
        if draw.textbbox((0,0),candidate,font=fnt)[2] > max_width and line:
            lines.append(line); line = word
        else: line = candidate
    if line:lines.append(line)
    return lines

def create_poster(path, topic, hook, subtitle, square=False):
    """Original isometric editorial illustration; no stock imagery or external API."""
    import hashlib, math
    from PIL import ImageFilter
    w,h=1080,1350
    seed=int(hashlib.sha256(hook.encode()).hexdigest()[:8],16)
    palettes=[("#F3E9D9","#292A26","#B54D2D","#E9B879"),("#191B25","#F4F1E9","#A58AF8","#4B437B"),("#E5EEE8","#17382F","#237C66","#8DC8AC"),("#F4E7E6","#43232F","#A43D65","#DCA2B4")]
    bg,ink,accent,light=palettes[seed%4]
    im=Image.new("RGB",(w,h),bg); d=ImageDraw.Draw(im)
    def cube(x,y,a,b,z,top,left,right):
        p=[(x,y),(x+a,y-b),(x+2*a,y),(x+a,y+b)]
        d.polygon([p[0],p[3],(p[3][0],p[3][1]+z),(x,y+z)],fill=left)
        d.polygon([p[3],p[2],(p[2][0],p[2][1]+z),(p[3][0],p[3][1]+z)],fill=right)
        d.polygon(p,fill=top)
    d.text((72,64),"THETECHNOZ SOLUTIONS",font=font(27),fill=ink)
    d.line((72,116,1008,116),fill=ink,width=2)
    d.text((72,145),topic.upper()+"  /  TECHNICAL BRIEF",font=font(24),fill=accent)
    size=76
    while len(wrapped(d,hook,936,font(size)))>3 and size>42: size-=4
    y=205
    for line in wrapped(d,hook,936,font(size)):
        d.text((72,y),line,font=font(size),fill=ink); y+=size+10
    # Illustrated central scene, separate from typography.
    shadow=Image.new("RGBA",im.size); sd=ImageDraw.Draw(shadow)
    sd.ellipse((165,780,940,1050),fill=(0,0,0,65))
    im=Image.alpha_composite(im.convert("RGBA"),shadow.filter(ImageFilter.GaussianBlur(30))).convert("RGB"); d=ImageDraw.Draw(im)
    if topic=="AI":
        cube(180,790,360,145,45,light,accent,ink)
        for j in range(4):
            cube(315,745-j*65,225,88,40,light,accent,ink)
        for j in range(5):
            x=260+j*135
            d.line((x,875,x,925,x+45,950),fill=accent,width=5)
            d.ellipse((x+36,941,x+54,959),fill=accent)
        d.text((75,1010),"COMPUTE  /  MEMORY  /  DECISION",font=font(23),fill=ink)
    else:
        cube(140,805,400,150,35,light,accent,ink)
        for x,y0,z in [(220,760,110),(390,695,175),(560,765,130),(460,855,90)]:
            cube(x,y0,110,48,z,light,accent,ink)
            d.line((x+110,y0+48,x+110,y0+48+z),fill=bg,width=5)
        d.text((75,1010),"PRODUCT  /  DEMAND  /  MARGIN",font=font(23),fill=ink)
    y=1080
    for line in wrapped(d,subtitle,936,font(37,False)):
        d.text((72,y),line,font=font(37,False),fill=ink); y+=48
    if y>1240: raise ValueError("Subtitle exceeds safe layout")
    d.line((72,1250,1008,1250),fill=ink,width=2)
    d.text((72,1275),"WHERE AI MEETS BUSINESS",font=font(24),fill=ink)
    path.parent.mkdir(parents=True,exist_ok=True)
    im.save(path,optimize=True)

def make_video(poster, output):
    """Combine animated branded image with an original 4.8-second sonic logo."""
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="thetechnoz-audio-") as folder:
        wav_path=Path(folder)/"original-brand-sound.wav"
        build_original_audio(wav_path)
        command=[
            "ffmpeg","-hide_banner","-loglevel","error","-y",
            "-loop","1","-framerate","30","-i",str(poster),
            "-i",str(wav_path),
            "-filter_complex",
            "[0:v]zoompan=z='min(zoom+0.00024,1.045)':d=144:s=720x1280:fps=30,"
            "format=yuv420p[v]",
            "-map","[v]","-map","1:a","-frames:v","144",
            "-c:v","libx264","-preset","veryfast","-crf","24","-r","30",
            "-c:a","aac","-b:a","128k","-ar","48000","-ac","2",
            "-t","4.8","-movflags","+faststart",str(output)]
        subprocess.run(command,check=True)
    subprocess.run(["ffprobe","-v","error","-show_entries",
                    "stream=codec_type,codec_name:format=duration",
                    "-of","json",str(output)],check=True,stdout=subprocess.DEVNULL)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--day-offset",type=int,default=0)

    args=ap.parse_args()
    target=datetime.now(PKT).date()+timedelta(days=args.day_offset)
    queue=json.loads(QUEUE.read_text(encoding="utf-8"))
    history=queue.get("posts",[])
    # Never use modular arithmetic to recycle TOPICS. The queue is our
    # permanent historical audit even after old media assets are cleaned up.
    check_queue(history)
    datekey=target.isoformat()
    used={headline(p) for p in history}
    ids={p.get("id") for p in history}
    pending=[]
    # Never generate the legacy 4.8-second Reel; separate animated workflow owns Reels.
    first_category="AI" if target.toordinal()%2==0 else "Amazon PL"
    slots=[(11,"image",Path(f"assets/daily-{datekey}.png"),first_category)]
    for hour,kind,path,category in slots:
        ident=f"{datekey}-{kind}"
        if ident in ids:
            print(f"Already queued {ident}; not generating again")
            continue
        candidates=[t for t in TOPICS if t[0]==category and normalized(t[1]) not in used]
        if not candidates:
            raise RuntimeError(f"CONTENT_EXHAUSTED: no unused {category} topics for {kind}. "
                               "No post prepared. Add and review original topics before publishing.")
        t=candidates[0]
        used.add(normalized(t[1]))
        when=datetime.combine(target,daytime(hour),PKT).astimezone(timezone.utc)
        topic,hook,subtitle,body=t
        caption=(f"{hook}\n\n{body}\n\nTheTechnoz Solutions — Where AI Meets Business.\n\n"
                 "#TheTechnozSolutions #ArtificialIntelligence #AmazonPrivateLabel #AIAutomation #Ecommerce")
        caption=decorate(caption,topic)
        entry={"id":ident,"kind":kind,"scheduled_at":when.isoformat().replace("+00:00","Z"),
               "image_url":RAW+str(path) if kind=="image" else None,
               "video_url":RAW+str(path) if kind=="reel" else None,
               "path":str(path),"caption":caption,"topic_category":topic,
               "platforms":["facebook","instagram"]}
        validate_unique(entry,history+[record for record,_ in pending])
        pending.append((entry,t))
    if not pending:
        print("All requested slots already queued. No new items or duplicates.")
        return
    # Validate all entries before expensive rendering or changing the queue.
    for entry,t in pending:
        path=ROOT/entry["path"]
        create_poster(path,*t[:3],square=True)
        queue["posts"].append(entry)
    check_queue(queue["posts"])
    QUEUE.write_text(json.dumps(queue,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Prepared {len(pending)} strictly unique posts for {target}; no topic reuse.")

if __name__=="__main__":
    main()
