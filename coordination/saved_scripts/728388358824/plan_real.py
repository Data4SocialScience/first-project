"""What does the real planner's fixed answer give the pipeline? No network."""
import inspect
from vp.pipeline import planned_visual_sources, visual_source_error
from vp.providers import ollama
src=inspect.getsource(ollama)
allowed=planned_visual_sources('footage',avatar_enabled=True)
print('pipeline allows',allowed,'| planner reads that list:', 'allowed_visual_sources' in src, '| planner mentions avatar:', 'avatar' in src)
print('an all-stock plan is refused:', bool(visual_source_error('stock',allowed)))
