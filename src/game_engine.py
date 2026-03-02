import pygame
from src.levels import LEVEL_LIST
from src.constants import *
from src.entities import Player, Enemy, GoldenMango, Bullet
from src.particles import DustParticle, StarParticle


class GameEngine:
    def __init__(self, bci_controller):
        pygame.init()
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption("BCI Platformer v2.0")
        self.clock = pygame.time.Clock()
        self.running = True
        self.bci = bci_controller
        
        # State Management
        self.state = STATE_CALIBRATION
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
        
        # Focus Shield Logic
        self.focus_timer = 0
        self.OPTIONS_FOCUS_THRESHOLD = 0.9
        self.OPTIONS_FOCUS_DURATION = 4 * FPS # 4 seconds
        self.current_focus_score = 0.0

        # Calibration UX
        self.calibration_status_msg = ""
        self.calibration_msg_timer = 0

    def load_level(self, level_index):
        """Loads a specific level configuration."""
        self.current_level_index = level_index
        config = LEVEL_LIST[level_index]
        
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
        # Also check for forced recalibration
        cmd = self.bci.get_current_command()
        if cmd == "NOISY" or cmd.startswith("CALIBRATING_"):
            self.state = STATE_CALIBRATION
            if cmd == "NOISY":
                self.calibration_status_msg = "Recalibrating due to signal noise..."
                self.calibration_msg_timer = pygame.time.get_ticks()
            return

        if self.menu_cooldown > 0:
            self.menu_cooldown -= 1
        else:
            if cmd == "BLINK": # Scroll Down (Looping)
                self.selected_menu_index = (self.selected_menu_index + 1) % len(self.menu_options)
                self.menu_cooldown = 45 # 0.75s cooldown
            elif cmd == "JAW_CLENCH": # Select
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
        hand_cmd = self.bci.check_hand_clench()
        

        # Check for forced recalibration
        if bci_command.startswith("CALIBRATING_") or bci_command == "NOISY":
             self.state = STATE_CALIBRATION
             if bci_command == "NOISY":
                 self.calibration_status_msg = "Recalibrating due to signal noise..."
                 self.calibration_msg_timer = pygame.time.get_ticks()
             return {'left': False, 'right': False, 'jump': False, 'shoot': False}

        inputs = {
            'left': keys[pygame.K_LEFT] or keys[pygame.K_a] or (hand_cmd == "LEFT_CLENCH"), 
            'right': keys[pygame.K_RIGHT] or keys[pygame.K_d] or (hand_cmd == "RIGHT_CLENCH"), 
            'jump': keys[pygame.K_UP] or keys[pygame.K_w] or (bci_command == "JAW_CLENCH"),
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

    def update_calibration(self):
        current_time = pygame.time.get_ticks()

        for event in pygame.event.get():
             if event.type == pygame.QUIT:
                self.running = False
        
        command = self.bci.get_current_command()
        
        if command == "NOISY":
            self.calibration_status_msg = "Noise detected! Retrying..."
            self.calibration_msg_timer = current_time
        elif command.startswith("CALIBRATING_"):
            # Update state variables to be used by draw_calibration
            self.current_calibration_phase = command.replace("CALIBRATING_", "")
            
            # Clear message after 2 seconds if it was warning about noise
            if self.calibration_status_msg and (current_time - self.calibration_msg_timer > 2000):
                 self.calibration_status_msg = ""
        elif command != "NOISY" and not command.startswith("CALIBRATING_"):
            # Calibration Complete
            self.state = STATE_MENU
            
    def draw_calibration(self):
        self.screen.fill((0, 0, 0)) # Pure black for focus
        
        current_time = pygame.time.get_ticks()
        
        # Fonts
        font_large = pygame.font.Font(None, 60)
        font_small = pygame.font.Font(None, 40)
        font_warn = pygame.font.Font(None, 40)
        
        # Main Title
        if not hasattr(self, 'current_calibration_phase'):
            self.current_calibration_phase = "NEUTRAL"
            
        phase_titles = {
            "NEUTRAL": ("CALIBRATION 1/5: RELAX", (0, 255, 255)),
            "JAW_CLENCH": ("CALIBRATION 2/5: CLENCH JAW", (255, 100, 100)),
            "BLINK": ("CALIBRATION 3/5: BLINK", (100, 255, 100)),
            "LEFT_CLENCH": ("CALIBRATION 4/5: LEFT HAND CLENCH", (255, 0, 255)),
            "RIGHT_CLENCH": ("CALIBRATION 5/5: RIGHT HAND CLENCH", (255, 165, 0))
        }
        
        title_text, title_color = phase_titles.get(self.current_calibration_phase, ("CALIBRATING...", (0, 255, 255)))
        
        text1 = font_large.render(title_text, True, title_color)
        rect1 = text1.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 80))
        self.screen.blit(text1, rect1)

        instruction_map = {
            "NEUTRAL": [
                "Please relax and hold still for 7 seconds.",
                "(Do not blink or clench jaw)"
            ],
            "JAW_CLENCH": [
                "CLENCH your jaw",
                "(Hold it for 7 seconds)"
            ],
            "BLINK": [
                "BLINK your eyes repeatedly and naturally!",
                "(Keep blinking for 7 seconds)"
            ],
            "LEFT_CLENCH": [
                "CLENCH your LEFT hand",
                "(Hold it for 7 seconds)"
            ],
            "RIGHT_CLENCH": [
                "CLENCH your RIGHT hand",
                "(Hold it for 7 seconds)"
            ]
        }
        
        lines = instruction_map.get(self.current_calibration_phase, ["Please wait..."])
            
        for i, line in enumerate(lines):
            txt = font_small.render(line, True, (200, 200, 200))
            rect = txt.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + (i * 40)))
            self.screen.blit(txt, rect)
        
        # Loading animation
        dots = "." * (int(current_time / 500) % 4)
        text_dots = font_small.render(dots, True, (0, 255, 255))
        rect_dots = text_dots.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 100))
        self.screen.blit(text_dots, rect_dots)

        # Error/Status Message (if any)
        if self.calibration_status_msg:
             text_warn = font_warn.render(self.calibration_status_msg, True, (255, 50, 50))
             rect_warn = text_warn.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 150))
             self.screen.blit(text_warn, rect_warn)
        
        pygame.display.flip()

    def run(self):
        while self.running:
            if self.state == STATE_CALIBRATION:
                self.update_calibration()
                if self.running:
                     self.draw_calibration()
                self.clock.tick(FPS)
                continue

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
                    # R to Restart or Recalibrate
                    if event.key == pygame.K_r:
                        if self.state == STATE_GAME_OVER or self.state == STATE_LEVEL_CLEARED:
                            self.load_level(self.current_level_index)
                        elif self.state == STATE_PAUSED:
                            self.bci.force_recalibration()
                            self.state = STATE_CALIBRATION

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
                    
                    # --- Update Focus Shield Logic ---
                    if self.player:
                        # Check Focus Score
                        try:
                            focus_score = self.bci.check_relaxation(silent=True)
                            self.current_focus_score = focus_score
                            
                            if focus_score >= self.OPTIONS_FOCUS_THRESHOLD:
                                if not self.player.shield:
                                    self.focus_timer += 1
                            else:
                                self.focus_timer = 0
                                
                            # Grant Shield
                            if self.focus_timer >= self.OPTIONS_FOCUS_DURATION:
                                if not self.player.shield:
                                    self.player.shield = True
                                    self.focus_timer = 0
                                    self.spawn_win_effect(self.player.rect.centerx, self.player.rect.centery) 
                                    
                        except Exception as e:
                            print(f"BCI Focus Check Error: {e}")
                    # ---------------------------------
                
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
                        self.shoot_cooldown = 60
                        self.player.shoot_animation_timer = 15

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
                    if self.player.shield:
                         hp_val = self.player.hp + 1
                         hp_col = (0, 255, 255) # Cyan/Blue
                    else:
                         hp_val = self.player.hp
                         hp_col = (255, 255, 255) # White
                         
                    hp_text = f"Health: {hp_val} / {self.player.max_hp}"
                    text = font.render(hp_text, True, hp_col)
                    self.screen.blit(text, (10, 10))
                
                # Focus Score Display
                focus_color = (0, 255, 0) if self.current_focus_score >= self.OPTIONS_FOCUS_THRESHOLD else (200, 200, 200)
                focus_text = f"Focus: {self.current_focus_score:.2f}"
                f_surf = font.render(focus_text, True, focus_color)
                self.screen.blit(f_surf, (10, 50))
                
                # Shield Progress Bar
                if not self.player.shield:
                    bar_width = 200
                    bar_height = 20
                    fill_pct = min(1.0, self.focus_timer / self.OPTIONS_FOCUS_DURATION)
                    
                    # Background
                    pygame.draw.rect(self.screen, (50, 50, 50), (10, 90, bar_width, bar_height))
                    # Fill
                    pygame.draw.rect(self.screen, (0, 255, 255), (10, 90, bar_width * fill_pct, bar_height))
                    # Border
                    pygame.draw.rect(self.screen, (255, 255, 255), (10, 90, bar_width, bar_height), 2)
                else:
                    # Show "SHIELD ACTIVE" text
                    s_text = font.render("SHIELD ACTIVE", True, (0, 255, 255))
                    self.screen.blit(s_text, (10, 90))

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
                
                # Recalibrate Prompt
                recal_text = font.render("Press R to Recalibrate BCI", True, (0, 255, 255))
                recal_rect = recal_text.get_rect(center=(SCREEN_WIDTH/2, SCREEN_HEIGHT/2 + 50))
                self.screen.blit(recal_text, recal_rect)

            pygame.display.flip()
            self.clock.tick(FPS)

        pygame.quit()