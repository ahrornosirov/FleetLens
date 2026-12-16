"""Make the poster charts and annotated photos. Run with training/.venv/bin/python."""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
ROOT=Path(__file__).resolve().parents[3]  # repository root
OUT=Path(__file__).resolve().parent/'img'
IMG=ROOT/'training/data/pti_nov23/images'
D=json.load(open(Path(__file__).with_name('data')/'live_test_FIX-CHECK-1.json'))
L=json.load(open(ROOT/'training/data/pti_nov23/draft_labels_claude.json'))['labels']
NAVY,TEAL,ORANGE,GREY,INK='#1B3A5C','#1F7A8C','#D9692B','#B9C2CC','#33414E'
plt.rcParams.update({'font.family':'Helvetica Neue','font.size':11,'axes.edgecolor':'#9AA5B1','axes.labelcolor':INK,'xtick.color':INK,'ytick.color':INK})

# Chart A: before / after the fixes
labels=['False alerts\n(of 126)','Clean panels\nflagged (of 31)','Wide shots to\ndetector (of 25)','Retake hints on\npoor photos (of 25)','Real defects\nfound (of 18)']
before=[27,14,22,0,8]; after=[9,4,7,10,8]
fig,ax=plt.subplots(figsize=(5.4,2.5),dpi=260)
import numpy as np
x=np.arange(len(labels)); w=.36
b1=ax.bar(x-w/2,before,w,color=GREY,label='Before fixes'); b2=ax.bar(x+w/2,after,w,color=TEAL,label='After fixes')
for bars in (b1,b2):
    for b in bars: ax.text(b.get_x()+b.get_width()/2,b.get_height()+.5,str(int(b.get_height())),ha='center',va='bottom',fontsize=10,color=INK)
ax.set_xticks(x,labels,fontsize=7.9); ax.set_ylabel('photos'); ax.set_ylim(0,31)
ax.spines[['top','right']].set_visible(False); ax.grid(axis='y',color='#E3E8EE',lw=.7); ax.set_axisbelow(True)
ax.legend(frameon=False,ncol=2,loc='upper right',fontsize=9.5)
fig.tight_layout(); fig.savefig(OUT/'chart_before_after.png'); plt.close(fig)

# Chart B: what gets caught, by defect type
types=[('Tire cracking',6,11),('Tire cut / chunk',1,2),('Tire tread wear',0,3),('Body dent',0,2),('Body scratch',0,1),('Torn mudflap',0,2)]
fig,ax=plt.subplots(figsize=(3.3,2.5),dpi=260)
y=np.arange(len(types))[::-1]
vals=[a/b*100 for _,a,b in types]
ax.barh(y,[100]*len(types),color='#EEF1F4',height=.62)
ax.barh(y,vals,color=[TEAL if v>0 else ORANGE for v in vals],height=.62)
for yy,(n,a,b),v in zip(y,types,vals): ax.text(max(v,0)+3,yy,f'{a}/{b}',va='center',fontsize=10,color=INK)
ax.set_yticks(y,[t[0] for t in types],fontsize=9.5); ax.set_xlim(0,110); ax.set_xlabel('labeled defects found (%)',fontsize=9.5)
ax.spines[['top','right','left']].set_visible(False); ax.tick_params(axis='y',length=0)
fig.tight_layout(); fig.savefig(OUT/'chart_by_type.png'); plt.close(fig)

# Annotated photos
font=ImageFont.truetype('/System/Library/Fonts/HelveticaNeue.ttc',30,index=1)
by={p['original_name']:p for p in D['photos']}
def photo(name):
    return ImageOps.exif_transpose(Image.open(IMG/name)).convert('RGB')
def box(d,im,b,color,width=7,dash=False,text=None,below=False):
    W,H=im.size; x1,y1,x2,y2=b[0]*W,b[1]*H,b[2]*W,b[3]*H
    if dash:
        step=26
        for (ax_,ay,bx,by_) in [(x1,y1,x2,y1),(x2,y1,x2,y2),(x2,y2,x1,y2),(x1,y2,x1,y1)]:
            n=int(max(abs(bx-ax_),abs(by_-ay))/step)+1
            for i in range(0,n,2):
                t0,t1=i/n,min(1,(i+1)/n); d.line([(ax_+(bx-ax_)*t0,ay+(by_-ay)*t0),(ax_+(bx-ax_)*t1,ay+(by_-ay)*t1)],fill=color,width=width)
    else: d.rectangle([x1,y1,x2,y2],outline=color,width=width)
    if text:
        tw=d.textlength(text,font=font); ty=y2+4 if below else max(0,y1-42)
        d.rectangle([x1,ty,x1+tw+16,ty+40],fill=color); d.text((x1+8,ty+4),text,fill='white',font=font)
def crop(im,c): W,H=im.size; return im.crop((int(c[0]*W),int(c[1]*H),int(c[2]*W),int(c[3]*H)))
def save(im,name,c=None,size=900):
    if c: im=crop(im,c)
    im.thumbnail((size,size)); im.save(OUT/name,quality=88)
LBL=(255,196,0); DET=(232,72,60); OK=(31,170,120)
# 022: clean panel, rivet rows flagged
im=photo('pti_022.png'); d=ImageDraw.Draw(im)
for i,det in enumerate(by['pti_022.png']['body_check']['detections']): box(d,im,det['box'],DET,5,text=f"{det['confidence']:.2f}",below=bool(i))
save(im,'fail_panel_clean.jpg',(0.18,0.20,0.80,0.56))
# 082: real corner damage; detector box lands beside it
im=photo('pti_082.png'); d=ImageDraw.Draw(im)
for df in L['pti_082.png']['defects']: box(d,im,df['box'],LBL,7,dash=True,text='labeled damage')
for det in by['pti_082.png']['body_check']['detections']: box(d,im,det['box'],DET,6,text=f"scratch {det['confidence']:.2f}")
save(im,'fail_panel_real.jpg',(0.0,0.38,0.85,1.0))
# 104: cracked tread caught
im=photo('pti_104.png'); d=ImageDraw.Draw(im)
for t in by['pti_104.png']['tire_check']['tires']: box(d,im,t['box'],DET if t['status']=='possible_damage' else OK,7,text=f"damage {t['score']:.2f}" if t['status']=='possible_damage' else None)
save(im,'tire_caught.jpg',(0,0,1,1),700)
# 099: worn shoulders missed
im=photo('pti_099.png'); d=ImageDraw.Draw(im)
for df in L['pti_099.png']['defects']: box(d,im,df['box'],LBL,7,dash=True,text='labeled: worn shoulders')
for t in by['pti_099.png']['tire_check']['tires']: box(d,im,t['box'],OK,5)
save(im,'tire_missed.jpg',(0.05,0.05,0.95,0.98),700)
print(sorted(p.name for p in OUT.iterdir()))
