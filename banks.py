"""Country-based public financial report collector. Python 3.10+."""
import geography as geo
from deep import Explorer, key
import argparse, csv, hashlib, os, re, time, shutil
from pathlib import Path
from collections import deque, defaultdict
from datetime import date
from urllib.parse import urljoin, urlsplit, urldefrag, unquote
import requests, fitz
from bs4 import BeautifulSoup
from urllib3.util.retry import Retry

YEAR = r'(?<!\d)(?:19[5-9]\d|20\d\d)(?!\d)'
PDF = re.compile(r'\.pdf(?:$|[?#])', re.I)
REPORT = re.compile(r'rapport|annuel|financier|relat.rio|contas|informe|anual|trimestre|تقرير|financial|annual|interim|quarter|integrated|statement|stability|monetary.policy|investor|disclosure|mpfss|q[1-4]|h[12]|pillar.?3|accounts|results|rapport|\bfs\b',re.I)
NAMES = dict(IM_Bank=r'i\s*&\s*m\s*bank|im.bank', BPR=r'\bbpr\b|banque populaire du rwanda',
             Equity=r'equity bank', Access=r'access bank', BRD=r'development bank of rwanda|\bbrd\b',
             BK=r'bank of kigali|bk group', BOA=r'bank of africa', NCBA='ncba', Ecobank='ecobank',
             BNR=r'national bank of rwanda|monetary policy and financial stability')
def clean(s):
    return re.sub('[^a-zA-Z0-9_-]+','_',s).strip('_')[:65] or 'Unknown'

def classify(path, url, label, source):
    with fitz.open(path, filetype='pdf') as doc:
        if not doc.is_pdf or doc.needs_pass or not len(doc):
            raise ValueError('Unreadable, encrypted or damaged PDF')
        repaired=doc.is_repaired
        pages=len(doc)
        first=' '.join(doc[0].get_text(sort=True).lower().split())
        intro=first[:700]+' '+' '.join(doc[i].get_text()[:500].lower() for i in range(1,min(3,pages)))
    name=unquote(Path(urlsplit(url).path).name).lower().replace('_',' ')
    info=first[:400]+' '+name+' '+label.lower()[:180]
    bank=source
    if source in ('Local','RSE','Unknown'):
        bank=next((b for b,p in NAMES.items() if re.search(p,(first[:140] if b=='BNR' else intro+' '+first+' '+name))), 'Unknown')
    flags=['review_repaired_pdf'] if repaired else []
    if len(first)<30: flags.append('little_text')
    if source.endswith('_Group') or re.search(r'group|consolidated|holdings',info): flags.append('check_consolidation')
    if source=='RSE': flags.append('verify_bank_scope')
    if bank=='Unknown': flags.append('check_issuer')
    # Prefer the first reporting date on the cover over upload folders and comparative columns.
    years=re.findall(YEAR,first[:350])
    filenames=re.findall(YEAR,name)
    year=next(iter(years or filenames or re.findall(YEAR,label) or re.findall(YEAR,intro)), '')
    if not years or (filenames and year!=filenames[0]): flags.append('check_year')
    if year and int(year)>date.today().year: flags.append('future_date')
    period='Unknown'
    if source=='CBK': period='Supervision'
    elif 'stability' in info or 'mpfss' in info:
        period='Policy' if 'monetary' in info or 'mpfss' in info else 'Stability'
    elif re.search(r'rapport.annuel|relat.rio.e.contas|informe.anual|rapport.d.activit|relat.rio.anual|(annual|inte.rated|intergrated)[\s-]+(annual[ -]+)?report',info):
        period='Annual'
    else:
        match=re.search(r'\b(?:q[1-4]|h[12]|mar(?:ch)?|jun(?:e)?|sep(?:t(?:ember)?)?|dec(?:ember)?)\b',info)
        if match:
            word=match[0][:3]
            period={'mar':'Q1','jun':'Q2','sep':'Q3','dec':'FY','h1':'Q2','h2':'FY','q4':'FY'}.get(word,word.upper())
        elif 'year ended' in info: period='FY'
        elif 'statement' in info: period='Component'
    if period in ('Unknown','Component'): flags.append('check_period')
    if not REPORT.search(info): flags.append('check_relevance')
    return bank,year,period,pages,' '.join(flags)

