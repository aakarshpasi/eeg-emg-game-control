import pygame
import random
import math
from src.levels import LEVEL_LIST

# ==========================================
# 0. STATES
# ==========================================
STATE_MENU = "MENU"
STATE_PLAYING = "PLAYING"
STATE_LEVEL_CLEARED = "LEVEL_CLEARED"
STATE_GAME_OVER = "GAME_OVER"
STATE_PAUSED = "PAUSED"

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


# ==========================================
# 2. PLAYER CLASS
# ==========================================
class Player(pygame.sprite.Sprite):
    def __init__(self, x, y):
        super().__init__()
        # Visuals
        self.animations = {'idle': [], 'walk': [], 'shoot': []}
        self.animation_index = 0
        self.animation_speed = 0.15
        self.current_state = 'idle'
        
        try:
            # Load Idle
            idle_surf = pygame.image.load("assets/images/player_idle.png").convert_alpha()
            self.animations['idle'].append(pygame.transform.scale(idle_surf, (60, 60)))
            
            # Load Walk
            walk1 = pygame.image.load("assets/images/player_walk1.png").convert_alpha()
            
            self.animations['walk'] = [
                pygame.transform.scale(walk1, (60, 60)),
                self.animations['idle'][0]
            ]

            # Load Shoot
            shoot_surf = pygame.image.load("assets/images/player_shoot.png").convert_alpha()
            self.animations['shoot'].append(pygame.transform.scale(shoot_surf, (60, 60)))

        except (FileNotFoundError, pygame.error):
            print("Warning: Player sprites not found, using fallback.")
            fallback = pygame.Surface((60, 60))
            fallback.fill(COLOR_PLAYER)
            self.animations['idle'] = [fallback]
            self.animations['walk'] = [fallback]
            self.animations['shoot'] = [fallback]
            
        self.image = self.animations['idle'][0]
        # Hitbox adjustment: thinner visual
        self.rect = pygame.Rect(x, y, 30, 60) # Width 30, Height 60
        self.rect.topleft = (x, y)

        # Combat Stats
        self.hp = 3
        self.max_hp = 3
        self.invincible_timer = 0  # Frames remaining of invincibility
        self.knockback_timer = 0   # Frames where control is lost
        
        # Physics
        self.velocity_y = 0
        self.velocity_x = 0
        self.on_ground = False
        self.facing_right = True

    def take_damage(self, source_rect=None):
        """Returns True if damage was actually taken"""
        if self.invincible_timer > 0:
            return False # Ignore damage if invincible
        
        self.hp -= 1
        self.invincible_timer = 60 # 1 second of invincibility
        
        if source_rect:
            # Knockback
            self.knockback_timer = 15 # 0.25s loss of control
            self.velocity_y = -8      # Bounce up
            if self.rect.centerx < source_rect.centerx:
                self.velocity_x = -10 # Knock left
            else:
                self.velocity_x = 10  # Knock right

        return True

    def update(self, inputs, platforms):
        """
        inputs: dict {'left': bool, 'right': bool, 'jump': bool}
        platforms: list of pygame.Rect objects
        """
        # A. Horizontal Movement
        if self.knockback_timer > 0:
            self.knockback_timer -= 1
            self.velocity_x *= FRICTION # Slide while knocked back
        elif inputs['left']:
            self.velocity_x = -MOVE_SPEED
            self.facing_right = False
        elif inputs['right']:
            self.velocity_x = MOVE_SPEED
            self.facing_right = True
        else:
            # Friction (slide to a stop)
            self.velocity_x *= FRICTION
            if abs(self.velocity_x) < 0.1:
                self.velocity_x = 0

        self.rect.x += self.velocity_x

        # B. Horizontal Collisions (Wall hitting)
        for platform in platforms:
            if self.rect.colliderect(platform):
                if self.velocity_x > 0: # Moving Right
                    self.rect.right = platform.left
                elif self.velocity_x < 0: # Moving Left
                    self.rect.left = platform.right
                self.velocity_x = 0

        # C. Vertical Movement (Gravity + Jumping)
        if inputs['jump'] and self.on_ground:
            self.velocity_y = JUMP_FORCE
            self.on_ground = False
        
        self.velocity_y += GRAVITY
        self.rect.y += self.velocity_y

        # D. Vertical Collisions (Landing)
        self.on_ground = False # Assume falling until proven otherwise
        for platform in platforms:
            if self.rect.colliderect(platform):
                if self.velocity_y > 0: # Falling down
                    self.rect.bottom = platform.top
                    self.velocity_y = 0
                    self.on_ground = True
                elif self.velocity_y < 0: # Bonking head
                    self.rect.top = platform.bottom
                    self.velocity_y = 0

        # Animation State Logic
        previous_state = self.current_state
        
        # Priority: Shoot > Walk > Idle
        if inputs['shoot']:
            self.current_state = 'shoot'
        elif abs(self.velocity_x) > 0.5:
            self.current_state = 'walk'
        else:
            self.current_state = 'idle'
            
        if self.current_state != previous_state:
            self.animation_index = 0
            
        # Animate
        frames = self.animations[self.current_state]
        self.animation_index += self.animation_speed
        if self.animation_index >= len(frames):
            self.animation_index = 0
            
        current_frame = frames[int(self.animation_index)]

        # Sprite direction flip
        if self.facing_right:
            self.image = current_frame
        else:
            self.image = pygame.transform.flip(current_frame, True, False)

        # Update Invincibility Visuals
        if self.invincible_timer > 0:
            self.invincible_timer -= 1
            # Flash effect: Toggle opacity every 10 frames
            if (self.invincible_timer // 10) % 2 == 0:
                self.image.set_alpha(100) # Semi-transparent
            else:
                self.image.set_alpha(255) # Normal
        else:
            self.image.set_alpha(255)

    def draw(self, screen, offset_x):
        # Draw offset to center the 60x60 sprite on the 30x60 hitbox
        # X: (60 - 30) / 2 = 15 pixels left
        # Y: 60 - 60 = 0 pixels up (aligned)
        player_draw_pos = (self.rect.x - offset_x - 15, self.rect.y)
        screen.blit(self.image, player_draw_pos)


# ==========================================
# 3. ENEMY CLASS
# ==========================================
class Enemy(pygame.sprite.Sprite):
    def __init__(self, x, y, patrol_distance=150, speed=2):
        super().__init__()
        # Visuals
        try:
            self.image = pygame.image.load("assets/images/enemy_slime.png").convert_alpha()
            self.image = pygame.transform.scale(self.image, (50, 50)) # Slighty bigger visual
        except (FileNotFoundError, pygame.error):
            self.image = pygame.Surface((40, 40))
            self.image.fill(COLOR_ENEMY)

        # Hitbox: 40x40 (slightly bigger than original 30x30)
        self.rect = pygame.Rect(x, y, 40, 40)
        
        # AI Logic
        self.start_x = x
        self.patrol_limit = patrol_distance
        self.direction = 1 # 1 = Right, -1 = Left
        self.speed = speed
        
        # Physics
        self.velocity_y = 0
        self.on_ground = False

    def draw(self, screen, offset_x):
        # Draw offset to center 50x50 sprite on 40x40 hitbox
        # X: (50 - 40) / 2 = 5 pixels left
        # Y: 50 - 40 = 10 pixels up (align bottom)
        draw_pos = (self.rect.x - offset_x - 5, self.rect.y - 10)
        screen.blit(self.image, draw_pos)

    def update(self, platforms):
        # Ledge Detection (Turn around if about to fall)
        if self.on_ground:
            look_ahead_x = self.rect.right + 2 if self.direction > 0 else self.rect.left - 2
            check_point = (look_ahead_x, self.rect.bottom + 2)
            
            has_ground = False
            for platform in platforms:
                if platform.collidepoint(check_point):
                    has_ground = True
                    break
            
            if not has_ground:
                self.direction *= -1
                if self.direction > 0:
                    self.start_x = self.rect.x
                else:
                    self.start_x = self.rect.x - self.patrol_limit

        # Patrol Movement (Left/Right)
        self.rect.x += self.speed * self.direction

        # Horizontal Collisions (Walls)
        for platform in platforms:
            if self.rect.colliderect(platform):
                # Toe-stub check
                if self.rect.bottom > platform.top + WALL_TOLERANCE:
                    if self.direction > 0: # Moving Right
                        self.rect.right = platform.left
                        self.direction = -1 
                        self.start_x = self.rect.x - self.patrol_limit
                    elif self.direction < 0: # Moving Left
                        self.rect.left = platform.right
                        self.direction = 1 
                        self.start_x = self.rect.x
        
        # Check boundaries relative to start position
        if self.rect.x > self.start_x + self.patrol_limit:
            self.direction = -1
        elif self.rect.x < self.start_x:
            self.direction = 1
            
        # Gravity
        self.velocity_y += GRAVITY
        self.rect.y += self.velocity_y
        
        # Vertical Collisions
        self.on_ground = False
        for platform in platforms:
            if self.rect.colliderect(platform):
                if self.velocity_y > 0: # Falling
                    self.rect.bottom = platform.top
                    self.velocity_y = 0
                    self.on_ground = True
                elif self.velocity_y < 0: # Bonking head
                    self.rect.top = platform.bottom
                    self.velocity_y = 0


# ==========================================
# 3.3. GOLDEN MANGO CLASS (Win Condition)
# ==========================================
class GoldenMango(pygame.sprite.Sprite):
    def __init__(self, x, y):
        super().__init__()
        self.image = pygame.Surface((30, 30))
        self.image.fill(COLOR_MANGO)
        self.rect = self.image.get_rect()
        self.rect.topleft = (x, y)
        
        # Simple bobbing animation
        self.start_y = y
        self.bob_offset = 0
        self.bob_direction = 1
        
    def update(self):
        # Bob up and down
        self.bob_offset += 0.5 * self.bob_direction
        if abs(self.bob_offset) > 10:
            self.bob_direction *= -1
            
        self.rect.y = self.start_y + self.bob_offset

    def draw(self, screen, offset_x):
        mango_draw_pos = (self.rect.x - offset_x, self.rect.y)
        if -50 < mango_draw_pos[0] < SCREEN_WIDTH + 50:
            screen.blit(self.image, mango_draw_pos)


# ==========================================
# 3.5. BULLET CLASS
# ==========================================
class Bullet:
    def __init__(self, x, y, direction):
        self.rect = pygame.Rect(x, y, 10, 5)
        self.speed = direction * 15
        self.color = COLOR_BULLET

    def update(self):
        self.rect.x += self.speed

    def draw(self, screen, offset_x):
        # Create a new rect shifted by the camera offset
        draw_rect = pygame.Rect(self.rect.x - offset_x, self.rect.y, self.rect.width, self.rect.height)
        if -50 < draw_rect.x < SCREEN_WIDTH + 50:
            pygame.draw.rect(screen, self.color, draw_rect)


# ==========================================
# 3.7. PARTICLE CLASSES
# ==========================================
class DustParticle:
    def __init__(self, x, y, color):
        self.x = x
        self.y = y
        self.vx = random.uniform(-2, 2)
        self.vy = random.uniform(-5, -2)
        self.life = random.randint(40, 60)
        self.color = color
        self.size = 3

    def update(self):
        self.x += self.vx
        self.y += self.vy
        self.vy += 0.2  # Gravity
        self.life -= 1
        self.size = max(0, self.size - 0.05)

    def draw(self, screen, offset_x):
        if self.life > 0:
            draw_pos = (self.x - offset_x, self.y)
            pygame.draw.circle(screen, self.color, draw_pos, int(self.size))


class StarParticle:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        # Explosion velocity
        angle = random.uniform(0, 6.28) # 0 to 2pi
        speed = random.uniform(2, 6)
        self.vx = math.cos(angle) * speed
        self.vy = math.sin(angle) * speed
        
        self.life = random.randint(30, 50)
        self.original_life = self.life
        self.color = (255, 215, 0)
        # Randomly vary color slightly
        if random.random() > 0.5:
            self.color = (255, 255, 100)
            
        self.size = random.uniform(3, 6)
        self.rotation = random.uniform(0, 360)
        self.rot_speed = random.uniform(-5, 5)

    def update(self):
        self.x += self.vx
        self.y += self.vy
        self.vx *= 0.95 # Friction
        self.vy *= 0.95
        
        self.rotation += self.rot_speed
        self.life -= 1
        self.size *= 0.95 # Shrink

    def draw(self, screen, offset_x):
        if self.life > 0:
            cx = self.x - offset_x
            cy = self.y
            
            points = [
                (cx, cy - self.size), # Top
                (cx + self.size * 0.6, cy), # Right
                (cx, cy + self.size), # Bottom
                (cx - self.size * 0.6, cy) # Left
            ]
            
            pygame.draw.polygon(screen, self.color, points)


# ==========================================
# 4. GAME ENGINE CLASS
# ==========================================
class GameEngine:
    def __init__(self, bci_controller):
        pygame.init()
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption("BCI Platformer v2.0")
        self.clock = pygame.time.Clock()
        self.running = True
        self.bci = bci_controller
        
        # State Management
        self.state = STATE_MENU
        self.current_level_index = 0
        
        # Menu Selection
        self.menu_options = [level.name for level in LEVEL_LIST]
        self.selected_menu_index = 0
        self.menu_cooldown = 0

        # Game Objects (Initialized in load_level)
        self.player = None
        self.bullets = []
        self.particles = []
        self.enemies = []
        self.platforms = []
        self.mango = None
        
        # Camera
        self.camera_x = 0 
        self.camera_lerp = CAMERA_LERP_FACTOR
        
        # Combat
        self.shoot_cooldown = 0
        self.game_over = False        

    def load_level(self, level_index):
        """Loads a specific level configuration."""
        self.current_level_index = level_index
        config = LEVEL_LIST[level_index]
        print(f"Loading Level: {config.name}")
        
        # Reset Player
        start_x, start_y = config.start_pos
        self.player = Player(start_x, start_y)
        
        # Reset Entities
        self.bullets = []
        self.particles = []
        
        # Load Enemies
        self.enemies = []
        for e_data in config.enemies:
            speed = e_data.get('speed', 2)
            self.enemies.append(Enemy(e_data['x'], e_data['y'], patrol_distance=e_data['patrol'], speed=speed))
            
        # Load Platforms
        self.platforms = []
        for rect_data in config.platform_rects:
            # rect_data is (x, y, w, h)
            self.platforms.append(pygame.Rect(rect_data))
            
        # Load Mango
        mx, my = config.mango_pos
        self.mango = GoldenMango(mx, my)
        
        # Camera Reset
        self.camera_x = 0
        
        # State
        self.state = STATE_PLAYING
        self.game_over = False

    def update_menu(self):
        # 1. Handle Event-based inputs (Keyboard)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_UP or event.key == pygame.K_w:
                    self.selected_menu_index = (self.selected_menu_index - 1) % len(self.menu_options)
                elif event.key == pygame.K_DOWN or event.key == pygame.K_s:
                    self.selected_menu_index = (self.selected_menu_index + 1) % len(self.menu_options)
                elif event.key == pygame.K_RETURN or event.key == pygame.K_SPACE:
                    self.load_level(self.selected_menu_index)

        # 2. Handle Continuous inputs (BCI) with Cooldown
        if self.menu_cooldown > 0:
            self.menu_cooldown -= 1
        else:
            bci_command = self.bci.get_current_command()
            if bci_command == "LEFT CLENCH": # UP
                self.selected_menu_index = (self.selected_menu_index - 1) % len(self.menu_options)
                self.menu_cooldown = 30 # 0.5s cooldown
            elif bci_command == "RIGHT CLENCH": # DOWN
                self.selected_menu_index = (self.selected_menu_index + 1) % len(self.menu_options)
                self.menu_cooldown = 30
            elif bci_command == "JAW": # Select
                self.load_level(self.selected_menu_index)
                self.menu_cooldown = 60

    def draw_menu(self):
        self.screen.fill(COLOR_BG)
        font_title = pygame.font.Font(None, 60)
        font_item = pygame.font.Font(None, 40)
        
        # Title
        title_surf = font_title.render("SELECT LEVEL", True, COLOR_MANGO)
        title_rect = title_surf.get_rect(center=(SCREEN_WIDTH // 2, 100))
        self.screen.blit(title_surf, title_rect)
        
        # Menu Items
        start_y = 200
        for i, option in enumerate(self.menu_options):
            color = (0, 255, 128) if i == self.selected_menu_index else (150, 150, 150)
            text_surf = font_item.render(option, True, color)
            rect = text_surf.get_rect(center=(SCREEN_WIDTH // 2, start_y + i * 60))
            self.screen.blit(text_surf, rect)
            
            if i == self.selected_menu_index:
                # Draw cursor/arrow
                cursor_rect = pygame.Rect(rect.left - 40, rect.centery - 5, 20, 10)
                pygame.draw.polygon(self.screen, color, [
                    (rect.left - 30, rect.centery),
                    (rect.left - 40, rect.top + 5),
                    (rect.left - 40, rect.bottom - 5)
                ])

        pygame.display.flip()

    def _get_inputs(self):
        """
        Consolidates inputs from Keyboard OR BCI.
        Returns a clean dictionary of commands.
        """
        keys = pygame.key.get_pressed()
        bci_command = self.bci.get_current_command() 

        inputs = {
            'left': keys[pygame.K_LEFT] or keys[pygame.K_a] or (bci_command == "LEFT CLENCH"),
            'right': keys[pygame.K_RIGHT] or keys[pygame.K_d] or (bci_command == "RIGHT CLENCH"),
            'jump': keys[pygame.K_UP] or keys[pygame.K_w] or (bci_command == "JAW"),
            'shoot': keys[pygame.K_SPACE] or (bci_command == "BLINK")
        }
        return inputs

    def spawn_dust(self, x, y, color):
        for _ in range(20):
            self.particles.append(DustParticle(x, y, color))

    def spawn_win_effect(self, x, y):
        for _ in range(50):
            self.particles.append(StarParticle(x, y))

    def trigger_death(self):
        # Spawn particles at player location
        self.spawn_dust(self.player.rect.centerx, self.player.rect.centery, (255, 255, 255))
        self.player.hp = 0
        self.state = STATE_GAME_OVER

    def run(self):
        while self.running:
            if self.state == STATE_MENU:
                self.update_menu()
                if self.running: # Check again in case quit
                    self.draw_menu()
                self.clock.tick(FPS)
                continue
            
            # ==========================
            # GAME LOOP (PLAYING / PAUSED)
            # ==========================

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                
                if event.type == pygame.KEYDOWN:
                    # R to Restart
                    if event.key == pygame.K_r:
                        if self.state == STATE_GAME_OVER or self.state == STATE_LEVEL_CLEARED:
                            self.load_level(self.current_level_index)

                    # ESC Handling
                    elif event.key == pygame.K_ESCAPE:
                        if self.state == STATE_PLAYING:
                            self.state = STATE_PAUSED
                        elif self.state == STATE_PAUSED:
                            self.state = STATE_PLAYING # Resume
                        elif self.state == STATE_GAME_OVER or self.state == STATE_LEVEL_CLEARED:
                            self.state = STATE_MENU
                    
                    # M Handling
                    elif event.key == pygame.K_m:
                        if self.state == STATE_PAUSED or self.state == STATE_GAME_OVER or self.state == STATE_LEVEL_CLEARED:
                            self.state = STATE_MENU

            # Logic Update (Only if Playing or Game Over background)
            if self.state != STATE_PAUSED:
                if self.state == STATE_PLAYING or self.state == STATE_GAME_OVER:
                    inputs = self._get_inputs()
                
                if self.state == STATE_PLAYING:
                    self.player.update(inputs, self.platforms)

                for enemy in self.enemies:
                    enemy.update(self.platforms)
                    if self.state == STATE_PLAYING:
                        # Player damage check
                        if self.player.rect.colliderect(enemy.rect):
                            if self.player.take_damage(source_rect=enemy.rect):
                                if self.player.hp <= 0:
                                    self.trigger_death()
                    
                # Win Condition Check
                self.mango.update()
                if self.state == STATE_PLAYING and self.player.rect.colliderect(self.mango.rect):
                    self.spawn_win_effect(self.mango.rect.centerx, self.mango.rect.centery)
                    self.state = STATE_LEVEL_CLEARED
                
                # Pit Death Check (Dissipate into dust)
                if self.state == STATE_PLAYING and self.player.rect.top > SCREEN_HEIGHT:
                    self.trigger_death()

                # Update Shooting
                if self.shoot_cooldown > 0:
                    self.shoot_cooldown -= 1
                if self.state == STATE_PLAYING:
                    if inputs['shoot'] and self.shoot_cooldown == 0:
                        direction = 1 if self.player.facing_right else -1
                        # Bullet height adjustment for new sprite
                        bullet_y = self.player.rect.centery - 8
                        self.bullets.append(Bullet(self.player.rect.centerx, bullet_y, direction))
                        self.shoot_cooldown = 20

                # Update Bullets
                for b in self.bullets:
                    b.update()
                self.bullets = [b for b in self.bullets if -100 < b.rect.x < 5000]

                # Update Particles
                for p in self.particles[:]:
                    p.update()
                    if p.life <= 0:
                        self.particles.remove(p)

                # Collision System (Bullets vs. Enemies and Platforms)
                for bullet in self.bullets[:]:
                    bullet_hit_platform = False
                    
                    # Check Platform Collision
                    if bullet.rect.collidelist(self.platforms) != -1:
                        bullet_hit_platform = True
                    
                    # Check Enemy Collision
                    if not bullet_hit_platform:
                        for enemy in self.enemies[:]:
                            if bullet.rect.colliderect(enemy.rect):
                                self.spawn_dust(enemy.rect.centerx, enemy.rect.centery, COLOR_ENEMY)
                                self.enemies.remove(enemy)
                                bullet_hit_platform = True
                                break
                    
                    if bullet_hit_platform:
                        self.bullets.remove(bullet)

                # Camera Logic
                target_cam_x = self.player.rect.centerx - (SCREEN_WIDTH // 2)
                if target_cam_x < 0:
                    target_cam_x = 0
                    
                # "Lerp" (Linear Interpolation) for smoothness
                self.camera_x += (target_cam_x - self.camera_x) * self.camera_lerp
            
            # Rendering
            self.screen.fill(COLOR_BG)
            offset_x = int(self.camera_x)

            # Draw Platforms
            for platform in self.platforms:
                draw_rect = platform.copy()
                draw_rect.x -= offset_x
                if draw_rect.right > 0 and draw_rect.left < SCREEN_WIDTH:
                    pygame.draw.rect(self.screen, COLOR_PLATFORM, draw_rect)

            # Draw Enemies
            for enemy in self.enemies:
                enemy.draw(self.screen, offset_x)

            # Draw Mango
            if self.state != STATE_LEVEL_CLEARED:
                self.mango.draw(self.screen, offset_x)

            # Draw Player
            if self.player and self.player.hp > 0:
                self.player.draw(self.screen, offset_x)
            
            # Draw Bullets
            for b in self.bullets:
                b.draw(self.screen, offset_x)

            # Draw Particles
            for p in self.particles:
                p.draw(self.screen, offset_x)

            # UI
            font = pygame.font.Font(None, 36)
            if self.state == STATE_GAME_OVER:
                # Game Over Display
                text = font.render("GAME OVER - Press 'R' to Restart", True, (255, 0, 0))
                text_rect = text.get_rect(center=(SCREEN_WIDTH/2, SCREEN_HEIGHT/2))
                self.screen.blit(text, text_rect)
                
                text2 = font.render("Press 'M' for Menu", True, (150, 150, 150))
                text2_rect = text2.get_rect(center=(SCREEN_WIDTH/2, SCREEN_HEIGHT/2 + 40))
                self.screen.blit(text2, text2_rect)
                
            elif self.state == STATE_LEVEL_CLEARED:
                # Level Cleared Display
                text = font.render("LEVEL CLEARED! - Press 'M' for Menu or 'R' to Play Again", True, COLOR_MANGO)
                text_rect = text.get_rect(center=(SCREEN_WIDTH/2, SCREEN_HEIGHT/2))
                self.screen.blit(text, text_rect)
            else:
                # HP Display
                if self.player:
                    hp_text = f"Health: {self.player.hp} / {self.player.max_hp}"
                    text = font.render(hp_text, True, (255, 255, 255))
                    self.screen.blit(text, (10, 10))

            # Pause Overlay
            if self.state == STATE_PAUSED:
                # Dim background
                overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
                overlay.set_alpha(128)
                overlay.fill((0, 0, 0))
                self.screen.blit(overlay, (0, 0))
                
                # Text
                text = font.render("PAUSED", True, (255, 255, 255))
                text_rect = text.get_rect(center=(SCREEN_WIDTH/2, SCREEN_HEIGHT/2 - 50))
                self.screen.blit(text, text_rect)
                
                sub_text = font.render("Press M for Menu, ESC to Resume", True, (200, 200, 200))
                sub_rect = sub_text.get_rect(center=(SCREEN_WIDTH/2, SCREEN_HEIGHT/2 + 10))
                self.screen.blit(sub_text, sub_rect)

            pygame.display.flip()
            self.clock.tick(FPS)

        pygame.quit()