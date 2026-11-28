#!/usr/bin/env python3
"""
=====================================================================
  CRYSTAL RAIDER  -  (c) 2003 Pixelworks Interactive
  First-person action game, built to look like it shipped in 2003.

  WASD move | MOUSE look | LEFT CLICK fire | R reload | SPACE jump | SHIFT run
  ESC menu (Resume / Settings / Main Menu / Quit) | P quick-pause | F12 screenshot

  Collect all 12 crystals. Shoot the Grunts. Don't die.
=====================================================================
"""
import array
import json
import math
import os
import random
import sys

import pygame
from pygame.locals import *
from OpenGL.GL import *

# ---------------------------------------------------------------- settings
FPS_LIMIT = 60          # default frame-rate cap (0 = unlimited). Also changeable in Settings. Try 30 for 2003.
NUM_CRYSTALS = 12       # crystals you must collect

DEFAULT_DIFFICULTY = 2  # index into DIFFICULTIES that is pre-selected (2 = Normal)
DIFFICULTIES = [
    # enemies = Grunts alive at once      speed  = Grunt speed multiplier
    # hp      = shots needed to kill      damage = health lost per hit      cool = seconds between hits
    # heal    = health per crystal        respawn = seconds until a dead Grunt returns
    {"name": "Very Easy", "enemies": 2, "speed": 0.60, "hp": 2, "damage": 4, "cool": 1.20, "heal": 20, "respawn": 6.0,
     "color": (120, 255, 120), "tint": (0.70, 1.00, 0.70)},
    {"name": "Easy", "enemies": 3, "speed": 0.80, "hp": 2, "damage": 7, "cool": 1.00, "heal": 15, "respawn": 5.0,
     "color": (170, 255, 120), "tint": (0.85, 1.00, 0.85)},
    {"name": "Normal", "enemies": 5, "speed": 1.00, "hp": 3, "damage": 10, "cool": 0.80, "heal": 10, "respawn": 3.5,
     "color": (255, 255, 255), "tint": (1.00, 1.00, 1.00)},
    {"name": "Hard", "enemies": 7, "speed": 1.20, "hp": 3, "damage": 15, "cool": 0.70, "heal": 8, "respawn": 2.5,
     "color": (255, 200, 90), "tint": (1.00, 0.85, 0.70)},
    {"name": "Extreme", "enemies": 9, "speed": 1.40, "hp": 4, "damage": 20, "cool": 0.60, "heal": 5, "respawn": 1.8,
     "color": (255, 120, 60), "tint": (0.80, 0.60, 0.90)},
    {"name": "HELL", "enemies": 14, "speed": 1.70, "hp": 5, "damage": 34, "cool": 0.45, "heal": 0, "respawn": 1.0,
     "color": (255, 40, 30), "tint": (0.50, 0.16, 0.16)},
]
MAG_SIZE = 15           # shots per magazine
RELOAD_TIME = 1.3       # seconds
# when packed into an .exe (PyInstaller) save next to the .exe, not into its temporary unpack folder
_DIR = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
SAVE_FILE = os.path.join(_DIR, "crystal_raider.sav")     # best time per difficulty
CFG_FILE = os.path.join(_DIR, "crystal_raider.cfg")      # saved settings (FPS cap is NOT saved: it starts at FPS_LIMIT)

DEFAULTS = {"sens": 1.0, "invert_y": False, "fov": 90, "volume": 100, "fps": FPS_LIMIT,
            "draw_dist": 48, "show_fps": True, "bobbing": True, "crosshair": True}
FPS_CHOICES = sorted({30, 60, 75, 120, 144, FPS_LIMIT} - {0}) + [0]
SETTINGS = [
    {"key": "sens", "label": "Mouse sensitivity", "kind": "slider", "lo": 0.2, "hi": 3.0, "step": 0.1, "fmt": "%.1f"},
    {"key": "invert_y", "label": "Invert mouse Y", "kind": "toggle"},
    {"key": "fov", "label": "Field of view", "kind": "slider", "lo": 70, "hi": 110, "step": 5, "fmt": "%d"},
    {"key": "volume", "label": "Sound volume", "kind": "slider", "lo": 0, "hi": 100, "step": 10, "fmt": "%d%%"},
    {"key": "fps", "label": "FPS limit", "kind": "choice", "choices": FPS_CHOICES, "names": {0: "Unlimited"}},
    {"key": "draw_dist", "label": "Draw distance", "kind": "choice", "choices": [32, 48, 80],
     "names": {32: "Short", 48: "Normal", 80: "Long"}},
    {"key": "show_fps", "label": "Show FPS counter", "kind": "toggle"},
    {"key": "bobbing", "label": "View bobbing", "kind": "toggle"},
    {"key": "crosshair", "label": "Crosshair", "kind": "toggle"},
]

W, H = 640, 480         # internal render resolution (upscaled to the window)
HAZE = (0.62, 0.70, 0.80)


# ===================================================================
#  procedural textures (generated once at load, like a baked asset pack)
# ===================================================================
def clampc(v):
    return max(0, min(255, int(v)))


def mix(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def rgb(c, k=1.0):
    return (clampc(c[0] * k), clampc(c[1] * k), clampc(c[2] * k))


def fbm(size, base=4, octs=4, seed=0):
    """Tileable fractal value noise, returns size x size floats in 0..1."""
    rnd = random.Random(seed)
    grids = []
    for o in range(octs):
        n = base << o
        grids.append((n, [[rnd.random() for _ in range(n)] for _ in range(n)]))
    out = []
    for y in range(size):
        row = []
        for x in range(size):
            v = tot = 0.0
            amp = 1.0
            for n, g in grids:
                fx, fy = x * n / size, y * n / size
                x0, y0 = int(fx), int(fy)
                tx, ty = fx - x0, fy - y0
                tx, ty = tx * tx * (3 - 2 * tx), ty * ty * (3 - 2 * ty)
                x1, y1 = (x0 + 1) % n, (y0 + 1) % n
                a, b, c, d = g[y0][x0], g[y0][x1], g[y1][x0], g[y1][x1]
                top = a + (b - a) * tx
                v += (top + ((c + (d - c) * tx) - top) * ty) * amp
                tot += amp
                amp *= 0.5
            row.append(v / tot)
        out.append(row)
    return out


def tex_grass():
    size = 128
    n1, n2, n3 = fbm(size, 3, 4, 1), fbm(size, 16, 2, 2), fbm(size, 4, 3, 3)
    s = pygame.Surface((size, size))
    for y in range(size):
        for x in range(size):
            c = mix((36, 66, 22), (112, 136, 54), n1[y][x])
            if n3[y][x] > 0.60:
                c = mix(c, (118, 96, 60), min(1.0, (n3[y][x] - 0.60) * 6))
            s.set_at((x, y), rgb(c, 0.82 + 0.32 * n2[y][x]))
    return s


def tex_brick():
    size = 128
    rnd = random.Random(5)
    s = pygame.Surface((size, size))
    s.fill((124, 120, 108))
    for r in range(8):
        off = 16 if r % 2 else 0
        for bx in range(-1, 5):
            x0 = bx * 32 + off
            base = (rnd.randint(128, 172), rnd.randint(60, 84), rnd.randint(44, 62))
            rc = pygame.Rect(x0 + 1, r * 16 + 1, 30, 14)
            pygame.draw.rect(s, base, rc)
            pygame.draw.line(s, rgb(base, 1.28), (rc.left, rc.top), (rc.right - 1, rc.top))
            pygame.draw.line(s, rgb(base, 0.68), (rc.left, rc.bottom - 1), (rc.right - 1, rc.bottom - 1))
    grime = fbm(size, 4, 4, 7)
    for y in range(size):
        for x in range(size):
            r, g, b = s.get_at((x, y))[:3]
            k = 0.62 + 0.55 * grime[y][x] + rnd.uniform(-0.07, 0.07)
            s.set_at((x, y), rgb((r, g, b), k))
    return s


def tex_crate():
    size = 128
    rnd = random.Random(9)
    n = fbm(size, 2, 4, 11)
    rows = [rnd.uniform(0.85, 1.15) for _ in range(size)]
    s = pygame.Surface((size, size))
    for y in range(size):
        for x in range(size):
            c = mix((148, 100, 52), (200, 150, 88), n[y][x])
            s.set_at((x, y), rgb(c, rows[y] * (0.9 + 0.1 * math.sin(x * 0.9 + n[y][x] * 8))))
    dark, light = (86, 54, 26), (214, 168, 104)
    for y in (31, 63, 95):
        pygame.draw.line(s, dark, (0, y), (size, y), 2)
    pygame.draw.rect(s, dark, (0, 0, size, size), 11)
    pygame.draw.rect(s, light, (0, 0, size, size), 1)
    pygame.draw.rect(s, rgb(dark, 0.6), (10, 10, size - 20, size - 20), 1)
    pygame.draw.line(s, dark, (10, 10), (size - 11, size - 11), 10)
    pygame.draw.line(s, dark, (size - 11, 10), (10, size - 11), 10)
    for nx, ny in ((5, 5), (122, 5), (5, 122), (122, 122), (64, 64)):
        pygame.draw.rect(s, (190, 190, 190), (nx - 1, ny - 1, 3, 3))
    return s


def tex_metal(base, seed):
    size = 64
    n, rust = fbm(size, 4, 3, seed), fbm(size, 4, 3, seed + 1)
    s = pygame.Surface((size, size))
    for y in range(size):
        for x in range(size):
            c = mix(base, (118, 70, 40), max(0, min(1, (rust[y][x] - 0.62) * 5)))
            s.set_at((x, y), rgb(c, 0.72 + 0.45 * n[y][x]))
    for p in (0, 32):
        pygame.draw.line(s, (20, 20, 24), (p, 0), (p, size))
        pygame.draw.line(s, (20, 20, 24), (0, p), (size, p))
        pygame.draw.line(s, rgb(base, 1.4), (p + 1, 0), (p + 1, size))
        pygame.draw.line(s, rgb(base, 1.4), (0, p + 1), (size, p + 1))
    for rx in (5, 27, 37, 59):
        for ry in (5, 27, 37, 59):
            pygame.draw.rect(s, rgb(base, 1.6), (rx, ry, 2, 2))
            pygame.draw.rect(s, (15, 15, 18), (rx, ry + 2, 2, 1))
    return s


def tex_face():
    s = pygame.Surface((32, 32))
    s.fill((26, 26, 32))
    pygame.draw.rect(s, (8, 8, 12), (3, 8, 26, 12))
    for ex in (7, 19):
        pygame.draw.rect(s, (255, 40, 20), (ex, 11, 6, 5))
        pygame.draw.rect(s, (255, 190, 120), (ex + 2, 12, 2, 2))
    for i in range(4):
        pygame.draw.line(s, (120, 120, 130), (8, 23 + i * 2), (23, 23 + i * 2))
    return s


def tex_tree():
    size = 128
    n = fbm(size, 8, 3, 31)
    s = pygame.Surface((size, size), SRCALPHA)
    pygame.draw.rect(s, (84, 58, 34, 255), (60, 100, 8, 28))
    for apex, base, hw in ((70, 112, 54), (46, 88, 46), (24, 64, 36), (4, 40, 26)):
        pygame.draw.polygon(s, (30, 80, 38, 255), [(64, apex), (64 - hw, base), (64 + hw, base)])
    for y in range(size):
        for x in range(size):
            r, g, b, a = s.get_at((x, y))
            if a:
                k = 0.55 + 0.75 * n[y][x] + 0.25 * (1 - x / size)
                s.set_at((x, y), (*rgb((r, g, b), k), 255))
    return s


def tex_sky():
    n = fbm(128, 4, 5, 41)
    s = pygame.Surface((128, 128))
    for y in range(128):
        for x in range(128):
            c = n[y][x]
            t = max(0.0, min(1.0, (c - 0.46) / 0.26))
            t = t * t * (3 - 2 * t)
            s.set_at((x, y), rgb(mix(mix((50, 100, 196), (98, 152, 228), c), (252, 252, 255), t)))
    return s


def tex_radial(size, power, color, maxa, ring=False):
    s = pygame.Surface((size, size), SRCALPHA)
    c = (size - 1) / 2
    for y in range(size):
        for x in range(size):
            d = math.hypot(x - c, y - c) / c
            a = max(0.0, 1 - abs(d - 0.75) / 0.2) if ring else max(0.0, 1 - d) ** power
            s.set_at((x, y), (*color, int(a * maxa)))
    return s


def upload_tex(s, mip=True, clamp=False, nearest=False):
    w, h = s.get_size()
    data = pygame.image.tostring(s, "RGBA", True)
    tid = glGenTextures(1)
    glBindTexture(GL_TEXTURE_2D, tid)
    wrap = GL_CLAMP_TO_EDGE if clamp else GL_REPEAT
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, wrap)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, wrap)
    mag = GL_NEAREST if nearest else GL_LINEAR
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, mag)
    if mip:
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_NEAREST)
        glTexParameteri(GL_TEXTURE_2D, GL_GENERATE_MIPMAP, GL_TRUE)      # GL 1.4 auto-mipmaps
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, data)
    else:
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, mag)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, data)
    return tid


