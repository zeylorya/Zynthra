"""Turns the minified page into the two builds: single file, and page + walls/ folder."""
import pathlib,base64,re
Z=pathlib.Path(__file__).resolve().parent.parent
page=(Z/'src/zynthra.min.html').read_text()
ids=re.findall(r'"?id"?:"([a-z0-9]+)","?name"?:"[^"]*","?by"?:"[^"]*","?built"?:1(,"?video"?:1)?',page)
assert len(ids)==len(list((Z/'walls').iterdir())),len(ids)
files=[(i,Z/'walls'/(i+('.mp4' if v else '.webp'))) for i,v in ids]
single=page+''.join(f'<script type="text/plain" id="wf-{i}">{base64.b64encode(f.read_bytes()).decode()}</script>' for i,f in files)+'<i hidden></i>'
(Z/'zynthra.html').write_text(single)
head,sep,rest=page.partition('<meta charset="utf-8">');assert sep
(Z/'index.html').write_text(head+sep+"<script>window.ZYN_WALL_DIR='walls/'</script>"+rest)
print('single',len(single)/1e6,'MB  index',len(page)/1e6,'MB')
