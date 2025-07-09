import tkinter as tk
from tkinter import ttk, messagebox
import datetime
import time
import threading
import pyautogui
import sys
import socket
import os
import csv
from pathlib import Path
from PIL import Image, ImageTk, ImageDraw


class ScreenOverlay:
    def __init__(self, parent_app, screenshot, button_type="START"):
        self.parent_app = parent_app
        self.screenshot = screenshot
        self.button_type = button_type
        self.selected_position = None

        # Create fullscreen overlay window
        self.overlay = tk.Toplevel()
        emoji = "🟢" if button_type == "START" else "🔴"
        self.overlay.title(f"Select {emoji} {button_type} Click Position")
        self.overlay.configure(bg="black", cursor="crosshair")

        # Make it fullscreen and topmost
        self.overlay.attributes('-fullscreen', True)
        self.overlay.attributes('-topmost', True)
        self.overlay.focus_force()

        # Convert screenshot to PhotoImage
        self.photo = ImageTk.PhotoImage(screenshot)

        # Create label with screenshot
        self.screen_label = tk.Label(self.overlay, image=self.photo, cursor="crosshair")
        self.screen_label.pack(fill="both", expand=True)

        # Instructions overlay with button type
        instruction_frame = tk.Frame(self.overlay, bg="yellow", relief="raised", bd=3)
        instruction_frame.place(x=20, y=20)

        instructions = tk.Label(instruction_frame,
                                text=f"Click where you want the {emoji} {button_type} button click to happen\nPress ESC to cancel",
                                font=("Arial", 14, "bold"), bg="yellow", fg="black", padx=10, pady=5)
        instructions.pack()

        # Bind events
        self.screen_label.bind("<Button-1>", self.on_click)
        self.overlay.bind("<KeyPress-Escape>", self.cancel)
        self.overlay.bind("<KeyPress>", self.on_key)

        # Focus for keyboard events
        self.overlay.focus_set()

    def on_click(self, event):
        # Get the actual screen coordinates
        self.selected_position = (event.x_root, event.y_root)

        # Visual feedback - draw crosshair on screenshot
        self.draw_crosshair(event.x, event.y)

        # Show confirmation dialog
        self.overlay.after(100, self.confirm_selection)

    def draw_crosshair(self, x, y):
        # Create a copy of screenshot with crosshair
        marked_image = self.screenshot.copy()
        draw = ImageDraw.Draw(marked_image)

        # Choose color based on button type
        color = "green" if self.button_type == "START" else "red"

        # Draw crosshair
        size = 20
        thickness = 3

        # Colored crosshair
        draw.line([x - size, y, x + size, y], fill=color, width=thickness)
        draw.line([x, y - size, x, y + size], fill=color, width=thickness)

        # White outline for visibility
        draw.line([x - size - 1, y - 1, x + size + 1, y - 1], fill="white", width=1)
        draw.line([x - size - 1, y + 1, x + size + 1, y + 1], fill="white", width=1)
        draw.line([x - 1, y - size - 1, x - 1, y + size + 1], fill="white", width=1)
        draw.line([x + 1, y - size - 1, x + 1, y + size + 1], fill="white", width=1)

        # Draw circle around point
        circle_size = 8
        draw.ellipse([x - circle_size, y - circle_size, x + circle_size, y + circle_size],
                     outline=color, width=2)
        draw.ellipse([x - circle_size - 1, y - circle_size - 1, x + circle_size + 1, y + circle_size + 1],
                     outline="white", width=1)

        # Update display
        self.photo = ImageTk.PhotoImage(marked_image)
        self.screen_label.config(image=self.photo)

    def confirm_selection(self):
        emoji = "🟢" if self.button_type == "START" else "🔴"
        result = messagebox.askyesno("Confirm Position",
                                     f"{emoji} {self.button_type} click position selected: {self.selected_position}\n\n"
                                     f"Use this position for {self.button_type} button clicks?",
                                     parent=self.overlay)

        if result:
            self.parent_app.set_click_position(self.selected_position, self.button_type)
            self.close()
        else:
            # Reset and allow new selection
            self.photo = ImageTk.PhotoImage(self.screenshot)
            self.screen_label.config(image=self.photo)
            self.selected_position = None

    def on_key(self, event):
        if event.keysym == "Escape":
            self.cancel(event)

    def cancel(self, event=None):
        self.close()

    def close(self):
        self.overlay.destroy()