# ===================================================================
#  terrain + geometry
# ===================================================================
def hgt(x, z):
    h = (1.3 * math.sin(x * 0.10 + 0.7) * math.cos(z * 0.08 + 0.3)
         + 0.7 * math.sin(x * 0.21 + z * 0.17 + 1.0) + 0.35 * math.cos(z * 0.33 - x * 0.12))
    return h * min(1.0, max(0.0, (math.hypot(x, z) - 3) / 10))


# Quake-style fixed per-face brightness (no GL lighting anywhere)
FACE_SHADE = {"+z": 0.84, "-z": 0.60, "+x": 0.74, "-x": 0.66, "+y": 1.0, "-y": 0.42}


def box(cx, y, cz, w, h, d, tile=1.0, col=(1, 1, 1)):
    hx, hd = w / 2, d / 2
    y0, y1 = y, y + h
    faces = [
        ("+z", [(cx - hx, y0, cz + hd), (cx + hx, y0, cz + hd), (cx + hx, y1, cz + hd), (cx - hx, y1, cz + hd)], w, h),
        ("-z", [(cx + hx, y0, cz - hd), (cx - hx, y0, cz - hd), (cx - hx, y1, cz - hd), (cx + hx, y1, cz - hd)], w, h),
        ("+x", [(cx + hx, y0, cz + hd), (cx + hx, y0, cz - hd), (cx + hx, y1, cz - hd), (cx + hx, y1, cz + hd)], d, h),
        ("-x", [(cx - hx, y0, cz - hd), (cx - hx, y0, cz + hd), (cx - hx, y1, cz + hd), (cx - hx, y1, cz - hd)], d, h),
        ("+y", [(cx - hx, y1, cz + hd), (cx + hx, y1, cz + hd), (cx + hx, y1, cz - hd), (cx - hx, y1, cz - hd)], w, d),
        ("-y", [(cx - hx, y0, cz - hd), (cx + hx, y0, cz - hd), (cx + hx, y0, cz + hd), (cx - hx, y0, cz + hd)], w, d),
    ]
    glBegin(GL_QUADS)
    for name, verts, su, sv in faces:
        k = FACE_SHADE[name]
        glColor3f(col[0] * k, col[1] * k, col[2] * k)
        su, sv = su / tile, sv / tile
        for uv, p in zip(((0, 0), (su, 0), (su, sv), (0, sv)), verts):
            glTexCoord2f(*uv)
            glVertex3f(*p)
    glEnd()


def octa(r, h, top, bot, alpha=1.0):
    T, B = (0, h, 0), (0, -h, 0)
    ring = [(r, 0, 0), (0, 0, r), (-r, 0, 0), (0, 0, -r)]
    glBegin(GL_TRIANGLES)
    for i in range(4):
        a, b = ring[i], ring[(i + 1) % 4]
        s = 1.0 if i % 2 == 0 else 0.7
        glColor4f(top[0] * s, top[1] * s, top[2] * s, alpha); glVertex3f(*T)
        glColor4f(0.3 * s, 0.6 * s, 0.9 * s, alpha); glVertex3f(*a); glVertex3f(*b)
        glColor4f(bot[0] * s, bot[1] * s, bot[2] * s, alpha); glVertex3f(*B)
        glColor4f(0.3 * s, 0.6 * s, 0.9 * s, alpha); glVertex3f(*b); glVertex3f(*a)
    glEnd()


def ray_box(o, d, lo, hi):
    tmin, tmax = 0.0, 1e9
    for i in range(3):
        if abs(d[i]) < 1e-9:
            if o[i] < lo[i] or o[i] > hi[i]:
                return None
        else:
            t1, t2 = (lo[i] - o[i]) / d[i], (hi[i] - o[i]) / d[i]
            if t1 > t2:
                t1, t2 = t2, t1
            tmin, tmax = max(tmin, t1), min(tmax, t2)
            if tmin > tmax:
                return None
    return tmin


# ===================================================================
#  2D drawing (everything is drawn at native 640x480)
# ===================================================================
_text_cache = {}


def text_tex(txt, font, color):
    key = (txt, color, id(font))
    if key in _text_cache:
        return _text_cache[key]
    if len(_text_cache) > 300:
        glDeleteTextures([v[0] for v in _text_cache.values()])
        _text_cache.clear()
    raw = font.render(txt, False, color)          # no anti-aliasing: very 2000s
    surf = pygame.Surface(raw.get_size(), SRCALPHA)
    surf.blit(raw, (0, 0))
    w, h = surf.get_size()
    tid = glGenTextures(1)
    glBindTexture(GL_TEXTURE_2D, tid)
    for p, v in ((GL_TEXTURE_MIN_FILTER, GL_NEAREST), (GL_TEXTURE_MAG_FILTER, GL_NEAREST),
                 (GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE), (GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)):
        glTexParameteri(GL_TEXTURE_2D, p, v)
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE,
                 pygame.image.tostring(surf, "RGBA", False))
    _text_cache[key] = (tid, w, h)
    return _text_cache[key]


def tex_quad(tid, x, y, w, h, col=(1, 1, 1, 1)):
    glBindTexture(GL_TEXTURE_2D, tid)
    glColor4f(*col)
    glBegin(GL_QUADS)
    glTexCoord2f(0, 0); glVertex2f(x, y)
    glTexCoord2f(1, 0); glVertex2f(x + w, y)
    glTexCoord2f(1, 1); glVertex2f(x + w, y + h)
    glTexCoord2f(0, 1); glVertex2f(x, y + h)
    glEnd()


def draw_text(s, x, y, font, color=(255, 255, 255), align="l", shadow=True):
    tid, w, h = text_tex(s, font, color)
    if align == "c":
        x -= w // 2
    elif align == "r":
        x -= w
    x, y = int(x), int(y)
    glEnable(GL_TEXTURE_2D)
    if shadow:
        tex_quad(text_tex(s, font, (0, 0, 0))[0], x + 1, y + 1, w, h)
    tex_quad(tid, x, y, w, h)
    glDisable(GL_TEXTURE_2D)


def fill(x, y, w, h, c, a=1.0, c2=None):
    glDisable(GL_TEXTURE_2D)
    glBegin(GL_QUADS)
    glColor4f(*c, a)
    glVertex2f(x, y); glVertex2f(x + w, y)
    glColor4f(*(c2 or c), a)
    glVertex2f(x + w, y + h); glVertex2f(x, y + h)
    glEnd()


def setup_2d():
    glDisable(GL_DEPTH_TEST); glDisable(GL_FOG); glDisable(GL_ALPHA_TEST)
    glMatrixMode(GL_PROJECTION); glLoadIdentity()
    glOrtho(0, W, H, 0, -1, 1)
    glMatrixMode(GL_MODELVIEW); glLoadIdentity()
    glEnable(GL_BLEND)
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)


# ===================================================================
#  synthesised sound effects
# ===================================================================
def make_sound(fn, dur):
    try:
        rate = 22050
        n = int(rate * dur)
        buf = array.array("h", (int(max(-1, min(1, fn(i / rate, i / n))) * 12000) for i in range(n)))
        return pygame.mixer.Sound(buffer=buf.tobytes())
    except Exception:
        return None


