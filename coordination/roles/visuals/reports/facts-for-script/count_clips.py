"""How many clips of a search carry every word of it. The same function as in the repair (branch feat/subject-a-camera-can-see).

From other code:  from count_clips import clips_in_stock ; clips_in_stock(hits, "robot")   (hits = the list "hits" of one Pixabay answer)
Needs PYTHONPATH=E:/content-engine/work/visuals-brands/src and the Python of E:/content-engine/work/visuals/.venv. It makes no search itself.
"""
from vp.providers.pixabay import has_every_word

def clips_in_stock(hits, search):
    return sum(has_every_word(hit, search) and not hit.get("isAiGenerated") for hit in hits)
