"""Country names, aliases and mixed-country archive routing."""
import csv, re, unicodedata
from pathlib import Path
from datetime import datetime
HERE=Path(__file__).resolve().parent
def read(path):
    if not path.exists(): return []
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
COUNTRIES={r['code']:r['country'] for r in read(HERE/'countries.csv')}
def norm(v):
    return re.sub('[^a-z0-9]+',' ',unicodedata.normalize('NFKD',v.lower()).encode('ascii','ignore').decode()).strip()
aliases={'CF':['central afrique','centrafrique','rca'],'CD':['rdc','drc','congo rdc','democratic republic of the congo','congo kinshasa'],'CG':['congo brazzaville'],'CI':['ivory coast','cote divoire'],'CV':['cape verde'],'TD':['tchad'],'GW':['guine bissau'],'GN':['guinee'],'CM':['cameroun'],'TZ':['tanzanie'],'BJ':['benin'],'SZ':['swaziland'],'UG':['ouganda'],'ZA':['rsa']}
names={norm(name):code for code,name in COUNTRIES.items()}
names.update({name:code for code,words in aliases.items() for name in words})
def resolve(value):
    return COUNTRIES.get(value.upper()) or COUNTRIES.get(names.get(norm(value)))
def eco(label):
    text=' '+norm(label)+' '
    hits={code for name,code in names.items() if ' '+name+' ' in text}
    if 'GW' in hits:hits.discard('GN')
    if 'SS' in hits:hits.discard('SD')
    if not hits and ' congo ' in text and 'democratic' not in text: hits.add('CG')
    if len(hits)==1:return COUNTRIES[hits.pop()]
def summary(out,source,show):
    out.mkdir(exist_ok=True,parents=True)
    rows=read(source)
    result=[]
    for code,country in COUNTRIES.items():
        folder=out/re.sub('[^a-zA-Z0-9_-]+','_',country).strip('_')
        sites=[r for r in rows if r['country']==country]
        docs=read(folder/'manifest.csv')
        years=[r['year'] for r in docs if r['year']]
        status='NO SOURCE' if not sites else 'Not run'
        runs=[p for p in [folder/'scan_errors.csv',folder/'errors.csv'] if p.exists()]
        last=max(runs,key=lambda p:p.stat().st_mtime) if runs else None
        warnings=''
        stamp=''
        if last:
            warnings=len(read(last))
            status='Scan' if last.name.startswith('scan') else 'Collection'
            if warnings:status+=' warnings'
            stamp=datetime.fromtimestamp(last.stat().st_mtime).isoformat(timespec='seconds')
        row=[code,country,len(sites),len({r['sha256'] for r in docs if (folder/r['file']).is_file()}),min(years,default=''),max(years,default=''),warnings,status,stamp]
        result.append(row)
        if show:print(f'{code}  {country:26} sources {len(sites):3}  PDFs {row[3]:4}  {status}')
    with (out/'Africa_progress.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f); w.writerow(['code','country','sources','unique_files','first_year','last_year','warnings','last_activity','timestamp']);w.writerows(result)