def links(html,base):
    soup=BeautifulSoup(html,'html.parser')
    seen=set()
    for tag in soup.select('a[href],button[data-href]'):
        v=tag.get('href') or tag.get('data-href','')
        if v.startswith(('javascript:','mailto:','#')):continue
        u=urldefrag(urljoin(base,v))[0]
        if urlsplit(u).scheme not in ('http','https'):continue
        if PDF.search(u) or '/download/' in u:
            row=tag.find_parent(['tr','article','li']) or tag.parent
            label=row.get_text(' ',strip=True)[:200]
            if u not in seen:
                seen.add(u)
                yield u,label
    for tag in soup.find_all(True):
        for k,v in tag.attrs.items():
            if not isinstance(v,str): continue
            if tag.name=='link': continue
            if k in ('href','data-url','data-href','data-file','data-download','data-pdf') or PDF.search(v):
                if v.startswith(('#','javascript:', 'mailto:')) or len(v)>1600: continue
                u=urldefrag(urljoin(base,v))[0]
                if urlsplit(u).scheme in ('http','https') and u not in seen:
                    seen.add(u)
                    yield u,' '.join([tag.get_text(' ',strip=True)[:180],tag.get('title',''),tag.get('aria-label','')]).strip()
    for v in re.findall(r"""(?<![\w./-])(?:https?://|/)[^\s<>"']+?\.pdf(?:\?[^\s<>"']*)?""",html.replace('\\/','/'),re.I):
        u=urljoin(base,v.replace('&amp;','&'))
        if u not in seen:
            seen.add(u)
            yield u,''

def render(page,url,limit):
    response=page.goto(url,wait_until='domcontentloaded',timeout=60000)
    if response and response.status>=400: raise ValueError(f'HTTP {response.status}')
    page.wait_for_timeout(2200)
    yield page.url,page.content()
    # Allow the BK document centre to render its annual report table.
    if urlsplit(url).hostname in ('bk.rw','www.bk.rw'):
        tab=page.get_by_text('ANNUAL REPORTS',exact=True).first
        if tab.count() and tab.is_visible():
            tab.click(timeout=5000)
            page.wait_for_timeout(1300)
            yield page.url,page.content()
    # Capture document tabs and JS-rendered listings without submitting forms.
    for tab in page.locator('[role=tab],button,a[data-toggle=tab],a[data-bs-toggle=tab]').all():
        if tab.is_visible() and re.fullmatch(r'(annual reports?|financial statements?|financial results?|integrated reports?|quarterly reports?)',tab.inner_text().strip(),re.I):
            tab.click(timeout=4000)
            page.wait_for_timeout(900)
            yield page.url,page.content()
    # Read year dropdowns and archive tabs. Never submit forms.
    for sel in page.locator('select').all():
        if not sel.is_visible(): continue
        for opt in sel.locator('option').all():
            label=opt.inner_text().strip()
            if re.fullmatch(YEAR,label):
                sel.select_option(label=label,timeout=4000)
                page.wait_for_timeout(1100)
                yield page.url,page.content()
    for el in page.locator('button,[role=tab]').all():
        if el.is_visible() and re.fullmatch(YEAR,el.inner_text().strip()):
            el.click(timeout=4000)
            page.wait_for_timeout(1000)
            yield page.url,page.content()
    for _ in range(limit):
        button=page.locator('button:visible, a:not([href]):visible, a[href="#"]:visible, [role=button]:visible').filter(has_text=re.compile(r'^\s*(load more|show more|next|next page|›|»)\s*$',re.I)).first
        if not button.count() or not button.is_visible() or not button.is_enabled(): return
        old=page.content()
        button.click(timeout=5000)
        page.wait_for_timeout(1500)
        if old==page.content(): return
        yield page.url,page.content()
    raise ValueError('Browser pagination limit reached')

