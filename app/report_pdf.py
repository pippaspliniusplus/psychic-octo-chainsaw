# SPDX-License-Identifier: GPL-3.0-or-later
"""Dependency-free, local A4 PDF renderer for the existing health report payloads.

PDF 1.4 with vector paths and standard Helvetica/WinAnsi text; no browser,
external commands, embedded user files, or network dependencies.
"""
import datetime as dt
import math
import re
import textwrap
import zlib

W,H=595,842
M=42
INK=(.10,.19,.25); MUTED=(.30,.38,.43); TEAL=(.04,.38,.34)
RULE=(.84,.89,.90); PALE=(.95,.97,.97)
RED=(.65,.18,.24); BLUE=(.10,.36,.60)
PALETTE=[(.20,.43,.48),(.70,.27,.32),(.72,.45,.12),(.42,.34,.65),
         (.13,.51,.36),(.30,.48,.68),(.62,.35,.60),(.50,.45,.30),
         (.27,.55,.57),(.49,.54,.56),(.55,.28,.18),(.30,.39,.61)]
TRANS=str.maketrans({'₂':'2','₁':'1','₀':'0','₃':'3','→':' to ','↑':'up ',
                     '–':'-','—':'-','‑':'-','−':'-','≤':'<=','≥':'>=','…':'...','✓':'yes',
                     ' ':' ',' ':' ','\u00a0':' '})

def clean(s):
    return str(s).translate(TRANS).encode('cp1252','replace').decode('cp1252').replace('\n',' ').replace('\r',' ')

def literal(s):
    """All input as escaped literal bytes (no executable PDF syntax)."""
    return '('+''.join(chr(b) if 32<=b<127 and b not in (40,41,92) else '\\%03o'%b
                       for b in clean(s).encode('cp1252'))+')'

def num(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)

def n(v,de=False):
    if not num(v): return "—"
    if v==round(v): s=str(int(v))
    else:
        digits=5 if abs(v)<.01 else 3 if abs(v)<1 else 2
        s=f'{v:.{digits}f}'.rstrip('0').rstrip('.')
    return s.replace('.',',') if de else s

def stamp(v):
    if num(v):
        try:return dt.datetime.fromtimestamp(v).strftime('%Y-%m-%d %H:%M')
        except (OverflowError, OSError, ValueError):return ''
    return str(v or '').replace('T',' ')

