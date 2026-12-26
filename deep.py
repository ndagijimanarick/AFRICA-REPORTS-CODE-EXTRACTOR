"""Explore public reporting controls. All page interactions use Playwright."""
import re, hashlib, csv
from urllib.parse import urlsplit, urljoin, urldefrag
from contextlib import suppress
from pathlib import Path

YEAR=re.compile(r'^(?:(?:fy|year)\s*)?(?:19|20)\d{2}(?:\s*[-/]\s*\d{2,4})?$',re.I)
QUARTER=re.compile(r'^(?:q[1-4]|[1-4]q|h[12]|hy|fy|half.?year|full.?year|[1-4](?:st|nd|rd|th)? quarter|quarter [1-4]|first quarter|third quarter|annual|interim|nine months|march|june|september|december)(?:\s+.*)?$',re.I)
TAB=re.compile(r'^(?:financial (?:statements?|results?|reports?)|annual reports?|integrated reports?|investor (?:briefings?|presentations?)|quarterly (?:reports?|results?)|reports (?:and|&) presentations|rapports annuels?|états financiers|relatórios anuais)$',re.I)
DOC=re.compile(r'\.pdf(?:$|[?#])|/downloads?/|/uploads/reports/|[?&](?:download|file)=',re.I)
OPEN=re.compile(r'^(?:open document|download(?: (?:pdf|report|document|file))?|view (?:document|pdf|report)|télécharger|baixar|↓)$',re.I)
NEXT=re.compile(r'^(?:next(?: page)?|load more|show more|see more|suivant|›|»|>)$',re.I)
CONTROL='button,[role=button],a,[role=tab],input[type=button],input[type=submit],[onclick],[aria-label*=download i]'
def key(text):
    return re.sub('[^a-z0-9]+',' ',text.casefold()).strip()
def title_state(url,title,base):
    return url if url.startswith(('https://','http://')) else base.split('#')[0]+'#download-'+hashlib.sha256(title.encode()).hexdigest()[:22]

