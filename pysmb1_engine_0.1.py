"""PySMB1 Engine 0.1 by Kondo Solutions — unofficial fan recreation (SMB1-base build).

Original game: Super Mario Bros. (c) 1985 Nintendo. All credit for the original
game and its characters goes to Nintendo. Not affiliated with or endorsed by Nintendo.

Run:
    python -m pip install pygame-ce
    python pysmb1_engine_0.1.py

Controls: arrows move, Z/Space jump, X run/fire.
          Player 2: WASD + F (jump) + G (fire).
          M toggles music. ESC returns to menu.
All artwork and audio are generated in memory. No external assets.
"""
import math, array, random
import pygame as pg

W, H, T, FPS = 256, 240, 16, 60

ENGINE = "PySMB1 Engine 0.1"
STUDIO = "Kondo Solutions"
TITLE = f"{ENGINE} by {STUDIO}"
CREDIT = "ORIGINAL GAME (C) 1985 NINTENDO"

# ---- SMB1 base physics -------------------------------------------------
WALK_ACCEL, RUN_ACCEL, SKID_DECEL = 0.09, 0.14, 0.34
WALK_MAX, RUN_MAX = 1.55, 2.65
GRAVITY, GRAVITY_WATER = 0.28, 0.08
JUMP_V, JUMP_CUT, MAX_FALL, SWIM_V = -5.6, -1.8, 7.0, -2.3
ENEMY_SPEED, SHELL_SPEED, STOMP_BOUNCE = 0.55, 4.0, -3.6
INV_FRAMES, TIME_TICK, START_TIME, LEVEL_W = 120, 24, 400, 212

pg.mixer.pre_init(22050, -16, 1, 512, allowedchanges=0)
pg.init()
screen = pg.display.set_mode((768, 720), pg.RESIZABLE)
pg.display.set_caption(TITLE)
s = pg.Surface((W, H))
clock = pg.time.Clock()
font = pg.font.Font(None, 13)

PAL = {'R': (190, 45, 0), 'B': (116, 75, 0), 'S': (255, 182, 85),
       'W': (255, 245, 210), 'G': (0, 168, 0), 'K': (35, 20, 10)}
MARIO = ['   RRRRR    ', '  RRRRRRRRR ', '  BBBSSBS   ', ' BSBSSSBSSS ',
         ' BSBSSSSBSSS', ' BBSSSSBBBB ', '   SSSSSSS  ', '  RRBRRR    ',
         ' RRRBRRBRRR ', 'RRRRBBBBRRRR', 'SSRBWBBWBRSS', 'SSSBBBBBBSSS',
         'SSBBBBBBBBSS', '  BBB  BBB  ', ' BBBB  BBBB ', 'BBBBB  BBBBB']
GOOMBA = ['     BBBBBB     ', '   BBBBBBBBBB   ', '  BBBBBBBBBBBB  ',
          ' BBBBBBBBBBBBBB ', 'BBBBKBBBBBBKBBBB', 'BBBBWKKBBKKWBBBB',
          'BBBBWWKBBKWWBBBB', 'BBBBBBBBBBBBBBBB', ' BBBBBBBBBBBBBB ',
          '    SSSSSSSS    ', '   SSSSSSSSSS   ', '  KKKSSSSKKK    ',
          ' KKKKK  KKKKK   ']

# Fire palettes swap the cap/shirt only; eyes and outline stay as drawn.
FIRE_PAL = {**PAL, 'R': (255, 245, 210)}
FIRE_LUIGI_PAL = {**PAL, 'R': (200, 255, 190)}

def sprite(rows, pal=PAL):
    a = pg.Surface((max(map(len, rows)), len(rows)), pg.SRCALPHA)
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c in pal:
                a.set_at((x, y), pal[c])
    return a

mario = sprite(MARIO)
goomba = sprite(GOOMBA)
luigi = mario.copy()
for yy in range(luigi.get_height()):
    for xx in range(luigi.get_width()):
        if luigi.get_at((xx, yy))[:3] == PAL["R"]:
            luigi.set_at((xx, yy), (0, 168, 0))
fire_mario = sprite(MARIO, FIRE_PAL)
fire_luigi = sprite(MARIO, FIRE_LUIGI_PAL)

def tone(notes):
    if not pg.mixer.get_init():
        return None
    a = array.array('h')
    for hz, d in notes:
        n = int(22050 * d)
        for i in range(n):
            env = 1 - i / n
            a.append(int(2800 * env * (1 if math.sin(2 * math.pi * hz * i / 22050) > 0 else -1)))
    return pg.mixer.Sound(buffer=a)

sounds = {k: tone(v) for k, v in {
    'jump': [(330, .05), (660, .09)], 'coin': [(988, .06), (1319, .12)],
    'stomp': [(150, .09)], 'grow': [(330, .05), (440, .05), (660, .1)],
    'die': [(440, .12), (330, .12), (165, .25)], 'fire': [(700, .05), (250, .06)],
    'win': [(523, .12), (659, .12), (784, .12), (1047, .3)]}.items()}