def write(path,rows,fields):
    temp=path.with_suffix('.tmp')
    with temp.open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fields)
        w.writeheader()
        w.writerows(rows)
    temp.replace(path)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--country',help='Country name or two-letter code')
    p.add_argument('--countries',action='store_true',help='Print African coverage and exit')
    p.add_argument('--sources',type=Path,default=Path(__file__).with_name('catalog.csv'))
    p.add_argument('--out',type=Path,default=Path('Reports'))
    p.add_argument('--backup-only',action='store_true',help='Use bundled PDF links without visiting archives')
    p.add_argument('--live-only',action='store_true',help='Skip backup.csv')
    p.add_argument('--scan',action='store_true',help='Find PDF links without downloading')
    p.add_argument('--list',action='store_true',help='List configured institutions and exit')
    p.add_argument('--start',type=int)
    p.add_argument('--end',type=int,default=date.today().year)
    p.add_argument('--local',type=Path)
    p.add_argument('--offline',action='store_true')
    p.add_argument('--deep',action='store_true',help='Explore report tabs, dropdown combinations and document controls')
    p.add_argument('--delay',type=int,default=1100,help='Milliseconds to wait for dynamic results')
    p.add_argument('--headed',action='store_true',help='Use a visible Chromium window')
    p.add_argument('--browser',action='store_true')
    p.add_argument('--refresh',action='store_true')
    p.add_argument('--only',help='Comma-separated source names')
    p.add_argument('--limit',type=int,default=100)
    a=p.parse_args()
    if a.countries or not a.country:
        geo.summary(a.out,a.sources,True)
        if a.countries:return
        a.country=input('Enter one country name or code: ').strip()
    a.country=geo.resolve(a.country)
    if not a.country:p.error('Unknown or ambiguous country. See --countries')
    if a.backup_only and (a.live_only or a.offline): p.error('Conflicting modes')
    if a.deep and (a.backup_only or a.offline):p.error('--deep needs live archives')
    if a.headed or a.deep:a.browser=True
    if a.limit<1: p.error('Use --limit 1 or higher')
    if a.offline and not a.local: p.error('Supply --local folder')
    if a.local and not a.local.is_dir(): p.error('Local folder missing')
    if a.start and a.start>a.end: p.error('Invalid range')
    root=a.out/clean(a.country)
    root.mkdir(parents=True,exist_ok=True)
    with a.sources.open(encoding='utf-8-sig') as f:
        seeds=[(r['institution'],r['url'].strip()) for r in csv.DictReader(f)
               if r['country'].casefold()==a.country.casefold() and (not a.only or r['institution'] in a.only.split(','))]
    banks_selected={b for b,_ in seeds}
    if a.list:
        print(a.country, sorted(set(b for b,u in seeds)))
        return
    if a.scan and (a.local or a.offline): p.error('Use --scan separately')
    if not seeds and not a.offline: p.error('No matching catalog entries. See --countries for availability')
    session=requests.Session()
    session.mount('https://',requests.adapters.HTTPAdapter(max_retries=Retry(total=2,backoff_factor=1,status_forcelist=[429,500,502,503,504])))
    fields='source issuer year period pages review sha256 file url archive label'.split()
    manifest=root/'manifest.csv'
    records={}
    if manifest.exists():
        with manifest.open(encoding='utf-8-sig') as f:
            for r in csv.DictReader(f):
                if (root/r['file']).is_file(): records[r['url']]=r
    hashes={r['sha256']:r['file'] for r in records.values()}
    candidates={}
    prefix='scan_' if a.scan else ''
    def candidate(source,url,label='',base=''):
        candidates[url]=dict(source=source,url=url,label=label,archive=base)
        if not a.scan: save(source,url,label,base)
    errors=[]
    audit=[]
    equity_refs={r['pdf_url']:r for r in geo.read(Path(__file__).with_name('Equity_Rwanda_44.csv'))}
    attempted=set()
    def fail(source,url,e):
        print('WARNING',source,url,str(e)[:180],flush=True)
        errors.append(dict(source=source,url=url,error=str(e)[:500]))
        write(root/(prefix+'errors.csv'),errors,['source','url','error'])
    deep=Explorer(root,prefix,records,a.scan,a.limit,a.delay,fail)
    def save(source,url,label='',archive='',local=None):
        if url in attempted: return
        attempted.add(url)
        tmp=root/'current.part'
        try:
            if url in deep.body: shutil.copyfile(deep.body[url],tmp)
            elif local: shutil.copyfile(local,tmp)
            elif url in records and not a.refresh:
                tmp=root/records[url]['file']
            else:
                print('Downloading',url,flush=True)
                time.sleep(.65)
                headers={'Referer':archive} if archive else {}
                if browser:
                    response=context(source).request.get(url,headers=headers,timeout=90000)
                    try:
                        if not response.ok:raise ValueError(f'HTTP {response.status}')
                        payload=response.body()
                        if b'%PDF-' not in payload[:1024]:raise ValueError('Server returned a non-PDF response')
                        tmp.write_bytes(payload)
                        del payload
                    finally:response.dispose()
                else:
                    with session.get(url,headers=headers,timeout=(12,75),stream=True) as res:
                        res.raise_for_status()
                        with tmp.open('wb') as f:
                            for chunk in res.iter_content(131072):
                                f.write(chunk)
                                if f.tell()>350*1024**2: raise ValueError('Over 350 MiB')
            h=hashlib.sha256()
            with tmp.open('rb') as f:
                if b'%PDF-' not in f.read(1024): raise ValueError('No PDF header')
                f.seek(0)
                for block in iter(lambda:f.read(1048576),b''): h.update(block)
            digest=h.hexdigest()
            if url in records and records[url]['sha256']!=digest and tmp.name!='current.part':
                raise ValueError('Cached PDF changed. Run --refresh')
            bank,y,period,n,review=classify(tmp,url,label,source)
            if source=='Equity' and a.country=='Rwanda':
                ref=equity_refs.get(url)
                if ref:
                    label=ref['title']
                    y=ref['year']
                    if 'integrated report' in label.lower():period='Annual'
                    elif y in ('2016','2017') and 'condensed' not in label.lower():period='Component'
                    else:
                        for token,slot in [('march','Q1'),('june','Q2'),('september','Q3'),('q3','Q3'),('december','FY')]:
                            if token in label.lower():
                                period=slot
                                break
            if a.country not in ('Rwanda','Kenya') and source!='Ecobank': review+=' verify_scope'
            if source=='RSE':
                text=key(label)
                if 'equity group' in text: bank='Equity_Group'
                elif 'bk group' in text:bank='BK_Group'
                elif 'i m bank' in text and 'rwanda' in text:bank='IM_Bank'
                if 'group' in text:review+=' check_consolidation'
            if a.country!='Rwanda' and source=='Local':bank='Unknown'
            if source=='Ecobank' and geo.eco(label)!=a.country:
                review+=' verify_country'
            if a.country!='Rwanda' and source=='Local':
                review+=' verify_issuer'
            rel=hashes.get(digest) or f'{clean(bank)}/{y or "Undated"}/{period}_{digest[:20]}.pdf'
            dest=root/rel
            dest.parent.mkdir(parents=True,exist_ok=True)
            if tmp!=dest: tmp.replace(dest)
            hashes[digest]=rel
            records[url]=dict(zip(fields,[source,bank,y,period,n,review,digest,rel,url,archive,label]))
            write(manifest,records.values(),fields)
            if url in deep.body:deep.body.pop(url).unlink(missing_ok=True)
        except Exception as e: fail(source,url,e)
        finally: (root/'current.part').unlink(missing_ok=True)
    if a.local:
        for file in sorted(a.local.rglob('*')):
            if file.suffix.lower()=='.pdf' and root.resolve() not in file.resolve().parents:
                save('Local',file.resolve().as_uri(),local=file)
    pw=browser=None
    if a.browser and not a.offline:
        from playwright.sync_api import sync_playwright
        pw=sync_playwright().start()
        try:
            browser=pw.chromium.launch(headless=not a.headed)
        except Exception as exc:
            fail('Browser','Chromium',exc)
            pw.stop()
            pw=None
    contexts={}
    def context(source):
        if source not in contexts: contexts[source]=browser.new_context()
        return contexts[source]
    scanned=set()
    def accept(source,u,label,base,found):
        if source=='Equity' and a.country=='Rwanda':
            if urlsplit(u).hostname not in ('equitygroupholdings.com','www.equitygroupholdings.com') or '/rw/' not in urlsplit(u).path or re.search('tariff|whistleblow|privacy|cookie',u,re.I):return False
        if source=='Zigama' and re.search('brochure|charter',u,re.I):return False
        if source=='Urwego' and 'tariff' in u.lower():return False
        if source=='BK' and not re.search('report|financ|result|quarter|annual|audited|integrated',label+' '+unquote(u),re.I):return False
        if re.search(r'facebook.com|wa.me/|linkedin.com|twitter.com|/share\?',u,re.I):return False
        if u not in found or len(found[u][0])<len(label):found[u]=(label,base)
        return True
    for source,seed in ([] if a.offline else seeds):
        if PDF.search(seed):
            candidate(source,seed)
            continue
        if a.backup_only: continue
        if (source,seed) in scanned: continue
        queue=deque([seed])
        visited=set()
        found={}
        page=context(source).new_page() if browser else None
        if page:
            page.set_default_timeout(5500)
            def capture(r):
                if r.ok and PDF.search(r.url) and source not in ('Ecobank','BNR'):
                    accept(source,r.url,'Browser PDF',page.url,found)
            page.on('response',capture)
        while queue and len(visited)<a.limit:
            url=queue.popleft()
            if url in visited: continue
            visited.add(url)
            scanned.add((source,url))
            print('Archive',url,flush=True)
            try:
                if page and a.deep:
                    snapshots=deep.explore(page,url,source,lambda u,t,base:accept(source,u,t,base,found))
                elif page: snapshots=render(page,url,a.limit)
                else:
                    time.sleep(.7)
                    res=session.get(url,timeout=(12,45))
                    res.raise_for_status()
                    snapshots=[(res.url,res.text)]
                for base,html in snapshots:
                    for u,label in links(html,base):
                        path=unquote(urlsplit(u).path)
                        if PDF.search(u) or (source=='BK' and label.lower().strip()=='download') or (a.country=='Rwanda' and '/download/' in path.lower()) or ('download' in path.lower() and (REPORT.search(label) or source in ('KCB_Group','KCB','BPR') and '/download/' in path)):
                            if source=='Ecobank' and geo.eco(label)!=a.country: continue
                            if source=='CBK' and not re.search('supervision|bsr|banking.sector|annual.report',path+' '+label,re.I): continue
                            if a.country!='Rwanda' and source not in ('RSE','BPR','BK','Equity','CBK','BNR','KCB','KCB_Group') and not REPORT.search(path+' '+label) and not re.search(YEAR+'|audited|financ|[0-9]{6}|/ar[-_]',path+' '+label,re.I): continue
                            if source=='BNR' and not REPORT.search(path+' '+label) and not re.search('fsr|mpfs',path,re.I): continue
                            accept(source,u,label,base,found)
                        elif urlsplit(u).netloc==urlsplit(base).netloc and u not in visited:
                            if source=='Ecobank' or '/wp-json/' in path or re.search(r'\.(jpg|css|js|png|svg|zip|docx?|xlsx?)$',path,re.I): continue
                            if source=='StandardChartered' and not path.startswith('/ke/'): continue
                            if source=='Equity' and not path.startswith('/rw/'): continue
                            if source=='IM_Bank' and not path.startswith('/ke/' if a.country=='Kenya' else '/rw/'): continue
                            if re.search(r'[?&](?:paged|page|pageno|page_number|p)=\d|/page/\d|[?&]year=|rapport|etats.financiers|relat.rio|informacao.financeira|integrated.report|bank.supervision|/reports/?$|/financials|financial.information|financial.performance|annual.report|financial.report|financial.statement|financial.result|financial.stability|monetary.policy.statement|investor.relation|publication|document.center|archive',u+' '+label,re.I) or path.rstrip('/').endswith('/reports') or re.fullmatch(YEAR+'|Next|›|»',label,re.I):
                                if u not in queue and (source,u) not in scanned: queue.append(u)
                    if page:
                        for c in page.context.cookies(base):
                            session.cookies.set(c['name'],c['value'],domain=c['domain'],path=c['path'],secure=c['secure'])
            except Exception as e: fail(source,url,e)
        if page: page.close()
        if queue: fail(source,seed,'Archive page limit reached')
        if not found: fail(source,seed,'No PDF candidates. Check archive manually or use --browser')
        audit.append(dict(source=source,archive=seed,pages_attempted=len(visited),candidates=len(found)))
        for u,(label,base) in found.items(): candidate(source,u,label,base)

    # Preserve a second route when a public archive becomes temporarily unavailable.
    backup=Path(__file__).with_name('backup.csv')
    if backup.exists() and not a.offline and not a.live_only and a.sources.resolve()==Path(__file__).with_name('catalog.csv').resolve():
        with backup.open(encoding='utf-8-sig') as f:
            for row in csv.DictReader(f):
                if row['source']=='BPR' and row['country']=='Rwanda' and any(
                    r['source']=='BPR' and key(row['label'])==key(r['label']) and u in records
                    for u,r in candidates.items()):continue
                if row['country']==a.country and row['source'] in banks_selected and row['url'] not in candidates:
                    candidate(row['source'],row['url'],row['label'],row['archive'])
    if browser: browser.close(); pw.stop()
    if a.deep:deep.flush()
    if 'BPR' in banks_selected and a.country=='Rwanda' and not a.offline:
        checklist=[]
        for ref in geo.read(Path(__file__).with_name('BPR_reference.csv')):
            title=key(ref['label'])
            hits=[u for u,r in {**records,**candidates}.items() if r['source']=='BPR' and (ref['url']==u or title==key(r['label']).replace('download','').strip())]
            done=[u for u in hits if u in records]
            checklist.append(dict(title=ref['label'],url=next(iter(done or hits),''),status='saved' if done else 'unresolved',file=records[done[0]]['file'] if done else ''))
        write(root/(prefix+'BPR_checklist.csv'),checklist,['title','url','status','file'])
    if a.deep and deep.rows:
        issues=[r for r in deep.rows if not r['url'] or (not a.scan and r['url'] not in records)]
        write(root/(prefix+'control_review.csv'),issues,list(deep.rows[0]))
        print('Control observations to review:',len(issues))
    if not a.scan: write(manifest,records.values(),fields)
    write(root/(prefix+'errors.csv'),errors,['source','url','error'])
    write(root/(prefix+'archives.csv'),audit,['source','archive','pages_attempted','candidates'])
    unique={r['sha256']:r for r in records.values()}
    if not a.offline and not candidates: fail('Catalog',a.country,'No candidate links in selected mode')
    if not a.offline: write(root/(prefix+'links.csv'),candidates.values(),['source','url','label','archive'])
    if a.country=='Rwanda' and 'Equity' in banks_selected and not a.offline:
        reference=geo.read(Path(__file__).with_name('Equity_Rwanda_44.csv'))
        for item in reference:
            row=records.get(item['pdf_url'],{})
            item['status']='saved' if row else 'unresolved'
            item['file']=row.get('file','')
            item['sha256']=row.get('sha256','')
        if reference:
            write(root/(prefix+'Equity_checklist.csv'),reference,list(reference[0]))
            print('Equity reference links saved:',sum(bool(r['file']) for r in reference),'of',len(reference))
    if not a.offline:
        stats=[]
        for b in sorted(banks_selected):
            urls={k for k,r in candidates.items() if r['source']==b}
            ok=urls.intersection(records)
            hashes_ok={records[u]['sha256'] for u in ok}
            stats.append(dict(source=b,links=len(urls),cached_or_saved=len(ok),unique_pdfs=len(hashes_ok),unresolved=len(urls-ok),warnings=sum(e['source']==b for e in errors)))
            if b=='Equity' and a.country=='Rwanda' and not a.live_only and len(urls)<44:
                fail(b,'Archive','Fewer than 44 Equity links in the December 2026 reference inventory')
        write(root/(prefix+'bank_audit.csv'),stats,['source','links','cached_or_saved','unique_pdfs','unresolved','warnings'])
        write(root/(prefix+'unresolved.csv'),[r for u,r in candidates.items() if u not in records],['source','url','label','archive'])
    if a.scan:
        geo.summary(a.out,a.sources,False)
        print(root,len(candidates),'candidate links (including direct seeds)',len(errors),'warnings')
        raise SystemExit(2 if errors else 0)
    write(root/'review.csv',[r for r in records.values() if r['review']],fields)
    counts=defaultdict(set)
    banks={b for b,_ in seeds if b!='RSE'} if not a.offline else set()
    for r in unique.values():
        b=r['issuer']
        banks.add(b)
        if r['year']: counts[b,int(r['year'])].add(r['period'])
    rows=[]
    for b in sorted(banks):
        periods=['Supervision'] if b=='CBK' else ['Policy','Stability'] if b=='BNR' else ['Annual','Q1','Q2','Q3','FY']
        start=a.start or min((y for bank,y in counts if bank==b),default=a.end)
        for y in range(start,a.end+1):
            seen=counts[b,y]
            rows.append(dict(issuer=b,year=y,detected=' '.join(sorted(seen)),not_detected=' '.join(k for k in periods if k not in seen)))
    write(root/'coverage.csv',rows,['issuer','year','detected','not_detected'])
    geo.summary(a.out,a.sources,False)
    print(root,len(records),'references',len(unique),'unique PDFs',len(errors),'warnings')
    if errors: raise SystemExit(2)

if __name__=='__main__': main()
