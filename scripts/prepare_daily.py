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
    """Editorial portrait layouts; stable palette selection, no repeated blue template."""
    import hashlib
    w,h = (1080,1350) if square else (720,1280)
    seed=int(hashlib.sha256(hook.encode()).hexdigest()[:8],16)
    palettes=[
        ("#F4EFE5","#172923","#B74427","#DED8C9"),
        ("#20201E","#F5F1E8","#EAC54F","#383833"),
        ("#E9E6F5","#282044","#6244AA","#D5CDEB"),
        ("#F1F4EC","#18392D","#26785C","#D8E5D7"),
        ("#F8E9E3","#42231E","#B74737","#EDD0C4"),
    ]
    bg,ink,accent,muted=palettes[seed%len(palettes)]
    im=Image.new("RGB",(w,h),bg); draw=ImageDraw.Draw(im)
    scale=w/1080
    def S(n): return int(n*scale)
    m=S(76)
    draw.rectangle((m,S(75),m+S(58),S(85)),fill=accent)
    draw.text((m,S(110)),"THETECHNOZ SOLUTIONS",font=font(S(29)),fill=ink)
    draw.line((m,S(175),w-m,S(175)),fill=ink,width=max(1,S(2)))
    draw.text((m,S(218)),topic.upper()+" / FIELD NOTES",font=font(S(26)),fill=accent)
    y=S(300)
    size=S(88)
    while size>S(48):
        lines=wrapped(draw,hook,w-2*m,font(size))
        if len(lines)*int(size*1.18)<S(430): break
        size-=S(4) or 1
    for line in wrapped(draw,hook,w-2*m,font(size)):
        draw.text((m,y),line,font=font(size),fill=ink)
        y+=int(size*1.18)
    y+=S(45)
    draw.line((m,y,m+S(115),y),fill=accent,width=max(1,S(7)))
    y+=S(35)
    for line in wrapped(draw,subtitle,w-2*m,font(S(42),False)):
        draw.text((m,y),line,font=font(S(42),False),fill=ink)
        y+=S(56)
    footer=h-S(155)
    if y>footer-S(30): raise ValueError("Editorial text exceeds safe layout")
    draw.rectangle((m,footer,w-m,footer+S(3)),fill=ink)
    draw.text((m,footer+S(30)),"WHERE AI MEETS BUSINESS",font=font(S(25)),fill=ink)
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