class UDPTriggeredClickTimerWithLogging:
    def __init__(self, root):
        self.root = root
        self.root.title("UDP Triggered Click Timer with Session Logging")
        self.root.geometry("520x1000")
        self.root.configure(bg="#f0f0f0")
        self.root.resizable(True, True)

        # Set window icon - handle both local and PyInstaller
        self.set_window_icon()

        # Initialize variables
        self.start_click_position = None
        self.stop_click_position = None
        self.udp_listening = False
        self.udp_socket = None
        self.udp_thread = None
        self.cancel_event = threading.Event()

        # UDP settings
        self.udp_port = 9999
        self.last_trigger_time = None
        self.events_received = 0

        # SESSION LOGGING - NEW FUNCTIONALITY
        self.current_session = None
        self.session_logs = []
        self.log_directory = str(Path.home() / "SpinView_Click_Logs")

        # Timing accuracy - capture timestamps as close to click as possible
        self.high_precision_timing = True

        # Auto-click state
        self.auto_click_enabled = False

        # Disable pyautogui failsafe
        pyautogui.FAILSAFE = False

        self.create_widgets()
        self.update_displays()
        self.ensure_log_directory()

    def ensure_log_directory(self):
        """Create log directory if it doesn't exist"""
        try:
            os.makedirs(self.log_directory, exist_ok=True)
            print(f"📁 Session log directory: {self.log_directory}")
        except Exception as e:
            print(f"❌ Error creating log directory: {e}")

    def set_window_icon(self):
        """Set window icon for both local and PyInstaller environments"""
        try:
            # Check if running as PyInstaller executable
            if getattr(sys, 'frozen', False):
                try:
                    icon_path = os.path.join(sys._MEIPASS, "mouse.ico")
                    if os.path.exists(icon_path):
                        self.root.iconbitmap(icon_path)
                        print(f"🖱️ Icon loaded from PyInstaller bundle: {icon_path}")
                        return
                except:
                    pass

                try:
                    self.root.iconbitmap(default=sys.executable)
                    print("🖱️ Icon loaded from executable")
                    return
                except:
                    pass
            else:
                if os.path.exists("mouse.ico"):
                    self.root.iconbitmap("mouse.ico")
                    print("🖱️ Icon: mouse.ico loaded from local file")
                    return

            print("⚠️ Icon not found - using default")

        except Exception as e:
            print(f"⚠️ Icon loading error: {e}")

    def create_widgets(self):
        # Title with mouse icon reference
        title_label = tk.Label(self.root, text="🖱️ UDP Click Timer with Session Logging",
                               font=("Arial", 14, "bold"), bg="#f0f0f0", fg="#333")
        title_label.pack(pady=8)

        # Current time display
        self.current_time_label = tk.Label(self.root, text="", font=("Arial", 10),
                                           bg="#f0f0f0", fg="#666")
        self.current_time_label.pack(pady=2)

        # UDP Status Section
        self.create_udp_status()

        # Click position setup
        self.create_position_setup()

        # Auto-click controls
        self.create_auto_click_controls()

        # SESSION LOGGING SECTION - NEW
        self.create_session_logging_section()

        # Status and manual controls
        self.create_status_controls()

    def create_udp_status(self):
        # UDP Status frame
        udp_frame = tk.LabelFrame(self.root, text="Instron UDP Trigger",
                                  font=("Arial", 10, "bold"), bg="#f0f0f0",
                                  padx=8, pady=8)
        udp_frame.pack(pady=8, padx=15, fill="x")

        # UDP listening controls
        udp_controls = tk.Frame(udp_frame, bg="#f0f0f0")
        udp_controls.pack(pady=5, fill="x")

        self.udp_button = tk.Button(udp_controls,
                                    text="🔴 Start UDP Listening",
                                    command=self.toggle_udp_listening,
                                    bg="#4CAF50", fg="white",
                                    font=("Arial", 10, "bold"),
                                    height=1, cursor="hand2", width=20)
        self.udp_button.pack(side=tk.LEFT, padx=5)

        tk.Button(udp_controls, text="🧪 Test",
                  command=self.test_udp_receiver,
                  bg="#FF9800", fg="white",
                  font=("Arial", 9), width=8).pack(side=tk.RIGHT, padx=5)

        # UDP status display
        self.udp_status_label = tk.Label(udp_frame, text="❌ Not listening for UDP triggers",
                                         bg="#f0f0f0", fg="#f44336",
                                         font=("Arial", 9), wraplength=400)
        self.udp_status_label.pack(pady=3)

        # Event statistics
        self.events_label = tk.Label(udp_frame, text="Events received: 0",
                                     bg="#f0f0f0", fg="#666",
                                     font=("Arial", 8))
        self.events_label.pack(pady=2)

    def create_position_setup(self):
        # Dual position setup frame
        pos_frame = tk.LabelFrame(self.root, text="Click Positions (START & STOP)",
                                  font=("Arial", 10, "bold"), bg="#f0f0f0",
                                  padx=8, pady=8)
        pos_frame.pack(pady=8, padx=15, fill="x")

        # START position setup
        start_frame = tk.LabelFrame(pos_frame, text="🟢 START Button Position",
                                    font=("Arial", 9, "bold"), bg="#f0f0f0", fg="#4CAF50",
                                    padx=5, pady=5)
        start_frame.pack(pady=5, fill="x")

        # START position buttons
        start_buttons = tk.Frame(start_frame, bg="#f0f0f0")
        start_buttons.pack(pady=3, fill="x")

        tk.Button(start_buttons, text="📸 Screen Overlay",
                  command=lambda: self.show_screen_overlay("START"),
                  bg="#4CAF50", fg="white", font=("Arial", 9), width=15).pack(side=tk.LEFT, padx=2)

        tk.Button(start_buttons, text="Manual",
                  command=lambda: self.manual_position_entry("START"),
                  bg="#4CAF50", fg="white", font=("Arial", 8), width=8).pack(side=tk.LEFT, padx=2)

        self.start_test_button = tk.Button(start_buttons, text="🎯 Test",
                                           command=lambda: self.test_click("START"),
                                           bg="#FF9800", fg="white", font=("Arial", 8), width=8,
                                           state="disabled")
        self.start_test_button.pack(side=tk.RIGHT, padx=2)

        # START position display
        self.start_position_label = tk.Label(start_frame, text="❌ No START position set",
                                             bg="#f0f0f0", fg="#f44336",
                                             font=("Arial", 9), wraplength=400)
        self.start_position_label.pack(pady=2)

        # STOP position setup
        stop_frame = tk.LabelFrame(pos_frame, text="🔴 STOP Button Position",
                                   font=("Arial", 9, "bold"), bg="#f0f0f0", fg="#f44336",
                                   padx=5, pady=5)
        stop_frame.pack(pady=5, fill="x")

        # STOP position buttons
        stop_buttons = tk.Frame(stop_frame, bg="#f0f0f0")
        stop_buttons.pack(pady=3, fill="x")

        tk.Button(stop_buttons, text="📸 Screen Overlay",
                  command=lambda: self.show_screen_overlay("STOP"),
                  bg="#f44336", fg="white", font=("Arial", 9), width=15).pack(side=tk.LEFT, padx=2)

        tk.Button(stop_buttons, text="Manual",
                  command=lambda: self.manual_position_entry("STOP"),
                  bg="#f44336", fg="white", font=("Arial", 8), width=8).pack(side=tk.LEFT, padx=2)

        self.stop_test_button = tk.Button(stop_buttons, text="🎯 Test",
                                          command=lambda: self.test_click("STOP"),
                                          bg="#FF9800", fg="white", font=("Arial", 8), width=8,
                                          state="disabled")
        self.stop_test_button.pack(side=tk.RIGHT, padx=2)

        # STOP position display
        self.stop_position_label = tk.Label(stop_frame, text="❌ No STOP position set",
                                            bg="#f0f0f0", fg="#f44336",
                                            font=("Arial", 9), wraplength=400)
        self.stop_position_label.pack(pady=2)

    def create_auto_click_controls(self):
        # Auto-click configuration
        auto_frame = tk.LabelFrame(self.root, text="Auto-Click Configuration",
                                   font=("Arial", 10, "bold"), bg="#f0f0f0",
                                   padx=8, pady=8)
        auto_frame.pack(pady=8, padx=15, fill="x")

        # Auto-click options
        options_frame = tk.Frame(auto_frame, bg="#f0f0f0")
        options_frame.pack(pady=5, fill="x")

        tk.Label(options_frame, text="Auto-click mode:",
                 bg="#f0f0f0", font=("Arial", 9, "bold")).pack(anchor="w")

        self.auto_mode_var = tk.StringVar(value="BOTH")

        tk.Radiobutton(options_frame, text="🟢 START events only",
                       variable=self.auto_mode_var, value="START",
                       bg="#f0f0f0", font=("Arial", 9)).pack(anchor="w", padx=20)

        tk.Radiobutton(options_frame, text="🔴 STOP events only",
                       variable=self.auto_mode_var, value="STOP",
                       bg="#f0f0f0", font=("Arial", 9)).pack(anchor="w", padx=20)

        tk.Radiobutton(options_frame, text="🟢🔴 Both START and STOP",
                       variable=self.auto_mode_var, value="BOTH",
                       bg="#f0f0f0", font=("Arial", 9)).pack(anchor="w", padx=20)

        # Enable/disable auto-click
        self.auto_click_button = tk.Button(auto_frame,
                                           text="🔴 Enable Auto-Click",
                                           command=self.toggle_auto_click,
                                           bg="#4CAF50", fg="white",
                                           font=("Arial", 10, "bold"),
                                           height=1, cursor="hand2",
                                           state="disabled")
        self.auto_click_button.pack(pady=5, fill="x")

        # Auto-click status
        self.auto_status_label = tk.Label(auto_frame, text="Auto-click disabled",
                                          bg="#f0f0f0", fg="#666",
                                          font=("Arial", 9))
        self.auto_status_label.pack(pady=2)

    def create_session_logging_section(self):
        """NEW: Session logging functionality"""
        # Session logging frame
        log_frame = tk.LabelFrame(self.root, text="📊 Session Logging",
                                  font=("Arial", 10, "bold"), bg="#f0f0f0",
                                  padx=8, pady=8)
        log_frame.pack(pady=8, padx=15, fill="both", expand=True)

        # Current session status
        session_status_frame = tk.Frame(log_frame, bg="#f0f0f0")
        session_status_frame.pack(pady=5, fill="x")

        tk.Label(session_status_frame, text="Current Session:",
                 bg="#f0f0f0", font=("Arial", 9, "bold")).pack(side=tk.LEFT)

        self.current_session_label = tk.Label(session_status_frame, text="No active session",
                                              bg="#f0f0f0", fg="#666", font=("Arial", 9))
        self.current_session_label.pack(side=tk.LEFT, padx=10)

        # Session controls
        controls_frame = tk.Frame(log_frame, bg="#f0f0f0")
        controls_frame.pack(pady=5, fill="x")

        tk.Button(controls_frame, text="📁 Export CSV",
                  command=self.export_session_logs_csv,
                  bg="#2196F3", fg="white", font=("Arial", 9), width=10).pack(side=tk.LEFT, padx=2)

        tk.Button(controls_frame, text="📄 Export TXT",
                  command=self.export_session_logs_txt,
                  bg="#4CAF50", fg="white", font=("Arial", 9), width=10).pack(side=tk.LEFT, padx=2)

        tk.Button(controls_frame, text="🗑️ Clear Logs",
                  command=self.clear_session_logs,
                  bg="#f44336", fg="white", font=("Arial", 9), width=10).pack(side=tk.LEFT, padx=2)

        tk.Button(controls_frame, text="📋 View Details",
                  command=self.show_session_details,
                  bg="#FF9800", fg="white", font=("Arial", 9), width=10).pack(side=tk.LEFT, padx=2)

        self.session_count_label = tk.Label(controls_frame, text="Sessions: 0",
                                            bg="#f0f0f0", fg="#666", font=("Arial", 9))
        self.session_count_label.pack(side=tk.RIGHT, padx=5)

        # Recent sessions list
        sessions_frame = tk.Frame(log_frame, bg="#f0f0f0")
        sessions_frame.pack(pady=5, fill="both", expand=True)

        tk.Label(sessions_frame, text="Recent Sessions:",
                 bg="#f0f0f0", font=("Arial", 9, "bold")).pack(anchor="w")

        # Scrollable session list
        list_container = tk.Frame(sessions_frame, bg="#f0f0f0")
        list_container.pack(fill="both", expand=True)

        scrollbar = tk.Scrollbar(list_container)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.session_listbox = tk.Listbox(list_container, yscrollcommand=scrollbar.set,
                                          font=("Courier", 9), height=6)
        self.session_listbox.pack(side=tk.LEFT, fill="both", expand=True)
        scrollbar.config(command=self.session_listbox.yview)

    def create_status_controls(self):
        # Status display
        self.status_label = tk.Label(self.root, text="Ready - Set START/STOP positions and start UDP listening",
                                     fg="#FF9800", font=("Arial", 9, "bold"),
                                     bg="#f0f0f0", wraplength=450)
        self.status_label.pack(pady=2)

        # Last event display
        self.last_event_label = tk.Label(self.root, text="",
                                         font=("Arial", 12, "bold"),
                                         bg="#f0f0f0", fg="#4CAF50", height=1)
        self.last_event_label.pack(pady=2)

        # Manual click buttons
        manual_frame = tk.Frame(self.root, bg="#f0f0f0")
        manual_frame.pack(pady=5)

        self.manual_start_button = tk.Button(manual_frame, text="🟢 Manual START Click",
                                             command=lambda: self.manual_click("START"),
                                             bg="#4CAF50", fg="white",
                                             font=("Arial", 9, "bold"),
                                             width=18, height=2,
                                             state="disabled", cursor="hand2")
        self.manual_start_button.pack(side=tk.LEFT, padx=5)

        self.manual_stop_button = tk.Button(manual_frame, text="🔴 Manual STOP Click",
                                            command=lambda: self.manual_click("STOP"),
                                            bg="#f44336", fg="white",
                                            font=("Arial", 9, "bold"),
                                            width=18, height=2,
                                            state="disabled", cursor="hand2")
        self.manual_stop_button.pack(side=tk.LEFT, padx=5)

    # ==================== SESSION LOGGING METHODS ====================

    def start_new_session(self, trigger_type="UDP"):
        """Start a new session when START click happens"""
        if self.current_session:
            # Force-close previous session if it wasn't properly ended
            print("⚠️ Warning: Starting new session while previous was active")
            self.end_current_session(trigger_type="FORCE_END")

        # Capture timestamp as close to click time as possible
        precise_timestamp = datetime.datetime.now()

        self.current_session = {
            'session_id': len(self.session_logs) + 1,
            'start_time': precise_timestamp,
            'start_timestamp_str': precise_timestamp.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3],
            'start_trigger_type': trigger_type,
            'udp_events_received': self.events_received
        }

        # Update UI with millisecond precision
        start_time_str = precise_timestamp.strftime('%H:%M:%S.%f')[:-3]  # Millisecond precision
        self.current_session_label.config(
            text=f"Session #{self.current_session['session_id']} - Started: {start_time_str}",
            fg="#4CAF50")

        print(f"📊 Session #{self.current_session['session_id']} STARTED at {start_time_str} (trigger: {trigger_type})")

    def end_current_session(self, trigger_type="UDP"):
        """End current session when STOP click happens"""
        if not self.current_session:
            print("⚠️ Warning: No active session to end")
            return

        # Capture timestamp as close to click time as possible
        precise_timestamp = datetime.datetime.now()

        # Complete session data
        self.current_session['end_time'] = precise_timestamp
        self.current_session['end_timestamp_str'] = precise_timestamp.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
        self.current_session['end_trigger_type'] = trigger_type

        # Calculate duration with high precision
        duration = precise_timestamp - self.current_session['start_time']
        self.current_session['duration_seconds'] = duration.total_seconds()
        self.current_session['duration_formatted'] = self.format_duration(duration.total_seconds())

        # Add metadata
        self.current_session['total_udp_events'] = self.events_received
        self.current_session['click_positions'] = {
            'start_position': self.start_click_position,
            'stop_position': self.stop_click_position
        }

        # Add to session logs
        self.session_logs.append(self.current_session.copy())

        # Update UI with millisecond precision
        end_time_str = precise_timestamp.strftime('%H:%M:%S.%f')[:-3]  # Millisecond precision
        self.current_session_label.config(text="No active session", fg="#666")

        print(
            f"📊 Session #{self.current_session['session_id']} ENDED at {end_time_str} - Duration: {self.current_session['duration_formatted']}")

        # Auto-save session log
        self.auto_save_session_log()

        # Update displays
        self.update_session_list()

        # Clear current session
        self.current_session = None

    def format_duration(self, seconds):
        """Format duration in seconds to readable format"""
        if seconds < 60:
            return f"{seconds:.2f}s"
        elif seconds < 3600:
            minutes = int(seconds // 60)
            remaining_seconds = seconds % 60
            return f"{minutes}m {remaining_seconds:.1f}s"
        else:
            hours = int(seconds // 3600)
            minutes = int((seconds % 3600) // 60)
            remaining_seconds = seconds % 60
            return f"{hours}h {minutes}m {remaining_seconds:.0f}s"

    def update_session_list(self):
        """Update the session list display with millisecond precision"""
        self.session_listbox.delete(0, tk.END)

        # Show most recent sessions first
        for session in reversed(self.session_logs[-10:]):  # Show last 10 sessions
            # Use millisecond precision timestamp
            start_time_ms = session['start_time'].strftime('%H:%M:%S.%f')[:-3]  # Just time part with milliseconds
            duration = session.get('duration_formatted', 'Active')
            session_id = session['session_id']

            list_text = f"#{session_id:2d} | {start_time_ms} | {duration:>10}"
            self.session_listbox.insert(0, list_text)

        self.session_count_label.config(text=f"Sessions: {len(self.session_logs)}")

    def auto_save_session_log(self):
        """Automatically save session log after each session (both CSV and TXT)"""
        try:
            timestamp = datetime.datetime.now().strftime('%Y%m%d')
            
            # Save CSV file
            csv_filename = f"spinview_click_sessions_{timestamp}.csv"
            csv_filepath = os.path.join(self.log_directory, csv_filename)
            
            # Save TXT file
            txt_filename = f"spinview_click_sessions_{timestamp}.txt"
            txt_filepath = os.path.join(self.log_directory, txt_filename)

            # Auto-save CSV
            self._auto_save_csv(csv_filepath)
            
            # Auto-save TXT
            self._auto_save_txt(txt_filepath)

            print(f"💾 Session auto-saved to CSV: {csv_filepath}")
            print(f"💾 Session auto-saved to TXT: {txt_filepath}")

        except Exception as e:
            print(f"❌ Auto-save failed: {e}")

    def _auto_save_csv(self, filepath):
        """Auto-save CSV with millisecond precision"""
        file_exists = os.path.exists(filepath)

        with open(filepath, 'a', newline='', encoding='utf-8') as csvfile:
            fieldnames = ['session_id', 'start_timestamp_milliseconds', 'end_timestamp_milliseconds', 'duration_seconds',
                          'duration_formatted', 'start_trigger', 'end_trigger', 'start_position_x',
                          'start_position_y', 'stop_position_x', 'stop_position_y', 'total_udp_events']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            # Write header only if file is new
            if not file_exists:
                writer.writeheader()

            # Write the most recent session
            if self.session_logs:
                latest_session = self.session_logs[-1]
                start_pos = latest_session['click_positions']['start_position'] or (0, 0)
                stop_pos = latest_session['click_positions']['stop_position'] or (0, 0)

                # Use full millisecond precision timestamps
                start_timestamp_ms = latest_session['start_time'].strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
                end_timestamp_ms = latest_session.get('end_time', datetime.datetime.now()).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]

                writer.writerow({
                    'session_id': latest_session['session_id'],
                    'start_timestamp_milliseconds': start_timestamp_ms,
                    'end_timestamp_milliseconds': end_timestamp_ms,
                    'duration_seconds': latest_session.get('duration_seconds', 0),
                    'duration_formatted': latest_session.get('duration_formatted', ''),
                    'start_trigger': latest_session['start_trigger_type'],
                    'end_trigger': latest_session.get('end_trigger_type', ''),
                    'start_position_x': start_pos[0],
                    'start_position_y': start_pos[1],
                    'stop_position_x': stop_pos[0],
                    'stop_position_y': stop_pos[1],
                    'total_udp_events': latest_session['total_udp_events']
                })

    def _auto_save_txt(self, filepath):
        """Auto-save TXT with millisecond precision (append mode)"""
        file_exists = os.path.exists(filepath)
        
        with open(filepath, 'a', encoding='utf-8') as txtfile:
            # Write header only if file is new
            if not file_exists:
                txtfile.write("SPINVIEW CLICK TIMER DAILY SESSION LOG\n")
                txtfile.write("=" * 50 + "\n")
                txtfile.write(f"Log Date: {datetime.datetime.now().strftime('%Y-%m-%d')}\n")
                txtfile.write(f"Log Directory: {self.log_directory}\n\n")

            # Write the most recent session
            if self.session_logs:
                latest_session = self.session_logs[-1]
                start_pos = latest_session['click_positions']['start_position'] or (0, 0)
                stop_pos = latest_session['click_positions']['stop_position'] or (0, 0)
                
                # Use full millisecond precision timestamps
                start_timestamp_ms = latest_session['start_time'].strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
                end_timestamp_ms = latest_session.get('end_time', datetime.datetime.now()).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]

                txtfile.write(f"Session #{latest_session['session_id']} - {datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]}:\n")
                txtfile.write(f"  🟢 START: {start_timestamp_ms} ({latest_session['start_trigger_type']}) at {start_pos}\n")
                txtfile.write(f"  🔴 END:   {end_timestamp_ms} ({latest_session.get('end_trigger_type', 'N/A')}) at {stop_pos}\n")
                txtfile.write(f"  ⏱️  Duration: {latest_session.get('duration_formatted', 'N/A')} ({latest_session.get('duration_seconds', 0):.3f}s)\n")
                txtfile.write(f"  📡 UDP Events: {latest_session['total_udp_events']}\n")
                txtfile.write("-" * 50 + "\n")

    def export_session_logs_csv(self):
        """Export all session logs to CSV with millisecond precision"""
        if not self.session_logs:
            messagebox.showinfo("No Data", "No sessions to export!")
            return

        try:
            timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"spinview_click_sessions_export_{timestamp}.csv"
            filepath = os.path.join(self.log_directory, filename)

            with open(filepath, 'w', newline='', encoding='utf-8') as csvfile:
                fieldnames = ['session_id', 'start_timestamp_milliseconds', 'end_timestamp_milliseconds', 'duration_seconds',
                              'duration_formatted', 'start_trigger', 'end_trigger', 'start_position_x',
                              'start_position_y', 'stop_position_x', 'stop_position_y', 'total_udp_events']
                writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

                writer.writeheader()
                for session in self.session_logs:
                    start_pos = session['click_positions']['start_position'] or (0, 0)
                    stop_pos = session['click_positions']['stop_position'] or (0, 0)

                    # Use full millisecond precision timestamps
                    start_timestamp_ms = session['start_time'].strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
                    end_timestamp_ms = session.get('end_time', datetime.datetime.now()).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]

                    writer.writerow({
                        'session_id': session['session_id'],
                        'start_timestamp_milliseconds': start_timestamp_ms,
                        'end_timestamp_milliseconds': end_timestamp_ms,
                        'duration_seconds': session.get('duration_seconds', 0),
                        'duration_formatted': session.get('duration_formatted', ''),
                        'start_trigger': session['start_trigger_type'],
                        'end_trigger': session.get('end_trigger_type', ''),
                        'start_position_x': start_pos[0],
                        'start_position_y': start_pos[1],
                        'stop_position_x': stop_pos[0],
                        'stop_position_y': stop_pos[1],
                        'total_udp_events': session['total_udp_events']
                    })

            messagebox.showinfo("Export Complete", f"CSV sessions exported to:\n{filepath}")
            print(f"📊 CSV export completed: {filepath}")

        except Exception as e:
            messagebox.showerror("Export Error", f"Failed to export CSV sessions: {str(e)}")

    def export_session_logs_txt(self):
        """Export all session logs to TXT format (human readable) with millisecond precision"""
        if not self.session_logs:
            messagebox.showinfo("No Data", "No sessions to export!")
            return

        try:
            timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"spinview_click_sessions_export_{timestamp}.txt"
            filepath = os.path.join(self.log_directory, filename)

            with open(filepath, 'w', encoding='utf-8') as txtfile:
                txtfile.write("SPINVIEW CLICK TIMER SESSION SUMMARY\n")
                txtfile.write("=" * 50 + "\n")
                txtfile.write(f"Export Date: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]}\n")
                txtfile.write(f"Total Sessions: {len(self.session_logs)}\n")
                txtfile.write(f"UDP Events Received: {self.events_received}\n\n")

                # Calculate summary statistics
                total_duration = sum(s.get('duration_seconds', 0) for s in self.session_logs)
                avg_duration = total_duration / len(self.session_logs) if self.session_logs else 0
                
                txtfile.write(f"Summary Statistics:\n")
                txtfile.write(f"  Total Recording Time: {self.format_duration(total_duration)}\n")
                txtfile.write(f"  Average Session Duration: {self.format_duration(avg_duration)}\n")
                txtfile.write(f"  Log Directory: {self.log_directory}\n\n")

                txtfile.write("DETAILED SESSION LIST:\n")
                txtfile.write("=" * 50 + "\n")

                for session in self.session_logs:
                    start_pos = session['click_positions']['start_position'] or (0, 0)
                    stop_pos = session['click_positions']['stop_position'] or (0, 0)
                    
                    # Use full millisecond precision timestamps
                    start_timestamp_ms = session['start_time'].strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
                    end_timestamp_ms = session.get('end_time', datetime.datetime.now()).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]

                    txtfile.write(f"Session #{session['session_id']}:\n")
                    txtfile.write(f"  Start: {start_timestamp_ms} ({session['start_trigger_type']})\n")
                    txtfile.write(f"  End:   {end_timestamp_ms} ({session.get('end_trigger_type', 'N/A')})\n")
                    txtfile.write(f"  Duration: {session.get('duration_formatted', 'N/A')} ({session.get('duration_seconds', 0):.3f} seconds)\n")
                    txtfile.write(f"  Click Positions:\n")
                    txtfile.write(f"    🟢 START: {start_pos}\n")
                    txtfile.write(f"    🔴 STOP:  {stop_pos}\n")
                    txtfile.write(f"  UDP Events During Session: {session['total_udp_events']}\n")
                    txtfile.write("-" * 50 + "\n")

            messagebox.showinfo("Export Complete", f"TXT sessions exported to:\n{filepath}")
            print(f"📄 TXT export completed: {filepath}")

        except Exception as e:
            messagebox.showerror("Export Error", f"Failed to export TXT sessions: {str(e)}")

    def clear_session_logs(self):
        """Clear all session logs"""
        if not self.session_logs:
            messagebox.showinfo("No Data", "No sessions to clear!")
            return

        result = messagebox.askyesno("Clear Logs",
                                     f"Are you sure you want to clear all {len(self.session_logs)} sessions?\n\n"
                                     "This action cannot be undone. Consider exporting first.")
        if result:
            self.session_logs.clear()
            self.current_session = None
            self.update_session_list()
            self.current_session_label.config(text="No active session", fg="#666")
            messagebox.showinfo("Cleared", "All session logs have been cleared.")

    def show_session_details(self):
        """Show detailed session information"""
        if not self.session_logs:
            messagebox.showinfo("No Data", "No sessions recorded yet!")
            return

        # Create details window
        details_window = tk.Toplevel(self.root)
        details_window.title("Session Details")
        details_window.geometry("700x500")
        details_window.configure(bg="#f0f0f0")

        # Session summary
        summary_frame = tk.Frame(details_window, bg="#f0f0f0")
        summary_frame.pack(pady=10, padx=10, fill="x")

        total_sessions = len(self.session_logs)
        total_duration = sum(s.get('duration_seconds', 0) for s in self.session_logs)
        avg_duration = total_duration / total_sessions if total_sessions > 0 else 0

        tk.Label(summary_frame, text="📊 Session Summary",
                 font=("Arial", 14, "bold"), bg="#f0f0f0").pack()

        summary_text = f"""
Total Sessions: {total_sessions}
Total Recording Time: {self.format_duration(total_duration)}
Average Session Duration: {self.format_duration(avg_duration)}
UDP Events Received: {self.events_received}
        """

        tk.Label(summary_frame, text=summary_text,
                 font=("Arial", 10), bg="#f0f0f0", justify="left").pack()

        # Detailed session list
        tk.Label(details_window, text="📋 Detailed Session List",
                 font=("Arial", 12, "bold"), bg="#f0f0f0").pack(pady=(10, 5))

        # Create text widget with scrollbar for detailed view
        text_frame = tk.Frame(details_window)
        text_frame.pack(pady=5, padx=10, fill="both", expand=True)

        scrollbar = tk.Scrollbar(text_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        text_widget = tk.Text(text_frame, yscrollcommand=scrollbar.set,
                              font=("Courier", 9), wrap=tk.WORD)
        text_widget.pack(side=tk.LEFT, fill="both", expand=True)
        scrollbar.config(command=text_widget.yview)

        # Populate with session details (with millisecond precision)
        for session in self.session_logs:
            # Use full millisecond precision timestamps
            start_timestamp_ms = session['start_time'].strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
            end_timestamp_ms = session.get('end_time', datetime.datetime.now()).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
            
            session_text = f"""
Session #{session['session_id']}:
  🟢 Start: {start_timestamp_ms} ({session['start_trigger_type']})
  🔴 End:   {end_timestamp_ms} ({session.get('end_trigger_type', 'N/A')})
  ⏱️  Duration: {session.get('duration_formatted', 'N/A')} ({session.get('duration_seconds', 0):.3f}s)
  🖱️  Click Positions: START{session['click_positions']['start_position']} STOP{session['click_positions']['stop_position']}
  📡 UDP Events: {session['total_udp_events']}
{'=' * 60}
"""
            text_widget.insert(tk.END, session_text)

        text_widget.config(state=tk.DISABLED)  # Make read-only

    # ==================== MODIFIED CLICK METHODS WITH LOGGING ====================

    def perform_auto_click(self, event_type):
        """Perform automatic click based on UDP trigger WITH SESSION LOGGING"""
        position = None

        if event_type == "START":
            position = self.start_click_position
        elif event_type == "STOP":
            position = self.stop_click_position

        if not position:
            print(f"❌ Auto-click failed: No {event_type} position set")
            return

        try:
            # CAPTURE TIMESTAMP BEFORE CLICK FOR MAXIMUM ACCURACY
            pre_click_timestamp = datetime.datetime.now()

            # Perform the click
            pyautogui.click(position[0], position[1])

            # CAPTURE TIMESTAMP AFTER CLICK
            post_click_timestamp = datetime.datetime.now()

            # Calculate click execution time
            click_duration = (post_click_timestamp - pre_click_timestamp).total_seconds() * 1000  # milliseconds

            click_time = pre_click_timestamp.strftime('%H:%M:%S.%f')[:-3]  # Millisecond precision
            emoji = "🟢" if event_type == "START" else "🔴"

            print(f"🖱️ Auto-click performed: {emoji} {event_type} at {click_time} (click took {click_duration:.1f}ms)")
            self.status_label.config(text=f"Auto-clicked {event_type} at {click_time}", fg="#4CAF50")

            # SESSION LOGGING INTEGRATION
            if event_type == "START":
                self.start_new_session(trigger_type="UDP_AUTO")
            elif event_type == "STOP":
                self.end_current_session(trigger_type="UDP_AUTO")

        except Exception as e:
            print(f"❌ Auto-click failed: {e}")

    def manual_click(self, button_type="START"):
        """Perform manual click for START or STOP buttons WITH SESSION LOGGING"""
        position = self.start_click_position if button_type == "START" else self.stop_click_position

        if not position:
            messagebox.showerror("No Position", f"Please set a {button_type} click position first!")
            return

        try:
            # CAPTURE TIMESTAMP BEFORE CLICK FOR MAXIMUM ACCURACY
            pre_click_timestamp = datetime.datetime.now()

            # Perform the click
            pyautogui.click(position[0], position[1])

            # CAPTURE TIMESTAMP AFTER CLICK
            post_click_timestamp = datetime.datetime.now()

            # Calculate click execution time
            click_duration = (post_click_timestamp - pre_click_timestamp).total_seconds() * 1000  # milliseconds

            click_time = pre_click_timestamp.strftime('%H:%M:%S.%f')[:-3]
            emoji = "🟢" if button_type == "START" else "🔴"

            self.status_label.config(text=f"Manual {button_type} click performed at {click_time}", fg="#4CAF50")
            print(f"🖱️ Manual {button_type} click at {position} at {click_time} (click took {click_duration:.1f}ms)")

            # SESSION LOGGING INTEGRATION
            if button_type == "START":
                self.start_new_session(trigger_type="MANUAL")
            elif button_type == "STOP":
                self.end_current_session(trigger_type="MANUAL")

        except Exception as e:
            messagebox.showerror("Click Failed", f"Manual {button_type} click failed: {str(e)}")

    # ==================== ORIGINAL UDP AND POSITION METHODS (UNCHANGED) ====================

    def toggle_udp_listening(self):
        """Start/stop UDP listening"""
        if self.udp_listening:
            self.stop_udp_listening()
        else:
            self.start_udp_listening()

    def start_udp_listening(self):
        """Start listening for UDP triggers"""
        try:
            # Create UDP socket
            self.udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.udp_socket.bind(('', self.udp_port))

            self.udp_listening = True
            self.events_received = 0

            # Start listening thread
            self.udp_thread = threading.Thread(target=self.udp_listener, daemon=True)
            self.udp_thread.start()

            # Update UI
            self.udp_button.config(text="🟢 Stop UDP Listening", bg="#f44336")
            self.udp_status_label.config(text=f"✅ Listening on port {self.udp_port}", fg="#4CAF50")
            self.status_label.config(text="UDP listening - waiting for Instron events", fg="#4CAF50")

            print(f"🔊 UDP listening started on port {self.udp_port}")

        except Exception as e:
            messagebox.showerror("UDP Error", f"Failed to start UDP listening: {str(e)}")

    def stop_udp_listening(self):
        """Stop UDP listening"""
        self.udp_listening = False

        if self.udp_socket:
            self.udp_socket.close()
            self.udp_socket = None

        # Update UI
        self.udp_button.config(text="🔴 Start UDP Listening", bg="#4CAF50")
        self.udp_status_label.config(text="❌ Not listening for UDP triggers", fg="#f44336")
        self.status_label.config(text="Ready - Start UDP listening for Instron events", fg="#FF9800")

        print("🔇 UDP listening stopped")

    def udp_listener(self):
        """UDP listener thread"""
        while self.udp_listening:
            try:
                # Receive UDP data with timeout
                self.udp_socket.settimeout(1.0)
                data, addr = self.udp_socket.recvfrom(1024)

                # Parse trigger data
                message = data.decode('utf-8')
                self.process_udp_trigger(message, addr)

            except socket.timeout:
                continue
            except Exception as e:
                if self.udp_listening:  # Only log if we're supposed to be listening
                    print(f"⚠️ UDP error: {e}")
                break

    def process_udp_trigger(self, message, addr):
        """Process received UDP trigger"""
        try:
            # Parse message format: "EVENT_TYPE:timestamp"
            if ':' in message:
                event_type, timestamp_str = message.split(':', 1)
            else:
                event_type = message
                timestamp_str = datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]

            self.events_received += 1
            self.last_trigger_time = datetime.datetime.now()

            # Update UI
            self.events_label.config(text=f"Events received: {self.events_received}")

            emoji = "🟢" if event_type == "START" else "🔴"
            self.last_event_label.config(text=f"{emoji} {event_type} at {timestamp_str}")

            print(f"📡 UDP received: {event_type} from {addr[0]} at {timestamp_str}")

            # Auto-click if enabled and event matches selected mode
            if self.auto_click_enabled:
                auto_mode = self.auto_mode_var.get()
                if auto_mode == "BOTH" or auto_mode == event_type:
                    self.perform_auto_click(event_type)

        except Exception as e:
            print(f"❌ Error processing UDP trigger: {e}")

    def toggle_auto_click(self):
        """Enable/disable auto-click"""
        if self.auto_click_enabled:
            self.auto_click_enabled = False
            self.auto_click_button.config(text="🔴 Enable Auto-Click", bg="#4CAF50")
            self.auto_status_label.config(text="Auto-click disabled", fg="#666")
        else:
            # Check requirements based on selected mode
            auto_mode = self.auto_mode_var.get()
            missing_positions = []

            if auto_mode == "START" and not self.start_click_position:
                missing_positions.append("START")
            elif auto_mode == "STOP" and not self.stop_click_position:
                missing_positions.append("STOP")
            elif auto_mode == "BOTH":
                if not self.start_click_position:
                    missing_positions.append("START")
                if not self.stop_click_position:
                    missing_positions.append("STOP")

            if missing_positions:
                messagebox.showerror("Missing Positions",
                                     f"Please set {' and '.join(missing_positions)} position(s) first!")
                return

            if not self.udp_listening:
                messagebox.showerror("UDP Not Listening", "Please start UDP listening first!")
                return

            self.auto_click_enabled = True
            self.auto_click_button.config(text="🟢 Disable Auto-Click", bg="#f44336")
            self.auto_status_label.config(text=f"Auto-click ON for {auto_mode} events", fg="#4CAF50")

    def test_udp_receiver(self):
        """Test UDP receiver functionality"""
        if not self.udp_listening:
            messagebox.showwarning("Not Listening", "Start UDP listening first!")
            return

        # Simulate UDP events for testing
        test_events = [
            ("START", datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]),
            ("STOP", datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3])
        ]

        for event_type, timestamp in test_events:
            message = f"{event_type}:{timestamp}"
            self.process_udp_trigger(message, ("127.0.0.1", 0))
            time.sleep(0.5)

        messagebox.showinfo("Test Complete", "UDP receiver test completed!")

    def show_screen_overlay(self, button_type="START"):
        """Show screen overlay for START or STOP button selection with fixed window positioning"""
        try:
            # Store current window position and state before hiding
            current_geometry = self.root.geometry()
            current_state = self.root.state()

            # Take screenshot
            self.root.withdraw()  # Hide main window
            time.sleep(0.3)  # Give time for window to hide

            screenshot = pyautogui.screenshot()

            # Show overlay with button type context
            overlay = ScreenOverlay(self, screenshot, button_type)

            # Store geometry for restoration
            self.stored_geometry = current_geometry
            self.stored_state = current_state

            # Show main window again after delay with proper restoration
            self.root.after(1000, self.check_overlay_closed)

        except Exception as e:
            self.root.deiconify()  # Make sure window comes back
            messagebox.showerror("Screenshot Error", f"Failed to create overlay: {str(e)}")

    def check_overlay_closed(self):
        # Bring main window back to front with proper positioning
        self.root.deiconify()

        # Force restore the exact previous position and state
        if hasattr(self, 'stored_geometry') and hasattr(self, 'stored_state'):
            # First restore geometry
            self.root.geometry(self.stored_geometry)

            # Handle different window states properly
            if self.stored_state == 'zoomed':  # Maximized
                self.root.state('zoomed')
            elif self.stored_state == 'normal':
                self.root.state('normal')
                # Re-apply geometry after state change to ensure position sticks
                self.root.after(50, lambda: self.root.geometry(self.stored_geometry))

        # Force window to front and focus
        self.root.lift()
        self.root.focus_force()
        self.root.attributes('-topmost', True)
        self.root.after(100, lambda: self.root.attributes('-topmost', False))

    def set_click_position(self, position, button_type="START"):
        """Set click position for START or STOP buttons"""
        if button_type == "START":
            self.start_click_position = position
            self.start_position_label.config(text=f"✅ START position: ({position[0]}, {position[1]})",
                                             fg="#4CAF50")
            self.start_test_button.config(state="normal")
            self.manual_start_button.config(state="normal")
        else:  # STOP
            self.stop_click_position = position
            self.stop_position_label.config(text=f"✅ STOP position: ({position[0]}, {position[1]})",
                                            fg="#4CAF50")
            self.stop_test_button.config(state="normal")
            self.manual_stop_button.config(state="normal")

        # Enable auto-click button if UDP is listening and we have required positions
        if self.udp_listening:
            self.auto_click_button.config(state="normal")
            self.update_status_message()

    def manual_position_entry(self, button_type="START"):
        """Manual position entry for START or STOP buttons"""
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Manual {button_type} Position Entry")
        dialog.geometry("350x200")
        dialog.configure(bg="#f0f0f0")
        dialog.grab_set()  # Make dialog modal
        dialog.resizable(False, False)

        # Center the dialog
        dialog.transient(self.root)

        emoji = "🟢" if button_type == "START" else "🔴"
        tk.Label(dialog, text=f"Enter {emoji} {button_type} click coordinates:",
                 bg="#f0f0f0", font=("Arial", 12, "bold")).pack(pady=15)

        coord_frame = tk.Frame(dialog, bg="#f0f0f0")
        coord_frame.pack(pady=10)

        tk.Label(coord_frame, text="X:", bg="#f0f0f0", font=("Arial", 11)).pack(side=tk.LEFT)
        x_entry = tk.Entry(coord_frame, width=10, font=("Arial", 11))
        x_entry.pack(side=tk.LEFT, padx=10)

        tk.Label(coord_frame, text="Y:", bg="#f0f0f0", font=("Arial", 11)).pack(side=tk.LEFT)
        y_entry = tk.Entry(coord_frame, width=10, font=("Arial", 11))
        y_entry.pack(side=tk.LEFT, padx=10)

        def set_position():
            try:
                x = int(x_entry.get())
                y = int(y_entry.get())
                self.set_click_position((x, y), button_type)
                dialog.destroy()
            except ValueError:
                messagebox.showerror("Invalid Input",
                                     "Please enter valid integer coordinates",
                                     parent=dialog)

        button_frame = tk.Frame(dialog, bg="#f0f0f0")
        button_frame.pack(pady=20)

        color = "#4CAF50" if button_type == "START" else "#f44336"
        tk.Button(button_frame, text=f"Set {button_type} Position", command=set_position,
                  bg=color, fg="white", font=("Arial", 11, "bold")).pack(side=tk.LEFT, padx=10)
        tk.Button(button_frame, text="Cancel", command=dialog.destroy,
                  bg="#666", fg="white", font=("Arial", 11)).pack(side=tk.LEFT, padx=10)

        # Focus on first entry
        x_entry.focus()

    def test_click(self, button_type="START"):
        """Test click for START or STOP buttons"""
        position = self.start_click_position if button_type == "START" else self.stop_click_position

        if not position:
            messagebox.showerror("No Position", f"Please set a {button_type} click position first!")
            return

        emoji = "🟢" if button_type == "START" else "🔴"
        result = messagebox.askyesno("Test Click",
                                     f"Perform test {emoji} {button_type} click at position {position}?\n\n"
                                     f"This will immediately click at that location.")

        if result:
            try:
                pyautogui.click(position[0], position[1])
                messagebox.showinfo("Test Complete",
                                    f"Test {button_type} click performed at {position}")
            except Exception as e:
                messagebox.showerror("Test Failed", f"Test {button_type} click failed: {str(e)}")

    def update_status_message(self):
        """Update the main status message based on current state"""
        if self.udp_listening and (self.start_click_position or self.stop_click_position):
            if self.start_click_position and self.stop_click_position:
                self.status_label.config(text="✅ Ready for auto-click - both START and STOP positions set",
                                         fg="#4CAF50")
            elif self.start_click_position:
                self.status_label.config(text="⚠️ START position set - consider setting STOP position too",
                                         fg="#FF9800")
            else:
                self.status_label.config(text="⚠️ STOP position set - consider setting START position too",
                                         fg="#FF9800")
        elif self.udp_listening:
            self.status_label.config(text="UDP listening - set START/STOP positions for auto-click", fg="#FF9800")
        else:
            self.status_label.config(text="Ready - Set positions and start UDP listening", fg="#FF9800")

    def update_displays(self):
        # Update current time
        current = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.current_time_label.config(text=f"Current Time: {current}")

        # Update auto-click button state
        has_required_positions = False
        auto_mode = self.auto_mode_var.get()

        if auto_mode == "START" and self.start_click_position:
            has_required_positions = True
        elif auto_mode == "STOP" and self.stop_click_position:
            has_required_positions = True
        elif auto_mode == "BOTH" and self.start_click_position and self.stop_click_position:
            has_required_positions = True

        if has_required_positions and self.udp_listening and not self.auto_click_enabled:
            self.auto_click_button.config(state="normal")
        elif not has_required_positions or not self.udp_listening:
            self.auto_click_button.config(state="disabled")

        self.root.after(100, self.update_displays)

    def cleanup(self):
        """Cleanup when closing application"""
        # End any active session before closing
        if self.current_session:
            self.end_current_session(trigger_type="APP_CLOSE")

        if self.udp_listening:
            self.stop_udp_listening()


