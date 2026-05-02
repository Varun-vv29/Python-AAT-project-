"""
Tile Detective - A 2D Puzzle Game built with Pygame
=====================================================
Find the hidden tile using directional arrows and distance-based color clues.

Controls:
  - Left Click : Reveal a clue (or win if you found the hidden tile!)
  - R Key / ↺ New Game button : Reset the board with a new hidden tile

Clue System:
  - Color temperature: Red/orange = very close, teal/blue = far away
  - Arrow direction: Points from the clicked tile toward the hidden tile
  - Distance number: Manhattan distance (|dx| + |dy|) shown in tile corner
"""

import pygame
import sys
import math
import random

# ─────────────────────────────────────────────
#  CONSTANTS & CONFIGURATION
# ─────────────────────────────────────────────

GRID_COLS   = 10
GRID_ROWS   = 10
TILE_SIZE   = 64
TILE_MARGIN = 4

HUD_HEIGHT    = 80
FOOTER_HEIGHT = 60

WINDOW_W = GRID_COLS * (TILE_SIZE + TILE_MARGIN) + TILE_MARGIN
WINDOW_H = GRID_ROWS * (TILE_SIZE + TILE_MARGIN) + TILE_MARGIN + HUD_HEIGHT + FOOTER_HEIGHT

FPS = 60

# ── Color Palette ──────────────────────────────
BG_COLOR     = (18,  22,  36)   # deep navy
HUD_COLOR    = (24,  30,  50)   # slightly lighter HUD bar
TITLE_COLOR  = (255, 215,  80)  # warm gold
TEXT_COLOR   = (200, 210, 240)  # soft blue-white
SUBTEXT_COLOR= (120, 135, 170)  # muted lavender

TILE_DEFAULT = ( 42,  52,  80)  # unclicked tile fill
TILE_HOVER   = ( 55,  68, 100)  # unclicked tile hovered
TILE_BORDER  = ( 60,  75, 115)  # unclicked border
TILE_BORDER_H= (100, 130, 200)  # hovered border

# Heat-map colors indexed by Manhattan distance (clamped at index 10).
# Index 0 = distance 0 (the winning tile itself, shown differently),
# Index 1 = distance 1 (extremely hot), … Index 10+ = freezing cold.
HEAT_COLORS = [
    (255,  80,  80),  # 0  – win (unused here, just for reference)
    (255, 110,  50),  # 1  – scorching
    (255, 165,  30),  # 2  – very hot
    (255, 210,  20),  # 3  – hot
    (210, 220,  30),  # 4  – warm
    (120, 210,  80),  # 5  – lukewarm
    ( 50, 200, 160),  # 6  – cool
    ( 40, 165, 200),  # 7  – cold
    ( 40, 120, 200),  # 8  – very cold
    ( 50,  90, 175),  # 9  – freezing
    ( 60,  60, 145),  # 10+ – arctic
]

WIN_TILE_COLOR = ( 80, 255, 140)  # emerald green win tile
WIN_BORDER     = (200, 255, 220)
WIN_GLOW       = ( 30, 180,  90)
ARROW_COLOR    = (255, 255, 255)

BTN_COLOR  = ( 50,  65, 105)
BTN_HOVER  = ( 70,  90, 145)
BTN_BORDER = (100, 130, 200)
BTN_TEXT   = (220, 235, 255)


# ─────────────────────────────────────────────
#  PURE HELPER FUNCTIONS
# ─────────────────────────────────────────────

def get_heat_color(distance: int) -> tuple:
    """Return a BGR-like RGB color representing how close the guess was.
    distance is the Manhattan distance from clicked tile to hidden tile."""
    idx = min(distance, len(HEAT_COLORS) - 1)
    return HEAT_COLORS[idx]


def get_direction_arrow(dx: int, dy: int) -> str:
    """Return a Unicode arrow that points from the clicked tile toward the
    hidden tile.  dx = hidden_col - clicked_col, dy = hidden_row - clicked_row.

    Screen Y-axis is flipped (down = positive), but atan2 already handles that
    correctly because we simply pass the raw grid deltas."""
    if dx == 0 and dy == 0:
        return "★"   # Should not normally appear on a clue tile

    # atan2 returns angle in (-π, π].  Convert to degrees in [0, 360).
    angle = math.degrees(math.atan2(dy, dx)) % 360

    # 8-direction compass; each sector is 45° wide.
    # Sectors: E=0°, SE=45°, S=90°, SW=135°, W=180°, NW=225°, N=270°, NE=315°
    compass = ["→", "↘", "↓", "↙", "←", "↖", "↑", "↗"]
    idx = int((angle + 22.5) / 45) % 8
    return compass[idx]


