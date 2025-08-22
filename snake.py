"""
Snake Game (Pygame)
- Clean, modular, and well-commented for beginners.
- Start screen, gameplay, and game-over screen.
- Smooth arrow-key movement, dynamic growth, random food.
- Increasing difficulty (speed ramps up with length).
- Score display at the top.
- Optional sound effects (safe fallbacks).
- Works with different screen sizes (e.g., 600x400, 800x600).

Run:
    python snake.py --width 800 --height 600
"""

import argparse
import random
import sys
from dataclasses import dataclass
import pygame


# ---------------------------- Config & Helpers ---------------------------- #

# Size of one grid cell in pixels (keep this constant for crisp movement).
CELL_SIZE = 20

# Colors (R, G, B)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
DARK = (25, 25, 25)
GRAY = (60, 60, 60)
GREEN = (0, 200, 0)
RED = (220, 50, 50)
YELLOW = (240, 210, 0)
BLUE = (40, 150, 255)


def clamp(value, lo, hi):
    return max(lo, min(value, hi))


@dataclass(frozen=True)
class Vec2:
    """Simple integer vector for grid coordinates."""
    x: int
    y: int

    def __add__(self, other):
        return Vec2(self.x + other.x, self.y + other.y)

    def __neg__(self):
        return Vec2(-self.x, -self.y)


# Cardinal directions in grid coordinates.
UP = Vec2(0, -1)
DOWN = Vec2(0, 1)
LEFT = Vec2(-1, 0)
RIGHT = Vec2(1, 0)


# ---------------------------- Entities ---------------------------- #

