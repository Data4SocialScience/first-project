"""Free: the plan for ONE job, the smiling photo with Wan-Animate-2. Sends nothing."""
import json
from pathlib import Path

from presenter_jobs import plan

here = Path(__file__).resolve().parent
PHOTO = here.parent / 'photo-test-2/people/man-smiling/photo/photo/photo.png'  # the same picture LivePortrait gets
WORDS = ('人物外观描述：一位成年男性，深棕色短发向后梳起，浅色皮肤，留着短胡茬，面带微笑，露出整齐的牙齿。'
         '他身穿蓝色三件套西装，内搭白色衬衫，系深棕色领带，领带上别着银色领带夹。'
         '背景描述：背景为深灰色的墙面，光线柔和均匀，无其他物品。')
FRAMES = 241  # 9.6 seconds, three pieces of the model
if __name__ == '__main__':
    minutes = plan.suggested_minutes('wan-animate-2', FRAMES)
    made = plan.make_plan('wan-animate-2', [{
        'id': 'photo', 'frames': FRAMES, 'photo': PHOTO, 'motion': here / 'movement-241.mp4',
        'canvas': [1080, 1920], 'prompt': WORDS}], minutes=minutes, hourly_usd=2.75)
    (here / 'plan.json').write_text(json.dumps(made, indent=2, ensure_ascii=False), encoding='utf-8')
    e = plan.expected_minutes('wan-animate-2', FRAMES)
    print('PLAN', made['identity'][:12], made['limits'], 'expected', round(e, 1), 'min', round(e * 2.75 / 60, 2), 'USD')
