"""List Canada's extra sources (treaties in force, budgets, Finance's explanatory notes) as JSON for library.py."""
import html as h, json, re, sys
from library import fetch
B = 'https://www.canada.ca'
page = fetch(B + '/en/department-finance/programs/tax-policy/tax-treaties/in-force.html')
out, seen = [], set()
for href, label in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', page, re.S):
    href, label = h.unescape(href), re.sub(r'\s+', ' ', h.unescape(re.sub(r'<[^>]+>', ' ', label))).strip()
    if '/tax-treaties/country/' in href:
        url = href if href.startswith('http') else B + href
    elif 'treaty-accord.gc.ca/text-texte.aspx' in href:
        url = 'https://www.treaty-accord.gc.ca/text-texte.aspx?lang=eng&id=' + re.search(r'id=(\d+)', href).group(1)
    else:
        continue
    if url not in seen and label:
        seen.add(url); out.append({'kind': 'treaty', 'url': url, 'title': label})
for y in (2025, 2024, 2023, 2022, 2021):
    out.append({'kind': 'finance', 'url': f'https://www.budget.canada.ca/{y}/report-rapport/tm-mf-en.html', 'title': f'Federal Budget {y}: Tax Measures, Supplementary Information'})
for f, t in {'2026/ita-lir-0126-n-2': 'January 2026', '2025/nwmm-amvm-1-n-2-1125': 'November 2025', '2025/ita-lir-0825-n-1': 'August 2025', '2025/ita-lir-0825-n-2': 'August 2025, Global Minimum Tax Act',
             '2024/nwmm-amvm-0424-n-2': 'April 2024', '2024/nwmm-amvm-0424-n-3': 'April 2024, Global Minimum Tax Act', '2023/ita-lir-1223-n': 'December 2023',
             '2023/ita-lir-0823-n-1': 'August 2023, including EIFEL', '2022/ita-lir-0222-1-n': 'February 2022', '2021/bia-leb-1221-am': 'December 2021, Bill C-8'}.items():
    out.append({'kind': 'finance', 'url': f'https://fin.canada.ca/drleg-apl/{f}-eng.html', 'title': f'Department of Finance explanatory notes, Income Tax Act amendments ({t})'})
open(sys.argv[1], 'w', encoding='utf-8').write(json.dumps(out, ensure_ascii=False, indent=1)); print(len(out), 'sources')
