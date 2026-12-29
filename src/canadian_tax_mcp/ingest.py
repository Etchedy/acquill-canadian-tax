"""Operator-only bounded CRA ingestion. Not exposed as an MCP tool."""
import argparse
import asyncio
import json
import re
import sys
import time
from collections import deque
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser
from bs4 import BeautifulSoup
from .core import Index, Web, canonical, html_document, now

ROOT='https://www.canada.ca'
PUB='/en/revenue-agency/services/forms-publications/publications/'
# The guides accountants reach for most, beside the folios: T2, payroll, taxable benefits, employee or self-employed,
# T4 and T4A slips, employment expenses, capital gains, business income, rental income, partnerships, trusts, GST/HST.
GUIDES=['t4012','t4001','t4130','rc4110','rc4120','rc4157','t4044','t4037','t4002','t4036','t4068','t4013','rc4022',
        'rc4027','rc4058','t4032','rc4082',
        # Added Dec 2026: non-profits (T1044), non-residents, newcomers, registered plans, farming, deaths, medical and disability
        # credits, SR&ED, investment slips, charities, new housing and rental rebates, public service bodies, support payments, students.
        't4117','t4058','t4055','t4144','t4145','t4061','t4040','t4079','t4003','t4011','rc4065','rc4064','t4088','t4015','t4033',
        'rc4028','rc4052','rc4231','rc4034','rc4049','rc4081','rc4091','p102','p105','rc4177','rc4466','rc4649','t4005']
SEEDS=[
 ROOT+'/en/revenue-agency/services/tax/technical-information/income-tax/income-tax-folios-index.html',
 ROOT+'/en/revenue-agency/services/tax/technical-information/technical-information-gst-hst/gst-hst-memoranda-series.html',
 *[ROOT+PUB+code+'.html' for code in GUIDES],
]
FOLIOS='/en/revenue-agency/services/tax/technical-information/income-tax/income-tax-folios-index/'
MEMO=re.compile(r'^'+re.escape(PUB)+r'\d{1,2}(?:-\d{1,2}){1,2}(?:-\d)?(?:\.html|/[^/]+\.html)$')
GUIDE=re.compile(r'^'+re.escape(PUB)+'(?:'+'|'.join(GUIDES)+r')(?:\.html|/[^/]+\.html)$')

def wanted(path):
    """Folios, the GST/HST memoranda and the listed guides (each guide's landing page and its chapters)."""
    return path.startswith(FOLIOS) or bool(MEMO.match(path)) or bool(GUIDE.match(path))

async def ingest(path, max_pages=600, delay=1.0):
    index,web=Index(path),Web()
    robot_text,_=await web.get(ROOT+'/robots.txt')
    robots=RobotFileParser();robots.parse(robot_text.splitlines())
    queue=deque((url,0) for url in SEEDS);seen=set();failures=[];saved=0
    while queue and len(seen)<max_pages:
        url,depth=queue.popleft()
        try:url=canonical(url)
        except ValueError:continue
        if url in seen:continue
        seen.add(url)
        if not robots.can_fetch('AcquillCanadianTaxMCP',url):
            failures.append({'url':url,'reason':'robots_disallowed'});continue
        try:
            html,_=await web.get(url)
            title,modified,blocks=html_document(html)
            index.put(url,title,modified,blocks);saved+=1
            print(f'Indexed {saved}: {title}',flush=True)
            if depth<3:
                soup=BeautifulSoup(html,'html.parser');main=soup.find('main') or soup
                for a in main.select('a[href]'):
                    link=urljoin(url,a['href']).split('#')[0]
                    if wanted(urlsplit(link).path) and link not in seen:
                        queue.append((link,depth+1))
        except Exception as e:
            failures.append({'url':url,'reason':str(e)})
        await asyncio.sleep(max(0.5,delay))
    report={'completed_at':now(),'saved_this_run':saved,'visited':len(seen),'queued_remaining':len(queue),
            'coverage':index.coverage(),'failures':failures,'seeds':SEEDS}
    with open(path+'.ingestion.json','w') as f:json.dump(report,f,indent=2)
    return report

def main():
    # A title with a non-breaking hyphen made print() fail on a Windows console (cp1252) and lost that page.
    if hasattr(sys.stdout,"reconfigure"):sys.stdout.reconfigure(errors="replace")
    parser=argparse.ArgumentParser();parser.add_argument('--db',default='data/cra.sqlite3');parser.add_argument('--max-pages',type=int,default=600)
    args=parser.parse_args()
    if not 1<=args.max_pages<=1000:parser.error('max-pages must be 1–1000')
    print(json.dumps(asyncio.run(ingest(args.db,args.max_pages)),indent=2))
if __name__=='__main__':main()
