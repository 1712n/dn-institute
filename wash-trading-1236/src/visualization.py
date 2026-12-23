from pathlib import Path
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

INK, GRAY, GREEN, GOLD = "#142F46","#496579","#007C76","#B94B22"


def plot(root):
    def read(name):
        return pd.read_csv(root/"findings"/(name+".csv"))

    def label(x,y,text,size=24,color=INK,anchor="la",bold=False):
        file = "arialbd.ttf" if bold else "arial.ttf"
        font = ImageFont.truetype(file,size) if Path("C:/Windows/Fonts",file).exists() else ImageFont.load_default(size)
        draw.text((x,y),str(text),font=font,fill=color,anchor=anchor)

    def heading(num,title,subtitle):
        im = Image.new("RGB",(1600,940),"white")
        nonlocal draw
        draw = ImageDraw.Draw(im)
        label(70,48,"EXECUTION SURVEILLANCE    /    "+num,22,GREEN,bold=True)
        label(70,92,title,47,bold=True)
        label(70,163,subtitle,27,GRAY)
        return im

    draw = None
    s = read("clock_slots")
    im = heading("01","The pair appears more often on a busy tape",
                 "58 and 8240   /   Share of five-minute marks with a bilateral execution, 24–25 September")
    cats = pd.cut(s.events_12,[-1,0,1,2,4,9,float("inf")],labels=["0","1","2","3–4","5–9","10+"])
    for k,(key,v) in enumerate(s.groupby(cats,observed=False)):
        y = 268+k*91
        label(164,y,key,30,anchor="rm",bold=True)
        draw.rectangle((208,y-24,1208,y+24),"#E9EFF3")
        if v.present.sum():
            draw.rectangle((208,y-24,208+1000*v.present.mean(),y+24),GREEN)
        label(1240,y,f"{v.present.mean():.1%}",31,anchor="lm",bold=True)
        label(1510,y,f"{v.present.sum()} / {len(v)}",25,GRAY,"rm")
    label(208,822,"Distinct timestamps from unrelated accounts within ±12 seconds of the mark",27,bold=True)
    label(208,871,"Bars span 0–100%. Counts show occupied marks / available marks.",24,GRAY)
    im.save(root/"figures/clock.png")

    p = read("suspicious_account_pairs").query("lo != 58")
    ids = sorted(set(p.lo)|set(p.hi))
    im = heading("02","Ten accounts form a complete trading network",
                 "Each cell shows the column counterparty’s share of the row account’s full-week base turnover.")
    for i,a in enumerate(ids):
        label(228,300+60*i,a,25,anchor="rm",bold=True)
        label(310+120*i,236,a,25,anchor="mm",bold=True)
        for j,b in enumerate(ids):
            x,y = 310+120*j,300+60*i
            if a==b:
                draw.rectangle((x-58,y-28,x+58,y+28),"#EFF3F6")
                continue
            r = p[(p.lo==min(a,b))&(p.hi==max(a,b))].iloc[0]
            v = r.lo_share if a<b else r.hi_share
            f = min(1,v/.19)
            draw.rectangle((x-58,y-28,x+58,y+28),tuple(int(u*(1-f)+w*f) for u,w in zip((237,247,245),(0,93,91))))
            label(x,y,f"{v:.1%}",23,"white" if f>.64 else INK,"mm")
    label(250,895,"Darker shading indicates greater dependence. The remaining turnover is external.",23,GRAY)
    im.save(root/"figures/network.png")

    h = read("market_h")
    h.index = pd.to_datetime(h.time)
    h = h.asfreq("h")
    im = heading("03","Market activity varies sharply across the week",
                 "Hourly last price (quote per base) and executed quantity (thousands of base units), September 2026")
    for vals,top,low,high,step in [(h["last"],260,8,11,1),(h.base/1000,590,0,
            (int(h.base.max()/300000)+1)*300,300)]:
        def ypos(v):
            return top+225*(high-v)/(high-low)
        for tick in range(low,high+1,step):
            y = ypos(tick)
            draw.line((155,y,1500,y),"#DCE5EA",2)
            label(135,y,tick,22,GRAY,"rm")
        coords = [(155+(i+.5)*8,ypos(v)) for i,v in enumerate(vals)]
        if low:
            for first,second in zip(coords,coords[1:]):
                if pd.notna(first[1]) and pd.notna(second[1]):
                    draw.line([first,second],INK,5)
        else:
            for x,y in coords:
                if pd.notna(y):
                    draw.rectangle((x-3,y,x+3,815),GREEN)
        for i in h.index.get_indexer(h.index[h.time.isna()]):
            x = 159+i*8
            draw.line((x,top,x,top+225),GOLD,3)
    label(155,215,"PRICE",21,INK,bold=True)
    label(155,542,"BASE VOLUME  /  1,000",21,GREEN,bold=True)
    for i in range(7):
        label(251+192*i,862,f"Sep {21+i}",25,GRAY,"mm")
    label(1490,904,"Orange line = no reported trades in the hour",21,GOLD,"rm")
    im.save(root/"figures/market.png")