class Snake:
    """Represents the snake: body, movement, growth, collisions."""

    def __init__(self, grid_w, grid_h):
        self.grid_w = grid_w
        self.grid_h = grid_h
        self.reset()

    def reset(self):
        # Start roughly at the center going to the right
        start = Vec2(self.grid_w // 2, self.grid_h // 2)
        self.body = [start, Vec2(start.x - 1, start.y), Vec2(start.x - 2, start.y)]
        self.direction = RIGHT
        self.pending_growth = 0
        self.alive = True
        # To prevent instant 180° turns within one tick
        self._last_move_dir = self.direction

    def head(self):
        return self.body[0]

    def set_direction(self, new_dir: Vec2):
        """Update movement direction if it's not a direct opposite of last move."""
        # Disallow reversal (e.g., RIGHT -> LEFT immediately)
        if (new_dir.x == -self._last_move_dir.x and new_dir.y == -self._last_move_dir.y):
            return
        self.direction = new_dir

    def move(self):
        """Advance the snake by one cell in current direction."""
        new_head = self.head() + self.direction
        # Insert new head
        self.body.insert(0, new_head)
        # Handle growth
        if self.pending_growth > 0:
            self.pending_growth -= 1
        else:
            # Remove tail if not growing
            self.body.pop()
        self._last_move_dir = self.direction

        # Check wall collision
        if (new_head.x < 0 or new_head.x >= self.grid_w or
                new_head.y < 0 or new_head.y >= self.grid_h):
            self.alive = False

        # Check self collision (head overlaps body)
        if new_head in self.body[1:]:
            self.alive = False

    def grow(self, amount=1):
        self.pending_growth += amount

    def occupies(self, pos: Vec2) -> bool:
        return pos in self.body

    def draw(self, surf):
        # Head with a brighter color; body slightly darker
        for i, seg in enumerate(self.body):
            x = seg.x * CELL_SIZE
            y = seg.y * CELL_SIZE
            rect = pygame.Rect(x, y, CELL_SIZE, CELL_SIZE)
            if i == 0:
                pygame.draw.rect(surf, BLUE, rect)
            else:
                pygame.draw.rect(surf, GREEN, rect)
                # Body border for definition
                pygame.draw.rect(surf, DARK, rect, 1)


class Food:
    """Represents the food: random placement avoiding the snake."""

    def __init__(self, grid_w, grid_h):
        self.grid_w = grid_w
        self.grid_h = grid_h
        self.pos = Vec2(0, 0)

    def randomize(self, snake: Snake):
        """Place food at a random empty cell."""
        all_cells = {(x, y) for x in range(self.grid_w) for y in range(self.grid_h)}
        snake_cells = {(seg.x, seg.y) for seg in snake.body}
        free_cells = list(all_cells - snake_cells)
        if not free_cells:
            # No space left (theoretically you win)
            self.pos = Vec2(0, 0)
            return
        x, y = random.choice(free_cells)
        self.pos = Vec2(x, y)

    def draw(self, surf):
        x = self.pos.x * CELL_SIZE
        y = self.pos.y * CELL_SIZE
        rect = pygame.Rect(x, y, CELL_SIZE, CELL_SIZE)
        pygame.draw.rect(surf, YELLOW, rect)
        pygame.draw.rect(surf, DARK, rect, 1)


# ---------------------------- Game Controller ---------------------------- #

class Game:
    """Owns the loop, state, rendering, input, and sound."""

    START, PLAYING, GAME_OVER = "START", "PLAYING", "GAME_OVER"

    def __init__(self, width: int, height: int):
        # Ensure width/height are multiples of CELL_SIZE (round down if needed)
        width = (width // CELL_SIZE) * CELL_SIZE
        height = (height // CELL_SIZE) * CELL_SIZE
        self.width, self.height = width, height

        self.grid_w = self.width // CELL_SIZE
        self.grid_h = self.height // CELL_SIZE

        pygame.init()
        pygame.display.set_caption("Snake (Pygame) — Clean & Modular")
        self.screen = pygame.display.set_mode((self.width, self.height))
        self.clock = pygame.time.Clock()

        # Fonts (None -> default font)
        self.font_sm = pygame.font.SysFont(None, 22)
        self.font_md = pygame.font.SysFont(None, 36)
        self.font_lg = pygame.font.SysFont(None, 64)

        # Entities
        self.snake = Snake(self.grid_w, self.grid_h)
        self.food = Food(self.grid_w, self.grid_h)
        self.food.randomize(self.snake)

        # Score and state
        self.score = 0
        self.state = self.START

        # Optional sounds
        self.sfx_eat = None
        self.sfx_die = None
        self._init_sound()

        # Base speed (frames per second). Increases as snake grows.
        self.base_speed = 10  # comfortable default
        self.max_speed = 24

    # --------------------- Sound (optional with fallbacks) --------------------- #
    def _init_sound(self):
        """Try to initialize basic sounds. Fail gracefully if unavailable."""
        try:
            pygame.mixer.init()
            # Generate very small 'beep' waveforms using pygame.sndarray if numpy exists
            # Fallback: use built-in click via short silence if generation fails
            try:
                import numpy as np  # optional
                sr = 22050
                duration = 0.08
                t = np.linspace(0, duration, int(sr * duration), False)
                # Eat: higher pitch sine
                eat_wave = 0.5 * np.sin(2 * np.pi * 880 * t)
                eat_samples = (eat_wave * 32767).astype(np.int16)
                self.sfx_eat = pygame.mixer.Sound(eat_samples)

                # Die: short noise burst
                noise = np.random.uniform(-0.5, 0.5, size=len(t))
                die_samples = (noise * 32767).astype(np.int16)
                self.sfx_die = pygame.mixer.Sound(die_samples)
            except Exception:
                # Silent fallbacks (no sound)
                self.sfx_eat = None
                self.sfx_die = None
        except Exception:
            self.sfx_eat = None
            self.sfx_die = None

    # ---------------------------- Game Flow ---------------------------- #

    def reset(self):
        self.snake.reset()
        self.food.randomize(self.snake)
        self.score = 0
        self.state = self.START

    def start(self):
        self.state = self.PLAYING

    def game_over(self):
        self.state = self.GAME_OVER
        if self.sfx_die:
            self.sfx_die.play()

    # ---------------------------- Update & Draw ---------------------------- #

    def current_speed(self):
        """Speed ramps up gently with snake length."""
        length = len(self.snake.body)
        # Increase 1 FPS every 3 segments, clamped to max_speed
        speed = self.base_speed + (length - 3) // 3
        return clamp(speed, self.base_speed, self.max_speed)

    def handle_input(self):
        """Process events and map keys to actions."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()

            # Keyboard
            if event.type == pygame.KEYDOWN:
                if self.state == self.START:
                    self.start()
                elif self.state == self.PLAYING:
                    if event.key in (pygame.K_UP, pygame.K_w):
                        self.snake.set_direction(UP)
                    elif event.key in (pygame.K_DOWN, pygame.K_s):
                        self.snake.set_direction(DOWN)
                    elif event.key in (pygame.K_LEFT, pygame.K_a):
                        self.snake.set_direction(LEFT)
                    elif event.key in (pygame.K_RIGHT, pygame.K_d):
                        self.snake.set_direction(RIGHT)
                elif self.state == self.GAME_OVER:
                    if event.key in (pygame.K_r, pygame.K_SPACE, pygame.K_RETURN):
                        self.reset()
                    elif event.key == pygame.K_ESCAPE:
                        pygame.quit()
                        sys.exit()

    def update(self):
        """Game logic update (only when playing)."""
        if self.state != self.PLAYING:
            return

        self.snake.move()
        if not self.snake.alive:
            self.game_over()
            return

        # Eat food
        if self.snake.head() == self.food.pos:
            self.snake.grow(1)
            self.score += 1
            if self.sfx_eat:
                self.sfx_eat.play()
            self.food.randomize(self.snake)

    def draw_grid(self, surf):
        """Subtle grid for visual clarity (fast enough for full redraw)."""
        surf.fill(BLACK)
        # Lightweight checkerboard for readability
        for y in range(self.grid_h):
            # Draw every other cell in a row to reduce loop body work
            start_x = 0 if y % 2 == 0 else 1
            for x in range(start_x, self.grid_w, 2):
                rect = pygame.Rect(x * CELL_SIZE, y * CELL_SIZE, CELL_SIZE, CELL_SIZE)
                pygame.draw.rect(surf, (10, 10, 10), rect)

    def draw_score(self):
        text = self.font_md.render(f"Score: {self.score}", True, WHITE)
        # Shadow for legibility
        shadow = self.font_md.render(f"Score: {self.score}", True, (0, 0, 0))
        self.screen.blit(shadow, (11, 11))
        self.screen.blit(text, (10, 10))

    def draw_start_screen(self):
        self.draw_grid(self.screen)
        title = self.font_lg.render("SNAKE", True, WHITE)
        sub = self.font_md.render("Press any key to start", True, GRAY)
        hint = self.font_sm.render("Use Arrow Keys (or WASD) to move", True, GRAY)

        # Centering
        self.screen.blit(title, title.get_rect(center=(self.width // 2, self.height // 2 - 40)))
        self.screen.blit(sub, sub.get_rect(center=(self.width // 2, self.height // 2 + 10)))
        self.screen.blit(hint, hint.get_rect(center=(self.width // 2, self.height // 2 + 40)))

        pygame.display.flip()

    def draw_game_over(self):
        self.draw_grid(self.screen)
        over = self.font_lg.render("GAME OVER", True, RED)
        scr = self.font_md.render(f"Score: {self.score}", True, WHITE)
        msg = self.font_md.render("Press R / Space / Enter to Restart", True, GRAY)
        esc = self.font_sm.render("Press ESC to Quit", True, GRAY)

        self.screen.blit(over, over.get_rect(center=(self.width // 2, self.height // 2 - 30)))
        self.screen.blit(scr, scr.get_rect(center=(self.width // 2, self.height // 2 + 15)))
        self.screen.blit(msg, msg.get_rect(center=(self.width // 2, self.height // 2 + 50)))
        self.screen.blit(esc, esc.get_rect(center=(self.width // 2, self.height // 2 + 80)))

        pygame.display.flip()

    def draw_play(self):
        self.draw_grid(self.screen)
        # Draw entities
        self.food.draw(self.screen)
        self.snake.draw(self.screen)
        self.draw_score()
        pygame.display.flip()

    # ---------------------------- Main Loop ---------------------------- #

    def run(self):
        """State-driven main loop."""
        while True:
            self.handle_input()

            if self.state == self.START:
                self.draw_start_screen()
                self.clock.tick(30)  # idle at 30 FPS on start screen

            elif self.state == self.PLAYING:
                self.update()
                self.draw_play()
                # Smooth, predictable speed based on snake length
                self.clock.tick(self.current_speed())

            elif self.state == self.GAME_OVER:
                self.draw_game_over()
                self.clock.tick(30)


# ---------------------------- Entrypoint ---------------------------- #

def parse_args():
    parser = argparse.ArgumentParser(description="Snake (Pygame) - Clean & Modular")
    parser.add_argument("--width", type=int, default=800, help="Window width (pixels)")
    parser.add_argument("--height", type=int, default=600, help="Window height (pixels)")
    return parser.parse_args()


def main():
    args = parse_args()
    game = Game(args.width, args.height)
    game.run()


if __name__ == "__main__":
    main()