def main():
    print("🖱️ UDP TRIGGERED CLICK TIMER WITH SESSION LOGGING")
    print("=" * 55)
    print("Enhanced version with comprehensive session logging")
    print("Logs click timing with millisecond precision")
    print("Auto-saves daily logs and supports CSV export")
    print()

    # Check if mouse.ico exists
    if os.path.exists("mouse.ico"):
        print("🖱️ Icon: mouse.ico found")
    else:
        print("⚠️ mouse.ico not found - using default icon")

    # Check if required packages are available
    try:
        import pyautogui
        from PIL import Image, ImageTk, ImageDraw
    except ImportError as e:
        print(f"Missing package: {e}")
        print("Installing required packages...")
        import subprocess

        if "pyautogui" in str(e):
            subprocess.check_call([sys.executable, "-m", "pip", "install", "pyautogui"])
        if "PIL" in str(e):
            subprocess.check_call([sys.executable, "-m", "pip", "install", "Pillow"])

        # Try imports again
        import pyautogui
        from PIL import Image, ImageTk, ImageDraw

    root = tk.Tk()
    app = UDPTriggeredClickTimerWithLogging(root)

    # Handle window closing
    def on_closing():
        app.cleanup()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_closing)
    root.mainloop()


if __name__ == "__main__":
    main()