import pygame

class LevelConfig:
    def __init__(self, name, start_pos, platform_rects, enemies, mango_pos):
        self.name = name
        self.start_pos = start_pos  # (x, y)
        self.platform_rects = platform_rects # list of (x, y, w, h) tuples or Rects
        self.enemies = enemies      # list of dicts: {'x': int, 'y': int, 'patrol': int}
        self.mango_pos = mango_pos  # (x, y)

# ==========================================
# LEVEL 1: The Basics (Horizontal)
# ==========================================
LEVEL_1 = LevelConfig(
    name="1. The Plains",
    start_pos=(100, 500),
    platform_rects=[
        (-100, -1000, 100, 2000), # Safety Wall
        (0, 550, 2200, 50),      # Floor
        (2450, 550, 1000, 50),   # Second Floor
        (400, 450, 200, 20),
        (700, 350, 200, 20),
        (1000, 250, 200, 20),
        (1600, 450, 150, 20),
        (1850, 350, 200, 20),
        (2150, 250, 350, 20),    # Bridge
        (2600, 425, 150, 20),
        (2900, 350, 200, 20),
        (3300, 500, 100, 50),    # Goal Podium
    ],
    enemies=[
        {'x': 800, 'y': 510, 'patrol': 600, 'speed': 4},
        {'x': 1050, 'y': 210, 'patrol': 100},
        {'x': 2000, 'y': 210, 'patrol': 200},
        {'x': 2700, 'y': 510, 'patrol': 150},
    ],
    mango_pos=(3350, 450)
)

# ==========================================
# LEVEL 2: The Climb (Vertical)
# ==========================================
LEVEL_2 = LevelConfig(
    name="2. The Tower",
    start_pos=(100, 500),
    platform_rects=[
        (-100, -1000, 100, 2000), # Safety Wall
        (0, 550, 800, 50),       # Base Floor
        (300, 450, 200, 20),
        (600, 350, 200, 20),
        (220, 270, 300, 20),
        (500, 150, 200, 20),
        (150, 50, 200, 20),      # High Perch
        (850, 200, 200, 20),
        (1100, 300, 100, 20),
        (1300, 400, 100, 20),
        (1500, 500, 200, 50),    # Goal Platform
    ],
    enemies=[
        {'x': 350, 'y': 410, 'patrol': 100},
        {'x': 650, 'y': 310, 'patrol': 100},
        {'x': 250, 'y': 210, 'patrol': 100},
        {'x': 550, 'y': 110, 'patrol': 100},
        {'x': 1150, 'y': 260, 'patrol': 100},
    ],
    mango_pos=(1550, 450)
)

# ==========================================
# LEVEL 3: Precision (Gaps & Enemies)
# ==========================================
LEVEL_3 = LevelConfig(
    name="3. The Gauntlet",
    start_pos=(50, 500),
    platform_rects=[
        (-100, -1000, 100, 2000), # Safety Wall
        (0, 550, 200, 50),       # Start
        (250, 500, 100, 20),     # Small steps
        (450, 450, 100, 20),
        (650, 400, 100, 20),
        (850, 400, 300, 20),     # Battle arena
        (1200, 350, 100, 20),
        (1400, 300, 100, 20),
        (1600, 250, 100, 20),
        (1800, 250, 500, 20),    # Long bridge
        (2400, 300, 100, 20),
        (2600, 400, 100, 20),
        (2800, 500, 200, 50),    # Goal
    ],
    enemies=[
        {'x': 900, 'y': 360, 'patrol': 200},
        {'x': 1900, 'y': 210, 'patrol': 100},
        {'x': 2100, 'y': 210, 'patrol': 100},
        {'x': 2200, 'y': 210, 'patrol': 100}, # Crowd
    ],
    mango_pos=(2850, 450)
)

LEVEL_LIST = [LEVEL_1, LEVEL_2, LEVEL_3]
