"""Procedural, seamlessly tiling texture sets (cloud workspace; numpy + Pillow).

usage:
  python3 textures.py PRESET OUT_DIR PREFIX [--color R,G,B] [--accent R,G,B] [--px 1024] [--tile-in 12]
                       [--spacing-in 2] [--line-in 0.11] [--seed 7]

Writes OUT_DIR/PREFIX_BaseColor.png (+ _Bump.png, _Roughness.png where the preset has them)
and OUT_DIR/PREFIX_preview.png (2x2 tiling, to check seams). Look at the preview before using it.

PRESET     what it makes                                   defaults (color / accent)
pinstripe  woven fabric with thin vertical pinstripes      dark green 9,70,42 / sage 128,172,142
stripe     woven fabric, two-tone vertical stripes         15,108,65 (light stripe derived)
fabric     plain woven fabric (no stripes)                 9,70,42
velvet     crushed-pile velvet, soft brushed direction     112,9,22
walnut     straight-grain dark walnut veneer               (fixed walnut/chestnut palette)
needles    dense conifer needles with clump shading        blue spruce 22,56,52
grid       flat tile with a lighter grid line              196,197,196 / 240,240,238  (tile = one tile)

Tile size: --tile-in is the real size one image covers; use the same number as the material's box mapping.
Grid preset: --tile-in = tile size (24 for 2'x2'), --line-in = joint width.
"""
import numpy as np, os, sys
from PIL import Image, ImageDraw, ImageFilter

a = sys.argv[1:]
if len(a) < 3: sys.exit(__doc__)
PRESET, OUT, PREFIX = a[0], a[1], a[2]
def opt(k, d, f=str):
    return f(a[a.index(k)+1]) if k in a else d
rgb = lambda s: np.array([float(v) for v in s.split(',')])/255
N = opt('--px', 1024, int); TILE = opt('--tile-in', 12.0, float)
rng = np.random.default_rng(opt('--seed', 7, int))
os.makedirs(OUT, exist_ok=True)

def pnoise(sx, sy):
    """periodic gaussian noise (tiles), sx/sy = blur sigma in px along x/y"""
    w = rng.standard_normal((N, N))
    fy = np.fft.fftfreq(N)[:, None]; fx = np.fft.fftfreq(N)[None, :]
    g = np.exp(-2*(np.pi**2)*((fx*sx)**2 + (fy*sy)**2))
    n = np.real(np.fft.ifft2(np.fft.fft2(w)*g)); return (n - n.mean())/n.std()
def save_rgb(arr, name): Image.fromarray((np.clip(arr, 0, 1)*255).round().astype(np.uint8)).save(os.path.join(OUT, PREFIX + name))
def save_l(arr, name, norm=True):
    if norm: arr = (arr - arr.min())/(arr.max() - arr.min() + 1e-9)
    Image.fromarray((np.clip(arr, 0, 1)*255).round().astype(np.uint8), "L").save(os.path.join(OUT, PREFIX + name))
def weave():
    return pnoise(0.6, 6.0), pnoise(6.0, 0.6), pnoise(40, 60), pnoise(0.8, 0.8)   # warp, weft, mottle, fine

x = np.arange(N)
if PRESET in ('pinstripe', 'fabric'):
    base = rgb(opt('--color', '9,70,42')); pin = rgb(opt('--accent', '128,172,142'))
    warp, weft, mott, fine = weave()
    px_in = N/TILE; per = N/max(1, int(round(TILE/opt('--spacing-in', 2.0, float))))
    d = np.abs(((x + per/2) % per) - per/2); half = opt('--line-in', 0.11, float)*px_in/2
    line = np.clip(1 - (d - half + 1.0)/2.0, 0, 1)[None, :].repeat(N, 0)
    if PRESET == 'fabric': line = np.zeros((N, N))
    lbreak = np.clip(1 + 0.25*pnoise(1.5, 4.0), 0.6, 1.2)
    al = np.clip(line*0.9*lbreak, 0, 1)[..., None]
    col = base*(1 - al) + pin*al
    shade = 1 + 0.06*warp + 0.04*weft + 0.03*mott + 0.03*fine
    save_rgb(col*shade[..., None], "_BaseColor.png")
    save_l(0.5 + 0.18*warp + 0.12*weft + 0.05*mott + 0.35*line, "_Bump.png")
elif PRESET == 'stripe':
    base0 = rgb(opt('--color', '15,108,65')); base = base0*0.82; light = np.clip(base0*1.30 + 0.02, 0, 1)
    warp, weft, mott, fine = weave()
    pairs = max(1, int(round(TILE/(2*opt('--spacing-in', 2.0, float))))); ph = (x % (N/pairs))/(N/pairs)
    s = 0.5 + 0.5*np.tanh(np.sin(2*np.pi*ph)*14); stripe = s[None, :].repeat(N, 0)
    col = base*(1 - stripe[..., None]) + light*stripe[..., None]
    shade = 1 + 0.06*warp + 0.04*weft + 0.025*mott + 0.03*fine + stripe*0.03*warp
    save_rgb(col*shade[..., None], "_BaseColor.png")
    seam = (1 - np.abs(np.tanh(np.sin(2*np.pi*ph)*14)))[None, :].repeat(N, 0)
    save_l(0.5 + 0.18*warp + 0.12*weft + 0.05*mott - 0.25*seam, "_Bump.png")
