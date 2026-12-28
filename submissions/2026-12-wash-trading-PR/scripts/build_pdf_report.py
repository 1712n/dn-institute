"""Create the submission PDF from the final reports and their original figures."""
import argparse
import html
import re
from datetime import date
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle,getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,PageBreak,Table,TableStyle,Image,KeepTogether

ROOT=Path(__file__).resolve().parents[1]
WIDTH=A4[0]-38*mm
INK=colors.HexColor('#242424');MUTED=colors.HexColor('#606060');LINE=colors.HexColor('#dddddd')

def inline(s):
    s=html.escape(s)
    s=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',lambda m:f'<link href="{m[2]}" color="#355e50">{m[1]}</link>' if m[2].startswith('https://') else m[1],s)
    s=re.sub(r'\*\*([^*]+)\*\*',r'<b>\1</b>',s)
    s=re.sub(r'`([^`]+)`',r'<font name="Courier" size="8">\1</font>',s)
    return s

def styles():
    base=getSampleStyleSheet()
    result={}
    for name,size,leading,space in [('body',10,14.5,8),('small',8.5,12,7),('h1',21,26,15),('h2',14,19,10),('h3',11.5,16,8),('caption',8.5,12,12)]:
        result[name]=ParagraphStyle(name,fontName='Helvetica-Bold' if name.startswith('h') else 'Helvetica',fontSize=size,leading=leading,textColor=MUTED if name in ['small','caption'] else INK,spaceAfter=space,spaceBefore=10 if name.startswith('h') else 0,keepWithNext=name.startswith('h'),splitLongWords=True,alignment=TA_LEFT)
    result['cover']=ParagraphStyle('cover',parent=result['h1'],fontSize=32,leading=36,spaceAfter=20)
    result['lead']=ParagraphStyle('lead',parent=result['body'],fontSize=13,leading=19,spaceAfter=19)
    result['table']=ParagraphStyle('table',parent=result['small'],fontSize=8,leading=11,spaceAfter=0)
    return result

def parse_report(path,sty):
    lines=path.read_text(encoding='utf-8').splitlines();story=[];paragraph=[];i=0
    def flush():
        if paragraph:
            story.append(Paragraph(inline(' '.join(paragraph)),sty['body']));paragraph.clear()
    while i<len(lines):
        line=lines[i].strip()
        if not line:flush();i+=1;continue
        if i==0 and line.startswith('# '):i+=1;continue
        if line.startswith('By Pierandrea Rollo.'):i+=1;continue
        if line.startswith('|'):
            flush();rows=[]
            while i<len(lines) and lines[i].strip().startswith('|'):
                cells=[s.strip() for s in lines[i].strip().strip('|').split('|')]
                if not all(re.fullmatch(r'[:\- ]+',s) for s in cells):rows.append(cells)
                i+=1
            count=len(rows[0]);widths=[WIDTH/count]*count
            if count==3:widths=[WIDTH*.23,WIDTH*.40,WIDTH*.37]
            if count==6:widths=[WIDTH*x for x in [.25,.10,.14,.15,.12,.24]]
            table=Table([[Paragraph(inline(c),sty['table']) for c in row] for row in rows],colWidths=widths,repeatRows=1,hAlign='LEFT')
            table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#f1f2f1')),('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,0),.7,LINE),('LINEBELOW',(0,1),(-1,-1),.35,LINE),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),8),('BOTTOMPADDING',(0,0),(-1,-1),8)]))
            story.extend([table,Spacer(1,10)]);continue
        image=re.fullmatch(r'!\[([^\]]*)\]\(([^)]+)\)',line)
        if image:
            flush();source=(path.parent/image[2]).resolve()
            if source.suffix=='.svg':source=source.with_suffix('.png')
            if not source.is_file():
                candidates=[ROOT/'outputs'/folder/'figures'/source.name for folder in ['investigation','extended']]
                source=next((p for p in candidates if p.is_file()),source)
            if not source.is_file():raise FileNotFoundError(source)
            obj=Image(str(source));scale=min(WIDTH/obj.imageWidth,175*mm/obj.imageHeight)
            obj.drawWidth=obj.imageWidth*scale;obj.drawHeight=obj.imageHeight*scale
            story.append(KeepTogether([Spacer(1,5),obj,Spacer(1,5),Paragraph(inline(image[1]),sty['caption'])]));i+=1;continue
        if line.startswith('#'):
            flush();level=len(line)-len(line.lstrip('#'));story.append(Paragraph(inline(line.lstrip('#').strip()),sty['h2' if level==2 else 'h3']));i+=1;continue
        if line.startswith('- '):flush();story.append(Paragraph('- '+inline(line[2:]),sty['body']));i+=1;continue
        paragraph.append(line);i+=1
    flush();return story