def draw_rounded_rect(surface, color, rect, radius=10, border=0, border_color=None):
    """Convenience wrapper: draw a rounded rect, optionally with a border."""
    if border > 0 and border_color:
        # Draw outer (border) rect first, then inner (fill) rect
        pygame.draw.rect(surface, border_color, rect, border_radius=radius)
        inner = pygame.Rect(rect.x + border, rect.y + border,
                            rect.width  - 2 * border,
                            rect.height - 2 * border)
        inner_radius = max(radius - border, 0)
        pygame.draw.rect(surface, color, inner, border_radius=inner_radius)
    else:
        pygame.draw.rect(surface, color, rect, border_radius=radius)


def lerp_color(c1, c2, t):
    """Linear interpolation between two RGB tuples by factor t ∈ [0, 1]."""
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


# ─────────────────────────────────────────────
#  GAME CLASS
# ─────────────────────────────────────────────

class Game:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WINDOW_W, WINDOW_H))
        pygame.display.set_caption("Tile Detective")
        self.clock = pygame.time.Clock()

        # Fonts (all built-in; no external assets needed)
        self.font_title = pygame.font.SysFont("Georgia",        28, bold=True)
        self.font_hud   = pygame.font.SysFont("Courier New",    18, bold=True)
        self.font_tile  = pygame.font.SysFont("Segoe UI Symbol",26, bold=True)
        self.font_big   = pygame.font.SysFont("Georgia",        36, bold=True)
        self.font_btn   = pygame.font.SysFont("Courier New",    15, bold=True)
        self.font_hint  = pygame.font.SysFont("Georgia",        13)

        # Restart button rect (updated each frame in draw_footer)
        self.btn_rect = pygame.Rect(0, 0, 145, 36)

        # Win animation state
        self.win_flash = 0
        self.particles = []

        self.reset()

    # ─── State reset ──────────────────────────────────────────────────────────

    def reset(self):
        """Pick a new hidden tile and clear the board."""
        self.hidden_col = random.randint(0, GRID_COLS - 1)
        self.hidden_row = random.randint(0, GRID_ROWS - 1)

        # grid[row][col] = None (unclicked) | dict (clue or win data)
        self.grid   = [[None] * GRID_COLS for _ in range(GRID_ROWS)]
        self.guesses = 0
        self.won     = False
        self.win_flash = 0
        self.particles = []

    # ─── Coordinate helpers ───────────────────────────────────────────────────

    def tile_rect(self, col: int, row: int) -> pygame.Rect:
        """Pixel rectangle for grid cell (col, row)."""
        x = TILE_MARGIN + col * (TILE_SIZE + TILE_MARGIN)
        y = HUD_HEIGHT + TILE_MARGIN + row * (TILE_SIZE + TILE_MARGIN)
        return pygame.Rect(x, y, TILE_SIZE, TILE_SIZE)

    def pixel_to_tile(self, px: int, py: int):
        """Convert pixel coords to (col, row). Returns (-1, -1) if outside grid."""
        for row in range(GRID_ROWS):
            for col in range(GRID_COLS):
                if self.tile_rect(col, row).collidepoint(px, py):
                    return col, row
        return -1, -1

    # ─── Game logic ───────────────────────────────────────────────────────────

    def handle_click(self, col: int, row: int):
        """Resolve a player click on tile (col, row)."""
        if self.won or col < 0 or row < 0:
            return
        if self.grid[row][col] is not None:
            return   # already revealed – ignore

        self.guesses += 1

        if col == self.hidden_col and row == self.hidden_row:
            # ── Player found the hidden tile ───────────────────────────────
            self.grid[row][col] = {"type": "win"}
            self.won = True
            self.win_flash = 0
            self._spawn_particles(col, row)
        else:
            # ── Generate a clue ────────────────────────────────────────────
            # dx, dy point FROM the clicked tile TOWARD the hidden tile.
            dx = self.hidden_col - col
            dy = self.hidden_row - row

            # Manhattan distance: how many tile-steps away is the hidden tile?
            manhattan = abs(dx) + abs(dy)

            self.grid[row][col] = {
                "type":     "clue",
                "distance": manhattan,
                "arrow":    get_direction_arrow(dx, dy),
                "heat":     get_heat_color(manhattan),
            }

    # ─── Particle system ──────────────────────────────────────────────────────

    def _spawn_particles(self, col, row):
        cx, cy = self.tile_rect(col, row).center
        palette = [
            (255, 215,  80), ( 80, 255, 140), (120, 180, 255),
            (255, 100, 150), (255, 255, 255),
        ]
        for _ in range(70):
            angle = random.uniform(0, math.tau)
            speed = random.uniform(2.5, 8.0)
            life  = random.randint(45, 100)
            self.particles.append({
                "x": cx, "y": cy,
                "vx": math.cos(angle) * speed,
                "vy": math.sin(angle) * speed - random.uniform(0, 4),
                "life": life, "max_life": life,
                "color": random.choice(palette),
                "size": random.randint(3, 7),
            })

    def _update_particles(self):
        alive = []
        for p in self.particles:
            p["x"]  += p["vx"]
            p["y"]  += p["vy"]
            p["vy"] += 0.25   # gravity
            p["life"] -= 1
            if p["life"] > 0:
                alive.append(p)
        self.particles = alive

    # ─── Drawing ──────────────────────────────────────────────────────────────

    def draw_hud(self):
        """Top bar: title + guess counter."""
        pygame.draw.rect(self.screen, HUD_COLOR, (0, 0, WINDOW_W, HUD_HEIGHT))
        pygame.draw.line(self.screen, (60, 80, 130),
                         (0, HUD_HEIGHT - 1), (WINDOW_W, HUD_HEIGHT - 1), 2)

        title_surf = self.font_title.render("  Tile Detective", True, TITLE_COLOR)
        self.screen.blit(title_surf, (14, 12))

        guess_surf = self.font_hud.render(f"Guesses: {self.guesses}", True, TEXT_COLOR)
        self.screen.blit(guess_surf, (WINDOW_W - guess_surf.get_width() - 16, 18))

        if not self.won:
            hint_surf = self.font_hint.render(
                "Click a tile to investigate  |  arrows = direction  |  colour = distance",
                True, SUBTEXT_COLOR)
            self.screen.blit(hint_surf, (16, 52))

    def draw_footer(self):
        """Bottom bar: restart button + clue legend."""
        fy = WINDOW_H - FOOTER_HEIGHT
        pygame.draw.rect(self.screen, HUD_COLOR, (0, fy, WINDOW_W, FOOTER_HEIGHT))
        pygame.draw.line(self.screen, (60, 80, 130), (0, fy), (WINDOW_W, fy), 2)

        # Restart button
        btn_w, btn_h = 145, 34
        btn_x = WINDOW_W - btn_w - 14
        btn_y = fy + (FOOTER_HEIGHT - btn_h) // 2
        self.btn_rect = pygame.Rect(btn_x, btn_y, btn_w, btn_h)
        btn_fill = BTN_HOVER if self.btn_rect.collidepoint(pygame.mouse.get_pos()) else BTN_COLOR
        draw_rounded_rect(self.screen, btn_fill, self.btn_rect,
                          radius=8, border=2, border_color=BTN_BORDER)
        lbl = self.font_btn.render("NEW GAME  [R]", True, BTN_TEXT)
        self.screen.blit(lbl, (btn_x + (btn_w - lbl.get_width())  // 2,
                                btn_y + (btn_h - lbl.get_height()) // 2))

        # Colour-temperature legend
        swatches = [
            (HEAT_COLORS[1],  "Hot = close"),
            (HEAT_COLORS[5],  "Warm"),
            (HEAT_COLORS[-1], "Cold = far"),
        ]
        sx = 14
        for color, label in swatches:
            pygame.draw.rect(self.screen, color,
                             pygame.Rect(sx, fy + 14, 14, 14), border_radius=3)
            ls = self.font_hint.render(label, True, SUBTEXT_COLOR)
            self.screen.blit(ls, (sx + 18, fy + 14))
            sx += 18 + ls.get_width() + 16

    def draw_tiles(self):
        """Draw every tile in the grid."""
        mouse_pos = pygame.mouse.get_pos()
        hov_col, hov_row = self.pixel_to_tile(*mouse_pos)

        for row in range(GRID_ROWS):
            for col in range(GRID_COLS):
                rect  = self.tile_rect(col, row)
                state = self.grid[row][col]
                is_hov = (col == hov_col and row == hov_row
                          and state is None and not self.won)

                if state is None:
                    # ── Unclicked tile ──────────────────────────────────────
                    fill   = TILE_HOVER   if is_hov else TILE_DEFAULT
                    border = TILE_BORDER_H if is_hov else TILE_BORDER
                    draw_rounded_rect(self.screen, fill, rect,
                                      radius=8, border=2, border_color=border)
                    if is_hov:
                        qm = self.font_tile.render("?", True, (90, 110, 160))
                        self.screen.blit(qm, (rect.centerx - qm.get_width()  // 2,
                                              rect.centery - qm.get_height() // 2))

                elif state["type"] == "win":
                    # ── Winning tile (pulsing emerald) ──────────────────────
                    pulse = abs(math.sin(self.win_flash * 0.05))
                    fill  = lerp_color(WIN_TILE_COLOR, WIN_GLOW, pulse)
                    draw_rounded_rect(self.screen, fill, rect,
                                      radius=8, border=3, border_color=WIN_BORDER)
                    star = self.font_tile.render("★", True, (255, 255, 200))
                    self.screen.blit(star, (rect.centerx - star.get_width()  // 2,
                                            rect.centery - star.get_height() // 2))

                elif state["type"] == "clue":
                    # ── Clue tile (heat colour + direction arrow) ───────────
                    heat = state["heat"]
                    # Darken the heat colour to use as background fill
                    bg = tuple(max(0, c - 65) for c in heat)
                    draw_rounded_rect(self.screen, bg, rect,
                                      radius=8, border=2, border_color=heat)

                    # Direction arrow glyph
                    arrow_surf = self.font_tile.render(state["arrow"], True, ARROW_COLOR)
                    self.screen.blit(arrow_surf,
                                     (rect.centerx - arrow_surf.get_width()  // 2,
                                      rect.centery - arrow_surf.get_height() // 2))

                    # Manhattan distance number in bottom-right corner
                    dist_surf = self.font_hint.render(str(state["distance"]),
                                                      True, (200, 215, 240))
                    self.screen.blit(dist_surf,
                                     (rect.right  - dist_surf.get_width()  - 4,
                                      rect.bottom - dist_surf.get_height() - 2))

    def draw_particles(self):
        for p in self.particles:
            pygame.draw.circle(self.screen, p["color"],
                               (int(p["x"]), int(p["y"])), max(1, p["size"]))

    def draw_win_overlay(self):
        """Semi-transparent overlay with congratulation message."""
        # Dim everything
        overlay = pygame.Surface((WINDOW_W, WINDOW_H), pygame.SRCALPHA)
        overlay.fill((10, 15, 30, 170))
        self.screen.blit(overlay, (0, 0))

        # Card
        bw, bh = 360, 175
        bx = (WINDOW_W - bw) // 2
        by = (WINDOW_H - bh) // 2
        draw_rounded_rect(self.screen, (22, 36, 62),
                          pygame.Rect(bx, by, bw, bh),
                          radius=18, border=3, border_color=WIN_TILE_COLOR)

        headline = self.font_big.render("You Found It!", True, WIN_TILE_COLOR)
        self.screen.blit(headline, (bx + (bw - headline.get_width()) // 2, by + 22))

        word = "guess" if self.guesses == 1 else "guesses"
        sub = self.font_hud.render(f"Solved in  {self.guesses}  {word}",
                                   True, TEXT_COLOR)
        self.screen.blit(sub, (bx + (bw - sub.get_width()) // 2, by + 84))

        tip = self.font_hint.render(
            "Press  R  or click  NEW GAME  to play again", True, SUBTEXT_COLOR)
        self.screen.blit(tip, (bx + (bw - tip.get_width()) // 2, by + 132))

    # ─── Main loop ────────────────────────────────────────────────────────────

    def run(self):
        while True:
            self.clock.tick(FPS)

            # Events
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()

                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_r:
                        self.reset()

                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    mx, my = event.pos
                    if self.btn_rect.collidepoint(mx, my):
                        self.reset()
                    else:
                        col, row = self.pixel_to_tile(mx, my)
                        self.handle_click(col, row)

            # Update
            if self.won:
                self.win_flash += 1
                self._update_particles()

            # Draw
            self.screen.fill(BG_COLOR)
            self.draw_hud()
            self.draw_tiles()
            self.draw_footer()
            self.draw_particles()
            if self.won:
                self.draw_win_overlay()

            pygame.display.flip()


# ─────────────────────────────────────────────
#  ENTRY POINT
# ─────────────────────────────────────────────

if __name__ == "__main__":
    game = Game()
    game.run()
