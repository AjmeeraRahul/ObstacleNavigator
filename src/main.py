import cv2
import numpy as np
import pygame
import time
import threading
from collections import defaultdict, deque
from ultralytics import YOLO
import math
import os
import subprocess
import platform
from dataclasses import dataclass
from typing import List, Dict, Tuple, Optional
import json
from datetime import datetime

@dataclass
class Detection:
    id: int
    class_name: str
    bbox: List[int]
    confidence: float
    track_id: int
    object_type: str
    center_x: float
    center_y: float

@dataclass
class NavigationCommand:
    direction: str
    urgency: str
    message: str
    obstacle_class: str
    obstacle_location: str

class ProfessionalObstacleNavigator:
    def __init__(self):
        print("🚀 Initializing Professional Obstacle Navigation System...")
        
        # Initialize models
        self.yolo_model = YOLO('yolov8n.pt')
        self.setup_audio()
        self.setup_tts()
        
        # Configuration
        self.config = self.load_config()
        
        # State management
        self.detection_history = deque(maxlen=30)
        self.navigation_history = deque(maxlen=20)
        self.last_obstacle_time = 0
        self.safety_status = "CLEAR"
        self.last_speech_time = 0
        
        # Threading
        self.tts_lock = threading.Lock()
        self.speaking = False
        self.processing = False
        
        # Performance tracking
        self.frame_count = 0
        self.fps = 0
        self.last_fps_time = time.time()
        
        # Camera calibration for better distance estimation
        self.focal_length = 800  # Approximate focal length in pixels
        self.calibration_distance = 2.0  # meters
        
        print("✅ Professional System Initialized!")
        print(f"🎯 TTS: {self.tts_engine_name}")
        print(f"🔊 Audio: {self.audio_status}")
        
    def load_config(self) -> Dict:
        """Load configuration with optimal settings"""
        return {
            'detection': {
                'confidence': 0.35,
                'iou': 0.6,
                'min_size_ratio': 0.002,
                'tracking_enabled': True
            },
            'navigation': {
                'zones': {
                    'safe': 3.0,      # > 3 meters - GREEN
                    'caution': 1.5,   # 1.5-3 meters - YELLOW
                    'danger': 0.5     # < 1.5 meters - RED
                },
                'voice_cooldown': 2.5,
                'urgent_cooldown': 1.2,
                'repetition_cooldown': 4.0
            },
            'objects': {
                'priority': ['person', 'car', 'truck', 'bus', 'motorcycle', 'bicycle'],
                'real_heights': {  # Real-world heights in meters for better estimation
                    'person': 1.7,
                    'car': 1.5,
                    'truck': 3.0,
                    'bus': 3.5,
                    'motorcycle': 1.2,
                    'bicycle': 1.4,
                    'chair': 0.9,
                    'dog': 0.6,
                    'cat': 0.3,
                    'bottle': 0.25,
                    'cell phone': 0.15,
                    'default': 1.0
                }
            },
            'display': {
                'show_fps': True,
                'show_confidence': True,
                'show_distance': True
            }
        }
    
    def setup_audio(self):
        """Initialize audio system with multiple fallbacks"""
        try:
            pygame.mixer.init(frequency=22050, size=-16, channels=2, buffer=512)
            self.audio_status = "ACTIVE"
            
            # Create spatial audio cues
            self.audio_left = self.generate_directional_beep(400, 150, "left")
            self.audio_right = self.generate_directional_beep(600, 150, "right")
            self.audio_center = self.generate_directional_beep(500, 200, "center")
            self.audio_urgent = self.generate_directional_beep(800, 300, "urgent")
            
        except Exception as e:
            print(f"⚠ Audio system disabled: {e}")
            self.audio_status = "DISABLED"
    
    def setup_tts(self):
        """Initialize professional TTS with multiple engines"""
        self.tts_engines = []
        self.tts_engine_name = "NONE"
        
        # Try Windows SAPI first (most reliable)
        try:
            import win32com.client
            engine = win32com.client.Dispatch("SAPI.SpVoice")
            # Configure voice
            voices = engine.GetVoices()
            if voices.Count > 0:
                # Prefer female voice for clearer instructions
                for i in range(voices.Count):
                    voice_desc = voices.Item(i).GetDescription().lower()
                    if "female" in voice_desc or "zira" in voice_desc:
                        engine.Voice = voices.Item(i)
                        break
            engine.Rate = 1
            engine.Volume = 100
            self.tts_engines.append(('sapi', engine))
            self.tts_engine_name = "Windows SAPI"
            print("✅ Windows SAPI TTS loaded")
        except ImportError:
            print("⚠ win32com not available, using fallback TTS")
        
        # Try pyttsx3 as backup
        try:
            import pyttsx3
            engine = pyttsx3.init()
            voices = engine.getProperty('voices')
            if voices:
                for voice in voices:
                    if 'female' in voice.name.lower():
                        engine.setProperty('voice', voice.id)
                        break
            engine.setProperty('rate', 165)
            engine.setProperty('volume', 1.0)
            self.tts_engines.append(('pyttsx3', engine))
            if self.tts_engine_name == "NONE":
                self.tts_engine_name = "pyttsx3"
            print("✅ pyttsx3 TTS loaded")
        except Exception as e:
            print(f"⚠ pyttsx3 failed: {e}")
        
        # System command fallback
        self.system_tts_available = self.test_system_tts()
        if self.system_tts_available and self.tts_engine_name == "NONE":
            self.tts_engine_name = "System Commands"
            print("✅ System TTS commands available")
    
    def test_system_tts(self) -> bool:
        """Test system TTS capabilities"""
        try:
            system = platform.system()
            if system == "Windows":
                result = subprocess.run([
                    'powershell', '-Command',
                    'Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Speak("test")'
                ], capture_output=True, timeout=3, creationflags=subprocess.CREATE_NO_WINDOW)
                return result.returncode == 0
            elif system == "Darwin":
                result = subprocess.run(['say', 'test'], capture_output=True, timeout=3)
                return result.returncode == 0
            elif system == "Linux":
                result = subprocess.run(['espeak', 'test'], capture_output=True, timeout=3)
                return result.returncode == 0
        except:
            return False
    
    def generate_directional_beep(self, frequency: int, duration: int, direction: str) -> pygame.mixer.Sound:
        """Generate spatial audio cues"""
        sample_rate = 22050
        n_samples = int(sample_rate * duration / 1000.0)
        buf = np.zeros((n_samples, 2), dtype=np.int16)
        max_sample = 2**(16 - 1) - 1
        
        # Create stereo effect based on direction
        for i in range(n_samples):
            t = float(i) / sample_rate
            sample = int(max_sample * np.sin(2 * np.pi * frequency * t) * np.exp(-t * 2))
            
            if direction == "left":
                buf[i][0] = sample  # Left channel dominant
                buf[i][1] = sample // 4
            elif direction == "right":
                buf[i][0] = sample // 4
                buf[i][1] = sample  # Right channel dominant
            else:  # center or urgent
                buf[i][0] = sample
                buf[i][1] = sample
        
        return pygame.sndarray.make_sound(buf)
    
    def speak(self, text: str, urgency: str = "normal") -> bool:
        """Professional speech synthesis with queuing and prioritization"""
        if not self.tts_engines and not self.system_tts_available:
            return False
            
        current_time = time.time()
        
        # Cooldown management
        cooldown = self.config['navigation']['urgent_cooldown'] if urgency == "urgent" else self.config['navigation']['voice_cooldown']
        if current_time - self.last_speech_time < cooldown:
            return False
        
        # Prevent speech overlap
        if self.speaking:
            return False
        
        # Acquire lock
        if not self.tts_lock.acquire(blocking=False):
            return False
        
        def speech_thread():
            self.speaking = True
            try:
                print(f"🎤 {text}")
                
                # Try each TTS engine until one works
                success = False
                for engine_name, engine in self.tts_engines:
                    try:
                        if engine_name == 'sapi':
                            engine.Speak(text)
                            success = True
                            break
                        else:  # pyttsx3
                            engine.say(text)
                            engine.runAndWait()
                            success = True
                            break
                    except Exception as e:
                        print(f"⚠ TTS engine {engine_name} failed: {e}")
                        continue
                
                # Fallback to system commands
                if not success and self.system_tts_available:
                    self.speak_system(text)
                    success = True
                
                if success:
                    self.last_speech_time = time.time()
                
            except Exception as e:
                print(f"🎤 TTS Error: {e}")
            finally:
                self.speaking = False
                self.tts_lock.release()
        
        thread = threading.Thread(target=speech_thread, daemon=True)
        thread.start()
        return True
    
    def speak_system(self, text: str):
        """System-level TTS fallback"""
        try:
            system = platform.system()
            if system == "Windows":
                subprocess.Popen([
                    'powershell', '-Command',
                    f'Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak("{text}")'
                ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
            elif system == "Darwin":
                subprocess.Popen(['say', text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif system == "Linux":
                subprocess.Popen(['espeak', text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            print(f"⚠ System TTS failed: {e}")
    
    def process_frame_advanced(self, frame: np.ndarray) -> List[Detection]:
        """Advanced frame processing with tracking and filtering"""
        self.frame_count += 1
        
        try:
            # Run YOLO inference
            results = self.yolo_model(
                frame,
                conf=self.config['detection']['confidence'],
                iou=self.config['detection']['iou'],
                verbose=False
            )
            
            detections = []
            for result in results:
                if result.boxes is not None and len(result.boxes) > 0:
                    boxes = result.boxes.cpu().numpy()
                    
                    for i, box in enumerate(boxes):
                        class_id = int(box.cls[0])
                        class_name = self.yolo_model.names[class_id]
                        confidence = float(box.conf[0])
                        
                        if confidence > self.config['detection']['confidence']:
                            x1, y1, x2, y2 = map(int, box.xyxy[0])
                            
                            # Size filtering
                            bbox_area = (x2 - x1) * (y2 - y1)
                            frame_area = frame.shape[0] * frame.shape[1]
                            
                            if bbox_area / frame_area < self.config['detection']['min_size_ratio']:
                                continue
                            
                            # Calculate center
                            center_x = (x1 + x2) / 2
                            center_y = (y1 + y2) / 2
                            
                            # Classify object type
                            object_type = "dynamic" if class_name in ['person', 'car', 'bicycle', 'motorcycle'] else "static"
                            
                            detections.append(Detection(
                                id=len(detections),
                                class_name=class_name,
                                bbox=[x1, y1, x2, y2],
                                confidence=confidence,
                                track_id=i,
                                object_type=object_type,
                                center_x=center_x,
                                center_y=center_y
                            ))
            
            return detections
            
        except Exception as e:
            print(f"🔴 Processing error: {e}")
            return []
    
    def estimate_distance(self, detection: Detection, frame_height: int) -> float:
        """Improved distance estimation using similar triangles principle"""
        x1, y1, x2, y2 = detection.bbox
        
        # Use object height in pixels
        object_height_pixels = y2 - y1
        
        # Get real-world height for the object
        real_height = self.config['objects']['real_heights'].get(
            detection.class_name,
            self.config['objects']['real_heights']['default']
        )
        
        # Distance estimation using similar triangles: Distance = (Real_Height × Focal_Length) / Pixel_Height
        # Add small epsilon to prevent division by zero
        if object_height_pixels > 0:
            distance = (real_height * self.focal_length) / (object_height_pixels + 1e-6)
        else:
            distance = 10.0  # Default far distance
        
        # Apply practical bounds (0.3m to 15m)
        distance = max(0.3, min(distance, 15.0))
        
        return distance
    
    def calculate_threat_level(self, detection: Detection, frame_shape: Tuple) -> Dict:
        """Calculate comprehensive threat assessment with improved distance estimation"""
        # Fix frame shape unpacking
        if len(frame_shape) == 3:  # (height, width, channels)
            frame_height, frame_width, _ = frame_shape
        else:  # (height, width)
            frame_height, frame_width = frame_shape
            
        # Get improved distance estimate
        distance_estimate = self.estimate_distance(detection, frame_height)
        
        # Location analysis
        center_x = detection.center_x
        horizontal_position = center_x / frame_width
        
        # Zone classification based on distance (simplified to 3 zones)
        zones = self.config['navigation']['zones']
        
        if distance_estimate > zones['safe']:  # > 3 meters
            threat_level = "SAFE"
            color = (0, 255, 0)  # GREEN
            audio_cue = None
        elif distance_estimate > zones['caution']:  # 1.5-3 meters
            threat_level = "CAUTION"
            color = (0, 255, 255)  # YELLOW
            audio_cue = self.audio_center
        else:  # < 1.5 meters
            threat_level = "DANGER"
            color = (0, 0, 255)  # RED
            audio_cue = self.audio_urgent
        
        # Location classification
        if horizontal_position < 0.33:
            location = "LEFT"
        elif horizontal_position > 0.66:
            location = "RIGHT"
        else:
            location = "CENTER"
        
        return {
            'threat_level': threat_level,
            'location': location,
            'color': color,
            'audio_cue': audio_cue,
            'distance_estimate': distance_estimate
        }
    
    def generate_navigation_command(self, detections: List[Detection], threat_assessments: Dict) -> Optional[NavigationCommand]:
        """Generate intelligent navigation commands"""
        if not detections:
            return None
        
        # Find highest threat (closest dangerous object)
        highest_threat = None
        min_distance = float('inf')
        
        for detection in detections:
            threat_info = threat_assessments[detection.id]
            
            # Only consider CAUTION and DANGER level threats
            if threat_info['threat_level'] in ['CAUTION', 'DANGER']:
                distance = threat_info['distance_estimate']
                
                # Prioritize closer objects
                if distance < min_distance:
                    min_distance = distance
                    highest_threat = (detection, threat_info)
        
        if not highest_threat:
            return None
        
        detection, threat_info = highest_threat
        
        # Generate command based on location and threat
        location = threat_info['location']
        threat_level = threat_info['threat_level']
        distance = threat_info['distance_estimate']
        
        if threat_level == "DANGER":  # < 1.5 meters
            urgency = "urgent"
            if location == "LEFT":
                message = f"Danger! {detection.class_name} {distance:.1f} meters on left! Move right!"
                direction = "RIGHT"
            elif location == "RIGHT":
                message = f"Danger! {detection.class_name} {distance:.1f} meters on right! Move left!"
                direction = "LEFT"
            else:  # CENTER
                message = f"Stop! {detection.class_name} {distance:.1f} meters ahead!"
                direction = "STOP"
        else:  # CAUTION (1.5-3 meters)
            urgency = "normal"
            if location == "LEFT":
                message = f"{detection.class_name} on left, {distance:.1f} meters. Steer right."
                direction = "RIGHT"
            elif location == "RIGHT":
                message = f"{detection.class_name} on right, {distance:.1f} meters. Steer left."
                direction = "LEFT"
            else:  # CENTER
                message = f"{detection.class_name} ahead, {distance:.1f} meters. Proceed with caution."
                direction = "CAUTION"
        
        return NavigationCommand(
            direction=direction,
            urgency=urgency,
            message=message,
            obstacle_class=detection.class_name,
            obstacle_location=location
        )
    
    def execute_navigation(self, command: NavigationCommand):
        """Execute navigation command with audio-visual feedback"""
        if not command:
            return
        
        # Speak the command
        speech_sent = self.speak(command.message, command.urgency)
        
        # Play audio cue if speech was sent
        if speech_sent and self.audio_status == "ACTIVE":
            if command.direction == "RIGHT":
                self.audio_right.play()
            elif command.direction == "LEFT":
                self.audio_left.play()
            else:
                self.audio_center.play()
        
        # Log navigation
        self.navigation_history.append({
            'timestamp': datetime.now().isoformat(),
            'command': command.direction,
            'obstacle': command.obstacle_class,
            'urgency': command.urgency,
            'message': command.message
        })
        
        print(f"🧭 NAV: {command.message}")
    
    def draw_professional_overlay(self, frame: np.ndarray, detections: List[Detection], threat_assessments: Dict, command: Optional[NavigationCommand]) -> np.ndarray:
        """Draw visualization overlay with colored boxes around detected objects"""
        height, width = frame.shape[:2]
        overlay = frame.copy()
        
        # Draw colored boxes around detected objects
        for detection in detections:
            if detection.id in threat_assessments:
                threat_info = threat_assessments[detection.id]
                x1, y1, x2, y2 = detection.bbox
                
                # Draw thick colored border (RED, YELLOW, or GREEN based on distance)
                cv2.rectangle(overlay, (x1, y1), (x2, y2), threat_info['color'], 4)
                
                # Draw information label with distance
                label = f"{detection.class_name}"
                if self.config['display']['show_distance']:
                    label += f" {threat_info['distance_estimate']:.1f}m"
                if self.config['display']['show_confidence']:
                    label += f" {detection.confidence:.0%}"
                
                label_size = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)[0]
                
                # Label background (same color as border)
                cv2.rectangle(overlay, (x1, y1 - label_size[1] - 10), 
                            (x1 + label_size[0] + 10, y1), threat_info['color'], -1)
                
                # Label text (white)
                cv2.putText(overlay, label, (x1 + 5, y1 - 5), 
                          cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        # Draw navigation command
        if command:
            command_color = (0, 0, 255) if command.urgency == "urgent" else (0, 255, 255)
            cv2.putText(overlay, f"COMMAND: {command.direction}", (width//2 - 150, 40),
                      cv2.FONT_HERSHEY_SIMPLEX, 0.9, command_color, 3)
        
        # Draw minimal system status
        status_text = f"FPS: {self.fps:.1f} | Objects: {len(detections)} | Status: {self.safety_status}"
        cv2.putText(overlay, status_text, (10, 30),
                  cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        return overlay
    
    def update_performance_metrics(self):
        """Update FPS and performance metrics"""
        current_time = time.time()
        if current_time - self.last_fps_time >= 1.0:
            self.fps = self.frame_count / (current_time - self.last_fps_time)
            self.frame_count = 0
            self.last_fps_time = current_time
    
    def run_professional_navigation(self, video_source: int = 0):
        """Main professional navigation loop"""
        cap = cv2.VideoCapture(video_source)
        
        # Configure camera
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        cap.set(cv2.CAP_PROP_FPS, 30)
        
        if not cap.isOpened():
            print("❌ Error: Camera not accessible")
            return
        
        print("\n" + "="*60)
        print("🎯 PROFESSIONAL OBSTACLE NAVIGATION SYSTEM ACTIVATED")
        print("="*60)
        print("🚀 Features: AI Navigation • Spatial Audio • Distance Estimation")
        print("🎨 Display: GREEN (Safe >3m) • YELLOW (Caution 1.5-3m) • RED (Danger <1.5m)")
        print("🎮 Controls: Press 'Q' to quit • 'T' for voice test • 'S' for status")
        print("="*60 + "\n")
        
        last_navigation_time = 0
        navigation_cooldown = 2.0
        
        try:
            while True:
                ret, frame = cap.read()
                if not ret:
                    print("❌ Camera feed lost")
                    break
                
                # Update performance metrics
                self.update_performance_metrics()
                
                # Process frame
                detections = self.process_frame_advanced(frame)
                
                # Calculate threat assessments with improved distance estimation
                threat_assessments = {}
                for detection in detections:
                    threat_assessments[detection.id] = self.calculate_threat_level(detection, frame.shape)
                
                # Generate navigation command (with cooldown)
                current_time = time.time()
                command = None
                if current_time - last_navigation_time >= navigation_cooldown:
                    command = self.generate_navigation_command(detections, threat_assessments)
                    if command:
                        self.execute_navigation(command)
                        last_navigation_time = current_time
                
                # Update safety status
                if detections:
                    threat_levels = [assess['threat_level'] for assess in threat_assessments.values()]
                    if 'DANGER' in threat_levels:
                        self.safety_status = "DANGER"
                    elif 'CAUTION' in threat_levels:
                        self.safety_status = "CAUTION"
                    else:
                        self.safety_status = "SAFE"
                else:
                    self.safety_status = "CLEAR"
                
                # Draw simplified overlay
                display_frame = self.draw_professional_overlay(frame, detections, threat_assessments, command)
                
                # Display
                cv2.imshow('Professional Obstacle Navigation', display_frame)
                
                # Handle input
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    break
                elif key == ord('t'):
                    self.speak("System check. All systems operational. Navigation ready.")
                elif key == ord('s'):
                    status_msg = f"Status: {self.safety_status}. Objects: {len(detections)}. FPS: {self.fps:.1f}"
                    print(f"📊 {status_msg}")
                    self.speak(status_msg)
                
        except KeyboardInterrupt:
            print("\n⚠ Navigation interrupted by user")
        except Exception as e:
            print(f"🔴 Unexpected error: {e}")
        finally:
            cap.release()
            cv2.destroyAllWindows()
            print("✅ Professional Navigation System Shutdown Complete")

if __name__ == "__main__":
    navigator = ProfessionalObstacleNavigator()
    navigator.run_professional_navigation()