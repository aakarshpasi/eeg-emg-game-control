import pygame
import random
import math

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
