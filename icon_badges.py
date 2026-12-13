"""Shared unread presentation and multi-resolution Windows icon rendering."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import io
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).with_name('outlookhub.ico')
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)

@dataclass(frozen=True)
class UnreadState:
    total: int
    stale: int
    unavailable: int
    accounts: int

    @property
    def label(self):
        return '99+' if self.total > 99 else str(self.total) if self.total else ''

    @property
    def tooltip(self):
        if not self.accounts:
            return 'Outlook Hub · No accounts'
        if self.unavailable == self.accounts:
            return 'Outlook Hub · Unread counts pending'
        result = f'Outlook Hub · {self.total:,} known unread'
        if self.stale or self.unavailable:
            result += f' ({self.stale} last known, {self.unavailable} unavailable)'
        return result


def unread_state(counts, stale_counts=()):
    counts, stale_counts = list(counts), list(stale_counts)
    live = [n for n in counts if type(n) is int and n >= 0]
    stale = [n for n in stale_counts if type(n) is int and n >= 0]
    return UnreadState(sum(live)+sum(stale), len(stale),
                       len(counts)+len(stale_counts)-len(live)-len(stale),
                       len(counts)+len(stale_counts))


def _font(size):
    for name in ('segoeuib.ttf', 'arialbd.ttf', 'DejaVuSans-Bold.ttf'):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    try:return ImageFont.load_default(size=size)
    except TypeError:return ImageFont.load_default()


def render_icon(label, size, overlay=False):
    """Draw at 4x resolution for a legible badge on 16px notification icons."""
    scale = 4
    n = size*scale
    if overlay:
        im = Image.new('RGBA', (n,n))
    else:
        with Image.open(BASE) as base:
            im = base.convert('RGBA').resize((n,n), Image.Resampling.LANCZOS)
    if label:
        draw = ImageDraw.Draw(im)
        # Tray badge is deliberately large enough to read at 16px.
        h = n if overlay else round(n*.68)
        w = min(n, max(h, round(h*(1.30 if len(label)>1 else 1))))
        x, y = n-w, n-h
        draw.rounded_rectangle((x,y,n-1,n-1), radius=h//2, fill='#ce2038', outline='white', width=max(1,round(n*.035)))
        font = _font(max(8,round(h*.65)))
        while getattr(font,"size",0) > 6 and draw.textbbox((0,0),label,font=font)[2] > w*.83:
            font = _font(font.size-1)
        bounds = draw.textbbox((0,0),label,font=font)
        draw.text((x+(w-bounds[2]+bounds[0])/2-bounds[0], y+(h-bounds[3]+bounds[1])/2-bounds[1]),label,font=font,fill='white')
    return im.resize((size,size), Image.Resampling.LANCZOS)


@lru_cache(maxsize=64)
def icon_png(label, size):
    out = io.BytesIO();render_icon(label,size).save(out,format='PNG');return out.getvalue()


def overlay_ico(label):
    out = io.BytesIO();render_icon(label,32,True).save(out,format='ICO',sizes=[(16,16),(32,32)]);return out.getvalue()
