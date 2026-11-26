"""Generate original, clearly-labelled illustrative product images for demo listings.

Each image is drawn from simple shapes with Pillow (no third-party or copyrighted
imagery), shows a recognisable sketch of the item type plus the listing title, and
carries a small "Demo illustration" label so it is never mistaken for a real photo.
"""

import hashlib
import io
import math

from PIL import Image, ImageDraw, ImageFont

W, H = 1200, 900
CX, CY = 600, 380

PALETTES = [
    ('#e8f5ec', '#cdeedb', '#087b44', '#f6c445'),
    ('#e9f1fb', '#d3e4f7', '#1f5fa8', '#f08a4b'),
    ('#f5eefb', '#e6d9f5', '#6d3fb0', '#4fc3a1'),
    ('#fdf3e7', '#f8e1c2', '#b8621b', '#3a86ff'),
    ('#eef6f7', '#d3ecee', '#14707a', '#ef476f'),
    ('#fbeff1', '#f5d5dc', '#a8324a', '#ffd166'),
    ('#f2f4e8', '#e2e8c8', '#5b6b12', '#7b61ff'),
]


def _font(size):
    for name in ('arialbd.ttf', 'DejaVuSans-Bold.ttf', 'LiberationSans-Bold.ttf'):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _wrap(draw, text, font, width):
    words, lines, line = text.split(), [], ''
    for word in words:
        test = f'{line} {word}'.strip()
        if draw.textlength(test, font=font) <= width:
            line = test
        else:
            lines.append(line)
            line = word
    lines.append(line)
    return lines[:2] if len(lines) <= 2 else lines[:1] + [lines[1][:-1] + '…']


# ── Item sketches ─────────────────────────────────────────────────────────────
def _book(d, c, a, title):
    d.rounded_rectangle((430, 170, 770, 600), 18, fill=c)
    d.rectangle((430, 170, 470, 600), fill=_shade(c))
    d.rectangle((770, 190, 790, 590), fill='#ffffff')
    d.rectangle((500, 230, 730, 250), fill=a)
    f = _font(30)
    for i, line in enumerate(_wrap(d, title.split('–')[0].split('(')[0], f, 230)):
        d.text((500, 280 + i * 40), line, fill='#ffffff', font=f)
    d.rectangle((500, 520, 640, 532), fill=a)


def _notebook(d, c, a, _):
    d.rounded_rectangle((440, 170, 760, 600), 16, fill='#ffffff', outline=c, width=8)
    for y in range(240, 580, 36):
        d.line((480, y, 730, y), fill=_tint(c), width=4)
    for y in range(195, 590, 50):
        d.ellipse((425, y, 455, y + 22), outline=c, width=6)
    d.rectangle((480, 200, 650, 222), fill=a)


