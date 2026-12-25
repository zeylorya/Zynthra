"""Turns the minified page into the two builds: single file, and page + walls/ folder."""
import pathlib,base64,re
Z=pathlib.Path(__file__).resolve().parent.parent
page=(Z/'src/zynthra.min.html').read_text()
ids=re.findall(r'"?id"?:"([a-z0-9]+)","?name"?:"[^"]*","?by"?:"[^"]*","?built"?:1(,"?video"?:1)?',page)
assert len(ids)==len(list((Z/'walls').iterdir())),len(ids)
files=[(i,Z/'walls'/(i+('.mp4' if v else '.webp'))) for i,v in ids]
# The single file skips the animated wallpapers to stay small; the website keeps them all.
head,sep,rest=page.partition('<meta charset="utf-8">');assert sep
single=head+sep+"<script>window.ZYN_NO_VIDEO=1</script>"+rest+''.join(f'<script type="text/plain" id="wf-{i}">{base64.b64encode(f.read_bytes()).decode()}</script>' for i,f in files if f.suffix!='.mp4')+'<i hidden></i>'
(Z/'zynthra.html').write_text(single)
(Z/'index.html').write_text(head+sep+"<script>window.ZYN_WALL_DIR='walls/'</script>"+rest)
print('single',len(single)/1e6,'MB  index',len(page)/1e6,'MB')