def build(target,site_url=None):
    sty=styles();target.parent.mkdir(parents=True,exist_ok=True)
    doc=SimpleDocTemplate(str(target),pagesize=A4,rightMargin=19*mm,leftMargin=19*mm,topMargin=22*mm,bottomMargin=20*mm,title='Potential wash trading: investigation report',author='Pierandrea Rollo',subject='Investigation for DN Institute challenge 1236',pageCompression=1)
    story=[Spacer(1,9*mm),Paragraph('TRADE REVIEW / CHALLENGE 1236',sty['small']),Spacer(1,12*mm),Paragraph('Potential wash trading.<br/>Findings and evidence.',sty['cover']),Paragraph('An investigation of one week of trading, with reproducible checks and source-linked evidence.',sty['lead']),Paragraph('Pierandrea Rollo | December 2026',sty['body']),Paragraph('<link href="https://pierandrea.io" color="#355e50">pierandrea.io</link>',sty['small']),Spacer(1,12*mm)]
    for title,text in [
        ('Is anything suspicious?','Yes. Ten accounts repeatedly trade with one another, while a separate pair, 58 and 8240, repeatedly reverses equal quantities on a roughly five-minute schedule.'),
        ('What should be investigated?','Prioritize those two cases. Review 3044 and 10228 for related timing, account 5487 for repeated trading behavior, and account 1997 for source-data issues.'),
        ('How strong is the conclusion?','The trading patterns are well supported. Common ownership and manipulative intent are not established. No volume is classified as confirmed wash trading.')]:
        story.extend([Paragraph(title,sty['h3']),Paragraph(text,sty['body'])])
    story.extend([Spacer(1,7*mm),Paragraph('Scope: 634,866 trades | 10,631 account IDs | 21-27 September 2026',sty['small']),Paragraph('One trading pair. Assets, exchange and source timezone are unspecified. Trade quantities must not be interpreted as actual account balances.',sty['small'])])
    if site_url:story.append(Paragraph(f'Interactive investigation: <link href="{html.escape(site_url)}" color="#355e50">{html.escape(site_url)}</link>',sty['small']))
    else:story.append(Paragraph('The companion website and complete code are included in the repository submission.',sty['small']))
    story.extend([PageBreak(),Paragraph('Main investigation',sty['h1'])]);story.extend(parse_report(ROOT/'docs/investigation.en.md',sty))
    story.extend([PageBreak(),Paragraph('Additional analysis',sty['h1'])]);story.extend(parse_report(ROOT/'docs/extended-analysis.en.md',sty))
    story.extend([Spacer(1,8*mm),Paragraph('Reproduction and disclosure',sty['h2']),Paragraph('The repository submission includes the findings CSV, reports, supporting tables, source code and pinned dependencies. Run scripts/reproduce.py with the original challenge CSV to regenerate all 20 research stages and compare the findings with the submitted file. Research, implementation and writing were developed with AI assistance. Methodological influences are attributed in the reports.',sty['body'])])
    def decorate(canvas,doc):
        canvas.saveState();canvas.setStrokeColor(LINE);canvas.setLineWidth(.5);canvas.line(19*mm,15*mm,A4[0]-19*mm,15*mm)
        canvas.setFont('Helvetica',8);canvas.setFillColor(MUTED);canvas.drawString(19*mm,10.5*mm,'Trade Review | Pierandrea Rollo');canvas.drawRightString(A4[0]-19*mm,10.5*mm,str(doc.page));canvas.restoreState()
    doc.build(story,onFirstPage=decorate,onLaterPages=decorate)
    print(f'PDF report: {target} ({target.stat().st_size:,} bytes)')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=ROOT/'reports/Trade_Review_Pierandrea_Rollo.pdf');p.add_argument('--site-url');args=p.parse_args();build(args.out,args.site_url)