def _device(d, c, a, kind):
    if kind == 'phone':
        d.rounded_rectangle((500, 150, 700, 610), 36, fill='#22252b')
        d.rounded_rectangle((515, 185, 685, 575), 18, fill=c)
        d.ellipse((590, 160, 610, 175), fill='#555')
    elif kind == 'tablet':
        d.rounded_rectangle((430, 170, 770, 610), 30, fill='#22252b')
        d.rounded_rectangle((455, 200, 745, 580), 10, fill='#f4f1e8')
        for y in range(240, 560, 34):
            d.line((485, y, 715, y), fill='#c9c4b5', width=6)
    elif kind == 'calculator':
        d.rounded_rectangle((480, 150, 720, 610), 28, fill='#2b2f36')
        d.rounded_rectangle((505, 180, 695, 270), 10, fill='#b9d3b0')
        for row in range(5):
            for col in range(4):
                x, y = 510 + col * 46, 295 + row * 60
                d.rounded_rectangle((x, y, x + 36, y + 42), 8, fill=a if (row, col) == (4, 3) else '#4a505a')
    elif kind == 'monitor':
        d.rounded_rectangle((360, 170, 840, 500), 16, fill='#22252b')
        d.rectangle((380, 190, 820, 480), fill=c)
        d.polygon([(560, 500), (640, 500), (670, 580), (530, 580)], fill='#3a3f47')
        d.rounded_rectangle((470, 575, 730, 600), 10, fill='#3a3f47')
    elif kind == 'laptop':
        d.rounded_rectangle((400, 180, 800, 470), 18, fill='#2b2f36')
        d.rectangle((420, 200, 780, 450), fill=c)
        d.polygon([(340, 480), (860, 480), (900, 560), (300, 560)], fill='#9aa1ab')
        d.rounded_rectangle((540, 495, 660, 520), 6, fill='#7b828c')
    elif kind == 'keyboard':
        d.rounded_rectangle((320, 300, 880, 520), 24, fill='#2b2f36')
        for row in range(4):
            for col in range(12):
                x, y = 345 + col * 44, 325 + row * 46
                d.rounded_rectangle((x, y, x + 36, y + 36), 6, fill=c if (row + col) % 7 else a)
    elif kind == 'router':
        d.rounded_rectangle((420, 380, 780, 500), 24, fill='#2b2f36')
        for x in (470, 730):
            d.rounded_rectangle((x - 10, 220, x + 10, 390), 8, fill='#2b2f36')
        for i, x in enumerate(range(480, 720, 50)):
            d.ellipse((x, 430, x + 20, 450), fill=a if i % 2 else c)
    elif kind == 'drive':
        d.rounded_rectangle((470, 200, 730, 560), 30, fill='#2b2f36')
        d.rounded_rectangle((495, 225, 705, 535), 22, fill=c)
        d.ellipse((585, 490, 615, 520), fill=a)
        d.line((600, 560, 600, 640), fill='#2b2f36', width=12)


def _headphones(d, c, a, _):
    d.arc((410, 150, 790, 560), 180, 360, fill='#2b2f36', width=34)
    for x in (390, 700):
        d.rounded_rectangle((x, 330, x + 110, 520), 40, fill=c)
        d.rounded_rectangle((x + 25, 355, x + 85, 495), 26, fill=_shade(c))


def _speaker(d, c, a, _):
    d.rounded_rectangle((420, 230, 780, 560), 70, fill=c)
    d.ellipse((520, 300, 680, 460), fill=_shade(c))
    d.ellipse((560, 340, 640, 420), fill=a)
    d.rounded_rectangle((470, 190, 730, 240), 25, outline='#2b2f36', width=14)


def _mouse(d, c, a, _):
    d.rounded_rectangle((500, 200, 700, 560), 100, fill=c)
    d.line((600, 200, 600, 330), fill='#ffffff', width=8)
    d.rounded_rectangle((588, 250, 612, 300), 10, fill=a)


def _charger(d, c, a, _):
    d.rounded_rectangle((470, 220, 650, 420), 24, fill='#f7f7f7', outline='#2b2f36', width=8)
    for x in (520, 590):
        d.rectangle((x, 160, x + 18, 225), fill='#9aa1ab')
    d.line([(560, 420), (560, 500), (700, 540), (760, 470)], fill=c, width=16, joint='curve')
    d.rounded_rectangle((740, 430, 790, 480), 10, fill=a)


def _watch(d, c, a, _):
    d.rounded_rectangle((545, 150, 655, 610), 30, fill=_shade(c))
    d.rounded_rectangle((490, 270, 710, 490), 50, fill='#22252b')
    d.rounded_rectangle((515, 295, 685, 465), 36, fill=c)
    d.line((600, 380, 600, 320), fill='#ffffff', width=8)
    d.line((600, 380, 650, 400), fill=a, width=8)


def _fan(d, c, a, _):
    d.ellipse((410, 150, 790, 530), outline='#2b2f36', width=12)
    for ang in (0, 120, 240):
        x = 600 + 120 * math.cos(math.radians(ang))
        y = 340 + 120 * math.sin(math.radians(ang))
        d.ellipse((x - 75, y - 55, x + 75, y + 55), fill=c)
    d.ellipse((570, 310, 630, 370), fill=a)
    d.rectangle((585, 530, 615, 600), fill='#2b2f36')
    d.rounded_rectangle((500, 595, 700, 625), 12, fill='#2b2f36')


def _stand(d, c, a, _):
    d.polygon([(380, 520), (820, 520), (760, 300), (440, 300)], fill=_tint(c), outline=c)
    d.line((440, 300, 380, 560), fill=c, width=18)
    d.line((760, 300, 820, 560), fill=c, width=18)
    d.rounded_rectangle((470, 230, 730, 300), 10, fill='#2b2f36')


