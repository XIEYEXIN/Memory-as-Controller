import re,html
from pathlib import Path
root=Path(__file__).resolve().parents[1]
src=(root/'README.md').read_text()
intro,*items=src.split('<details>')
assert items
esc=html.escape
nav=[];body=[]
for i,x in enumerate(items,1):
    title=esc(x.split('<summary>')[1].split('</summary>')[0])
    tag=chr(96)*4
    note=esc(x.split('</summary>')[1].split(tag+'text')[0].strip())
    original=x.split(tag+'text\n')[1].split('\n'+tag)[0]
    seq=re.split(r'(?m)^\[(system|system fragment|user|assistant|response_format)\]\n',original)
    assert seq[0]==''
    nav.append(f'<a href="#s{i}">{title}</a>')
    parts=[]
    for role,msg in zip(seq[1::2],seq[2::2]):
        show='' if role=='system' and len(msg)>8000 and 3<=i<=17 else ' open'
        parts.append(f'<details{show}><summary>{role} · {len(msg):,} 字符</summary><pre>{esc(msg)}</pre></details>')
    body.append(f'<section id="s{i}"><h2>{title}</h2><p>{note}</p>'+''.join(parts)+'</section>')
page="""<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>SpatialClaw · Fresh no-tool 完整请求</title>
<style>
*{box-sizing:border-box}body{margin:0;display:grid;grid-template-columns:285px 1fr;background:#f5f6f7;color:#152734;font:15px/1.65 system-ui,sans-serif}nav{height:100vh;position:sticky;top:0;overflow:auto;background:#132b3d;padding:20px 10px}a{color:#dce9f3;display:block;padding:6px 10px;text-decoration:none;font-size:13px;border-radius:4px}a:hover,a:focus{background:#245466}main{width:100%;min-width:0;max-width:1080px;margin:auto;padding:22px 4vw 100px}h1,h2{line-height:1.25}section{padding-top:16px;margin-top:25px;border-top:1px solid #b7cbd4}section:target h2{color:#00665c}details{margin:8px 0;background:white;border-radius:8px;border:1px solid #d9e3ea}summary{cursor:pointer;font-weight:600;padding:10px 14px;color:#075e59}pre{margin:0;padding:15px;border-top:1px solid #e6e8ec;white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.6 ui-monospace,monospace}button{cursor:pointer;padding:6px 10px;border:1px solid #92b2bf;background:white;border-radius:6px;margin-right:8px}@media(max-width:800px){body{display:block}nav{height:180px;position:static}}
</style><nav><a href="#top"><b>SpatialClaw / Fresh no-tool</b></a>"""+''.join(nav)+"""</nav><main id="top"><h1>SpatialClaw · Fresh no-tool</h1>"""+''.join('<p>'+esc(line.lstrip('- '))+'</p>' for line in intro.splitlines() if line and not line.startswith('#'))+"""<p>重复的长 system 默认折叠。点击角色名可查看全文。</p><button onclick="document.querySelectorAll('details').forEach(d=>d.open=true)">全部展开</button><button onclick="document.querySelectorAll('details').forEach(d=>d.open=false)">全部折叠</button>"""+''.join(body)+'</main></html>'
assert 'base64,' not in page
(root/'docs/prompts.html').write_text(page)
print(len(page),page.count('<pre>'))