def color(v,default=TEAL):
    if isinstance(v,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',v):
        rgb=tuple(int(v[i:i+2],16)/255 for i in (1,3,5))
        # Print with enough contrast on white; use consistent color hues.
        return tuple(x*.67 for x in rgb)
    return default

def rgb(c):return ' '.join(f'{v:.4f}' for v in c)
def coord(v):return f'{v:.3f}'
def width(s,size):return len(clean(s))*size*.60 # conservative for Helvetica body copy

class Canvas:
    def __init__(self): self.ops=[]
    def cmd(self,s):self.ops.append(s)
    def text(self,x,y,s,size=10,bold=False,c=INK,align='left'):
        if align=='right': x-=width(s,size)
        elif align=='center': x-=width(s,size)/2
        self.cmd(f'BT /F{2 if bold else 1} {size} Tf {rgb(c)} rg 1 0 0 1 {coord(x)} {coord(H-y)} Tm {literal(s)} Tj ET')
    def line(self,x,y,x2,y2,c=RULE,w=.7):
        self.cmd(f'{rgb(c)} RG {w} w {coord(x)} {coord(H-y)} m {coord(x2)} {coord(H-y2)} l S')
    def rect(self,x,y,w,h,fill=PALE,stroke=None):
        if w<0 or h<0:return
        self.cmd(f'{rgb(fill)} rg '+(f'{rgb(stroke)} RG .6 w ' if stroke else '')+
                 f'{coord(x)} {coord(H-y-h)} {coord(w)} {coord(h)} re '+('B' if stroke else 'f'))
    def dot(self,x,y,c=TEAL,r=1.6):
        # Small vector square for an actual observation, no interpolated values.
        self.rect(x-r,y-r,2*r,2*r,c)
    def stream(self):return '\n'.join(self.ops).encode('ascii')

def pdf(pages,title):
    objects=[b'<< /Type /Catalog /Pages 2 0 R >>',b'',
             b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
             b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>']
    kids=[]
    for page in pages:
        page_id=len(objects)+1; stream_id=page_id+1;kids.append(f'{page_id} 0 R')
        objects.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {W} {H}] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {stream_id} 0 R >>'.encode())
        data=zlib.compress(page.stream(),9)
        objects.append(f'<< /Length {len(data)} /Filter /FlateDecode >>\nstream\n'.encode()+data+b'\nendstream')
    objects[1]=f'<< /Type /Pages /Count {len(kids)} /Kids [{" ".join(kids)}] >>'.encode()
    objects.append(f'<< /Title {literal(title)} /Creator (openExpress-UT) /Producer (openExpress-UT PDF) >>'.encode())
    raw=bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n'); offsets=[0]
    for i,ob in enumerate(objects,1):
        offsets.append(len(raw));raw.extend(f'{i} 0 obj\n'.encode()+ob+b'\nendobj\n')
    xref=len(raw)
    raw.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
    for i in offsets[1:]:raw.extend(f'{i:010d} 00000 n \n'.encode())
    raw.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R /Info {len(objects)} 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    return bytes(raw)

class Document:
    def __init__(self,mode,start,end,de=False):
        self.de=de; self.mode=mode;self.start=start;self.end=end
        self.caption=start if start==end else start+' - '+end
        names={'day':('Daily health report','Tagesgesundheitsbericht'),
               'week':('Weekly health report','Wöchentlicher Gesundheitsbericht'),
               'month':('Monthly health report','Monatlicher Gesundheitsbericht'),
               'year':('Annual health report','Jährlicher Gesundheitsbericht')}
        self.title=self.t(*names[mode]);self.pages=[];self.section_name='';self.pending_heading=''
        self.new_page()
    def t(self,en,de):return de if self.de else en
    def new_page(self):
        self.c=Canvas();self.pages.append(self.c);self.y=102
        self.c.rect(M,36,38,5,TEAL)
        self.c.text(M,57,'openExpress-UT',11,True,TEAL)
        self.c.text(M,79,self.title,22,True)
        self.c.text(M,94,self.caption,10,False,MUTED)
        self.c.line(M,105,W-M,105)
        self.y=121
        if self.section_name:
            self.c.text(M,self.y,self.section_name+' '+self.t('(continued)','(Fortsetzung)'),11,True,TEAL)
            self.y+=20
    def room(self,h):
        if self.y+h>H-53:self.new_page()
    def wrapped(self,text,size=10,limit=W-2*M-12):
        return textwrap.wrap(clean(text),width=max(10,int(limit/(size*.60))),break_long_words=True,break_on_hyphens=False) or ['']
    def paragraph(self,text,size=10,c=MUTED):
        if self.pending_heading:
            self.room(210);self.draw_heading()
        lines=self.wrapped(text,size)
        for line in lines:
            self.room(size+5);self.c.text(M,self.y,line,size,False,c);self.y+=size+4
        self.y+=5
    def heading(self,label):
        self.section_name='';self.pending_heading=label
    def draw_heading(self):
        if self.pending_heading:
            self.section_name=self.pending_heading;self.pending_heading=''
            self.c.text(M,self.y,self.section_name,13,True,TEAL);self.y+=20
    def unit(self,u):
        return {'steps':'Schritte','days':'Tage','years':'Jahre','count':'Anzahl',
                'load':'Belastung','score':'Punkte','breaths/min':'Atemzüge/min','floors':'Etagen'}.get(u,u) if self.de else u
    def value_lines(self,m):
        z=m.get('measured') or {};u=self.unit(m.get('unit','')); mode=m.get('mode','')
        t=self.t; f=lambda v:n(v,self.de)
        bits=[]
        def value(key,en,de,unit=True):
            if num(z.get(key)):
                bits.append(t(en,de)+': '+f(z[key])+(' '+u if u and unit else ''))
        if z.get('latest_tied'):
            bits.append(t('Multiple readings at latest time','Mehrere Messwerte zur letzten Zeit'))
        elif mode in ('status','training_status','status_months'):
            if z.get('latest_en'):bits.append(t('Latest','Zuletzt')+': '+z.get('latest_de' if self.de else 'latest_en',''))
        else:value('latest','Latest recorded','Zuletzt erfasst')
        when=stamp(z.get('latest_stamp') or z.get('date') or z.get('latest_day'))
        if when:bits.append(t('Recorded','Erfasst')+': '+when)
        value('recorded','Recorded total','Erfasste Summe')
        value('total','Period total','Zeitraumsumme')
        value('mean','Mean of recorded days' if 'days' in z else 'Mean','Mittel erfasster Tage' if 'days' in z else 'Mittelwert')
        value('sample_average','Sample mean','Messwertmittel')
        if num(z.get('minimum')) and num(z.get('maximum')):
            bits.append(t('Range','Spanne')+': '+f(z['minimum'])+' - '+f(z['maximum'])+(' '+u if u else ''))
        value('change','Change','Änderung')
        value('sample_count','Samples','Messwerte',False)
        if 'sample_minimum' in z and 'sample_maximum' in z:
            bits.append(t('Sample range','Messwertspanne')+': '+f(z['sample_minimum'])+' - '+f(z['sample_maximum'])+(' '+u if u else ''))
        value('count','Readings','Messungen',False)
        value('days','Recorded days','Erfasste Tage',False)
        value('partial_days','Partial days','Unvollständige Tage',False)
        value('derived_days','Calculated days','Berechnete Tage',False)
        value('direct_days','Directly recorded days','Direkt erfasste Tage',False)
        value('matched_days','Days with compatible calorie components','Tage mit passenden Kalorienkomponenten',False)
        if z.get('known') is not None and z.get('count') is not None:
            bits.append(t('Activities with value','Aktivitäten mit Wert')+': '+f(z['known'])+'/'+f(z['count']))
        if z.get('band_en'):bits.append(t('Watch score band','Bereich des Uhr-Scores')+': '+z.get('band_de' if self.de else 'band_en',''))
        if m.get('derived'):bits.append(t('Calculated from matching recorded components','Aus passenden erfassten Teilwerten berechnet'))
        if m.get('estimated'):bits.append(t('Estimate from ascent','Schätzung aus Aufstieg'))
        if isinstance(m.get('partial'),list) and m['partial']:
            bits.append(t('Gray bars: partial records','Graue Balken: unvollständige Werte'))
        if m.get('partial') is True:bits.append(t('Partial counter','Unvollständiger Zähler'))
        for k,en,de in [('moderate','Moderate minutes','Moderate Minuten'),('vigorous','Vigorous minutes','Intensive Minuten')]:
            v=z.get(k,m.get(k))
            if num(v):bits.append(t(en,de)+': '+f(v))
        if m.get('fitness_trend') or m.get('training_trend'):
            if self.mode=='day':bits.append(t('Latest known as of selected day; chart shows recorded updates over 30 days','Letzter bekannter Wert am gewählten Tag; Verlauf erfasster Aktualisierungen über 30 Tage'))
        if m.get('key')=='recovery_time':bits.append(t('Estimate at recording time, not a live countdown','Schätzung zur Aufzeichnungszeit, kein Live-Countdown'))
        if m.get('key')=='floors_climbed' and not m.get('estimated'):bits.append(t('Estimated from recorded ascent','Aus erfasstem Aufstieg geschätzt'))
        if mode in ('status','status_months','training_status'):
            cats=m.get('categories',[]);counts=z.get('counts',[])
            if counts:bits.append('; '.join(c.get('de' if self.de else 'en','')+': '+f(v) for c,v in zip(cats,counts) if v))
        return '  |  '.join(bits)

    def card(self,title,summary,draw=None,chart_height=0):
        lines=self.wrapped(summary,10) if summary else []
        # Bounded line wrapping for long categorical legends and titles.
        title_lines=self.wrapped(title,13)
        h=12+16*len(title_lines)+14*len(lines)+chart_height+10
        self.room(h+12+(20 if self.pending_heading else 0));self.draw_heading();top=self.y
        self.c.rect(M,top,W-2*M,h,(.985,.99,.99),RULE)
        yy=top+17
        for line in title_lines:self.c.text(M+9,yy,line,13,True);yy+=16
        for line in lines:self.c.text(M+9,yy,line,10,False,MUTED);yy+=14
        if draw:draw(self.c,yy+2,chart_height-10)
        self.y=top+h+12

    def metric(self,m):
        t=self.t; title=m.get('de' if self.de else 'en') or m.get('key','')
        unit=self.unit(m.get('unit',''))
        if unit:title+=' ('+unit+')'
        modes=m.get('mode')
        summary=self.value_lines(m)
        if not m.get('points') and not m.get('stacks'):
            if summary:self.card(title,summary+'  |  '+t('No trend points in this window','Keine Verlaufspunkte im Zeitraum'))
            return
        legend=m.get('categories',[])
        if modes in ('status','status_months','training_status'):
            height=(138 if modes=='status_months' else 102)+18*math.ceil(len(legend)/3)
            self.card(title,summary,lambda c,y,h:self.categorical(c,y,h,m),height)
        else:
            self.card(title,summary,lambda c,y,h:self.numeric(c,y,h,m),131)

    def axes(self,c,y,h,m,lo,hi,left=90,bars=False):
        top=y+5;bottom=y+h-20;right=W-M-14
        xmax=max(0,float(m.get('xmax',0)));span=max(1,xmax+1 if bars else xmax)
        def x(v):return left+(right-left)*((v+.5 if bars else v)/span)
        def dy(v):return bottom-(bottom-top)*(v-lo)/(hi-lo)
        for v in (hi,(hi+lo)/2,lo):
            yy=dy(v);c.line(left,yy,right,yy,RULE,.7);c.text(left-5,yy+3,n(v,self.de),8,False,MUTED,'right')
        ticks=m.get('ticks') or [[0,'0'],[xmax,n(xmax)]]
        for i,(v,label) in enumerate(ticks):
            align='center' if bars or 0<i<len(ticks)-1 else 'left' if i==0 else 'right'
            c.text(x(v),bottom+13,label,8,False,MUTED,align)
        return x,dy,top,bottom,(right-left)/span

    def numeric(self,c,y,h,m):
        pts=[(x,v) for x,v in m.get('points',[]) if num(x) and num(v)]
        if not pts:return
        rs=[(x,a,b) for x,a,b in m.get('ranges',[]) if all(num(v) for v in (x,a,b))]
        vals=[v for _,v in pts]+[v for _,a,b in rs for v in (a,b)]
        bars=m.get('mode')=='bar';lo=min(vals);hi=max(vals)
        if bars:lo=0;hi=max(.01,hi*1.12)
        else:
            pad=max((hi-lo)*.12,abs(hi)*.015,.01 if m.get('key')=='walking_distance' else .3)
            lo=min(0,lo-pad) if lo<0 else max(0,lo-pad);hi+=pad
            if m.get('unit')=='%':hi=min(100,hi)
        if m.get('range') and len(m['range'])==2:
            lo,hi=m['range']
        if hi<=lo:hi=lo+1
        period=m.get('xunit') is None or m.get('xunit')=='days'
        x,dy,top,bottom,slot=self.axes(c,y,h,m,lo,hi,bars=bars or period)
        hue=color(m.get('color'))
        for a,b,d in rs:
            xx=x(a);y1=dy(b);y2=dy(d)
            c.line(xx,y1,xx,y2,(.48,.57,.60),.8)
            c.line(xx-2,y1,xx+2,y1,(.48,.57,.60));c.line(xx-2,y2,xx+2,y2,(.48,.57,.60))
        partial={r[0] for r in m.get('partial',[]) if isinstance(r,(tuple,list))} if isinstance(m.get('partial'),list) else set()
        prior=None
        for a,v in sorted(pts):
            xx,yy=x(a),dy(v)
            if bars:
                bw=min(22,slot*.68)
                if v==0:c.line(xx-bw/2,bottom,xx+bw/2,bottom,hue,1.3)
                else:c.rect(xx-bw/2,yy,bw,max(.25,bottom-yy),hue if a not in partial else (.60,.66,.68),hue)
            else:
                gap=m.get('gap',1 if period else 0)
                if prior and not m.get('discrete') and gap and 0<a-prior[0]<=gap:
                    c.line(prior[1],prior[2],xx,yy,hue,.8)
                c.dot(xx,yy,hue,.85 if len(pts)>180 else 1.6)
            prior=(a,xx,yy)

    def categorical(self,c,y,h,m):
        cats=m.get('categories',[]); lookup={v['value']:i for i,v in enumerate(cats)}
        cols=[color(v.get('color'),PALETTE[i%len(PALETTE)]) for i,v in enumerate(cats)]
        stacks=m.get('mode')=='status_months'
        legend_height=math.ceil(len(cats)/3)*18
        chart_h=h-legend_height-5
        left=90;right=W-M-14;top=y+5;bottom=y+chart_h-20
        count=max(1,m.get('xmax',0)+1);slot=(right-left)/count
        def x(v):return left+(v+.5)*slot
        if stacks:
            max_count=max([sum(vals) for _,vals in m.get('stacks',[])]+[1])
            hi=max(1,max_count)
            x,dy,top,bottom,slot=self.axes(c,y,chart_h,m,0,hi,left,True)
            for a,vec in m.get('stacks',[]):
                cumulative=0
                for i,v in enumerate(vec):
                    if v and i<len(cols):
                        bw=min(25,slot*.68);yy=dy(cumulative+v)
                        c.rect(x(a)-bw/2,yy,bw,dy(cumulative)-yy,cols[i]);cumulative+=v
        else:
            # One colored tile per actually recorded day; no numeric interpretation.
            c.rect(left,top+15,right-left,36,(.96,.97,.97))
            for a,v in m.get('points',[]):
                i=lookup.get(v)
                if i is not None:
                    bw=min(24,slot*.8);c.rect(x(a)-bw/2,top+15,bw,36,cols[i])
            bottom=top+51
            for a,label in m.get('ticks',[]):c.text(x(a),bottom+14,label,8,False,MUTED,'center')
        yy=y+chart_h+6;cw=(W-2*M-24)/3
        for i,cat in enumerate(cats):
            xx=M+12+(i%3)*cw;cy=yy+(i//3)*18
            c.rect(xx,cy-7,7,7,cols[i])
            label=cat.get('de' if self.de else 'en','')
            c.text(xx+11,cy,label,8,False,MUTED)

    def pressure(self,m):
        z=m.get('measured',{});t=self.t;f=lambda v:n(v,self.de)
        bits=[]
        if z.get('latest_tied'):bits.append(t('Multiple latest pairs','Mehrere letzte Messpaare'))
        elif 'latest_systolic' in z:
            bits.append(t('Latest','Zuletzt')+': '+f(z['latest_systolic'])+'/'+f(z['latest_diastolic'])+' mmHg')
        if z.get('latest_stamp'):bits.append(stamp(z['latest_stamp']))
        if 'mean_systolic' in z:bits.append(t('Mean','Mittelwert')+': '+f(z['mean_systolic'])+'/'+f(z['mean_diastolic'])+' mmHg')
        if 'min_systolic' in z:
            bits.append(t('Systolic / diastolic range','Systolische / diastolische Spanne')+': '+f(z['min_systolic'])+'-'+f(z['max_systolic'])+' / '+f(z['min_diastolic'])+'-'+f(z['max_diastolic'])+' mmHg')
        if 'days' in z:bits.append(t('Recorded days','Erfasste Tage')+': '+f(z['days']))
        if 'count' in z:bits.append(t('Readings','Messungen')+': '+f(z['count']))
        def plot(c,y,h):
            pts=m['points']
            vals=[v for x,s,d in pts for v in (s,d)]
            lo=max(0,min(vals)-5);hi=max(vals)+5;period=m['mode']!='clock'
            x,dy,_,_,_=self.axes(c,y+12,h-12,m,lo,hi,bars=period)
            for j,hue,lab in ((1,RED,t('Systolic','Systolisch')),(2,BLUE,t('Diastolic','Diastolisch'))):
                xx=M+12+(j-1)*150;c.rect(xx,y,7,7,hue);c.text(xx+11,y+7,lab,9,False,MUTED)
                last=None
                for point in pts:
                    a=point[0];px=x(a);py=dy(point[j])
                    if period and last and a-last[0]==1:c.line(last[1],last[2],px,py,hue,1)
                    c.dot(px,py,hue,2);last=(a,px,py)
        if m.get('points'):self.card(t('Blood pressure (mmHg)','Blutdruck (mmHg)'),'  |  '.join(bits),plot,171)

    def sleep(self,s):
        t=self.t;f=lambda v:n(v,self.de)
        start=stamp(s['start']);end=stamp(s['end'])
        bits=[start+' - '+end,t('Recorded interval' if s.get('explicit') else 'Observed stage interval',
                                'Aufzeichnungszeitraum' if s.get('explicit') else 'Erfasster Phasenzeitraum')]
        if num(s.get('score')):bits.append(t('Sleep score','Schlafscore')+': '+f(s['score'])+'/100')
        stages=s.get('stages',[])
        for cat in stages:
            v=s.get('durations',{}).get(str(cat['value']))
            if num(v):bits.append(cat.get('de' if self.de else 'en','')+': '+f(v/3600)+' h')
        def plot(c,y,h):
            left=M+14;right=W-M-14;span=max(1,s['xmax'])
            def x(v):return left+(right-left)*v/span
            colors={a['value']:color(a.get('color'),PALETTE[i]) for i,a in enumerate(stages)}
            c.rect(left,y+4,right-left,24,PALE)
            for a,b,stage in s.get('segments',[]):
                c.rect(x(a),y+4,max(.1,x(b)-x(a)),24,colors.get(stage,MUTED))
            ticks=s.get('ticks',[])
            for i,(v,label) in enumerate(ticks):
                c.text(x(v),y+41,label,8,False,MUTED,'left' if i==0 else 'right' if i==len(ticks)-1 else 'center')
            for i,stage in enumerate(stages):
                xx=left+(i%4)*120;yy=y+59+(i//4)*14
                c.rect(xx,yy-7,7,7,colors[stage['value']]);c.text(xx+10,yy,stage.get('de' if self.de else 'en',''),8,False,MUTED)
        self.card(t('Sleep recording','Schlafaufzeichnung'),'  |  '.join(bits),plot if s.get('segments') else None,90 if s.get('segments') else 0)

    def finish(self):
        for i,page in enumerate(self.pages,1):
            page.line(M,H-43,W-M,H-43)
            page.text(M,H-28,self.t('Private local report | Not a medical assessment','Privater lokaler Bericht | Keine medizinische Bewertung'),8,False,MUTED)
            page.text(W-M,H-28,f'{i} / {len(self.pages)}',9,True,MUTED,'right')
        return pdf(self.pages,self.title+' '+self.caption)

def build(mode,anchor,data,de=False):
    """Render the same data as Daily Health/Statistics, no new aggregation."""
    if data.get('error'):raise ValueError('report-unavailable')
    start=anchor if mode=='day' else data['start'];end=anchor if mode=='day' else data['end']
    doc=Document(mode,start,end,de);t=doc.t
    if mode=='day':
        doc.paragraph(t('Local recorded measurements and available watch trends. Historical fitness and training estimates retain their actual recording dates.',
                        'Lokal erfasste Messwerte und verfügbare Uhr-Verläufe. Historische Fitness- und Trainingswerte behalten ihre tatsächlichen Aufzeichnungsdaten.'))
    else:
        doc.paragraph(t('Calendar period, inclusive. Summaries use recorded days only. Totals, daily means and last recorded estimates follow the app statistics; annual graphs show monthly totals, means or last recorded values as appropriate.',
                        'Kalenderzeitraum einschließlich Enddatum. Nur erfasste Tage fließen in Statistiken ein. Summen, Tagesmittel und letzte Werte entsprechen der App-Statistik; Jahresgrafiken zeigen passende Monatssummen, Mittelwerte oder letzte Werte.'))
        doc.paragraph(t('Days with watch health data','Tage mit Gesundheitsmesswerten der Uhr')+f": {data.get('health',{}).get('days',0)}/{data.get('day_count',0)}")
    doc.paragraph(t('Metric units. Missing dates and intervals are left blank. Range whiskers show the available sample or daily-value range. No cloud upload; the exported PDF contains personal health data.',
                    'Metrische Einheiten. Fehlende Tage und Zeiträume bleiben leer. Spannweiten zeigen die verfügbare Messwert- oder Tageswertspanne. Kein Cloud-Upload; die exportierte PDF enthält persönliche Gesundheitsdaten.'))
    bp=data.get('bpm',{});scale=data.get('scale',{});pulse=data.get('manual_pulse',{})
    health=data if mode=='day' else data.get('health',{})
    if bp.get('pressure') or bp.get('pulse') or pulse.get('chart'):
        doc.heading(t('Blood pressure and pulse','Blutdruck und Puls'))
        if bp.get('pressure'):doc.pressure(bp['pressure'])
        if mode=='day' and bp.get('records'):
            records=bp['records']
            bits=[]
            for r in records:
                line=stamp(r.get('date'))+'   '+n(r['systolic'],de)+'/'+n(r['diastolic'],de)+' mmHg'
                if num(r.get('pulse')):line+='   '+n(r['pulse'],de)+' bpm'
                bits.append(line)
            # Multiple compact text cards; latest 20 is the existing app limit.
            for i in range(0,len(bits),8):
                doc.card(t('Recorded pressure pairs','Erfasste Blutdruckpaare')+
                         (t(' (latest 20)',' (letzte 20)') if bp.get('count',0)>len(records) else ''),
                         '  |  '.join(bits[i:i+8]))
        if bp.get('pulse'):doc.metric(bp['pulse'])
        if pulse.get('chart'):doc.metric(pulse['chart'])
        if mode!='day':doc.paragraph(t('Pressure and pulse trends: daily means; annual monthly means of recorded daily means.',
                                      'Blutdruck- und Pulsverlauf: Tagesmittel; jährlich Monatsmittel der erfassten Tagesmittel.'))
    if scale.get('metrics') or scale.get('charts'):
        doc.heading(t('Body measurements','Körpermesswerte'))
        for m in scale.get('metrics',scale.get('charts',[])):doc.metric(m)
        if mode!='day':doc.paragraph(t('Weight and body composition: last recorded value per day; annual monthly means of these daily values.',
                                      'Gewicht und Körperzusammensetzung: letzter Tageswert; jährlich Monatsmittel dieser Tageswerte.'))
    for name,r in ((t('Scale history','Waagenverlauf'),scale),(t('Blood pressure history','Blutdruckverlauf'),bp)):
        warnings=[]
        if r.get('error'):warnings.append(t('History limit reached','Verlaufsgrenze erreicht'))
        if r.get('missing'):warnings.append(t('Selected sources unavailable','Einbezogene Quellen fehlen')+': '+str(r['missing']))
        if r.get('conflicts'):warnings.append(t('Conflicting fields omitted','Widersprüchliche Felder ausgelassen')+': '+str(r['conflicts']))
        if warnings:doc.paragraph(name+': '+' | '.join(warnings))
    if mode=='day':
        if health.get('totals'):
            doc.heading(t('Daily activity tracking','Tagesaktivität'))
            for m in health['totals']:doc.metric(m)
        rest=health.get('resting',{});hrv=health.get('hrv_status',{})
        if health.get('metrics') or rest or hrv or health.get('hrv_trend'):
            doc.heading(t('Watch health readings','Gesundheitsmesswerte der Uhr'))
            if rest:
                labels=[(k,t(en,de)) for k,en,de in [('current','Resting heart rate today','Ruheherzfrequenz heute'),('recorded','Recorded resting heart rate','Gespeicherte Ruheherzfrequenz')]]
                bits=[label+': '+n(rest[k],de)+' bpm' for k,label in labels if num(rest.get(k))]
                if bits:doc.card(t('Resting heart rate','Ruheherzfrequenz'),' | '.join(bits))
            for m in health.get('metrics',[]):doc.metric(m)
            if hrv:
                import wellness
                labels=wellness.STATUS.get(hrv.get('status'))
                bits=[t('Watch status','Uhr-Status')+': '+labels[1 if de else 0]] if labels else []
                for key,en,ger in [('last_night_average','Last night mean','Letzte Nacht Mittelwert'),
                                   ('last_night_high','Last night high','Letzte Nacht Maximum'),
                                   ('weekly_average','Watch 7-day average','7-Tage-Mittel der Uhr'),
                                   ('baseline_lower','Watch baseline lower','Referenzbereich unten'),
                                   ('baseline_upper','Watch baseline upper','Referenzbereich oben')]:
                    if num(hrv.get(key)):bits.append(t(en,ger)+': '+n(hrv[key],de)+' ms')
                if bits:doc.card(t('HRV status','HFV-Status'),' | '.join(bits))
            if health.get('hrv_trend'):doc.metric(health['hrv_trend'])
        if health.get('sleep') or num(health.get('sleep_score')):
            doc.heading(t('Sleep','Schlaf'))
            for s in health.get('sleep',[]):doc.sleep(s)
            if num(health.get('sleep_score')):doc.card(t('Sleep score','Schlafscore'),n(health['sleep_score'],de)+'/100')
        for field,en,ger in [('fitness','Fitness','Fitness'),('training','Training and recovery','Training und Erholung')]:
            if health.get(field):
                doc.heading(t(en,ger))
                for m in health[field]:
                    doc.metric(m)
                    if m.get('intraday'):doc.metric(dict(m['intraday'],discrete=True))
    else:
        if health.get('charts'):
            doc.heading(t('Daily health and fitness trends','Gesundheits- und Fitnessverlauf'))
            for m in health['charts']:doc.metric(m)
        activity=data.get('activity',{})
        if activity.get('count'):
            doc.heading(t('Imported activity totals','Importierte Aktivitätssummen'))
            doc.paragraph(t('Only workouts imported locally. No routes or location data included.',
                            'Nur lokal importierte Aktivitäten. Keine Routen oder Standortdaten enthalten.'))
            for m in activity.get('charts',[]):doc.metric(m)
    if not doc.section_name:
        doc.paragraph(t('No supported recorded health measurements for this period.','Keine unterstützten aufgezeichneten Gesundheitsmesswerte im Zeitraum.'))
    return doc.finish()