def _bag(d, c, a, _):
    d.rounded_rectangle((440, 230, 760, 610), 60, fill=c)
    d.arc((510, 140, 690, 320), 180, 360, fill=_shade(c), width=26)
    d.rounded_rectangle((490, 400, 710, 540), 26, fill=_shade(c))
    d.line((510, 420, 690, 420), fill=a, width=8)


def _table(d, c, a, _):
    d.rounded_rectangle((330, 280, 870, 330), 10, fill=c)
    for x in (370, 800):
        d.rectangle((x, 330, x + 30, 600), fill=_shade(c))
    d.rectangle((640, 330, 790, 410), fill=_tint(c))
    d.rounded_rectangle((690, 360, 740, 372), 4, fill=a)


def _chair(d, c, a, _):
    d.rounded_rectangle((470, 150, 730, 380), 40, fill=c)
    d.rounded_rectangle((440, 390, 760, 460), 26, fill=_shade(c))
    d.rectangle((585, 460, 615, 560), fill='#2b2f36')
    for x in (470, 600, 730):
        d.line((600, 560, x, 610), fill='#2b2f36', width=12)
        d.ellipse((x - 16, 600, x + 16, 632), fill='#2b2f36')


def _shelf(d, c, a, _):
    d.rectangle((420, 140, 780, 620), outline=c, width=20)
    for y in (260, 380, 500):
        d.rectangle((420, y, 780, y + 16), fill=c)
    colors = [a, _shade(c), '#5e6ad2', '#e76f51']
    for i, x in enumerate(range(450, 700, 38)):
        d.rectangle((x, 170 if i % 2 else 190, x + 28, 260), fill=colors[i % 4])


def _soft(d, c, a, kind):
    if kind == 'beanbag':
        d.ellipse((380, 260, 820, 620), fill=c)
        d.ellipse((450, 200, 750, 470), fill=_shade(c))
    elif kind == 'mattress':
        d.rounded_rectangle((300, 330, 900, 520), 50, fill=c)
        d.rounded_rectangle((300, 330, 900, 390), 30, fill=_tint(c))
        d.rounded_rectangle((330, 280, 520, 350), 30, fill='#ffffff')
    elif kind == 'bedding':
        d.rounded_rectangle((340, 300, 860, 560), 30, fill=c)
        for x in range(380, 840, 60):
            d.line((x, 300, x, 560), fill=_tint(c), width=10)
        d.rounded_rectangle((380, 230, 600, 320), 40, fill='#ffffff')
        d.rounded_rectangle((620, 230, 840, 320), 40, fill='#ffffff')
    elif kind == 'mat':
        d.rounded_rectangle((300, 420, 760, 500), 20, fill=c)
        d.ellipse((700, 330, 900, 530), fill=_shade(c))
        d.ellipse((760, 390, 840, 470), fill=_tint(c))


def _rack(d, c, a, _):
    d.line((400, 600, 600, 220), fill='#7b828c', width=14)
    d.line((800, 600, 600, 220), fill='#7b828c', width=14)
    for y in range(300, 520, 50):
        d.line((420, y, 780, y), fill='#9aa1ab', width=6)
    d.rectangle((470, 300, 560, 420), fill=c)
    d.rectangle((620, 350, 730, 470), fill=a)


def _board(d, c, a, _):
    d.rounded_rectangle((340, 170, 860, 560), 16, fill='#c79a63')
    d.rectangle((370, 200, 830, 530), fill='#ffffff')
    d.line((410, 260, 640, 260), fill=c, width=10)
    d.line((410, 320, 760, 320), fill=c, width=10)
    d.line((410, 380, 560, 380), fill=a, width=10)
    d.rounded_rectangle((680, 440, 800, 470), 8, fill=a)


def _basket(d, c, a, _):
    d.polygon([(420, 260), (780, 260), (730, 600), (470, 600)], fill=c)
    for y in range(300, 600, 50):
        d.line((430, y, 770, y), fill=_shade(c), width=6)
    d.rounded_rectangle((400, 230, 800, 280), 20, fill=_shade(c))


