"""Render the generated technical report to a paginated PDF."""
from pathlib import Path
from html import escape
import re
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, LongTable, Paragraph, SimpleDocTemplate, TableStyle
from PIL import Image as PILImage
from matplotlib import get_data_path

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'reports/technical_report.md'
TARGET=ROOT/'output/pdf/LUMEN_AI_Forecasting_Technical_Report.pdf'
W,H=landscape(A4)
INK=colors.HexColor('#172638')
ACCENT=colors.HexColor('#00776D')
MARGIN=43
WIDTH=W-2*MARGIN
fonts=Path(get_data_path())/'fonts/ttf'
pdfmetrics.registerFont(TTFont('LumenSans',str(fonts/'DejaVuSans.ttf')))
pdfmetrics.registerFont(TTFont('LumenSansBold',str(fonts/'DejaVuSans-Bold.ttf')))
pdfmetrics.registerFontFamily('LumenSans',normal='LumenSans',bold='LumenSansBold')
STYLES={
    'title':ParagraphStyle('Title',fontName='Helvetica-Bold',fontSize=30,leading=34,spaceAfter=18,textColor=INK,keepWithNext=True),
    'heading':ParagraphStyle('Heading',fontName='Helvetica-Bold',fontSize=16,leading=21,spaceBefore=14,spaceAfter=7,textColor=ACCENT,keepWithNext=True),
    'sub':ParagraphStyle('Sub',fontName='Helvetica-Bold',fontSize=12,leading=16,spaceBefore=9,spaceAfter=6,textColor=INK,keepWithNext=True),
    'body':ParagraphStyle('Body',fontSize=10,leading=13,spaceAfter=7,textColor=INK),
    'cell':ParagraphStyle('Cell',fontSize=8,leading=10,textColor=INK),
    'header':ParagraphStyle('Header',fontSize=8,leading=10,fontName='Helvetica-Bold',textColor=colors.white),
}
for style in STYLES.values():
    style.fontName='LumenSansBold' if style.fontName=='Helvetica-Bold' else 'LumenSans'

def paragraph(line,style):
    line=escape(line.replace('—','-').replace('_',' '),quote=False)
    line=re.sub(r'\*\*(.+?)\*\*',r'<b>\1</b>',line)
    return Paragraph(line,STYLES[style])

def decorate(canvas,doc):
    canvas.setStrokeColor(colors.HexColor('#D9E5E8'))
    canvas.line(MARGIN,32,W-MARGIN,32)
    canvas.setFillColor(INK)
    canvas.setFont('LumenSans',8)
    canvas.drawString(MARGIN,18,'LUMEN  /  LOAD FORECASTING RESEARCH')
    canvas.drawRightString(W-MARGIN,18,str(doc.page))

def export():
    lines=SOURCE.read_text(encoding='utf-8').splitlines()
    flow=[]
    idx=0
    while idx<len(lines):
        line=lines[idx].strip()
        idx+=1
        if not line:
            continue
        if line.startswith('|'):
            rows=[]
            while True:
                items=[x.strip() for x in line.strip('|').split('|')]
                if any(set(x)-{'-',':'} for x in items):
                    rows.append(items)
                if idx==len(lines) or not lines[idx].startswith('|'):
                    break
                line=lines[idx]
                idx+=1
            cells=[[paragraph(cell,'header' if not i else 'cell') for cell in row] for i,row in enumerate(rows)]
            lengths=[max(len(row[k]) for row in rows) for k in range(len(rows[0]))]
            weights=[max(9,min(25,n)) for n in lengths]
            table=LongTable(cells,colWidths=[WIDTH*n/sum(weights) for n in weights],repeatRows=1,spaceAfter=9)
            table.setStyle(TableStyle([
                ('BACKGROUND',(0,0),(-1,0),INK),('VALIGN',(0,0),(-1,-1),'TOP'),
                ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#EDF5F5')]),
                ('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)
            ]))
            flow.append(table)
        elif line.startswith('!['):
            image=SOURCE.parent/re.search(r'\(([^)]+)\)',line).group(1)
            with PILImage.open(image) as picture:
                w,h=picture.size
            scale=min((WIDTH-5)/w,425/h)
            item=Image(str(image),width=w*scale,height=h*scale,hAlign='CENTER')
            item.spaceAfter=12
            flow.append(item)
        elif line.startswith('#'):
            marker,_,leaf=line.partition(' ')
            flow.append(paragraph(leaf,{'#':'title','##':'heading','###':'sub'}[marker]))
        else:
            flow.append(paragraph(line,'body'))
    TARGET.parent.mkdir(parents=True,exist_ok=True)
    doc=SimpleDocTemplate(str(TARGET),pagesize=(W,H),title='LUMEN AI Load Forecasting',
                          leftMargin=MARGIN,rightMargin=MARGIN,topMargin=34,bottomMargin=42)
    doc.build(flow,onFirstPage=decorate,onLaterPages=decorate)
    print(TARGET)

if __name__=='__main__':
    export()

