import tkinter as tk
from tkinter import ttk, messagebox
import datetime
import time
import threading
import pyautogui
import sys
import socket
import os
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


class UDPTriggeredClickTimer:
    def __init__(self, root):
        self.root = root
        self.root.title("UDP Triggered Click Timer")
        self.root.geometry("480x800")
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

        # Instron state tracking
        self.instron_state = "UNKNOWN"
        self.auto_click_enabled = False

        # Disable pyautogui failsafe
        pyautogui.FAILSAFE = False

        self.create_widgets()
        self.update_displays()

    def set_window_icon(self):
        """Set window icon for both local and PyInstaller environments"""
        try:
            # Check if running as PyInstaller executable
            if getattr(sys, 'frozen', False):
                # Running as PyInstaller executable
                # The icon is embedded in the .exe, try to extract it
                import tempfile

                # Try to find icon in temp directory or use default
                try:
                    # PyInstaller creates a temp directory, icon should be embedded
                    # We'll create a temporary icon file from embedded resource
                    app_path = sys.executable

                    # For PyInstaller, we can try to use the embedded icon
                    # But it's easier to include the icon file in the build
                    icon_path = os.path.join(sys._MEIPASS, "mouse.ico")
                    if os.path.exists(icon_path):
                        self.root.iconbitmap(icon_path)
                        print(f"🖱️ Icon loaded from PyInstaller bundle: {icon_path}")
                        return
                except:
                    pass

                # Fallback: try to extract from exe or use embedded
                try:
                    # Alternative: use the exe itself as icon source
                    self.root.iconbitmap(default=sys.executable)
                    print("🖱️ Icon loaded from executable")
                    return
                except:
                    pass

            else:
                # Running as Python script - look for local file
                if os.path.exists("mouse.ico"):
                    self.root.iconbitmap("mouse.ico")
                    print("🖱️ Icon: mouse.ico loaded from local file")
                    return

            # Final fallback - no icon
            print("⚠️ Icon not found - using default")

        except Exception as e:
            print(f"⚠️ Icon loading error: {e}")
            # Continue without icon

    def create_widgets(self):
        # Title with mouse icon reference
        title_label = tk.Label(self.root, text="🖱️ UDP Triggered Click Timer",
                               font=("Arial", 14, "bold"), bg="#f0f0f0", fg="#333")
        title_label.pack(pady=8)

        # Current time display
        self.current_time_label = tk.Label(self.root, text="", font=("Arial", 10),
                                           bg="#f0f0f0", fg="#666")
        self.current_time_label.pack(pady=2)

        # UDP Status Section
        self.create_udp_status()

        # Click position setup (same as original)
        self.create_position_setup()

        # Auto-click controls
        self.create_auto_click_controls()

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

    # UDP Functionality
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

    def perform_auto_click(self, event_type):
        """Perform automatic click based on UDP trigger"""
        position = None

        if event_type == "START":
            position = self.start_click_position
        elif event_type == "STOP":
            position = self.stop_click_position

        if not position:
            print(f"❌ Auto-click failed: No {event_type} position set")
            return

        try:
            # Perform the click
            pyautogui.click(position[0], position[1])

            click_time = datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]
            emoji = "🟢" if event_type == "START" else "🔴"

            print(f"🖱️ Auto-click performed: {emoji} {event_type} at {click_time}")
            self.status_label.config(text=f"Auto-clicked {event_type} at {click_time}", fg="#4CAF50")

        except Exception as e:
            print(f"❌ Auto-click failed: {e}")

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
        """Show screen overlay for START or STOP button selection"""
        try:
            # Take screenshot
            self.root.withdraw()  # Hide main window
            time.sleep(0.3)  # Give time for window to hide

            screenshot = pyautogui.screenshot()

            # Show overlay with button type context
            overlay = ScreenOverlay(self, screenshot, button_type)

            # Show main window again after delay
            self.root.after(1000, self.check_overlay_closed)

        except Exception as e:
            self.root.deiconify()  # Make sure window comes back
            messagebox.showerror("Screenshot Error", f"Failed to create overlay: {str(e)}")

    def check_overlay_closed(self):
        # Bring main window back to front
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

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

    def manual_click(self, button_type="START"):
        """Perform manual click for START or STOP buttons"""
        position = self.start_click_position if button_type == "START" else self.stop_click_position

        if not position:
            messagebox.showerror("No Position", f"Please set a {button_type} click position first!")
            return

        try:
            pyautogui.click(position[0], position[1])
            click_time = datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]
            emoji = "🟢" if button_type == "START" else "🔴"
            self.status_label.config(text=f"Manual {button_type} click performed at {click_time}", fg="#4CAF50")
            print(f"🖱️ Manual {button_type} click at {position} at {click_time}")
        except Exception as e:
            messagebox.showerror("Click Failed", f"Manual {button_type} click failed: {str(e)}")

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
        if self.udp_listening:
            self.stop_udp_listening()

def main():
    print("🖱️ UDP TRIGGERED CLICK TIMER")
    print("=" * 35)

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
    app = UDPTriggeredClickTimer(root)

    # Handle window closing
    def on_closing():
        app.cleanup()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_closing)
    root.mainloop()


if __name__ == "__main__":
    main()  # !/usr/bin/env python3
"""
Camera Computer - UDP Triggered Click Timer
Modified version of your mouse clicker that triggers on UDP events from Instron
Icon: mouse.ico (mouse icon for camera click functionality)
"""