def build_sounds():
    if not pygame.mixer.get_init():
        return {}
    tau = 2 * math.pi
    return {
        "shot": make_sound(lambda t, p: (random.uniform(-1, 1) * 0.7 + math.sin(t * tau * (240 - 170 * p)) * 0.6) * (1 - p) ** 2, 0.16),
        "pick": make_sound(lambda t, p: math.copysign(1, math.sin(t * tau * (660 if p < 0.45 else 990))) * 0.35 * (1 - p), 0.22),
        "hurt": make_sound(lambda t, p: ((t * 110) % 1 * 2 - 1) * (1 - p) * 0.9, 0.18),
        "kill": make_sound(lambda t, p: (math.sin(t * tau * (420 - 300 * p)) * 0.6 + random.uniform(-1, 1) * 0.3) * (1 - p), 0.3),
        "step": make_sound(lambda t, p: (random.uniform(-1, 1) * 0.5 + math.sin(t * tau * 70) * 0.8) * (1 - p) ** 3 * 0.5, 0.09),
        "reload": make_sound(lambda t, p: random.uniform(-1, 1) * (0.7 if (p < 0.07 or 0.52 < p < 0.60) else 0.0), 0.7),
        "empty": make_sound(lambda t, p: random.uniform(-1, 1) * (1 - p) ** 4 * 0.5, 0.05),
        "blip": make_sound(lambda t, p: math.sin(t * tau * 880) * (1 - p) * 0.4, 0.05),
    }


# ===================================================================
#  the game
# ===================================================================
def load_cfg():
    cfg = dict(DEFAULTS)
    try:
        with open(CFG_FILE) as f:
            data = json.load(f)
        for k, v in data.items():
            if k in DEFAULTS and k != "fps":
                try:
                    cfg[k] = type(DEFAULTS[k])(v)
                except (TypeError, ValueError):
                    pass
    except (OSError, ValueError):
        pass
    return cfg