elif PRESET == 'velvet':
    base = rgb(opt('--color', '112,9,22'))
    crush, crush2, fuzz, brush = pnoise(70, 50), pnoise(22, 30), pnoise(0.7, 0.7), pnoise(4, 90)
    pile = 0.7*crush + 0.3*crush2                         # keep soft: sharpened mottling reads as camouflage
    save_rgb(base[None, None, :]*(1 + 0.07*pile + 0.025*brush + 0.03*fuzz)[..., None], "_BaseColor.png")
    save_l(0.82 - 0.06*pile + 0.03*fuzz, "_Roughness.png", norm=False)
    save_l(0.5 + 0.25*fuzz + 0.08*pile, "_Bump.png")
elif PRESET == 'walnut':
    y, xx = np.mgrid[0:N, 0:N].astype(float)
    warp1, warp2 = pnoise(140, 1400), pnoise(25, 220)      # big warps make cartoon "eyes" - keep these gentle
    g = 44*xx/N + 0.55*warp1 + 0.12*warp2; ph = g - np.floor(g)
    late = (np.clip((ph - 0.62)/0.12, 0, 1)*np.clip((0.98 - ph)/0.06, 0, 1))**0.8
    fineln, streak, pores, blot = pnoise(0.9, 120), pnoise(1.2, 60), pnoise(0.7, 9), pnoise(160, 260)
    dark, mid, warm = np.array([30, 18, 11])/255, np.array([62, 39, 25])/255, np.array([86, 55, 34])/255
    t = np.clip(0.5 + 0.18*blot, 0, 1)[..., None]; body = mid*(1 - t) + warm*t
    col = body*(1 - 0.5*late[..., None]) + dark*(0.5*late[..., None])
    shade = 1 + 0.08*streak + 0.05*fineln - 0.08*np.clip(pores - 1.2, 0, None) + 0.03*warp2
    save_rgb(col*shade[..., None], "_BaseColor.png")
    save_l(0.42 + 0.06*late + 0.05*np.clip(pores - 1.0, 0, None) + 0.02*streak, "_Roughness.png", norm=False)
    save_l(0.5 - 0.10*late - 0.12*np.clip(pores - 1.0, 0, None) + 0.05*streak, "_Bump.png")
elif PRESET == 'needles':
    mid = np.array([int(v) for v in opt('--color', '22,56,52').split(',')], float)
    dark, tip = mid*0.5, np.clip(mid*1.7, 0, 255)
    img = Image.new("RGB", (N, N), tuple(int(v) for v in dark)); dr = ImageDraw.Draw(img)
    hgt = Image.new("L", (N, N), 40); dh = ImageDraw.Draw(hgt); clump = pnoise(60, 60)
    for k in range(int(26000*(N/1024.0)**2)):
        x0, y0 = rng.uniform(0, N, 2); ci = clump[int(y0) % N, int(x0) % N]
        ang = rng.normal(-np.pi/2, 0.9) if rng.random() < 0.6 else rng.uniform(0, 2*np.pi)
        L = rng.uniform(7, 16); t = np.clip(rng.beta(2, 3) + 0.15*ci, 0, 1)
        c = mid*(1 - t) + tip*t if rng.random() < 0.7 else dark*(1 - t) + mid*t
        col = tuple(int(v) for v in np.clip(c*rng.uniform(0.85, 1.12), 0, 255)); hv = int(80 + 150*t)
        x1, y1 = x0 + L*np.cos(ang), y0 + L*np.sin(ang)
        for ox in (-N, 0, N):
            for oy in (-N, 0, N):
                dr.line([(x0+ox, y0+oy), (x1+ox, y1+oy)], fill=col, width=2); dh.line([(x0+ox, y0+oy), (x1+ox, y1+oy)], fill=hv, width=2)
    arr = np.asarray(img.filter(ImageFilter.GaussianBlur(0.5))).astype(float)/255
    save_rgb(arr*(1 + 0.18*clump[..., None]), "_BaseColor.png")
    h = np.clip(0.6*np.asarray(hgt.filter(ImageFilter.GaussianBlur(0.8))).astype(float)/255 + 0.4*(0.5 + 0.2*clump), 0, 1)
    save_l(h, "_Bump.png", norm=False); save_l(0.72 - 0.12*(h - 0.5), "_Roughness.png", norm=False)
elif PRESET == 'grid':
    grey = rgb(opt('--color', '196,197,196')); white = rgb(opt('--accent', '240,240,238'))
    half = opt('--line-in', 0.25, float)*(N/TILE)/2; c = np.arange(N) + 0.5; d = np.minimum(c, N - c)
    l1 = np.clip(half + 0.5 - d, 0, 1); line = np.maximum(l1[None, :], l1[:, None])[..., None]
    save_rgb(grey*(1 - line) + white*line, "_BaseColor.png")
else:
    sys.exit("unknown preset %r\n%s" % (PRESET, __doc__))

p = Image.open(os.path.join(OUT, PREFIX + "_BaseColor.png")); t = Image.new("RGB", (2*N, 2*N))
for i in range(2):
    for j in range(2): t.paste(p, (i*N, j*N))
t.resize((1024, 1024)).save(os.path.join(OUT, PREFIX + "_preview.png"))
print("wrote", sorted(f for f in os.listdir(OUT) if f.startswith(PREFIX)))