def _bicycle(d, c, a, _):
    for x in (420, 780):
        d.ellipse((x - 140, 330, x + 140, 610), outline='#2b2f36', width=16)
        d.ellipse((x - 14, 456, x + 14, 484), fill='#2b2f36')
    pts = [(420, 470), (560, 300), (720, 300), (780, 470), (600, 470), (420, 470)]
    d.line(pts, fill=c, width=18, joint='curve')
    d.line((600, 470, 560, 300), fill=c, width=18)
    d.line((720, 300, 700, 240), fill='#2b2f36', width=12)
    d.line((660, 240, 750, 240), fill='#2b2f36', width=12)
    d.rounded_rectangle((520, 270, 600, 292), 10, fill='#2b2f36')
    d.ellipse((585, 455, 615, 485), fill=a)


def _helmet(d, c, a, _):
    d.chord((380, 200, 820, 640), 180, 360, fill=c)
    for x in range(470, 760, 70):
        d.rounded_rectangle((x, 260, x + 30, 380), 14, fill=_shade(c))
    d.rectangle((380, 410, 820, 440), fill='#2b2f36')
    d.line((470, 440, 560, 560), fill='#2b2f36', width=8)


def _lock(d, c, a, _):
    d.arc((470, 140, 730, 420), 180, 360, fill='#9aa1ab', width=36)
    d.line((488, 280, 488, 330), fill='#9aa1ab', width=36)
    d.line((712, 280, 712, 330), fill='#9aa1ab', width=36)
    d.rounded_rectangle((430, 320, 770, 590), 36, fill=c)
    d.ellipse((580, 410, 620, 450), fill='#2b2f36')
    d.rectangle((592, 440, 608, 500), fill='#2b2f36')


def _pump(d, c, a, _):
    d.rounded_rectangle((560, 220, 640, 590), 20, fill=c)
    d.rounded_rectangle((470, 180, 730, 230), 20, fill='#2b2f36')
    d.rounded_rectangle((480, 580, 720, 620), 16, fill='#2b2f36')
    d.ellipse((610, 400, 690, 480), fill='#ffffff', outline='#2b2f36', width=8)
    d.line([(640, 560), (760, 520), (780, 380)], fill='#2b2f36', width=10, joint='curve')


def _racket(d, c, a, _):
    d.ellipse((440, 130, 700, 430), outline=c, width=20)
    for i in range(470, 680, 30):
        d.line((i, 160, i, 400), fill=_tint(c), width=3)
    for j in range(170, 420, 30):
        d.line((460, j, 680, j), fill=_tint(c), width=3)
    d.line((570, 430, 570, 620), fill='#2b2f36', width=26)
    d.ellipse((720, 470, 800, 550), fill='#ffffff', outline=a, width=8)


def _ball(d, c, a, _):
    d.ellipse((440, 200, 760, 520), fill='#ffffff', outline='#2b2f36', width=10)
    d.regular_polygon((600, 360, 60), 5, fill='#2b2f36')
    for ang in range(0, 360, 72):
        x = 600 + 125 * math.cos(math.radians(ang - 90))
        y = 360 + 125 * math.sin(math.radians(ang - 90))
        d.regular_polygon((x, y, 34), 5, fill=c)
    d.ellipse((480, 560, 720, 600), fill=_tint(c))


def _bat(d, c, a, _):
    d.polygon([(560, 600), (640, 600), (660, 260), (540, 260)], fill='#e3c08d')
    d.rounded_rectangle((585, 130, 615, 270), 12, fill=c)
    d.ellipse((700, 500, 780, 580), fill='#c1121f')
    d.arc((700, 500, 780, 580), 120, 240, fill='#ffffff', width=4)


def _dumbbell(d, c, a, _):
    d.rounded_rectangle((440, 350, 760, 390), 14, fill='#7b828c')
    for x in (400, 700):
        d.rounded_rectangle((x, 270, x + 50, 470), 14, fill=c)
        d.rounded_rectangle((x + (55 if x < 600 else -45), 300, x + (95 if x < 600 else -5), 440), 12, fill=_shade(c))


