"""vp — modular automated video pipeline.

Macro boundaries live in docs/00-build-brief.md; this package must never
silently weaken one. Media crosses boundaries as artifact references, never
bytes (brief §5.4).
"""

__version__ = "0.1.0"

from vp.redaction import RedactingFilter as RedactingFilter
from vp.redaction import install_redacting_filter

install_redacting_filter()
