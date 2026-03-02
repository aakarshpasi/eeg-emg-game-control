import pygame
from src.constants import *

# ==========================================
# PLAYER CLASS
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
        
        # Focus Shield
        self.shield = False
        
        # Cooldowns
        self.jump_cooldown = 0
        self.was_on_ground = False
        self.shoot_animation_timer = 0

    def take_damage(self, source_rect=None):
        """Returns True if damage was actually taken"""
        if self.invincible_timer > 0:
            return False # Ignore damage if invincible
        
        # Shield Logic
        if self.shield:
            self.shield = False
            # Absorb damage (don't reduce HP)
        else:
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

        # Cooldown management
        if self.jump_cooldown > 0:
            self.jump_cooldown -= 1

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
        if inputs['jump'] and self.on_ground and self.jump_cooldown == 0:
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
                    if not self.was_on_ground:
                         self.jump_cooldown = 12
                    self.on_ground = True
                elif self.velocity_y < 0: # Bonking head
                    self.rect.top = platform.bottom
                    self.velocity_y = 0

        # Animation State Logic
        previous_state = self.current_state
        
        if self.shoot_animation_timer > 0:
            self.shoot_animation_timer -= 1
        
        # Priority: Shoot > Walk > Idle
        if self.shoot_animation_timer > 0:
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
            
        self.was_on_ground = self.on_ground

    def draw(self, screen, offset_x):
        # Draw offset to center the 60x60 sprite on the 30x60 hitbox
        player_draw_pos = (self.rect.x - offset_x - 15, self.rect.y)
        screen.blit(self.image, player_draw_pos)
        
        # Draw Shield Overlay
        if self.shield:
             # Cyan circle around player
             center = (self.rect.centerx - offset_x, self.rect.centery)
             pygame.draw.circle(screen, (0, 255, 255), center, 40, 3)


# ==========================================
# ENEMY CLASS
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
# GOLDEN MANGO CLASS (Win Condition)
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
# BULLET CLASS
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