def _pen(d, c, a, _):
    for i, col in enumerate((c, a, _shade(c))):
        x = 470 + i * 90
        d.rounded_rectangle((x, 180, x + 50, 520), 20, fill=col)
        d.polygon([(x, 520), (x + 50, 520), (x + 25, 600)], fill='#e3c08d')
        d.polygon([(x + 18, 575), (x + 32, 575), (x + 25, 600)], fill='#2b2f36')


def _organiser(d, c, a, _):
    d.rounded_rectangle((400, 330, 800, 590), 16, fill='#c79a63')
    d.rectangle((420, 350, 560, 570), fill='#b5874f')
    for i, x in enumerate((450, 490, 520)):
        d.rounded_rectangle((x, 200 + i * 20, x + 20, 360), 8, fill=(c, a, '#2b2f36')[i])
    d.rectangle((600, 280, 700, 350), fill='#ffffff')


def _lamp(d, c, a, _):
    d.rounded_rectangle((470, 580, 730, 620), 16, fill='#2b2f36')
    d.line((600, 580, 520, 380), fill='#2b2f36', width=16)
    d.line((520, 380, 680, 250), fill='#2b2f36', width=16)
    d.polygon([(640, 200), (780, 260), (720, 340)], fill=c)
    d.polygon([(720, 340), (780, 260), (860, 420), (760, 440)], fill=(255, 236, 160))


def _kettle(d, c, a, _):
    d.rounded_rectangle((460, 260, 740, 580), 60, fill=c)
    d.arc((660, 290, 820, 520), 270, 90, fill='#2b2f36', width=26)
    d.polygon([(460, 330), (360, 290), (370, 330), (460, 390)], fill=c)
    d.rounded_rectangle((520, 220, 680, 270), 20, fill='#2b2f36')
    d.rounded_rectangle((440, 580, 760, 620), 16, fill='#2b2f36')


def _bucket(d, c, a, _):
    d.polygon([(430, 280), (690, 280), (660, 600), (460, 600)], fill='#c3c8ce')
    d.arc((430, 160, 690, 400), 200, 340, fill='#7b828c', width=10)
    d.rounded_rectangle((700, 420, 820, 600), 20, fill=c)
    d.arc((790, 450, 860, 560), 270, 90, fill=c, width=14)


def _net(d, c, a, _):
    d.polygon([(600, 140), (380, 600), (820, 600)], fill=_tint(c), outline=c)
    for x in range(420, 800, 40):
        d.line((600, 140, x, 600), fill=c, width=2)
    d.ellipse((585, 125, 615, 155), fill=a)


def _iron(d, c, a, _):
    d.polygon([(380, 520), (820, 520), (780, 360), (520, 340)], fill=c)
    d.arc((520, 220, 800, 440), 200, 330, fill='#2b2f36', width=30)
    d.rectangle((380, 520, 820, 550), fill='#9aa1ab')
    d.ellipse((630, 420, 670, 460), fill=a)


def _heater(d, c, a, _):
    d.rounded_rectangle((440, 200, 760, 600), 40, fill='#f1f1f1', outline='#2b2f36', width=8)
    for y in range(260, 500, 40):
        d.rounded_rectangle((480, y, 720, y + 20), 10, fill='#e76f51')
    d.ellipse((580, 530, 620, 570), fill=c)


def _trunk(d, c, a, _):
    d.rounded_rectangle((330, 270, 870, 600), 24, fill=c)
    d.rectangle((330, 360, 870, 380), fill=_shade(c))
    d.rounded_rectangle((570, 340, 630, 420), 10, fill=a)
    for x in (380, 800):
        d.rectangle((x, 270, x + 20, 600), fill=_shade(c))


def _bottle(d, c, a, _):
    for i, x in enumerate((440, 560, 680)):
        d.rounded_rectangle((x, 250, x + 90, 600), 30, fill=(c, a, _shade(c))[i])
        d.rounded_rectangle((x + 20, 200, x + 70, 255), 12, fill='#2b2f36')


def _guitar(d, c, a, _):
    d.ellipse((430, 360, 690, 620), fill=c)
    d.ellipse((470, 260, 650, 440), fill=c)
    d.ellipse((530, 420, 590, 480), fill='#2b2f36')
    d.rectangle((548, 110, 572, 380), fill='#7a4b23')
    d.rounded_rectangle((530, 80, 590, 130), 10, fill='#7a4b23')


