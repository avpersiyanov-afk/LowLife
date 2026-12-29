"""Generate winter PNGs and a comparison sheet. Run with CPython 3 and Pillow."""
import os
import sys
from pathlib import Path
from math import cos, sin, pi
from PIL import Image, ImageDraw, ImageOps

from restyle_icons import HERE, ROOT, background, pyrevit_icons, dark_path, preview

sys.path.insert(0, os.path.join(ROOT, 'lib'))
from lowlife.favorites_core import is_slot

PINE = '#08745b'
BERRY = '#e63347'
GOLD = '#ffbd27'
ICE = '#219bc9'


def ornament(style):
    # Draw in a 36px corner, supersampled for crisp diagonals.
    tile = Image.new('RGBA', (144, 144))
    d = ImageDraw.Draw(tile)

    def dot(x, y, r, color, edge=None):
        d.ellipse(tuple(4*v for v in (x-r, y-r, x+r, y+r)), color, edge, 6)

    def line(points, color, width):
        d.line([(4*x, 4*y) for x, y in points], color, int(width*4), joint='curve')

    if style == 0:
        d.polygon([(18, 83), (44, 35), (77, 22), (122, 76), (89, 65),
                   (94, 103)], BERRY, '#a62634', 5)
        line([(14, 21), (19, 13)], '#ff7860', 2)
        d.rounded_rectangle((12, 77, 104, 112), 16, 'white', ICE, 5)
        dot(30, 20, 5, 'white', ICE)
    elif style == 1:
        for width, color in [(5, ICE), (2, 'white')]:
            for i in range(6):
                a = pi*i/3
                def point(x, y):
                    return (18+x*cos(a)-y*sin(a), 18+y*cos(a)+x*sin(a))
                line([point(0, 0), point(14, 0)], color, width)
                line([point(11, -4), point(7, 0), point(11, 4)], color, width)
    elif style == 2:
        line([(7, 31), (11, 11), (32, 6)], PINE, 3)
        for i in (12, 19, 26):
            line([(i-5, 3), (i, 9), (i-3, 16)], PINE, 3)
            line([(3, i-4), (9, i), (15, i-3)], PINE, 3)
        for x, y in [(14, 14), (22, 16), (16, 22)]:
            dot(x, y, 4, BERRY, 'white')
    elif style == 3:
        line([(17, 0), (17, 11)], PINE, 3)
        line([(12, 10), (22, 10)], GOLD, 5)
        dot(17, 21, 12, BERRY, 'white')
        line([(7, 20), (17, 23), (27, 20)], GOLD, 3)
        dot(14, 16, 2, 'white')
    elif style == 4:
        pts = [(72+r*sin(i*pi/5), 74-r*cos(i*pi/5))
               for i in range(10) for r in [63 if i%2 == 0 else 31]]
        d.polygon(pts, GOLD, '#b85312', 6)
        dot(16, 16, 3, 'white')
    else:
        line([(1, 25), (11, 11), (24, 6), (36, 5)], PINE, 3)
        for x, y, c in [(6, 24, BERRY), (16, 15, GOLD), (29, 11, ICE)]:
            dot(x, y, 5, c, PINE)
            dot(x-1, y-1, 1, 'white')
    return tile.resize((36, 36), Image.Resampling.LANCZOS)


def placement(src, style):
    # Keep the emblem upright. Prefer the least occupied corner of the original.
    tile = ornament(style)
    corners = [(0, 0), (60, 0)]
    if style in (1, 4):
        corners += [(0, 60), (60, 60)]
    bg = background(src)

    def overlap(pos):
        x, y = pos
        mask = ImageOps.mirror(tile) if x and style in (0, 2, 5) else tile
        return sum(max(abs(a-b) for a, b in zip(src.getpixel((x+i, y+j)), bg))
                   for i in range(36) for j in range(36)
                   if mask.getpixel((i, j))[3] > 80)

    x, y = min(corners, key=overlap)
    if x and style in (0, 2, 5):
        tile = ImageOps.mirror(tile)
    return tile, (x, y)


def decorate(src, tile, pos):
    out = src.copy()
    out.alpha_composite(tile, pos)
    snow = ImageDraw.Draw(out)
    for i, j, r in [(14, 87, 4), (24, 90, 2), (81, 87, 3)]:
        if pos[1] and abs(i - pos[0] - 18) < 20:
            continue
        snow.ellipse((i-r, j-r, i+r, j+r), 'white', ICE, 1)
    out.putalpha(src.getchannel('A'))
    return out


def snow_preview(paths):
    """Illustrate the same trajectories as WPF, in a six-second loop."""
    from lowlife.ribbon_snow import STRIPS
    base = Image.new("RGB", (112 * len(paths), 224), "#eef0f3")
    base.paste("#3b4453", (0, 112, base.width, 224))
    origins = []
    for i, p in enumerate(paths):
        for row, path in enumerate((p, dark_path(p))):
            icon = Image.open(path)
            xy = (112*i + 8, 112*row + 8)
            base.paste(icon, xy, icon)
            origins.append(xy)
    frames = []
    palette = base.resize((base.width // 2, 112), Image.Resampling.LANCZOS).quantize(256)
    mask = Image.new("L", (96, 96))
    ImageDraw.Draw(mask).rounded_rectangle((3, 3, 92, 92), radius=15, fill=255)
    for frame in range(72):
        layer = Image.new("RGBA", (96, 96))
        draw = ImageDraw.Draw(layer)
        for seconds, flakes in STRIPS:
            for x, y, r in flakes:
                y = (y + 32 * frame / (12 * seconds)) % 32
                draw.ellipse(((x-r)*3, (y-r)*3, (x+r)*3, (y+r)*3),
                             "white", "#00bfff", 1)
        layer = Image.composite(layer, Image.new("RGBA", layer.size), mask)
        out = base.copy()
        for xy in origins:
            out.paste(layer, xy, layer)
        small = out.resize(palette.size, Image.Resampling.LANCZOS)
        frames.append(small.quantize(palette=palette, dither=Image.Dither.NONE))
    frames[0].save(os.path.join(HERE, 'winter-snow.gif'), save_all=True,
                   append_images=frames[1:], duration=[80, 80, 90]*24, loop=0)


if __name__ == '__main__':
    paths = []
    # Append new groups without shifting the original ornament cycle.
    for p in sorted(pyrevit_icons(), key=lambda p: (
            Path(p).parent.stem == 'BottomElevations',
            Path(p).parent.stem == 'AbsoluteElevation',
            Path(p).parent.stem == 'VisibilityDiagnostics',
            Path(p).parent.stem in ('BuildSecurityCircuits', 'BuildSecuritySchematic',
                                    'MarkSecurityDevices', 'CircuitNoteToGeneric', 'InspectSecurity'),
            Path(p).parent.name == 'TagDetails.pushbutton',
            Path(p).parent.name.startswith('ARLevel'), 'ServiceCircuit' in Path(p).parent.name)):
        if any(s.endswith('.panel') and is_slot(Path(s).stem) for s in Path(p).parts):
            continue
        tile, pos = placement(Image.open(p), len(paths) % 6)
        paths.append(p)
        for source in (p, dark_path(p)):
            if os.path.exists(source):
                dest = Path(source).with_name(Path(source).name.replace('icon.', 'winter.'))
                decorate(Image.open(source), tile, pos).save(dest)
    preview(os.path.join(HERE, 'winter-preview.png'), paths=paths, variant='winter')
    snow_preview(paths[:4] + paths[-2:])
