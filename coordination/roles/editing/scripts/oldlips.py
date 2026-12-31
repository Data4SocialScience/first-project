"""The behaviour before the repair: the plan is simply made again, and nothing refuses."""
import vp.adapters.lipsync_person as lp, vp.pipeline as p
lp.refuse_other_lips = lambda *a, **k: None
p.OfflinePipeline._plan_of_the_paid_lips = lambda self, job: None
