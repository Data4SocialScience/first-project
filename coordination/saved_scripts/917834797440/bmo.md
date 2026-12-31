Stacked on #91 (Presenter). In a tall video, captions with the position `center` lay across the mouth of the speaking person.

- When a lip-synced person fills the picture, these captions move down to about three quarters of the height, for the whole video, so they do not hop. This concerned `fast_explainer` and every plain FFmpeg caption.
- The news styles were already right: their drawn captions lie between 60 and 87% of the height.
- Wide videos, videos without a person, and the split picture (person above, footage below) are unchanged.
- Found while looking: three lines of drawn Urdu were cut a little at the bottom. They now get slightly smaller. One and two lines are unchanged.

**Checked:** 57 related tests, 4 of them new, and a picture with a drawn person. **Not checked:** the full suite, a real person.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