def sound(k):
    snd = sounds.get(k)
    if snd:
        snd.play()

# Original GBC-flavoured score, synthesized in RAM.
SCORE = {
 'menu': ([60,64,67,72,69,67,64,62,65,69,74,72,67,64,62,55], [48,48,45,45,50,50,43,43], .19),
 'overworld': ([72,76,79,76,74,77,81,77,76,74,72,67,69,71,74,67], [48,48,53,53,45,45,55,55], .145),
 'underground': ([48,55,51,58,50,57,53,60,48,55,51,58,46,53,50,55], [36,36,38,38,36,36,34,34], .17),
 'water': ([72,76,79,76,74,71,69,72,77,81,84,81,79,74,71,67], [48,48,45,45,53,53,55,55], .24),
 'sky': ([79,81,84,88,86,84,81,79,77,79,81,84,83,81,79,74], [48,48,45,45,53,53,55,55], .14),
 'castle': ([48,49,55,54,48,51,57,56,46,47,53,52,43,46,49,47], [36,36,36,36,34,34,31,31], .13),
 'star': ([72,79,76,81,74,81,77,83,76,83,79,84,77,84,81,86], [48,48,50,50,52,52,53,53], .10),
}

def build_music(name, fast=False):
    if not pg.mixer.get_init():
        return None
    rate = pg.mixer.get_init()[0]
    lead, bass, beat = SCORE[name]
    beat *= .76 if fast else 1
    n = int(rate * beat)
    samples = array.array('h')
    for j, note in enumerate(lead):
        f = 440 * 2 ** ((note - 69) / 12)
        b = 440 * 2 ** ((bass[j // 2] - 69) / 12)
        for i in range(n):
            t = i / rate
            env = min(1, i / 90, (n - i) / 180)
            pulse = 1 if (t * f) % 1 < .25 else -1
            tri = 4 * abs((t * b) % 1 - .5) - 1
            drum = (1 if (i * 73 % 127) < 63 else -1) * max(0, 1 - t / .035) if j % 2 == 0 else 0
            samples.append(int(env * (1100 * pulse + 900 * tri + 350 * drum)))
    return pg.mixer.Sound(buffer=samples)

music_cache = {}
music_key = None
music_enabled = True
music_channel = pg.mixer.Channel(0) if pg.mixer.get_init() else None
if music_channel:
    pg.mixer.set_reserved(1)

def music(name, fast=False):
    global music_key
    key = (name, fast) if music_enabled and name else None
    if key == music_key:
        return
    music_key = key
    if not music_channel:
        return
    music_channel.stop()
    if key:
        if key not in music_cache:
            music_cache[key] = build_music(*key)
        music_channel.play(music_cache[key], loops=-1)

def rect(c, r):
    pg.draw.rect(s, c, r)

def txt(t, x, y):
    s.blit(font.render(str(t), False, (255, 255, 255)), (x, y))

class Game:
    def __init__(self):
        self.score = 0
        self.coins = 0
        self.lives = 3
        self.world = 1
        self.stage = 1
        self.coop = False
        self.luigi = False
        self.partner = None
        self.reset()

    def reset(self):
        self.tiles = {}
        self.enemies = []
        self.items = []
        self.shots = []
        self.hazards = []
        self.x, self.y = 40.0, 192.0
        self.vx = self.vy = 0.0
        self.power = 0
        self.face = 1
        self.ground = False
        self.cam = 0.0
        self.time = START_TIME
        self.frame = 0
        self.inv = 0
        self.star = 0
        self.delay = 0
        self.state = 'play'
        self.goal = 198 * T
        self.level_w = LEVEL_W
        self.boss_hp = 5
        self.active_cams = [0.0]
        self.world_tick = True

        if self.stage == 4:
            self.theme = 'castle'
        elif (self.world, self.stage) in ((2, 2), (7, 2)):
            self.theme = 'water'
        elif (self.world, self.stage) in ((1, 2), (4, 2)):
            self.theme = 'underground'
        elif self.stage == 3:
            self.theme = 'sky'
        else:
            self.theme = 'overworld'

        if (self.world, self.stage) == (1, 1):
            for x in range(LEVEL_W):
                if x not in list(range(69, 71)) + list(range(86, 89)) + list(range(153, 155)):
                    for y in (13, 14):
                        self.tiles[x, y] = 'ground'
            for x, y, k in [(16, 9, '?'), (20, 9, 'brick'), (21, 9, 'M'), (22, 9, 'brick'),
                            (23, 9, '?'), (24, 9, 'brick'), (22, 5, '?'), (78, 9, 'M'),
                            (79, 9, 'brick'), (80, 9, '?'), (94, 5, 'brick'), (95, 5, 'brick'),
                            (96, 5, 'brick'), (106, 9, '?'), (109, 9, 'M'), (112, 9, '?'),
                            (129, 9, 'brick'), (130, 9, '?'), (131, 9, 'brick'),
                            (168, 9, 'brick'), (169, 9, '?')]:
                self.tiles[x, y] = k
            for x, h in [(28, 1), (38, 1), (46, 1), (57, 1), (163, 1), (179, 1)]:
                for a in range(2):
                    for y in range(13 - h, 13):
                        self.tiles[x + a, y] = 'pipeL' if a == 0 else 'pipeR'
            for start, n in [(134, 4), (140, 4), (148, 4), (181, 8)]:
                for i in range(n):
                    for j in range(i + 1):
                        self.tiles[start + i, 12 - j] = 'step'
            for x in (22, 40, 51, 52, 80, 97, 98, 114, 115, 124, 125, 128, 171, 172, 174):
                self.enemies.append([x * 16.0, 208.0, -ENEMY_SPEED, 0.0, True, 'goomba'])
        else:
            rng = random.Random(self.world * 100 + self.stage)
            for x in range(LEVEL_W):
                if self.theme in ('castle', 'water') or x < 12 or x > 185 or x % 31 not in (0, 1, 2):
                    for y in (13, 14):
                        self.tiles[x, y] = 'ground'
            for x in range(16, 185, 9):
                y = rng.choice((7, 8, 9, 10))
                self.tiles[x, y] = rng.choice(('?', 'M', 'brick', 'star', 'life'))
                for j in range(1, rng.randint(2, 5)):
                    self.tiles[x + j, y] = 'brick'
                if self.theme != 'water':
                    kind = 'koopa' if x % 2 else 'goomba'
                    self.enemies.append([x * 16 + 64.0, 208.0, -ENEMY_SPEED, 0.0, True, kind])
                else:
                    self.enemies.append([x * 16.0, float(y * 16), -0.8, 0.0, True, 'fish'])
            if self.theme == 'castle':
                for x in range(25, 180, 24):
                    self.hazards.append((x * 16, 195))
                self.enemies.append([190 * 16.0, 208.0, -0.4, 0.0, True, 'bowser'])
            elif self.theme != 'water':
                for x in range(35, 180, 35):
                    for a in range(2):
                        self.tiles[x + a, 12] = 'pipeL' if a == 0 else 'pipeR'

    def restart(self):
        self.score = 0
        self.coins = 0
        self.lives = 3
        self.world = 1
        self.stage = 1
        self.reset()

    def advance(self):
        if self.stage == 4:
            if self.world == 8:
                self.restart()
                return
            self.world += 1
            self.stage = 1
        else:
            self.stage += 1
        power = self.power
        self.lives = max(1, self.lives)
        self.reset()
        self.power = power
        if power:
            self.y -= 15

    def respawn(self):
        p = self.partner if self.coop else None
        if p and p.state not in ('play', 'win'):
            p = None
        self.state = 'play'
        if self.time <= 1:
            self.time = START_TIME
        self.x = (p.x - 24) if p else 40.0
        self.y = (p.y - 40) if p else 192.0
        self.vx = self.vy = 0.0
        self.power = 0
        self.inv = INV_FRAMES
        self.ground = False
        if p:
            self.cam = p.cam
            # Never drop in over a pit or inside a block.
            while self.x > 40.0:
                b = self.box()
                cols = (b.left // T, (b.right - 1) // T)
                if (all((c, 13) in self.tiles for c in cols)
                        and not any(b.colliderect(q) for _, _, q in self.solids(b))):
                    break
                self.x -= 4
            else:
                self.x, self.y = 40.0, 192.0

    def box(self):
        return pg.Rect(round(self.x), round(self.y), 12, 30 if self.power else 15)

    def solids(self, r):
        return [(x, y, pg.Rect(x * T, y * T, T, T))
                for x in range(r.left // T, r.right // T + 1)
                for y in range(r.top // T, r.bottom // T + 1) if (x, y) in self.tiles]

    def coin(self):
        self.coins += 1
        self.score += 200
        sound('coin')
        if self.coins >= 100:
            self.coins -= 100
            self.lives += 1

    def bump(self, x, y):
        k = self.tiles.get((x, y))
        if k == '?':
            self.coin()
            self.tiles[x, y] = 'used'
        elif k == 'M':
            self.items.append([x * 16.0, y * 16.0 - 16, 1.0, 0.0,
                               'flower' if self.power else 'mushroom'])
            self.tiles[x, y] = 'used'
        elif k in ('star', 'life'):
            self.items.append([x * 16.0, y * 16.0 - 16, 1.0, 0.0, k])
            self.tiles[x, y] = 'used'
        elif k == 'brick' and self.power:
            del self.tiles[x, y]
            self.score += 50

    def die(self):
        self.lives -= 1
        sound('die')
        self.state = 'dead'
        self.delay = 90
        self.vx = self.vy = 0.0

    def update(self, keys, jump, fire):
        if self.state != 'play':
            if self.state == 'dead':
                self.delay -= 1
                if self.delay <= 0:
                    if self.coop:
                        if self.lives <= 0:
                            self.state = 'out'
                        else:
                            self.respawn()
                    elif self.lives <= 0:
                        self.restart()
                    else:
                        self.reset()
            return

        self.frame += 1
        self.star = max(0, self.star - 1)
        self.inv = max(0, self.inv - 1)
        if self.frame % TIME_TICK == 0:
            self.time -= 1
        if self.time <= 0:
            self.die()
            return

        d = int(keys[pg.K_RIGHT]) - int(keys[pg.K_LEFT])
        run = keys[pg.K_x] or keys[pg.K_LSHIFT]
        limit = RUN_MAX if run else WALK_MAX
        if d:
            self.face = d
            if self.vx * d < 0:
                self.vx += d * SKID_DECEL
            else:
                self.vx += d * (RUN_ACCEL if run else WALK_ACCEL)
            self.vx = max(-limit, min(limit, self.vx))
        else:
            self.vx *= 0.86 if self.ground else 0.98
            if abs(self.vx) < 0.05:
                self.vx = 0.0

        if jump:
            if self.ground:
                self.vy = JUMP_V
                self.ground = False
                sound('jump')
            elif self.theme == 'water':
                self.vy = SWIM_V
                sound('jump')
        if not (keys[pg.K_z] or keys[pg.K_SPACE] or keys[pg.K_UP]) and self.vy < JUMP_CUT:
            self.vy = JUMP_CUT
        if self.theme == 'water' and self.vy < SWIM_V - 0.4:
            self.vy = SWIM_V - 0.4

        if fire and self.power == 2 and len(self.shots) < 2:
            self.shots.append([self.x + (12 if self.face > 0 else -5), self.y + 12, self.face * 4.0, 0.0])
            sound('fire')

        self.x += self.vx
        r = self.box()
        for x, y, b in self.solids(r):
            if r.colliderect(b):
                if self.vx > 0:
                    self.x = b.left - r.width
                elif self.vx < 0:
                    self.x = b.right
                self.vx = 0.0
                r = self.box()

        self.x = max(0 if self.coop else self.cam, self.x)
        self.x = min(self.level_w * T - 12, self.x)
        self.vy = min(MAX_FALL, self.vy + (GRAVITY_WATER if self.theme == 'water' else GRAVITY))
        self.y += self.vy
        r = self.box()
        self.ground = False
        for x, y, b in self.solids(r):
            if r.colliderect(b):
                if self.vy > 0:
                    self.y = b.top - r.height
                    self.ground = True
                elif self.vy < 0:
                    self.y = b.bottom
                    self.bump(x, y)
                self.vy = 0.0
                r = self.box()
        if not self.ground and self.vy >= 0:
            # Sub-pixel gravity rounds away for a frame; feet are still touching.
            feet = r.move(0, 1)
            if any(feet.colliderect(b) for _, _, b in self.solids(feet)):
                self.y = float(r.y)
                self.vy = 0.0
                self.ground = True
        if self.theme == 'water' and self.y < 0:
            self.y = 0.0
            self.vy = max(0.0, self.vy)
        if self.y > H + 20:
            self.die()
            return

        self.cam = max(0 if self.coop else self.cam,
                       min(self.level_w * T - W, self.x - 110))
        if not self.coop:
            self.active_cams = [self.cam]
        cams = self.active_cams

        for e in self.enemies:
            if not e[4] or not any(c - 32 < e[0] < c + W + 32 for c in cams):
                continue
            if self.world_tick:
                e[0] += e[2]
                er = pg.Rect(e[0], e[1] - 13, 16, 13)
                if any(er.colliderect(b) for _, _, b in self.solids(er)):
                    e[0] -= e[2]
                    e[2] *= -1
                e[3] = 0 if e[5] == 'fish' else min(6, e[3] + 0.25)
                e[1] += e[3]
                er = pg.Rect(e[0], e[1] - 13, 16, 13)
                for _, _, b in self.solids(er):
                    if er.colliderect(b) and e[3] > 0:
                        e[1] = b.top
                        e[3] = 0
                if e[1] > H + 24:
                    e[4] = False
            else:
                er = pg.Rect(e[0], e[1] - 13, 16, 13)

            if e[5] == 'shell' and e[2] != 0:
                for o in self.enemies:
                    if o is e or not o[4] or o[5] == 'bowser':
                        continue
                    if er.colliderect(pg.Rect(o[0], o[1] - 13, 16, 13)):
                        o[4] = False
                        self.score += 100
                        sound('stomp')

            if not e[4]:
                continue
            if self.box().colliderect(er):
                if self.star:
                    e[4] = False
                    self.score += 100
                    sound('stomp')
                elif e[5] == 'koopa' and self.vy > 0 and self.box().bottom < er.top + 10:
                    e[5] = 'shell'
                    e[2] = 0.0
                    self.y = float(er.top - self.box().height)
                    self.vy = STOMP_BOUNCE
                    self.score += 100
                    sound('stomp')
                elif e[5] == 'shell' and e[2] == 0:
                    if self.vy > 0 and self.box().bottom < er.top + 10:
                        self.y = float(er.top - self.box().height)
                        self.vy = STOMP_BOUNCE
                    else:
                        e[2] = SHELL_SPEED if er.centerx >= self.box().centerx else -SHELL_SPEED
                    sound('stomp')
                elif e[5] != 'bowser' and self.vy > 0 and self.box().bottom < er.top + 10:
                    e[4] = False
                    self.vy = STOMP_BOUNCE
                    self.score += 100
                    sound('stomp')
                elif e[5] == 'shell' and (er.centerx - self.box().centerx) * e[2] >= 0:
                    pass  # sliding away from the player who kicked it
                elif not self.inv:
                    if self.power:
                        self.power = 0
                        self.y += 15
                        self.inv = INV_FRAMES
                    else:
                        self.die()
                        return

        for i in self.items[:]:
            if i[4] in ('mushroom', 'star') and self.world_tick:
                i[0] += i[2]
                ir = pg.Rect(i[0], i[1], 16, 16)
                if any(ir.colliderect(b) for _, _, b in self.solids(ir)):
                    i[0] -= i[2]
                    i[2] *= -1
                i[3] = min(6, i[3] + 0.25)
                i[1] += i[3]
                ir = pg.Rect(i[0], i[1], 16, 16)
                for _, _, b in self.solids(ir):
                    if ir.colliderect(b) and i[3] > 0:
                        i[1] = b.top - 16
                        i[3] = -3.0 if i[4] == 'star' else 0.0
            if self.box().colliderect(pg.Rect(i[0], i[1], 16, 16)):
                if i[4] == 'star':
                    self.star = 600
                elif i[4] == 'life':
                    self.lives += 1
                else:
                    if not self.power:
                        self.y -= 15
                    self.power = 2 if i[4] == 'flower' else max(1, self.power)
                    self.score += 1000
                self.items.remove(i)
                sound('grow')
                continue
            if i[1] > H + 24:
                self.items.remove(i)

        for b in self.shots[:]:
            b[0] += b[2]
            br = pg.Rect(b[0], b[1], 5, 5)
            if any(br.colliderect(q) for _, _, q in self.solids(br)):
                self.shots.remove(b)
                continue
            b[3] += 0.25
            b[1] += b[3]
            br = pg.Rect(b[0], b[1], 5, 5)
            if any(br.colliderect(q) for _, _, q in self.solids(br)):
                b[1] -= b[3]
                b[3] = -3.0
            hit = False
            for e in self.enemies:
                if e[4] and br.colliderect(pg.Rect(e[0], e[1] - 13, 16, 13)):
                    if e[5] == 'bowser':
                        self.boss_hp -= 1
                        e[4] = self.boss_hp > 0
                    else:
                        e[4] = False
                    self.score += 100
                    hit = True
                    break
            if hit or not any(c - 16 < b[0] < c + W + 16 for c in cams) or b[1] > H:
                self.shots.remove(b)

        for hx, hy in self.hazards:
            for j in range(1, 5):
                ang = self.frame * 0.035
                px = hx + math.cos(ang) * j * 8
                py = hy + math.sin(ang) * j * 8
                if not self.star and not self.inv and self.box().colliderect(pg.Rect(px - 4, py - 4, 8, 8)):
                    if self.power:
                        self.power = 0
                        self.y += 15
                        self.inv = INV_FRAMES
                    else:
                        self.die()
                        return

        if self.x >= self.goal:
            self.state = 'win'
            self.score += self.time * 50
            sound('win')

    def draw(self):
        sky = ((0, 0, 0) if self.theme in ('castle', 'underground')
               else (40, 100, 200) if self.theme == 'water' else (92, 148, 252))
        s.fill(sky)
        c = int(self.cam)

        for x in range(0, self.level_w * T, 144):
            a = x - c
            if -80 < a < W and self.theme in ('overworld', 'sky'):
                for dx, dy, r in [(0, 0, 12), (13, -7, 15), (28, 0, 12)]:
                    pg.draw.circle(s, (255, 255, 255), (a + dx, 65 + dy), r)
                pg.draw.polygon(s, (0, 168, 0), [(a - 30, 208), (a + 20, 159), (a + 70, 208)])

        for (x, y), k in self.tiles.items():
            a = x * T - c
            b = y * T
            if not -16 < a < W:
                continue
            if k.startswith('pipe'):
                rect((0, 65, 0), (a, b, 16, 16))
                rect((0, 168, 0), (a + 2, b + 1, 13, 15))
                rect((150, 232, 48), (a + 3, b + 2, 3, 14))
                rect((0, 95, 0), (a, b + 6, 16, 2))
                rect((0, 200, 0), (a + 1, b + 1, 15, 5))
                continue
            if k == 'used':
                col = (120, 90, 40)
            elif k in ('?', 'M', 'star', 'life'):
                col = (228, 154, 32)
            elif k in ('ground', 'brick', 'step'):
                col = (200, 76, 12)
            else:
                col = (150, 80, 30)
            rect((60, 35, 10), (a, b, 16, 16))
            rect(col, (a + 1, b + 1, 14, 14))
            rect((255, 184, 100), (a + 1, b + 1, 14, 1))
            if k in ('ground', 'brick'):
                rect((60, 35, 10), (a, b + 7, 16, 1))
                rect((60, 35, 10), (a + 7, b, 1, 8))
                rect((60, 35, 10), (a + 3, b + 8, 1, 8))
            if k in ('?', 'M', 'star', 'life'):
                txt('?', a + 5, b + 3)

        for e in self.enemies:
            if not e[4]:
                continue
            a = int(e[0]) - c
            b = int(e[1]) - 13
            if e[5] == 'goomba':
                s.blit(goomba, (a, b))
            elif e[5] in ('koopa', 'shell'):
                pg.draw.ellipse(s, (0, 160, 0), (a, b + 2, 15, 11))
                rect((240, 210, 100), (a + 3, b + 10, 10, 3))
                if e[5] == 'koopa':
                    rect((240, 210, 100), (a, b - 5, 6, 9))
            elif e[5] == 'fish':
                pg.draw.ellipse(s, (220, 45, 20), (a, b, 15, 12))
                rect((255, 255, 255), (a + 2, b + 2, 4, 4))
            else:
                pg.draw.ellipse(s, (0, 150, 0), (a - 8, b - 12, 30, 25))
                rect((240, 170, 50), (a - 10, b - 7, 13, 12))

        for hx, hy in self.hazards:
            for j in range(1, 5):
                ang = self.frame * 0.035
                px = hx + math.cos(ang) * j * 8
                py = hy + math.sin(ang) * j * 8
                pg.draw.circle(s, (255, 100, 0), (int(px) - c, int(py)), 4)

        for x, y, _, __, k in self.items:
            a = int(x) - c
            b = int(y)
            if k == 'mushroom':
                pg.draw.ellipse(s, (220, 40, 0), (a, b, 16, 11))
                rect((255, 220, 160), (a + 4, b + 8, 8, 8))
                pg.draw.circle(s, (255, 255, 220), (a + 5, b + 4), 2)
            elif k == 'flower':
                pg.draw.circle(s, (255, 120, 0), (a + 8, b + 6), 6)
                pg.draw.circle(s, (255, 240, 120), (a + 8, b + 6), 2)
                rect((0, 160, 0), (a + 7, b + 10, 2, 6))
            elif k == 'star':
                pg.draw.circle(s, (255, 230, 60), (a + 8, b + 8), 7)
                pg.draw.circle(s, (255, 255, 200), (a + 8, b + 8), 3)
            else:
                rect((255, 245, 210), (a + 2, b + 2, 12, 12))
                txt('U', a + 6, b + 4)

        for x, y, _, __ in self.shots:
            pg.draw.circle(s, (255, 100, 0), (int(x) - c, int(y)), 3)

        a = self.goal - c
        rect((230, 255, 220), (a + 6, 48, 2, 160))
        pg.draw.circle(s, (0, 168, 0), (a + 7, 47), 4)
        pg.draw.polygon(s, (255, 255, 255), [(a + 6, 54), (a - 15, 54), (a + 6, 68)])
        a += 50
        rect((175, 68, 12), (a, 160, 48, 48))
        rect((175, 68, 12), (a + 12, 144, 24, 16))
        rect((0, 0, 0), (a + 18, 184, 12, 24))

        if not self.inv or self.inv // 4 % 2 == 0:
            if self.power == 2:
                im = fire_luigi if self.luigi else fire_mario
            else:
                im = luigi if self.luigi else mario
            im = pg.transform.scale(im, (12, 30 if self.power else 16))
            im = pg.transform.flip(im, self.face < 0, False)
            s.blit(im, (int(self.x) - c, int(self.y)))

        if self.partner and self.partner.state not in ('dead', 'out'):
            pim = pg.transform.scale(luigi if self.partner.luigi else mario,
                                     (12, 30 if self.partner.power else 16))
            s.blit(pg.transform.flip(pim, self.partner.face < 0, False),
                   (int(self.partner.x) - c, int(self.partner.y)))

        txt('LUIGI' if self.luigi else 'MARIO', 16, 10)
        txt(f'{self.score:06}', 16, 21)
        txt(f'COIN x{self.coins:02}', 82, 21)
        txt('WORLD', 154, 10)
        txt(f'{self.world}-{self.stage}', 163, 21)
        txt('TIME', 216, 10)
        txt(self.time, 218, 21)
        if self.state == 'win':
            txt('GAME CLEAR!  ENTER TO RESTART' if (self.world, self.stage) == (8, 4)
                else 'COURSE CLEAR!  ENTER TO CONTINUE', 30, 105)
        elif self.state == 'dead':
            txt(f'LIVES x {self.lives}', 100, 105)
        elif self.state == 'out':
            txt('OUT - PARTNER CAN CONTINUE', 35, 105)

menu_index = 0
menu_options = ("ORIGINAL 1985", "MARIO & LUIGI", "YOU VS. BOO", "WORLD SELECT", "HOW TO PLAY", "EXIT")
menu_page = "home"
selected_world = 1
selected_stage = 1

def draw_menu():
    s.fill((20, 48, 104))
    def center(label, y, size=16, color=(255, 245, 210)):
        im = pg.font.Font(None, size).render(label, False, color)
        s.blit(im, ((W - im.get_width()) // 2, y))
    rect((250, 208, 80), (9, 9, 238, 222))
    rect((22, 61, 125), (12, 12, 232, 216))
    rect((125, 32, 26), (19, 19, 218, 65))
    rect((245, 185, 66), (19, 19, 218, 3))
    center("PYSMB1", 25, 33)
    center("ENGINE 0.1", 51, 27)
    center(f"by {STUDIO}", 88, 14, (255, 218, 100))
    if menu_page == "home":
        for i, label in enumerate(menu_options):
            y = 101 + i * 18
            rect((255, 205, 65) if i == menu_index else (10, 30, 72), (25, y, 206, 17))
            rect((160, 45, 25) if i == menu_index else (42, 92, 155), (27, y + 1, 202, 15))
            center(label, y + 2, 15)
            if i == menu_index:
                s.blit(mario, (31, y + 2))
    elif menu_page == "world":
        center("WORLD SELECT", 112, 22)
        center(f"< WORLD {selected_world}-{selected_stage} >", 145, 22)
        center("LEFT / RIGHT: WORLD", 175, 13)
        center("UP / DOWN: STAGE", 190, 13)
    else:
        center("HOW TO PLAY", 111, 22)
        center("ARROWS: MOVE", 140)
        center("Z / SPACE: JUMP", 157)
        center("X: RUN / FIRE", 174)
        center("ESC: HOME / M: MUSIC", 191, 13)
    center(CREDIT, 216, 12)

class MappedKeys:
    MAP = {pg.K_RIGHT: pg.K_d, pg.K_LEFT: pg.K_a, pg.K_x: pg.K_g,
           pg.K_z: pg.K_f, pg.K_SPACE: pg.K_w, pg.K_UP: pg.K_w,
           pg.K_LSHIFT: pg.K_LSHIFT}
    def __init__(self, keys):
        self.keys = keys
    def __getitem__(self, k):
        if k in self.MAP:
            return self.keys[self.MAP[k]]
        return False

def link_players(a, b):
    a.coop = b.coop = True
    a.luigi = False
    b.luigi = True
    a.partner = b
    b.partner = a
    b.x = a.x + 18
    b.cam = a.cam

def coop_step(a, b, keys, jump, fire, j2, f2):
    # Re-link every frame: reset() rebinds these containers.
    for name in ('tiles', 'enemies', 'items', 'hazards'):
        setattr(b, name, getattr(a, name))
    a.active_cams = b.active_cams = [a.cam, b.cam]
    a.world_tick = a.state == 'play'
    b.world_tick = not a.world_tick
    a.update(MappedKeys(keys), j2, f2)
    b.boss_hp = a.boss_hp
    b.update(keys, jump, fire)
    a.boss_hp = b.boss_hp
    if a.state == 'play' and b.state == 'play':
        b.time = a.time
    elif b.state == 'play':
        a.time = b.time

def race_setup(level):
    a = Game()
    a.tiles.clear()
    a.enemies.clear()
    a.goal = 110 * 16
    a.level_w = 124
    for x in range(124):
        if x not in (32, 33, 65, 66, 92, 93):
            for y in (13, 14):
                a.tiles[x, y] = 'ground'
    for x in range(16, 108, 11):
        for j in range(1 + level % 2):
            a.tiles[x, 12 - j] = 'step'
    return a

g = Game()
g2 = None
running = True
menu = True
mode = 'solo'
race_level = 0
boo = 40.0
race_frames = 0
result = ''
left = pg.Surface((W, H))
right = pg.Surface((W, H))
canvas = pg.Surface((W * 2, H))

while running:
    jump = fire = j2 = f2 = False
    for e in pg.event.get():
        if e.type == pg.QUIT:
            running = False
        elif e.type == pg.KEYDOWN:
            if e.key == pg.K_m:
                music_enabled = not music_enabled
                continue
            if menu:
                if e.key == pg.K_ESCAPE:
                    if menu_page != 'home':
                        menu_page = 'home'
                    else:
                        running = False
                elif menu_page == 'home':
                    if e.key == pg.K_UP:
                        menu_index = (menu_index - 1) % len(menu_options)
                    elif e.key == pg.K_DOWN:
                        menu_index = (menu_index + 1) % len(menu_options)
                    elif e.key == pg.K_RETURN:
                        if menu_index == 0:
                            menu = False
                            mode = 'solo'
                            g = Game()
                        elif menu_index == 1:
                            menu = False
                            mode = 'multi'
                            g = Game()
                            g2 = Game()
                            link_players(g, g2)
                        elif menu_index == 2:
                            menu = False
                            mode = 'boo'
                            race_level = 0
                            g = race_setup(race_level)
                            boo = 40.0
                            race_frames = 0
                            result = ''
                        elif menu_index == 3:
                            menu_page = 'world'
                        elif menu_index == 4:
                            menu_page = 'help'
                        else:
                            running = False
                elif menu_page == 'world':
                    if e.key == pg.K_LEFT:
                        selected_world = (selected_world - 2) % 8 + 1
                    elif e.key == pg.K_RIGHT:
                        selected_world = selected_world % 8 + 1
                    elif e.key == pg.K_UP:
                        selected_stage = selected_stage % 4 + 1
                    elif e.key == pg.K_DOWN:
                        selected_stage = (selected_stage - 2) % 4 + 1
                    elif e.key == pg.K_RETURN:
                        g = Game()
                        g.world = selected_world
                        g.stage = selected_stage
                        g.reset()
                        menu = False
                        menu_page = 'home'
                        mode = 'solo'
                continue
            if e.key == pg.K_ESCAPE:
                menu = True
                menu_page = 'home'
                continue
            if e.key in (pg.K_z, pg.K_SPACE, pg.K_UP):
                jump = True
            if e.key == pg.K_x:
                fire = True
            if e.key in (pg.K_w, pg.K_f):
                j2 = True
            if e.key == pg.K_g:
                f2 = True
            if e.key == pg.K_RETURN:
                if mode == 'boo' and result:
                    if result == 'MARIO WINS!':
                        race_level = min(3, race_level + 1)
                    g = race_setup(race_level)
                    boo = 40.0
                    race_frames = 0
                    result = ''
                elif mode == 'multi':
                    if g.state in ('win', 'out') and g2.state in ('win', 'out'):
                        if g.state == g2.state == 'out':
                            g = Game()
                            g2 = Game()
                        else:
                            g.advance()
                            g2.advance()
                        link_players(g, g2)
                elif g.state == 'win':
                    g.advance()

    s = left
    if menu:
        draw_menu()
        music('menu')
    else:
        keys = pg.key.get_pressed()
        if mode == 'multi':
            coop_step(g, g2, keys, jump, fire, j2, f2)
            g.draw()
            s = right
            g2.draw()
            s = left
        elif mode == 'boo':
            if not result:
                g.update(keys, jump, fire)
                race_frames += 1
                boo += 1.65 + race_level * 0.22
                if g.state == 'win':
                    result = 'MARIO WINS!'
                elif g.state in ('dead', 'out') or boo >= g.goal:
                    result = 'BOO WINS!'
            g.draw()
            bx = int(boo - g.cam)
            by = 155 + int(8 * math.sin(race_frames * 0.07))
            pg.draw.circle(s, (245, 245, 255), (bx, by), 9)
            pg.draw.polygon(s, (245, 245, 255), [(bx - 6, by + 4), (bx - 12, by + 9), (bx + 3, by + 7)])
            pg.draw.circle(s, (30, 20, 40), (bx + 3, by - 3), 2)
            pg.draw.circle(s, (30, 20, 40), (bx + 6, by - 3), 1)
            txt(f'BOO {race_level + 1}  {race_frames / FPS:.1f}s', 65, 34)
            if result:
                rect((0, 0, 0), (30, 88, 196, 44))
                txt(result, 92, 96)
                txt('ENTER: NEXT RACE / RETRY', 55, 113)
        else:
            g.update(keys, jump, fire)
            g.draw()
        mg = g2 if mode == 'multi' and g.state != 'play' else g
        if mg.state == 'play':
            music('star' if mg.star else mg.theme, mg.time < 100)
        else:
            music(None)

    if not menu and mode == 'multi':
        canvas.blit(left, (0, 0))
        canvas.blit(right, (W, 0))
        pg.draw.line(canvas, (255, 255, 255), (W, 0), (W, H))
        out = canvas
    else:
        out = left
    screen.fill((0, 0, 0))
    w, h = screen.get_size()
    ow, oh = out.get_size()
    scale = min(w / ow, h / oh)
    size = (max(1, int(ow * scale)), max(1, int(oh * scale)))
    screen.blit(pg.transform.scale(out, size), ((w - size[0]) // 2, (h - size[1]) // 2))
    pg.display.flip()
    clock.tick(FPS)

pg.quit()