def _dice(d, c, a, _):
    for (x, y, col) in ((420, 300, c), (620, 240, a), (560, 420, _shade(c))):
        d.rounded_rectangle((x, y, x + 170, y + 170), 28, fill=col)
        for dx, dy in ((45, 45), (125, 125), (85, 85)):
            d.ellipse((x + dx - 14, y + dy - 14, x + dx + 14, y + dy + 14), fill='#ffffff')


def _garment(d, c, a, _):
    d.polygon([(480, 170), (720, 170), (840, 300), (780, 360), (740, 320), (740, 610), (460, 610), (460, 320), (420, 360), (360, 300)], fill=c)
    d.polygon([(560, 170), (600, 260), (640, 170)], fill='#ffffff')
    for y in (330, 410, 490):
        d.ellipse((592, y, 608, y + 16), fill=a)


def _goggles(d, c, a, _):
    d.rounded_rectangle((380, 300, 820, 470), 80, fill=c)
    d.rounded_rectangle((420, 330, 590, 440), 50, fill=_tint(c))
    d.rounded_rectangle((610, 330, 780, 440), 50, fill=_tint(c))
    d.line((340, 385, 380, 385), fill='#2b2f36', width=16)
    d.line((820, 385, 860, 385), fill='#2b2f36', width=16)


def _circuit(d, c, a, _):
    d.rounded_rectangle((380, 200, 820, 560), 20, fill=c)
    d.rectangle((520, 300, 680, 440), fill='#22252b')
    for x in range(530, 680, 30):
        d.line((x, 280, x, 300), fill='#d9d9d9', width=6)
        d.line((x, 440, x, 460), fill='#d9d9d9', width=6)
    for y in (250, 500):
        d.line((420, y, 780, y), fill=_tint(c), width=6)
    d.ellipse((420, 230, 460, 270), fill=a)


def _flask(d, c, a, _):
    d.rectangle((560, 160, 640, 330), fill='#e8eef2', outline='#2b2f36', width=6)
    d.polygon([(560, 330), (640, 330), (780, 600), (420, 600)], fill='#e8eef2', outline='#2b2f36')
    d.polygon([(500, 470), (700, 470), (780, 600), (420, 600)], fill=c)
    d.ellipse((560, 520, 590, 550), fill='#ffffff')


def _ruler(d, c, a, _):
    d.polygon([(380, 600), (380, 220), (760, 600)], fill=_tint(c), outline=c)
    d.polygon([(430, 560), (430, 340), (650, 560)], fill='#ffffff')
    d.rounded_rectangle((520, 160, 860, 220), 8, fill=a)
    for x in range(540, 850, 20):
        d.line((x, 160, x, 180 if x % 40 else 195), fill='#2b2f36', width=3)


def _plant(d, c, a, _):
    d.polygon([(500, 450), (700, 450), (670, 610), (530, 610)], fill='#c96f3b')
    for ang, ln in ((-60, 200), (-100, 230), (-130, 190), (-30, 170), (-150, 150)):
        x = 600 + ln * math.cos(math.radians(ang))
        y = 450 + ln * math.sin(math.radians(ang))
        d.line((600, 450, x, y), fill='#2d6a4f', width=8)
        d.ellipse((x - 45, y - 28, x + 45, y + 28), fill=c)


def _umbrella(d, c, a, _):
    d.pieslice((360, 180, 840, 560), 180, 360, fill=c)
    for x in (480, 600, 720):
        d.line((600, 190, x, 370), fill=_shade(c), width=6)
    d.line((600, 370, 600, 580), fill='#2b2f36', width=14)
    d.arc((540, 540, 610, 620), 0, 180, fill='#2b2f36', width=14)


def _shoerack(d, c, a, _):
    d.rectangle((400, 180, 800, 620), outline='#7b828c', width=14)
    for y in (290, 400, 510):
        d.rectangle((400, y, 800, y + 12), fill='#7b828c')
    for row, y in enumerate((290, 400, 510)):
        for k, x in enumerate((430, 560, 690)):
            col = (c, a, _shade(c))[(row + k) % 3]
            d.rounded_rectangle((x, y - 50, x + 90, y), 18, fill=col)
            d.rectangle((x, y - 50, x + 35, y - 20), fill=col)