class Game:
    def __init__(self, scale):
        self.scale = scale
        self.ww, self.wh = W * scale, H * scale
        self.cfg = load_cfg()
        self.clock = pygame.time.Clock()
        self.t = 0.0
        sun = (0.42, 0.40, -0.81)
        l = math.sqrt(sum(v * v for v in sun))
        self.sun = tuple(v / l for v in sun)
        self.init_gl()
        self.f_logo = pygame.font.SysFont(["impact", "arialblack", "arial", "dejavusans"], 58)
        self.f_hud = pygame.font.SysFont(["verdana", "tahoma", "arial", "dejavusans"], 34, bold=True)
        self.f_mid = pygame.font.SysFont(["verdana", "tahoma", "arial", "dejavusans"], 20, bold=True)
        self.f_s = pygame.font.SysFont(["verdana", "tahoma", "arial", "dejavusans"], 13, bold=True)
        self.frame_tex = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, self.frame_tex)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB, W, H, 0, GL_RGB, GL_UNSIGNED_BYTE, None)
        self.load_assets()
        self.snd = build_sounds()
        self.state = "title"
        self.msgs = []
        self.eye_boost = 0.0
        self.paused = False
        self.menu, self.menu_prev, self.sel = "main", "main", 0     # menu: None | main | pause | settings
        self.menu_rects, self.drag = [], None
        self.shot_req = False
        self.new_record = False
        self.bests = self.load_best()
        self.diff_idx = DEFAULT_DIFFICULTY
        self.reset()

    def init_gl(self):
        glClearColor(*HAZE, 1)
        glEnable(GL_DEPTH_TEST)
        glShadeModel(GL_SMOOTH)
        glEnable(GL_FOG)
        glFogi(GL_FOG_MODE, GL_LINEAR)
        glFogfv(GL_FOG_COLOR, (*HAZE, 1))
        glFogf(GL_FOG_START, 6.0)
        glFogf(GL_FOG_END, 48.0)
        glHint(GL_PERSPECTIVE_CORRECTION_HINT, GL_FASTEST)

    # ---- loading screen (also hides texture generation time)
    def loading(self, msg, frac):
        pygame.event.pump()
        glViewport(0, 0, W, H)
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        setup_2d()
        fill(0, 0, W, H, (0.02, 0.03, 0.08), 1, (0.05, 0.08, 0.2))
        draw_text("CRYSTAL RAIDER", W // 2, 150, self.f_logo, (255, 200, 40), "c")
        fill(W // 2 - 152, 300, 304, 22, (0.6, 0.65, 0.8))
        fill(W // 2 - 150, 302, 300, 18, (0, 0, 0))
        fill(W // 2 - 148, 304, int(296 * frac), 14, (1.0, 0.7, 0.1), 1, (0.7, 0.35, 0.0))
        draw_text("Loading... " + msg, W // 2, 332, self.f_s, (200, 210, 230), "c")
        self.present()

    def load_assets(self):
        steps = [
            ("terrain textures", "grass", lambda: upload_tex(tex_grass())),
            ("walls", "brick", lambda: upload_tex(tex_brick())),
            ("crates", "crate", lambda: upload_tex(tex_crate())),
            ("sky", "sky", lambda: upload_tex(tex_sky())),
            ("vegetation", "tree", lambda: upload_tex(tex_tree(), clamp=True)),
            ("enemy skins", "skin", lambda: upload_tex(tex_metal((150, 62, 50), 21))),
            ("weapon skins", "gun", lambda: upload_tex(tex_metal((92, 98, 112), 25))),
            ("faces", "face", lambda: upload_tex(tex_face(), mip=False, nearest=True)),
            ("sprites", "corona", lambda: upload_tex(tex_radial(64, 2.0, (255, 255, 255), 255), mip=False, clamp=True)),
            ("sprites", "ring", lambda: upload_tex(tex_radial(64, 1, (255, 255, 255), 255, ring=True), mip=False, clamp=True)),
            ("sprites", "blob", lambda: upload_tex(tex_radial(32, 1.2, (0, 0, 0), 170), mip=False, clamp=True)),
        ]
        self.tx = {}
        for i, (msg, key, fn) in enumerate(steps):
            self.loading(msg, i / (len(steps) + 2))
            self.tx[key] = fn()
        self.loading("building level geometry", (len(steps)) / (len(steps) + 2))
        self.gen_level()
        self.build_world()
        self.build_sky()
        self.loading("done", 1.0)
        glClearColor(*HAZE, 1)

    # ---- difficulty + best times (one per difficulty, saved next to the script)
    @property
    def diff(self):
        return DIFFICULTIES[self.diff_idx]

    @property
    def best(self):
        return self.bests.get(self.diff["name"])

    def best_str(self, name):
        b = self.bests.get(name)
        if b is None:
            return "--:--"
        m, sec = divmod(int(b), 60)
        return "%d:%02d" % (m, sec)

    def load_best(self):
        try:
            with open(SAVE_FILE) as f:
                data = json.load(f)
            if isinstance(data, (int, float)):            # old single-number save format
                return {"Normal": float(data)}
            return {k: float(v) for k, v in data.items()}
        except (OSError, ValueError, AttributeError, TypeError):
            return {}

    def on_win(self):
        name = self.diff["name"]
        self.new_record = name not in self.bests or self.play_time < self.bests[name]
        if self.new_record:
            self.bests[name] = self.play_time
            try:
                with open(SAVE_FILE, "w") as f:
                    json.dump(self.bests, f)
            except OSError:
                pass
        self.end("win")

    # ---- level
    def free(self, x, z, m, clear=True):
        if clear and math.hypot(x, z) < 7:
            return False
        if abs(x) > 38 or abs(z) > 38:
            return False
        for x0, z0, x1, z1, _a, _b in self.solids:
            if x0 - m < x < x1 + m and z0 - m < z < z1 + m:
                return False
        return True

    def gen_level(self):
        rng = random.Random(2003)
        self.solids, self.brick, self.crates, self.trees = [], [], [], []
        for x, z, w, d in [(0, -41, 84, 2), (0, 41, 84, 2), (-41, 0, 2, 84), (41, 0, 2, 84)]:
            s = (x - w / 2, z - d / 2, x + w / 2, z + d / 2, -4, 4.2)
            self.solids.append(s); self.brick.append(s)
        tries = 0
        while len(self.brick) < 11 and tries < 400:
            tries += 1
            x, z, ln = rng.uniform(-34, 34), rng.uniform(-34, 34), rng.choice([5, 7, 9])
            w, d = (ln, 1.0) if rng.random() < 0.5 else (1.0, ln)
            if math.hypot(x, z) > ln / 2 + 7 and self.free(x, z, ln / 2 + 1.0):
                yb = hgt(x, z) - 1.2
                s = (x - w / 2, z - d / 2, x + w / 2, z + d / 2, yb, yb + 3.8)
                self.solids.append(s); self.brick.append(s)
        tries = 0
        while len(self.crates) < 16 and tries < 500:
            tries += 1
            x, z, sz = rng.uniform(-36, 36), rng.uniform(-36, 36), rng.uniform(1.3, 2.0)
            if self.free(x, z, sz / 2 + 1.2):
                yb = hgt(x, z) - 0.5
                s = (x - sz / 2, z - sz / 2, x + sz / 2, z + sz / 2, yb, yb + sz + 0.5)
                self.solids.append(s); self.crates.append(s)
        tries = 0
        while len(self.trees) < 38 and tries < 900:
            tries += 1
            x, z = rng.uniform(-37, 37), rng.uniform(-37, 37)
            if self.free(x, z, 1.8):
                g = hgt(x, z)
                self.trees.append((x, z, rng.uniform(0.85, 1.35), rng.uniform(0, 3.14)))
                self.solids.append((x - 0.3, z - 0.3, x + 0.3, z + 0.3, g - 1, g + 3))

    def vertex_light(self, x, z):
        """Baked 'lightmap': slope shading from the sun + contact shadows near solids."""
        hx = (hgt(x + 1, z) - hgt(x - 1, z)) / 2
        hz = (hgt(x, z + 1) - hgt(x, z - 1)) / 2
        l = math.sqrt(hx * hx + 1 + hz * hz)
        d = max(0.0, (-hx * self.sun[0] + self.sun[1] - hz * self.sun[2]) / l)
        b = 0.50 + 0.55 * d
        for x0, z0, x1, z1, _a, _b in self.solids:
            dx = max(x0 - x, 0, x - x1)
            dz = max(z0 - z, 0, z - z1)
            dist = math.hypot(dx, dz)
            if dist < 2.4:
                b *= 0.58 + 0.42 * dist / 2.4
        return min(1.0, b)

    def build_world(self):
        self.world = glGenLists(1)
        glNewList(self.world, GL_COMPILE)
        # terrain
        glBindTexture(GL_TEXTURE_2D, self.tx["grass"])
        step, n = 2.0, 32
        cols = {}
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                cols[(i, j)] = self.vertex_light(i * step, j * step)
        glBegin(GL_QUADS)
        for i in range(-n, n):
            for j in range(-n, n):
                for a, b in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)):
                    x, z = a * step, b * step
                    k = cols[(a, b)]
                    glColor3f(k, k * 1.0, k * 0.96)
                    glTexCoord2f(x / 5, z / 5)
                    glVertex3f(x, hgt(x, z), z)
        glEnd()

        def solid_box(s, tile):
            x0, z0, x1, z1, y0, y1 = s
            box((x0 + x1) / 2, y0, (z0 + z1) / 2, x1 - x0, y1 - y0, z1 - z0, tile)

        glBindTexture(GL_TEXTURE_2D, self.tx["brick"])
        for s in self.brick:
            solid_box(s, 3.0)
        glBindTexture(GL_TEXTURE_2D, self.tx["crate"])
        for s in self.crates:
            solid_box(s, s[2] - s[0])
        # cross-quad alpha-tested trees
        glBindTexture(GL_TEXTURE_2D, self.tx["tree"])
        glEnable(GL_ALPHA_TEST)
        glAlphaFunc(GL_GREATER, 0.5)
        for x, z, sc, ang in self.trees:
            g = hgt(x, z) - 0.3
            k = self.vertex_light(x, z) * 0.35 + 0.65
            glColor3f(k, k, k)
            hw, hh = 1.9 * sc, 4.6 * sc
            glBegin(GL_QUADS)
            for a in (ang, ang + math.pi / 2):
                dx, dz = math.cos(a) * hw, math.sin(a) * hw
                glTexCoord2f(0, 0); glVertex3f(x - dx, g, z - dz)
                glTexCoord2f(1, 0); glVertex3f(x + dx, g, z + dz)
                glTexCoord2f(1, 1); glVertex3f(x + dx, g + hh, z + dz)
                glTexCoord2f(0, 1); glVertex3f(x - dx, g + hh, z - dz)
            glEnd()
        glDisable(GL_ALPHA_TEST)
        glEndList()

    def build_sky(self):
        self.sky_list = glGenLists(1)
        els = [0, 5, 12, 22, 34, 48, 64, 85]
        alph = [1.0, 0.8, 0.5, 0.28, 0.12, 0, 0, 0]
        seg, R = 24, 90

        def pt(i, j):
            el, az = math.radians(els[i]), 2 * math.pi * j / seg
            return (R * math.cos(el) * math.cos(az), R * math.sin(el), R * math.cos(el) * math.sin(az))

        ring = lambda i, j: ((i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j))
        glNewList(self.sky_list, GL_COMPILE)
        glEnable(GL_TEXTURE_2D)
        glBindTexture(GL_TEXTURE_2D, self.tx["sky"])
        glColor3f(1, 1, 1)
        glBegin(GL_QUADS)
        for i in range(len(els) - 1):
            for j in range(seg):
                for a, b in ring(i, j):
                    p = pt(a, b)
                    glTexCoord2f(b / seg * 3, els[a] / 90 * 1.3)
                    glVertex3f(*p)
        glEnd()
        glDisable(GL_TEXTURE_2D)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glBegin(GL_QUADS)
        for i in range(len(els) - 1):
            for j in range(seg):
                for a, b in ring(i, j):
                    glColor4f(*HAZE, alph[a])
                    glVertex3f(*pt(a, b))
        glEnd()
        glDisable(GL_BLEND)
        # distant low-poly mountain range (vertex-coloured, fades into the haze)
        rnd = random.Random(7)
        n = 56
        hts = [3.0 + 3.2 * (math.sin(2 * math.pi * i / n * 3 + 1) + 1) + rnd.uniform(0, 5.5) for i in range(n)]
        rock, snow = (0.36, 0.46, 0.60), (0.88, 0.92, 0.97)

        def mpt(i, el):
            a, e = 2 * math.pi * i / n, math.radians(el)
            return (R * 0.985 * math.cos(e) * math.cos(a), R * 0.985 * math.sin(e), R * 0.985 * math.cos(e) * math.sin(a))

        glBegin(GL_TRIANGLES)
        for i in range(n):
            t = max(0.0, min(1.0, (hts[i] - 8) / 4))
            pc = mix(rock, snow, t)
            glColor3f(*HAZE); glVertex3f(*mpt(i - 0.5, -4))
            glColor3f(*HAZE); glVertex3f(*mpt(i + 0.5, -4))
            glColor3f(*pc); glVertex3f(*mpt(i, hts[i]))
        glEnd()
        glEndList()

    # ---- game state
    def reset(self):
        rng = random.Random()
        self.px, self.pz, self.yaw, self.pitch = 0.0, 0.0, 0.0, 0.0
        self.pj = self.vj = 0.0
        self.hp, self.kills, self.got, self.play_time = 100.0, 0, 0, 0.0
        self.shot_cd = self.flash = self.recoil = self.hurt = self.bob = 0.0
        self.ammo, self.reload = MAG_SIZE, 0.0
        self.sx = self.sy = 0.0
        self.step_idx = 0
        self.paused = False
        self.parts, self.msgs = [], []
        self.eye_y = hgt(0, 0) + 1.7
        self.crystals = []
        tries = 0
        while len(self.crystals) < NUM_CRYSTALS and tries < 2000:
            tries += 1
            x, z = rng.uniform(-36, 36), rng.uniform(-36, 36)
            if self.free(x, z, 1.5) and all(math.hypot(x - c["x"], z - c["z"]) > 7 for c in self.crystals):
                self.crystals.append({"x": x, "z": z, "got": False, "ph": rng.uniform(0, 6.28)})
        self.enemies = []
        for _ in range(self.diff["enemies"]):
            e = {"x": 0, "z": 0, "hp": 3, "alive": True, "respawn": 0, "flash": 0, "cool": 1.0, "ph": rng.uniform(0, 6), "dying": 0, "near": False}
            self.spawn_enemy(e)
            self.enemies.append(e)

    def spawn_enemy(self, e):
        x = z = 0.0
        for _ in range(40):
            a, d = random.uniform(0, 6.283), random.uniform(22, 34)
            x, z = self.px + math.cos(a) * d, self.pz + math.sin(a) * d
            if self.free(x, z, 1.0, clear=False):
                break
        e.update(x=max(-37, min(37, x)), z=max(-37, min(37, z)), hp=self.diff["hp"], alive=True, flash=0, cool=1.0, dying=0)

    def start(self):
        self.reset()
        self.menu = None
        self.state = "play"
        self.eye_boost = 0.0
        self.msg("Mission: recover all %d crystals.  [%s]" % (NUM_CRYSTALS, self.diff["name"]))
        pygame.mouse.set_visible(False)
        pygame.event.set_grab(True)
        pygame.mouse.get_rel()

    def end(self, state):
        self.state = state
        pygame.mouse.set_visible(True)
        pygame.event.set_grab(False)

    def msg(self, s):
        self.msgs.append([s, 4.0])
        self.msgs = self.msgs[-4:]

    def play(self, name):
        s = self.snd.get(name)
        if s:
            s.set_volume(self.cfg["volume"] / 100.0 * (0.6 if name == "step" else 1.0))
            s.play()

    def resolve(self, x, z, r):
        for _ in range(2):
            for x0, z0, x1, z1, _a, _b in self.solids:
                cx, cz = min(max(x, x0), x1), min(max(z, z0), z1)
                dx, dz = x - cx, z - cz
                d2 = dx * dx + dz * dz
                if d2 < r * r:
                    if d2 > 1e-9:
                        d = math.sqrt(d2)
                        x, z = cx + dx / d * r, cz + dz / d * r
                    else:
                        m = min(x - x0, x1 - x, z - z0, z1 - z)
                        if m == x - x0: x = x0 - r
                        elif m == x1 - x: x = x1 + r
                        elif m == z - z0: z = z0 - r
                        else: z = z1 + r
        return x, z

    def forward(self):
        cp = math.cos(self.pitch)
        return (-math.sin(self.yaw) * cp, math.sin(self.pitch), -math.cos(self.yaw) * cp)

    def camvecs(self):
        sy, cy, sp, cp = math.sin(self.yaw), math.cos(self.yaw), math.sin(self.pitch), math.cos(self.pitch)
        self.cam_r = (cy, 0.0, -sy)
        self.cam_u = (sy * sp, cp, cy * sp)

    def sparks(self, x, y, z, n, speed=4.0):
        for _ in range(n):
            self.parts.append([x, y, z, random.uniform(-speed, speed), random.uniform(0, speed),
                               random.uniform(-speed, speed), random.uniform(0.4, 0.9)])

    def start_reload(self):
        if self.reload <= 0 and self.ammo < MAG_SIZE:
            self.reload = RELOAD_TIME
            self.play("reload")

    def shoot(self):
        if self.reload > 0:
            return
        if self.ammo <= 0:
            self.shot_cd = 0.3
            self.play("empty")
            self.start_reload()
            return
        self.ammo -= 1
        self.shot_cd, self.flash, self.recoil = 0.22, 0.07, 1.0
        self.play("shot")
        o = (self.px, self.eye_y, self.pz)
        d = self.forward()
        bt = 60.0
        for x0, z0, x1, z1, y0, y1 in self.solids:
            t = ray_box(o, d, (x0, y0, z0), (x1, y1, z1))
            if t is not None and t < bt:
                bt = t
        t = 0.5
        while t < bt:                                   # terrain hit
            if o[1] + d[1] * t < hgt(o[0] + d[0] * t, o[2] + d[2] * t):
                bt = t
                break
            t += 0.5
        hit = None
        for e in self.enemies:
            if not e["alive"]:
                continue
            vx, vy, vz = e["x"] - o[0], hgt(e["x"], e["z"]) + 1.0 - o[1], e["z"] - o[2]
            t = vx * d[0] + vy * d[1] + vz * d[2]
            if t > 0 and vx * vx + vy * vy + vz * vz - t * t < 0.9 and t < bt:
                hit, bt = e, t
        pt = (o[0] + d[0] * bt, o[1] + d[1] * bt, o[2] + d[2] * bt)
        if hit:
            hit["hp"] -= 1
            hit["flash"] = 0.12
            self.sparks(*pt, 8)
            if hit["hp"] <= 0:
                hit["alive"], hit["respawn"], hit["dying"] = False, self.diff["respawn"], 0.8
                self.kills += 1
                self.sparks(hit["x"], hgt(hit["x"], hit["z"]) + 1.0, hit["z"], 30, 6)
                self.play("kill")
        elif bt < 60:
            self.sparks(*pt, 5, 2.0)

    # ---- update
    def update(self, dt):
        keys = pygame.key.get_pressed()
        mx, my = pygame.mouse.get_rel()
        sens = 0.0025 * self.cfg["sens"]
        self.yaw -= mx * sens
        self.pitch = max(-1.4, min(1.4, self.pitch + (my if self.cfg["invert_y"] else -my) * sens))
        k = min(1.0, dt * 8)                                  # weapon sway lags behind the view
        self.sx += (max(-0.06, min(0.06, -mx * 0.0010)) - self.sx) * k
        self.sy += (max(-0.05, min(0.05, my * 0.0010)) - self.sy) * k
        fx, fz = -math.sin(self.yaw), -math.cos(self.yaw)
        rx, rz = math.cos(self.yaw), -math.sin(self.yaw)
        dx = dz = 0.0
        if keys[K_w]: dx += fx; dz += fz
        if keys[K_s]: dx -= fx; dz -= fz
        if keys[K_d]: dx += rx; dz += rz
        if keys[K_a]: dx -= rx; dz -= rz
        l = math.hypot(dx, dz)
        speed = 8.0 if (keys[K_LSHIFT] or keys[K_RSHIFT]) else 5.0
        if l > 0:
            self.px += dx / l * speed * dt
            self.pz += dz / l * speed * dt
            self.px, self.pz = self.resolve(self.px, self.pz, 0.4)
            if self.pj <= 0:
                self.bob += dt * speed * 1.6
                idx = int(self.bob / math.pi)
                if idx != self.step_idx:
                    self.step_idx = idx
                    self.play("step")
        if keys[K_SPACE] and self.pj <= 0:
            self.vj = 6.2
        self.vj -= 18 * dt
        self.pj = max(0.0, self.pj + self.vj * dt)
        if self.pj == 0 and self.vj < 0:
            self.vj = 0
        self.eye_y = hgt(self.px, self.pz) + 1.7 + self.pj

        self.shot_cd -= dt
        self.flash = max(0, self.flash - dt)
        self.recoil = max(0, self.recoil - dt * 6)
        self.hurt = max(0, self.hurt - dt)
        if self.reload > 0:
            self.reload -= dt
            if self.reload <= 0:
                self.ammo = MAG_SIZE
        elif keys[K_r]:
            self.start_reload()
        if pygame.mouse.get_pressed()[0] and self.shot_cd <= 0 and self.reload <= 0:
            self.shoot()

        for c in self.crystals:
            if not c["got"] and math.hypot(c["x"] - self.px, c["z"] - self.pz) < 1.3:
                c["got"] = True
                self.got += 1
                self.hp = min(100, self.hp + self.diff["heal"])
                self.sparks(c["x"], hgt(c["x"], c["z"]) + 1.1, c["z"], 20, 3.5)
                self.msg("Picked up a Crystal (%d/%d)" % (self.got, NUM_CRYSTALS))
                self.play("pick")

        sp = min(2.0 + self.kills * 0.08, 4.0) * self.diff["speed"]
        for e in self.enemies:
            if not e["alive"]:
                e["dying"] = max(0, e["dying"] - dt)
                e["respawn"] -= dt
                if e["respawn"] <= 0:
                    self.spawn_enemy(e)
                continue
            e["flash"] = max(0, e["flash"] - dt)
            e["cool"] -= dt
            ex, ez = self.px - e["x"], self.pz - e["z"]
            d = math.hypot(ex, ez)
            e["near"] = d < 2.4
            if d > 0.01:
                e["x"] += ex / d * sp * dt
                e["z"] += ez / d * sp * dt
            for o in self.enemies:
                if o is not e and o["alive"]:
                    ox, oz = e["x"] - o["x"], e["z"] - o["z"]
                    od = math.hypot(ox, oz)
                    if 0.001 < od < 1.2:
                        e["x"] += ox / od * 2 * dt
                        e["z"] += oz / od * 2 * dt
            e["x"], e["z"] = self.resolve(e["x"], e["z"], 0.6)
            if d < 1.5 and e["cool"] <= 0:
                e["cool"] = self.diff["cool"]
                self.hp -= self.diff["damage"]
                self.hurt = 0.35
                self.play("hurt")

        for p in self.parts:
            p[0] += p[3] * dt; p[1] += p[4] * dt; p[2] += p[5] * dt
            p[4] -= 12 * dt
            g = hgt(p[0], p[2]) + 0.05
            if p[1] < g:
                p[1], p[4] = g, abs(p[4]) * 0.3
            p[6] -= dt
        self.parts = [p for p in self.parts if p[6] > 0]
        for m in self.msgs:
            m[1] -= dt
        self.msgs = [m for m in self.msgs if m[1] > 0]

        self.play_time += dt
        if self.got >= NUM_CRYSTALS:
            self.on_win()
        elif self.hp <= 0:
            self.hp = 0
            self.end("dead")

    # ---- rendering helpers
    def billboard(self, tid, x, y, z, size, col):
        r, u = self.cam_r, self.cam_u
        glBindTexture(GL_TEXTURE_2D, tid)
        glColor4f(*col)
        glBegin(GL_QUADS)
        for (sx, sy), uv in zip(((-1, -1), (1, -1), (1, 1), (-1, 1)), ((0, 0), (1, 0), (1, 1), (0, 1))):
            glTexCoord2f(*uv)
            glVertex3f(x + (r[0] * sx + u[0] * sy) * size, y + (r[1] * sx + u[1] * sy) * size,
                       z + (r[2] * sx + u[2] * sy) * size)
        glEnd()

    def ground_blob(self, x, z, rad, a):
        glBindTexture(GL_TEXTURE_2D, self.tx["blob"])
        glColor4f(1, 1, 1, a)
        glBegin(GL_QUADS)
        for (sx, sz), uv in zip(((-1, -1), (1, -1), (1, 1), (-1, 1)), ((0, 0), (1, 0), (1, 1), (0, 1))):
            px, pz = x + sx * rad, z + sz * rad
            glTexCoord2f(*uv)
            glVertex3f(px, hgt(px, pz) + 0.06, pz)
        glEnd()

    def draw_enemy(self, e):
        glPushMatrix()
        glTranslatef(e["x"], hgt(e["x"], e["z"]), e["z"])
        glRotatef(math.degrees(math.atan2(self.px - e["x"], self.pz - e["z"])), 0, 1, 0)
        if not e["alive"]:                                    # topple over backwards
            glRotatef(-90 * min(1.0, (1 - e["dying"] / 0.8) * 1.6), 1, 0, 0)
        walk = math.sin(self.t * 8 + e["ph"]) * 35 if e["alive"] else 0
        glBindTexture(GL_TEXTURE_2D, self.tx["skin"])
        if e["flash"] > 0:
            glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_ADD)
            col = (0.5, 0.5, 0.5)
        else:
            col = self.diff["tint"]
        for sx, a in ((-0.2, walk), (0.2, -walk)):
            glPushMatrix(); glTranslatef(sx, 0.75, 0); glRotatef(a, 1, 0, 0)
            box(0, -0.75, 0, 0.3, 0.75, 0.32, 0.5, col); glPopMatrix()
        box(0, 0.7, 0, 0.84, 0.8, 0.44, 0.5, col)
        arm = -75 + 10 * math.sin(self.t * 14 + e["ph"]) if (e["near"] and e["alive"]) else None
        for sx, a in ((-0.56, -walk), (0.56, walk)):
            glPushMatrix(); glTranslatef(sx, 1.42, 0); glRotatef(a if arm is None else arm, 1, 0, 0)
            box(0, -0.72, 0, 0.24, 0.72, 0.28, 0.5, col); glPopMatrix()
        box(0, 1.5, 0, 0.5, 0.5, 0.5, 0.5, col)
        glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_MODULATE)
        glBindTexture(GL_TEXTURE_2D, self.tx["face"])
        glColor3f(0.9, 0.9, 0.9)
        glBegin(GL_QUADS)
        glTexCoord2f(0, 0); glVertex3f(-0.22, 1.56, 0.253)
        glTexCoord2f(1, 0); glVertex3f(0.22, 1.56, 0.253)
        glTexCoord2f(1, 1); glVertex3f(0.22, 1.94, 0.253)
        glTexCoord2f(0, 1); glVertex3f(-0.22, 1.94, 0.253)
        glEnd()
        glPopMatrix()

    def set_3d(self):
        glEnable(GL_DEPTH_TEST)
        glDisable(GL_BLEND)
        glMatrixMode(GL_PROJECTION); glLoadIdentity()
        top = 0.15 * math.tan(math.radians(self.vfov / 2))
        glFrustum(-top * W / H, top * W / H, -top, top, 0.15, 150)
        glMatrixMode(GL_MODELVIEW); glLoadIdentity()

    def draw_world(self, entities=True, gun=True):
        glViewport(0, 0, W, H)
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        self.set_3d()
        self.camvecs()
        glFogf(GL_FOG_END, float(self.cfg["draw_dist"]))
        eye_y = self.eye_y + self.eye_boost + (math.sin(self.bob * 2) * 0.05 if self.pj <= 0 and gun and self.cfg["bobbing"] else 0)
        glRotatef(-math.degrees(self.pitch), 1, 0, 0)
        glRotatef(-math.degrees(self.yaw), 0, 1, 0)

        # sky dome (camera rotation only) + sun corona
        glDisable(GL_DEPTH_TEST); glDisable(GL_FOG)
        glMatrixMode(GL_TEXTURE); glLoadIdentity(); glTranslatef(self.t * 0.004, 0, 0)
        glMatrixMode(GL_MODELVIEW)
        glCallList(self.sky_list)
        glMatrixMode(GL_TEXTURE); glLoadIdentity(); glMatrixMode(GL_MODELVIEW)
        glEnable(GL_TEXTURE_2D); glEnable(GL_BLEND); glBlendFunc(GL_SRC_ALPHA, GL_ONE)
        s = self.sun
        self.billboard(self.tx["corona"], s[0] * 80, s[1] * 80, s[2] * 80, 13, (1, 0.95, 0.75, 0.9))
        glDisable(GL_BLEND)
        glEnable(GL_DEPTH_TEST); glEnable(GL_FOG)

        glTranslatef(-self.px, -eye_y, -self.pz)
        glEnable(GL_TEXTURE_2D)
        glCallList(self.world)

        if entities:
            for e in self.enemies:
                if e["alive"] or e["dying"] > 0:
                    self.draw_enemy(e)
            glDisable(GL_TEXTURE_2D)
            glEnable(GL_TEXTURE_2D)
            glEnable(GL_BLEND); glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
            glDepthMask(GL_FALSE)
            for e in self.enemies:
                if e["alive"]:
                    self.ground_blob(e["x"], e["z"], 0.9, 0.9)
            for c in self.crystals:
                if not c["got"]:
                    self.ground_blob(c["x"], c["z"], 0.55, 0.7)
            glDepthMask(GL_TRUE)
            glDisable(GL_BLEND)

            glDisable(GL_TEXTURE_2D)
            for c in self.crystals:
                if c["got"]:
                    continue
                glPushMatrix()
                glTranslatef(c["x"], hgt(c["x"], c["z"]) + 1.1 + 0.25 * math.sin(self.t * 2 + c["ph"]), c["z"])
                glRotatef(self.t * 70 + c["ph"] * 20, 0, 1, 0)
                octa(0.38, 0.65, (0.75, 1.0, 1.0), (0.1, 0.35, 0.8))
                glPopMatrix()
            glEnable(GL_TEXTURE_2D)
            glEnable(GL_BLEND); glBlendFunc(GL_SRC_ALPHA, GL_ONE)
            glDepthMask(GL_FALSE)
            for c in self.crystals:
                if not c["got"]:
                    y = hgt(c["x"], c["z"]) + 1.1 + 0.25 * math.sin(self.t * 2 + c["ph"])
                    self.billboard(self.tx["corona"], c["x"], y, c["z"], 1.3 + 0.2 * math.sin(self.t * 5 + c["ph"]),
                                   (0.3, 0.8, 1.0, 0.55))
            glDisable(GL_TEXTURE_2D)
            glPointSize(max(2, self.scale * 2))
            glBegin(GL_POINTS)
            for p in self.parts:
                glColor4f(1, 0.55 + 0.4 * p[6], 0.15, min(1, p[6] * 2))
                glVertex3f(p[0], p[1], p[2])
            glEnd()
            glDepthMask(GL_TRUE)
            glDisable(GL_BLEND)
            glEnable(GL_TEXTURE_2D)
        if gun:
            self.draw_gun()
            self.draw_flare(eye_y)

    def draw_gun(self):
        glClear(GL_DEPTH_BUFFER_BIT)
        glLoadIdentity()
        glDisable(GL_FOG)
        glEnable(GL_TEXTURE_2D)
        glBindTexture(GL_TEXTURE_2D, self.tx["gun"])
        by = math.sin(self.bob * 2) * 0.012 if self.pj <= 0 else 0
        drop = math.sin((1 - self.reload / RELOAD_TIME) * math.pi) if self.reload > 0 else 0.0
        glPushMatrix()
        glTranslatef(0.24 + math.cos(self.bob) * 0.006 - self.sx, -0.27 + by + self.sy - drop * 0.22, self.recoil * 0.06)
        glRotatef(5 + drop * 20, 0, 1, 0)
        glRotatef(self.recoil * 4 - drop * 25, 1, 0, 0)
        box(0, 0, -0.62, 0.075, 0.085, 0.34, 0.25)                          # receiver
        box(0, 0.085, -0.66, 0.045, 0.02, 0.30, 0.25, (0.65, 0.65, 0.75))    # top rail
        box(0, 0.02, -0.94, 0.032, 0.032, 0.22, 0.25, (0.5, 0.5, 0.6))       # barrel
        box(0, 0.016, -1.05, 0.046, 0.046, 0.03, 0.25, (0.25, 0.9, 1.0))     # glowing muzzle ring
        box(0.042, 0.005, -0.66, 0.012, 0.06, 0.14, 0.25, (0.3, 0.95, 1.0))  # energy cell
        glPushMatrix()
        glTranslatef(0, 0, -0.52)
        glRotatef(-16, 1, 0, 0)
        box(0, -0.13, 0, 0.05, 0.13, 0.07, 0.25, (0.82, 0.55, 0.34))         # grip
        glPopMatrix()
        if self.flash > 0:
            glDisable(GL_DEPTH_TEST)
            glEnable(GL_BLEND); glBlendFunc(GL_SRC_ALPHA, GL_ONE)
            glBindTexture(GL_TEXTURE_2D, self.tx["corona"])
            glTranslatef(0, 0.035, -1.12)
            glColor4f(1, 0.75, 0.3, 1)
            glBegin(GL_QUADS)
            for sx, sy, u, v in ((-1, -1, 0, 0), (1, -1, 1, 0), (1, 1, 1, 1), (-1, 1, 0, 1)):
                glTexCoord2f(u, v); glVertex3f(sx * 0.2, sy * 0.2, 0)
            glEnd()
            glDisable(GL_BLEND)
        glPopMatrix()
        glEnable(GL_FOG)

    def draw_flare(self, eye_y):
        f, r, u, s = self.forward(), self.cam_r, self.cam_u, self.sun
        cz = s[0] * f[0] + s[1] * f[1] + s[2] * f[2]
        if cz < 0.2:
            return
        th = math.tan(math.radians(self.vfov / 2))
        ndx = (s[0] * r[0] + s[1] * r[1] + s[2] * r[2]) / cz / (th * W / H)
        ndy = (s[0] * u[0] + s[1] * u[1] + s[2] * u[2]) / cz / th
        if abs(ndx) > 1.3 or abs(ndy) > 1.3:
            return
        o = (self.px, eye_y, self.pz)
        for x0, z0, x1, z1, y0, y1 in self.solids:
            if ray_box(o, s, (x0, y0, z0), (x1, y1, z1)) is not None:
                return
        sx, sy = (ndx + 1) / 2 * W, (1 - ndy) / 2 * H
        vis = max(0.0, 1 - math.hypot(ndx, ndy) / 1.3)
        setup_2d()
        glBlendFunc(GL_SRC_ALPHA, GL_ONE)
        glEnable(GL_TEXTURE_2D)
        cx, cy = W / 2, H / 2
        for pos, size, key, col in ((0.0, 150, "corona", (1, 0.95, 0.7, 0.55)), (0.35, 22, "ring", (0.4, 0.8, 1, 0.4)),
                                    (0.7, 38, "corona", (0.4, 1, 0.5, 0.3)), (1.0, 64, "ring", (1, 0.6, 0.3, 0.3)),
                                    (1.5, 30, "corona", (0.7, 0.5, 1, 0.35))):
            x, y = sx + (cx - sx) * pos, sy + (cy - sy) * pos
            tex_quad(self.tx[key], x - size / 2, y - size / 2, size, size, (col[0], col[1], col[2], col[3] * vis))
        glDisable(GL_TEXTURE_2D)

    # ---- HUD (Half-Life style)
    def draw_radar(self):
        """Halo-style motion tracker: crystals (cyan) and Grunts (red)."""
        cx, cy, R, rng = W - 58, 62, 46, 26.0
        glDisable(GL_TEXTURE_2D)
        glBegin(GL_TRIANGLE_FAN)
        glColor4f(0.0, 0.10, 0.03, 0.55)
        glVertex2f(cx, cy)
        for i in range(33):
            a = i / 32 * 2 * math.pi
            glVertex2f(cx + math.cos(a) * R, cy + math.sin(a) * R)
        glEnd()
        for rr in (R, R * 0.5):
            glBegin(GL_LINE_LOOP)
            glColor4f(0.2, 1.0, 0.3, 0.7)
            for i in range(32):
                a = i / 32 * 2 * math.pi
                glVertex2f(cx + math.cos(a) * rr, cy + math.sin(a) * rr)
            glEnd()
        a = self.t * 2.5
        glBegin(GL_LINES)
        glColor4f(0.2, 1.0, 0.3, 0.5); glVertex2f(cx, cy)
        glColor4f(0.2, 1.0, 0.3, 0.0); glVertex2f(cx + math.cos(a) * R, cy + math.sin(a) * R)
        glEnd()
        sy_, cy_ = math.sin(self.yaw), math.cos(self.yaw)

        def blip(wx, wz, col, clamp):
            dx, dz = wx - self.px, wz - self.pz
            lx = dx * cy_ - dz * sy_
            ly = -dx * sy_ - dz * cy_
            d = math.hypot(lx, ly) / rng
            if d > 1:
                if not clamp:
                    return
                lx, ly, col = lx / d, ly / d, tuple(v * 0.5 for v in col)
            fill(cx + lx / rng * R - 1.5, cy - ly / rng * R - 1.5, 3, 3, col)

        for c in self.crystals:
            if not c["got"]:
                blip(c["x"], c["z"], (0.3, 0.9, 1.0), True)
        for e in self.enemies:
            if e["alive"]:
                blip(e["x"], e["z"], (1.0, 0.2, 0.15), False)
        fill(cx - 1, cy - 1, 3, 3, (1, 1, 1))

    def draw_hud(self):
        setup_2d()
        if self.hurt > 0:
            fill(0, 0, W, H, (1, 0, 0), min(0.4, self.hurt))
        cx, cy = W // 2, H // 2
        if self.cfg["crosshair"]:
            for rx, ry, rw, rh in ((cx - 9, cy, 6, 1), (cx + 4, cy, 6, 1), (cx, cy - 9, 1, 6), (cx, cy + 4, 1, 6)):
                fill(rx, ry, rw, rh, (0.2, 1.0, 0.2))
        orange = (255, 176, 0) if self.hp > 25 else (255, 50, 20)
        oc = tuple(v / 255 for v in orange)
        fill(16, H - 44, 6, 22, oc); fill(8, H - 36, 22, 6, oc)          # medical cross
        draw_text(str(int(self.hp)), 40, H - 53, self.f_hud, orange)
        draw_text("HEALTH", 14, H - 18, self.f_s, orange)
        # ammo
        acol = (255, 176, 0) if self.ammo > 3 else (255, 50, 20)
        if self.reload > 0:
            draw_text("RELOADING", W // 2, H - 40, self.f_mid, (255, 176, 0), "c")
        else:
            draw_text(str(self.ammo), W // 2, H - 53, self.f_hud, acol, "c")
            draw_text("AMMO", W // 2, H - 18, self.f_s, acol, "c")
        # crystal counter
        glDisable(GL_TEXTURE_2D)
        glBegin(GL_TRIANGLES)
        glColor4f(0.5, 0.95, 1, 1)
        glVertex2f(W - 150, H - 46); glVertex2f(W - 160, H - 34); glVertex2f(W - 140, H - 34)
        glColor4f(0.1, 0.4, 0.9, 1)
        glVertex2f(W - 160, H - 34); glVertex2f(W - 140, H - 34); glVertex2f(W - 150, H - 20)
        glEnd()
        draw_text("%d/%d" % (self.got, NUM_CRYSTALS), W - 14, H - 53, self.f_hud, (255, 176, 0), "r")
        draw_text("CRYSTALS", W - 14, H - 18, self.f_s, (255, 176, 0), "r")
        if self.cfg["show_fps"]:
            draw_text("fps: %d" % self.clock.get_fps(), 6, 4, self.f_s, (255, 255, 0))
        self.draw_radar()
        m, s = divmod(int(self.play_time), 60)
        draw_text("%d:%02d" % (m, s), W - 12, 114, self.f_s, (230, 230, 230), "r")
        draw_text(self.diff["name"].upper(), W - 12, 130, self.f_s, self.diff["color"], "r")
        for i, (txt, ttl) in enumerate(self.msgs):
            draw_text(txt, 8, 24 + i * 15, self.f_s, (120, 255, 120) if ttl > 1 else (70, 150, 70))

    def draw_title(self):
        setup_2d()
        fill(0, 40, W, 130, (0, 0, 0), 0.45)
        draw_text("CRYSTAL RAIDER", W // 2 + 3, 63, self.f_logo, (120, 40, 0), "c", False)
        draw_text("CRYSTAL RAIDER", W // 2, 60, self.f_logo, (255, 200, 40), "c")
        draw_text("- THE LOST SHARDS -", W // 2, 128, self.f_mid, (200, 220, 255), "c")
        draw_text("WASD move   MOUSE look   CLICK fire   SPACE jump   SHIFT run", W // 2, 410, self.f_s, (200, 210, 230), "c")
        draw_text("(c) 2003 Pixelworks Interactive. All rights reserved.", W // 2, 440, self.f_s, (150, 160, 190), "c")
        draw_text("OpenGL 1.2 renderer  -  640x480  -  16-bit colour  -  %s" % (("%d fps cap" % self.cfg["fps"]) if self.cfg["fps"] else "no fps cap"),
                  W // 2, 456, self.f_s, (110, 120, 150), "c")
        if self.best:
            bm, bs = divmod(int(self.best), 60)
            draw_text("Best time (%s): %d:%02d" % (self.diff["name"], bm, bs), W // 2, 372, self.f_s, (255, 200, 40), "c")

    def draw_end(self):
        setup_2d()
        fill(0, 0, W, H, (0, 0, 0), 0.6)
        m, s = divmod(int(self.play_time), 60)
        if self.state == "win":
            draw_text("MISSION COMPLETE", W // 2, 130, self.f_logo, (255, 200, 40), "c")
        else:
            draw_text("YOU DIED", W // 2, 130, self.f_logo, (230, 40, 30), "c")
        draw_text("Difficulty: %s" % self.diff["name"], W // 2, 198, self.f_mid, self.diff["color"], "c")
        draw_text("Crystals: %d/%d" % (self.got, NUM_CRYSTALS), W // 2, 230, self.f_mid, (120, 240, 255), "c")
        draw_text("Time: %d:%02d     Grunts destroyed: %d" % (m, s, self.kills), W // 2, 262, self.f_mid, (255, 255, 255), "c")
        if self.state == "win" and self.best:
            bm, bs = divmod(int(self.best), 60)
            draw_text(("NEW RECORD!   " if self.new_record else "") + "Best time: %d:%02d" % (bm, bs),
                      W // 2, 296, self.f_mid, (255, 200, 40), "c")
        if int(self.t * 2) % 2 == 0:
            draw_text("Press ENTER to play again", W // 2, 340, self.f_mid, (255, 200, 40), "c")
        draw_text("ESC: main menu", W // 2, 385, self.f_s, (150, 160, 190), "c")

    def draw_pause(self):
        setup_2d()
        fill(0, 0, W, H, (0, 0, 0), 0.55)
        draw_text("PAUSED", W // 2, 190, self.f_logo, (255, 200, 40), "c")
        draw_text("Press P to resume", W // 2, 270, self.f_mid, (220, 230, 255), "c")

    def screenshot(self):
        self.shot_req = False
        data = glReadPixels(0, 0, W, H, GL_RGB, GL_UNSIGNED_BYTE)
        surf = pygame.image.fromstring(bytes(data), (W, H), "RGB", True)
        n = 1
        while os.path.exists("screenshot_%03d.bmp" % n):
            n += 1
        name = "screenshot_%03d.bmp" % n
        pygame.image.save(surf, name)
        self.msg("Saved " + name)

    # ---- present: copy the 640x480 render and upscale it (bilinear, like a 2003 LCD)
    def present(self):
        glBindTexture(GL_TEXTURE_2D, self.frame_tex)
        glCopyTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 0, 0, W, H)
        glViewport(0, 0, self.ww, self.wh)
        glDisable(GL_DEPTH_TEST); glDisable(GL_FOG); glDisable(GL_BLEND); glDisable(GL_ALPHA_TEST)
        glEnable(GL_TEXTURE_2D)
        glMatrixMode(GL_PROJECTION); glLoadIdentity(); glOrtho(0, 1, 0, 1, -1, 1)
        glMatrixMode(GL_MODELVIEW); glLoadIdentity()
        glColor3f(1, 1, 1)
        glBegin(GL_QUADS)
        glTexCoord2f(0, 0); glVertex2f(0, 0)
        glTexCoord2f(1, 0); glVertex2f(1, 0)
        glTexCoord2f(1, 1); glVertex2f(1, 1)
        glTexCoord2f(0, 1); glVertex2f(0, 1)
        glEnd()
        glDisable(GL_TEXTURE_2D)
        glViewport(0, 0, W, H)
        pygame.display.flip()

    # ================================================================ menus
    @property
    def vfov(self):
        """Settings store the horizontal FOV (like 2003 games); GL wants the vertical one."""
        return math.degrees(2 * math.atan(math.tan(math.radians(self.cfg["fov"]) / 2) * H / W))

    def save_cfg(self):
        data = {k: v for k, v in self.cfg.items() if k != "fps"}
        try:
            with open(CFG_FILE, "w") as f:
                json.dump(data, f, indent=1)
        except OSError:
            pass

    def quit_game(self):
        self.save_cfg()
        pygame.quit()
        sys.exit()

    def open_menu(self, name):
        self.menu, self.sel, self.drag = name, 0, None
        pygame.mouse.set_visible(True)
        pygame.event.set_grab(False)

    def close_menu(self):
        self.menu = None
        if self.state == "play":
            pygame.mouse.set_visible(False)
            pygame.event.set_grab(True)
            pygame.mouse.get_rel()

    def go_title(self):
        self.state = "title"
        self.paused = False
        self.open_menu("main")

    def menu_items(self):
        act = lambda label, ident: {"t": "action", "label": label, "id": ident}
        if self.menu == "main":
            return [act("New Game", "new"), act("Settings", "settings"), act("Quit", "quit")]
        if self.menu == "difficulty":
            return [{"t": "action", "label": d["name"], "id": "diff%d" % i, "color": d["color"]}
                    for i, d in enumerate(DIFFICULTIES)] + [act("Back", "back")]
        if self.menu == "pause":
            return [act("Resume", "resume"), act("Settings", "settings"),
                    act("Back to Main Menu", "title"), act("Quit", "quit")]
        return [{"t": "setting", "d": d} for d in SETTINGS] + [act("Reset to defaults", "reset"), act("Back", "back")]

    def adjust(self, item, d):
        if item["t"] != "setting":
            return
        sd = item["d"]
        k, v = sd["key"], self.cfg[sd["key"]]
        if sd["kind"] == "toggle":
            v = not v
        elif sd["kind"] == "slider":
            v = round(min(sd["hi"], max(sd["lo"], v + d * sd["step"])), 2)
            if isinstance(sd["step"], int):
                v = int(v)
        else:
            ch = sd["choices"]
            v = ch[((ch.index(v) if v in ch else 0) + d) % len(ch)]
        self.cfg[k] = v
        self.play("blip")

    def set_slider(self, sd, x, bar):
        frac = min(1.0, max(0.0, (x - bar[0]) / bar[2]))
        v = round((sd["lo"] + frac * (sd["hi"] - sd["lo"]) - sd["lo"]) / sd["step"]) * sd["step"] + sd["lo"]
        v = round(min(sd["hi"], max(sd["lo"], v)), 2)
        if isinstance(sd["step"], int):
            v = int(v)
        if v != self.cfg[sd["key"]]:
            self.cfg[sd["key"]] = v
            self.play("blip")

    def activate(self, item):
        if item["t"] == "setting":
            if item["d"]["kind"] != "slider":
                self.adjust(item, 1)
            return
        i = item["id"]
        if i == "new":
            self.menu_prev, self.menu, self.sel = self.menu, "difficulty", self.diff_idx
        elif i.startswith("diff"):
            self.diff_idx = int(i[4:])
            self.start()
        elif i == "resume":
            self.close_menu()
        elif i == "settings":
            self.menu_prev, self.menu, self.sel = self.menu, "settings", 0
        elif i == "title":
            self.go_title()
        elif i == "quit":
            self.quit_game()
        elif i == "reset":
            self.cfg = dict(DEFAULTS)
            self.save_cfg()
            self.play("blip")
        elif i == "back":
            self.menu_back()

    def menu_back(self):
        if self.menu == "settings":
            self.save_cfg()
            self.menu, self.sel = self.menu_prev, 1
        elif self.menu == "pause":
            self.close_menu()
        elif self.menu == "difficulty":
            self.menu, self.sel = "main", 0
        else:
            self.quit_game()

    def menu_event(self, ev):
        items = self.menu_items()
        n = len(items)
        hit = lambda r, x, y: r is not None and r[0] <= x < r[0] + r[2] and r[1] <= y < r[1] + r[3]
        if ev.type == KEYDOWN:
            k = ev.key
            if k == K_ESCAPE:
                self.menu_back()
            elif k in (K_UP, K_w):
                self.sel = (self.sel - 1) % n
                self.play("blip")
            elif k in (K_DOWN, K_s):
                self.sel = (self.sel + 1) % n
                self.play("blip")
            elif k in (K_LEFT, K_a):
                self.adjust(items[self.sel], -1)
            elif k in (K_RIGHT, K_d):
                self.adjust(items[self.sel], 1)
            elif k in (K_RETURN, K_KP_ENTER, K_SPACE):
                self.activate(items[self.sel])
        elif ev.type == MOUSEMOTION:
            lx, ly = ev.pos[0] / self.scale, ev.pos[1] / self.scale
            for r in self.menu_rects:
                if hit(r["row"], lx, ly) and self.sel != r["idx"]:
                    self.sel = r["idx"]
                    self.play("blip")
            if self.drag is not None and ev.buttons[0]:
                for r in self.menu_rects:
                    if r["idx"] == self.drag:
                        self.set_slider(items[r["idx"]]["d"], lx, r["bar"])
        elif ev.type == MOUSEBUTTONDOWN and ev.button == 1:
            lx, ly = ev.pos[0] / self.scale, ev.pos[1] / self.scale
            for r in self.menu_rects:
                if not hit(r["row"], lx, ly):
                    continue
                self.sel = r["idx"]
                it = items[r["idx"]]
                if it["t"] == "setting":
                    if hit(r["larr"], lx, ly):
                        self.adjust(it, -1)
                    elif hit(r["rarr"], lx, ly):
                        self.adjust(it, 1)
                    elif it["d"]["kind"] == "slider":
                        if hit(r["bar"], lx, ly):
                            self.drag = r["idx"]
                            self.set_slider(it["d"], lx, r["bar"])
                    else:
                        self.adjust(it, 1)
                else:
                    self.activate(it)
                break
        elif ev.type == MOUSEBUTTONUP:
            self.drag = None

    def draw_menu(self):
        setup_2d()
        items = self.menu_items()
        n = len(items)
        main, sett, diffm = self.menu == "main", self.menu == "settings", self.menu == "difficulty"
        pw = 500 if sett else (360 if diffm else 320)
        if main:
            row_h, top, bot = 34, 12, 12
        else:
            row_h, top, bot = min(36, (H - 150) // n), 50, (64 if diffm else 34)
        ph = top + n * row_h + bot
        px, py = (W - pw) // 2, (205 if main else (H - ph) // 2)
        fill(px, py, pw, ph, (0.02, 0.04, 0.10), 0.85)
        for r in ((px, py, pw, 1), (px, py + ph - 1, pw, 1), (px, py, 1, ph), (px + pw - 1, py, 1, ph)):
            fill(*r, (0.55, 0.65, 0.95), 0.9)
        if not main:
            draw_text({"settings": "SETTINGS", "difficulty": "SELECT DIFFICULTY"}.get(self.menu, "PAUSED"),
                      W // 2, py + 11, self.f_mid, (255, 200, 40), "c")
            fill(px + 14, py + 42, pw - 28, 1, (0.55, 0.65, 0.95), 0.7)
            hint = ("UP/DOWN select   LEFT/RIGHT change   ENTER toggle   ESC back" if sett
                    else "UP/DOWN select   ENTER start   ESC back" if diffm
                    else "UP/DOWN select   ENTER accept   ESC resume")
            draw_text(hint, W // 2, py + ph - 22, self.f_s, (130, 140, 175), "c")
            if diffm and self.sel < len(DIFFICULTIES):
                d = DIFFICULTIES[self.sel]
                draw_text("%d Grunts   speed %d%%   damage %d   heal +%d" % (d["enemies"], d["speed"] * 100, d["damage"], d["heal"]),
                          W // 2, py + ph - 56, self.f_s, d["color"], "c")
                draw_text("Grunt HP %d   Best time: %s" % (d["hp"], self.best_str(d["name"])),
                          W // 2, py + ph - 40, self.f_s, (170, 180, 210), "c")
        self.menu_rects = []
        for i, it in enumerate(items):
            ry = py + top + i * row_h
            sel = i == self.sel
            if sel:
                fill(px + 6, ry, pw - 12, row_h - 2, (1.0, 0.69, 0.0), 0.22)
            col = (255, 200, 40) if sel else (205, 215, 235)
            th = text_tex("Ag", self.f_mid, col)[2]
            ty = ry + (row_h - th) // 2
            rect = {"idx": i, "row": (px, ry, pw, row_h), "larr": None, "rarr": None, "bar": None}
            if it["t"] == "action":
                draw_text(("> " if sel else "") + it["label"], W // 2, ty, self.f_mid, col if sel else it.get("color", col), "c")
            else:
                sd = it["d"]
                v = self.cfg[sd["key"]]
                draw_text(sd["label"], px + 22, ty, self.f_mid, col)
                x0, x1 = px + 250, px + pw - 22
                if sd["kind"] == "slider":
                    bar = (x0 + 18, ry + row_h // 2 - 4, 118, 8)
                    fill(bar[0] - 1, bar[1] - 1, bar[2] + 2, bar[3] + 2, (0.5, 0.55, 0.7))
                    fill(*bar, (0.05, 0.07, 0.12))
                    frac = (v - sd["lo"]) / (sd["hi"] - sd["lo"])
                    fill(bar[0], bar[1], bar[2] * frac, bar[3], (1.0, 0.7, 0.1), 1, (0.8, 0.4, 0.0))
                    fill(bar[0] + bar[2] * frac - 2, bar[1] - 3, 4, bar[3] + 6, (1, 1, 1))
                    draw_text("<", x0, ty, self.f_mid, col)
                    draw_text(">", x0 + 142, ty, self.f_mid, col)
                    draw_text(sd["fmt"] % v, x1, ty, self.f_mid, col, "r")
                    rect.update(bar=bar, larr=(x0 - 4, ry, 24, row_h), rarr=(x0 + 138, ry, 24, row_h))
                elif sd["kind"] == "toggle":
                    draw_text("ON" if v else "OFF", x1, ty, self.f_mid, (120, 255, 120) if v else (255, 110, 90), "r")
                else:
                    draw_text("<", x0, ty, self.f_mid, col)
                    draw_text(">", x1 - 12, ty, self.f_mid, col)
                    draw_text(sd.get("names", {}).get(v, str(v)), (x0 + x1) // 2, ty, self.f_mid, col, "c")
                    rect.update(larr=(x0 - 4, ry, 24, row_h), rarr=(x1 - 20, ry, 24, row_h))
            self.menu_rects.append(rect)

    # ================================================================ main loop
    def run(self):
        while True:
            dt = max(0.001, min(self.clock.tick(self.cfg["fps"]) / 1000.0, 0.05))
            self.t += dt
            for ev in pygame.event.get():
                if ev.type == QUIT:
                    self.quit_game()
                if ev.type == KEYDOWN and ev.key == K_F12:
                    self.shot_req = True
                    continue
                if self.menu:
                    self.menu_event(ev)
                    continue
                if ev.type == KEYDOWN:
                    if ev.key == K_ESCAPE:
                        if self.state == "play":
                            self.open_menu("pause")
                        else:
                            self.go_title()
                    elif ev.key in (K_RETURN, K_KP_ENTER) and self.state in ("win", "dead"):
                        self.start()
                    elif ev.key == K_p and self.state == "play":
                        self.paused = not self.paused
                        pygame.mouse.set_visible(self.paused)
                        pygame.event.set_grab(not self.paused)
                        pygame.mouse.get_rel()
            if self.state == "title":
                self.yaw, self.pitch, self.eye_boost = self.t * 0.12, -0.22, 3.5
                self.draw_world(entities=False, gun=False)
                if self.menu == "main":
                    self.draw_title()
                else:
                    setup_2d()
                    fill(0, 0, W, H, (0, 0, 0), 0.35)
                self.draw_menu()
            else:
                if self.state == "play" and not self.paused and not self.menu:
                    self.update(dt)
                self.draw_world()
                self.draw_hud()
                if self.menu:
                    setup_2d()
                    fill(0, 0, W, H, (0, 0, 0), 0.55)
                    self.draw_menu()
                elif self.paused:
                    self.draw_pause()
                elif self.state != "play":
                    self.draw_end()
            if self.shot_req:
                self.screenshot()
            self.present()


def main():
    pygame.mixer.pre_init(22050, -16, 1, 512)
    pygame.init()
    pygame.display.set_caption("CRYSTAL RAIDER  -  (c) 2003 Pixelworks Interactive")
    info = pygame.display.Info()
    scale = max(1, min(3, int(info.current_h * 0.85) // H)) if info.current_h > 0 else 2
    pygame.display.set_mode((W * scale, H * scale), DOUBLEBUF | OPENGL)
    Game(scale).run()


if __name__ == "__main__":
    main()