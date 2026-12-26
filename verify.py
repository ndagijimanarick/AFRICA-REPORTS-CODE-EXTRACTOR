from pathlib import Path
from tempfile import TemporaryDirectory
import contextlib,sys,io,os
import banks,geography as geo
def verify():
    cat=geo.read(geo.HERE/'catalog.csv')
    bk=geo.read(geo.HERE/'backup.csv')
    assert len(geo.COUNTRIES)==54
    for t,c in [('Niger','Niger'),('Nigeria','Nigeria'),('South Sudan','South Sudan'),('DR Congo','DR Congo'),('Guinea-Bissau','Guinea-Bissau')]:assert geo.eco(t)==c
    rows=[]
    with TemporaryDirectory() as tmp:
        for code,c in geo.COUNTRIES.items():
            assert geo.resolve(code)==geo.resolve(c)==c
            sources=[r for r in cat if r['country']==c]
            archives=[r for r in sources if not banks.PDF.search(r['url'])]
            count=0
            if sources:
                sys.argv=['banks.py','--country',code,'--scan','--backup-only','--out',tmp]
                with contextlib.redirect_stdout(io.StringIO()):
                    try:banks.main()
                    except SystemExit as e:assert e.code==0,(code,e)
                count=len(geo.read(Path(tmp)/banks.clean(c)/'scan_links.csv'))
                assert count>0,c
            rows.append(dict(code=code,country=c,archive_seeds=len(archives),bundled_pdf_candidates=count,source_labels=' | '.join(sorted(set(r['institution'] for r in sources)))))
        assert len(geo.read(Path(tmp)/'Africa_progress.csv'))==54
    banks.write(geo.HERE/'coverage_by_country.csv',rows,list(rows[0]))
    print(len(cat),'catalog entries,',sum(bool(r['bundled_pdf_candidates']) for r in rows),'countries with candidates,',sum(r['bundled_pdf_candidates'] for r in rows),'candidate references')
if __name__=='__main__':verify()
