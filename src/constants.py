# ==========================================
# 0. STATES
# ==========================================
STATE_MENU = "MENU"
STATE_PLAYING = "PLAYING"
STATE_LEVEL_CLEARED = "LEVEL_CLEARED"
STATE_GAME_OVER = "GAME_OVER"
STATE_PAUSED = "PAUSED"
STATE_CALIBRATION = "CALIBRATION"

# ==========================================
# 1. SETTINGS & CONSTANTS
# ==========================================
SCREEN_WIDTH = 800
SCREEN_HEIGHT = 600
FPS = 60

# Colors
COLOR_BG = (30, 30, 30)
COLOR_PLAYER = (0, 255, 128)
COLOR_PLATFORM = (100, 100, 100)
COLOR_BULLET = (255, 50, 50)
COLOR_ENEMY = (128, 0, 128)
COLOR_MANGO = (255, 215, 0)

# Physics Constants
GRAVITY = 0.9
JUMP_FORCE = -16
MOVE_SPEED = 6
FRICTION = 0.8

# Misc Constants
CAMERA_LERP_FACTOR = 0.05
WALL_TOLERANCE = 5