def _sleeve(d, c, a, _):
    d.rounded_rectangle((340, 220, 860, 580), 40, fill=c)
    d.rounded_rectangle((340, 220, 860, 280), 30, fill=_shade(c))
    d.line((380, 250, 820, 250), fill='#d9d9d9', width=6)
    d.rounded_rectangle((800, 236, 840, 264), 8, fill=a)
    d.rounded_rectangle((420, 380, 780, 520), 20, outline=_tint(c), width=6)


def _heater_alias(d, c, a, t):
    _heater(d, c, a, t)


SKETCHES = {
    'book': _book, 'notebook': _notebook, 'headphones': _headphones, 'speaker': _speaker,
    'mouse': _mouse, 'charger': _charger, 'watch': _watch, 'fan': _fan, 'stand': _stand, 'bag': _bag,
    'table': _table, 'chair': _chair, 'shelf': _shelf, 'rack': _rack, 'board': _board, 'basket': _basket,
    'bicycle': _bicycle, 'helmet': _helmet, 'lock': _lock, 'pump': _pump, 'racket': _racket, 'ball': _ball,
    'bat': _bat, 'dumbbell': _dumbbell, 'pen': _pen, 'organiser': _organiser, 'lamp': _lamp, 'kettle': _kettle,
    'bucket': _bucket, 'net': _net, 'iron': _iron, 'heater': _heater_alias, 'trunk': _trunk, 'bottle': _bottle,
    'guitar': _guitar, 'dice': _dice, 'coat': _garment, 'blazer': _garment, 'goggles': _goggles,
    'shoerack': _shoerack, 'sleeve': _sleeve, 'circuit': _circuit, 'flask': _flask, 'ruler': _ruler, 'plant': _plant, 'umbrella': _umbrella,
}
DEVICE_KINDS = {'phone', 'tablet', 'calculator', 'monitor', 'laptop', 'keyboard', 'router', 'drive'}
SOFT_KINDS = {'beanbag', 'mattress', 'bedding', 'mat'}


def _hex(color):
    color = color.lstrip('#')
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def _shade(color, f=0.72):
    r, g, b = _hex(color) if isinstance(color, str) else color
    return (int(r * f), int(g * f), int(b * f))


def _tint(color, f=0.55):
    r, g, b = _hex(color) if isinstance(color, str) else color
    return (int(r + (255 - r) * f), int(g + (255 - g) * f), int(b + (255 - b) * f))


def render(title, art, category_label, seed=''):
    """Return WebP bytes for an illustrative product image."""
    digest = int(hashlib.sha256((seed or title).encode()).hexdigest(), 16)
    bg, bg2, main, accent = PALETTES[digest % len(PALETTES)]
    img = Image.new('RGB', (W, H), bg)
    d = ImageDraw.Draw(img)
    # soft backdrop
    d.ellipse((CX - 360, CY - 300, CX + 360, CY + 300), fill=bg2)
    d.ellipse((CX - 330, 620, CX + 330, 680), fill=_shade(bg2, 0.9))

    if art in DEVICE_KINDS:
        _device(d, main, accent, art)
    elif art in SOFT_KINDS:
        _soft(d, main, accent, art)
    else:
        SKETCHES.get(art, _trunk)(d, main, accent, title)

    # Title band
    f_title, f_meta = _font(42), _font(26)
    lines = _wrap(d, title, f_title, W - 200)
    top = 690 if len(lines) == 2 else 720
    d.rounded_rectangle((60, top, W - 60, 870), 28, fill='#ffffff')
    y = top + 22
    d.text((100, y), category_label.upper(), fill=_shade(main), font=f_meta)
    y += 38
    for line in lines:
        d.text((100, y), line, fill='#1b1f24', font=f_title)
        y += 52

    # Honest label
    label = 'Demo illustration'
    f_label = _font(24)
    tw = d.textlength(label, font=f_label)
    d.rounded_rectangle((40, 36, 40 + tw + 36, 84), 22, fill=(255, 255, 255))
    d.text((58, 46), label, fill='#6b21a8', font=f_label)

    buffer = io.BytesIO()
    img.save(buffer, format='WEBP', quality=80, method=6)
    return buffer.getvalue()