class Explorer:
    def __init__(self,root,prefix,records,scan,limit,delay,fail):
        self.root=root
        self.path=root/(prefix+'controls.csv')
        self.records=records
        self.scan=scan
        self.limit=limit
        self.delay=delay
        self.fail=fail
        self.rows=[]
        self.body={}
        self.stash=root/'.intermediate'
    def flush(self):
        if not self.rows:return
        with self.path.open('w',newline='',encoding='utf-8-sig') as fp:
            w=csv.DictWriter(fp,fieldnames=list(self.rows[0]))
            w.writeheader()
            for r in self.rows:
                saved=self.records.get(r['url'])
                w.writerow(dict(r,status=('saved' if saved else r['status']),file=saved['file'] if saved else ''))
    def store(self,u,raw):
        if self.scan or not raw.startswith(b'%PDF-'):return
        self.stash.mkdir(exist_ok=True)
        f=self.stash/(hashlib.sha256(u.encode()).hexdigest()+'.pdf')
        f.write_bytes(raw)
        self.body[u]=f
    def explore(self,p,url,source,accept):
        response=p.goto(url,wait_until='domcontentloaded',timeout=60000)
        if response and response.status>=400:raise ValueError(f'HTTP {response.status}')
        p.wait_for_timeout(max(1400,self.delay))
        original=p.url
        state=['All','','']
        captured={}
        def emit(u,title):
            if not u or not u.startswith(('https://','http://')):return
            if re.search('facebook.com|twitter.com|linkedin.com|wa.me/|mailto:',u,re.I):return
            if source=='Ecobank':return # use the main country-aware filter
            if accept(u,title,original) is False:return
            captured[u]=title
        def note(u='',title='',status='linked'):
            self.rows.append(dict(source=source,archive=original,tab=state[0],year=state[1],period=state[2],title=title[:400],url=u,status=status,file=''))
        def network(r):
            with suppress(Exception):
                if r.ok and 'application/pdf' in r.headers.get('content-type','').lower():
                    emit(r.url,' '.join(state))
        p.context.on('response',network)
        def settle():
            p.wait_for_timeout(self.delay)
            with suppress(Exception):p.wait_for_load_state('networkidle',timeout=1800)
        def options(pattern):
            for i,sel in enumerate(p.locator('select').all()):
                if not sel.is_visible():continue
                opts=sel.locator('option').evaluate_all('(os)=>os.map((o,i)=>[i,o.text.trim(),o.value,o.disabled])')
                good=[v for v in opts if not v[3] and pattern.fullmatch(v[1])]
                if good:return i,good
            return None,[]
        def choose(i,row):
            sel=p.locator('select').nth(i)
            sel.select_option(index=row[0],timeout=3500)
            settle()
            if sel.input_value()!=row[2]:raise ValueError('Selection was reset')
            if DOC.search(row[2]):emit(urljoin(p.url,row[2]),' '.join(state))
        def click_document(el,title):
            downloads=[]
            children=[]
            def receive(download):downloads.append(download)
            def attach(child):
                children.append(child)
                child.on('download',receive)
            p.on('download',receive)
            p.on('popup',attach)
            before=p.url
            old=set(captured)
            try:
                el.click(timeout=4000,no_wait_after=True)
                settle()
                for child in children:
                    with suppress(Exception):
                        child.wait_for_load_state('domcontentloaded',timeout=900)
                        if DOC.search(child.url):emit(child.url,title)
                for d in downloads:
                    u=title_state(d.url,title+' '.join(state),original)
                    emit(u,title)
                    if not self.scan and u in captured:
                        self.stash.mkdir(exist_ok=True)
                        f=self.stash/(hashlib.sha256(u.encode()).hexdigest()+'.pdf')
                        d.save_as(f)
                        self.body[u]=f
                if p.url!=before and DOC.search(p.url):emit(p.url,title)
                if not captured:note('',title,'no new link after click')
            finally:
                p.remove_listener('download',receive)
                p.remove_listener('popup',attach)
                for child in children:
                    with suppress(Exception):child.close()
                if p.url!=before and p.url.split('#')[0]!=before.split('#')[0]:
                    p.go_back(wait_until='domcontentloaded',timeout=12000)
                    settle()
        def visible():
            # Text and URLs are read only from rendered controls and report cards.
            return p.locator(CONTROL).evaluate_all("""els=>els.map((e,i)=>{
                if(!e.getClientRects().length || e.disabled || e.getAttribute('aria-disabled')==='true')return null;
                let name=(e.innerText||e.value||e.getAttribute('aria-label')||e.title||'').trim();
                if(!name && e.querySelector('img[alt*=download i],svg[class*=download i],i[class*=download i]'))name='Download';
                if(e.closest('.pagination,[aria-label*=pagination i],.pager') && /^\\d+$/.test(name) && !e.closest('.active,[aria-current=page]'))name='PAGE '+name;
                let url=e.getAttribute('href')||e.dataset.url||e.dataset.file||e.dataset.href||e.dataset.pdf||'';
                let row=e.closest('tr,article,li,.card,.report-card')||e.parentElement;
                for(let j=0;j<4 && row.parentElement && (row.innerText||'').trim().length<24;j++)row=row.parentElement;
                return [i,name,url,(row.innerText||'').trim().slice(0,360),e.hasAttribute('download'),!!e.closest('form')];
            }).filter(Boolean)""")
        def visit():
            seen=set()
            for step in range(self.limit):
                initial=p.evaluate('document.body.scrollHeight')
                for n in range(10):
                    p.evaluate('window.scrollTo(0,document.body.scrollHeight)')
                    p.wait_for_timeout(350)
                    size=p.evaluate('document.body.scrollHeight')
                    if size==initial:break
                    initial=size
                else:note('', 'Scroll limit reached','review')
                controls=visible()
                fingerprint=hashlib.sha256(str(controls).encode()).digest()
                if fingerprint in seen:
                    note('','Pagination repeated','review')
                    break
                seen.add(fingerprint)
                yield p.url,p.content()
                nxt=None
                numbered=[]
                for i,name,raw,card,download,form in controls:
                    if raw.lower().startswith(('mailto:','tel:')):continue
                    direct=raw and not raw.startswith(('#','javascript:','blob:'))
                    u=urldefrag(urljoin(p.url,raw))[0] if direct else ''
                    if name.startswith('PAGE ') and not direct and not form:
                        if int(name[5:])>step+1:numbered.append((int(name[5:]),i))
                        continue
                    if NEXT.fullmatch(name) and not direct and not form:
                        nxt=i
                        continue
                    if u and (DOC.search(u) or download or OPEN.fullmatch(name)):
                        emit(u,card or name)
                    elif OPEN.fullmatch(name) and not direct and source!='Ecobank':
                        if form and not (source=='IM_Bank' and state[1]):continue
                        if name.lower()=='open document' and not state[1]:continue
                        if not re.search('report|statement|financ|result|briefing|20[0-9]{2}',card+' '+' '.join(state),re.I):continue
                        try:click_document(p.locator(CONTROL).nth(i),card or name)
                        except Exception as exc:note('',card,str(exc)[:160])
                for u,t in captured.items():note(u,t)
                if not captured and source!='Ecobank' and (state[1] or not options(YEAR)[1]):note('','No visible direct document','review')
                captured.clear()
                self.flush()
                if nxt is None and numbered:nxt=min(numbered)[1]
                if nxt is None:break
                p.locator(CONTROL).nth(nxt).click(timeout=4000)
                settle()
            else:note('','Pagination cap','review')
        try:
            yield from visit()
            labels=p.locator('a,button,[role=tab],li,span,[data-toggle],.nav-link').evaluate_all("""es=>es.filter(e=>e.getClientRects().length).map(e=>(e.innerText||'').trim()).filter(t=>t.length<60)""")
            tabs=list(dict.fromkeys(x for x in labels if TAB.fullmatch(x)))
            for tab in ['']+tabs:
                state[:]=[tab or 'Default','','']
                try:
                    if tab:
                        ctl=p.get_by_text(tab,exact=True).filter(visible=True).first
                        href=ctl.get_attribute('href',timeout=2500) or ''
                        if href and not href.startswith(('#','javascript:')):continue
                        ctl.click(timeout=3500)
                        settle()
                        yield from visit()
                    idx,years=options(YEAR)
                    for year in years or [None]:
                        state[1:]=[year[1] if year else '','']
                        try:
                            if year:
                                choose(idx,year)
                                yield p.url,p.content()
                            qi,quarters=options(QUARTER)
                            if not quarters and year:yield from visit()
                            for q in quarters:
                                state[2]=q[1]
                                try:
                                    choose(qi,q)
                                    yield from visit()
                                except Exception as ex:note('',q[1],str(ex)[:160])
                        except Exception as ex:note('',state[1],str(ex)[:160])
                    for ctl in p.locator('button,[role=tab],[data-year],[data-bs-toggle=collapse],summary').all():
                        if not ctl.is_visible():continue
                        title=ctl.inner_text(timeout=2000).strip()
                        if not YEAR.fullmatch(title):continue
                        state[1:]=[title,'']
                        if ctl.get_attribute('aria-expanded')!='true':
                            ctl.click(timeout=3000)
                            settle()
                        yield from visit()
                        qi,quarters=options(QUARTER)
                        for q in quarters:
                            state[2]=q[1]
                            choose(qi,q)
                            yield from visit()
                except Exception as ex:note('',tab,str(ex)[:160])
        finally:
            p.context.remove_listener('response',network)
            self.flush()
