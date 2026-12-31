"""Makes the pictures of a finished test sheet large: wide pages, a click shows one in full size.

    python large_pictures.py <sheet.html>      changes this one file, not the shared tool
"""
import sys
from pathlib import Path

ADDED = """<style id="large">main{max-width:1760px}.media{grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr))}
.media img{cursor:zoom-in}#full{position:fixed;inset:0;z-index:9;background:#10151b;display:none;cursor:zoom-out}
#full.on{display:flex;align-items:center;justify-content:center}#full img{width:100%;height:100%;max-height:none;border-radius:0}</style>
<div id="full"></div><script>
const full=document.getElementById('full');
document.addEventListener('click',e=>{const p=e.target.closest('.media img');
if(p){full.replaceChildren(Object.assign(new Image(),{src:p.src,alt:''}));full.classList.add('on')}else full.classList.remove('on')});
document.addEventListener('keydown',e=>{if(e.key==='Escape')full.classList.remove('on')});
</script>
"""
path = Path(sys.argv[1])
page = path.read_text(encoding="utf-8")
assert 'id="large"' not in page, "already done"
head, end, tail = page.rpartition("</body>")
page = head + ADDED + end + tail if end else page + ADDED
page = page.replace("Please judge as a viewer,", "Click on a picture to see it large. Please judge as a viewer,", 1)
path.write_text(page, encoding="utf-8", newline="\n")
print("done", path)
