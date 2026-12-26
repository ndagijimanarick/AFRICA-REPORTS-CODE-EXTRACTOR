"""Local end-to-end browser test, no external sites needed."""
import http.server, threading, tempfile,sys,os,csv,fitz
from pathlib import Path
from unittest.mock import patch
import playwright.sync_api as pw
import banks
HTML="""<button role="tab" onclick="switchTab('results')">Financial Results</button>
<button role="tab" onclick="switchTab('annual')">Annual Reports</button>
<button role="tab" onclick="switchTab('briefing')">Investor Briefings</button>
<select id="yr"><option>Select Year</option><option>2025</option><option>2024</option></select>
<select id="qt"><option>Select Quarter</option><option>Q1</option><option>Q2</option></select>
<button onclick="window.open('/file/'+tab+yr.value+(tab=='results'?qt.value:'')+'.pdf')">Open Document</button>
<script>let tab='results';function switchTab(t){tab=t;qt.hidden=t!='results'; yr.selectedIndex=0}</script>"""
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        p=self.path
        mime='text/html'
        if p=='/im':b=HTML.encode()
        elif p=='/bpr':b=b'<a href="/download/signed?sig=123">BPR Integrated Report 2025</a>'
        elif p.startswith('/rse'):
            i=int(p[-1]) if '=' in p else 1
            b=(f'<article>I&amp;M Bank Rwanda 202{i} <a href="/uploads/reports/{i}.pdf">Download</a></article>'+ (f'<a href="?paged={i+1}">{i+1}</a>' if i<3 else '')).encode()
        elif p=='/favicon.ico':b=b''
        else:
            mime='application/pdf'
            with fitz.open() as doc:
                doc.new_page().insert_text((50,50),'Report 2025 '+p)
                b=doc.tobytes()
        self.send_response(200);self.send_header('Content-Type',mime);self.end_headers();self.wfile.write(b)
def test():
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    orig=pw.BrowserType.launch
    with tempfile.TemporaryDirectory() as tmp,patch.object(pw.BrowserType,'launch',lambda self,**kw:orig(self,executable_path=os.getenv('TEST_CHROMIUM'),**kw)):
        cat=Path(tmp)/'test.csv'
        cat.write_text('country,institution,url\n'+''.join(f'Rwanda,{bank},http://127.0.0.1:{server.server_port}/{route}\n' for bank,route in [('IM_Bank','im'),('BPR','bpr'),('RSE','rse')]))
        sys.argv=['banks.py','--country','RW','--deep','--out',tmp,'--sources',str(cat),'--delay','100']
        try:banks.main()
        except SystemExit:pass
        root=Path(tmp)/'Rwanda'
        print((root/'bank_audit.csv').read_text())
        print((root/'errors.csv').read_text()[:500])
        rr=banks.geo.read(root/'manifest.csv')
        from collections import Counter
        counts=Counter(r['source'] for r in rr)
        print([r['url'] for r in rr])
        print((root/'control_review.csv').read_text()[:450])
        assert counts=={'IM_Bank':8,'BPR':1,'RSE':3},counts
    server.shutdown()
if __name__=='__main__':test()
