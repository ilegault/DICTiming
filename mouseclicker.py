import tkinter as tk
from tkinter import ttk, messagebox
import datetime
import time
import threading
import pyautogui
import sys
from PIL import Image, ImageTk, ImageDraw


class ScreenOverlay:
    def __init__(self, parent_app, screenshot):
        self.parent_app = parent_app
        self.screenshot = screenshot
        self.selected_position = None

        # Create fullscreen overlay window
        self.overlay = tk.Toplevel()
        self.overlay.title("Select Click Position")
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

        # Instructions overlay
        instruction_frame = tk.Frame(self.overlay, bg="yellow", relief="raised", bd=3)
        instruction_frame.place(x=20, y=20)

        instructions = tk.Label(instruction_frame,
                                text="Click where you want the automated click to happen\nPress ESC to cancel",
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

        # Draw crosshair
        size = 20
        thickness = 3

        # Red crosshair
        draw.line([x - size, y, x + size, y], fill="red", width=thickness)
        draw.line([x, y - size, x, y + size], fill="red", width=thickness)

        # White outline for visibility
        draw.line([x - size - 1, y - 1, x + size + 1, y - 1], fill="white", width=1)
        draw.line([x - size - 1, y + 1, x + size + 1, y + 1], fill="white", width=1)
        draw.line([x - 1, y - size - 1, x - 1, y + size + 1], fill="white", width=1)
        draw.line([x + 1, y - size - 1, x + 1, y + size + 1], fill="white", width=1)

        # Draw circle around point
        circle_size = 8
        draw.ellipse([x - circle_size, y - circle_size, x + circle_size, y + circle_size],
                     outline="red", width=2)
        draw.ellipse([x - circle_size - 1, y - circle_size - 1, x + circle_size + 1, y + circle_size + 1],
                     outline="white", width=1)

        # Update display
        self.photo = ImageTk.PhotoImage(marked_image)
        self.screen_label.config(image=self.photo)

    def confirm_selection(self):
        result = messagebox.askyesno("Confirm Position",
                                     f"Click position selected: {self.selected_position}\n\n"
                                     f"Use this position?",
                                     parent=self.overlay)

        if result:
            self.parent_app.set_click_position(self.selected_position)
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


class UniversalClickTimer:
    def __init__(self, root):
        self.root = root
        self.root.title("Universal Click Timer")
        self.root.geometry("480x520")
        self.root.configure(bg="#f0f0f0")
        self.root.resizable(True, True)  # Allow resizing

        # Set window icon (for taskbar and window title bar)
        try:
            # Try to load icon file if it exists
            self.root.iconbitmap("timer_icon.ico")
        except:
            # If no icon file, create a simple colored icon using tkinter
            try:
                # Create a simple icon using default method
                self.root.iconbitmap(default="timer_icon.ico")
            except:
                pass  # Use default if no icon available

        # Initialize variables first
        self.scheduled = False
        self.cancel_event = threading.Event()
        self.click_position = None
        self.confirmed_time = None

        # Disable pyautogui failsafe
        pyautogui.FAILSAFE = False

        self.create_widgets()
        self.update_displays()

    def create_widgets(self):
        # Compact title
        title_label = tk.Label(self.root, text="Universal Click Timer",
                               font=("Arial", 14, "bold"), bg="#f0f0f0", fg="#333")
        title_label.pack(pady=8)

        # Current time display - smaller
        self.current_time_label = tk.Label(self.root, text="", font=("Arial", 10),
                                           bg="#f0f0f0", fg="#666")
        self.current_time_label.pack(pady=2)

        # Click position setup
        self.create_position_setup()

        # Time scheduling
        self.create_time_scheduler()

        # Status and controls
        self.create_status_controls()

    def create_position_setup(self):
        # Compact position setup frame
        pos_frame = tk.LabelFrame(self.root, text="Click Position",
                                  font=("Arial", 10, "bold"), bg="#f0f0f0",
                                  padx=8, pady=8)
        pos_frame.pack(pady=8, padx=15, fill="x")

        # Main overlay button - smaller
        self.overlay_button = tk.Button(pos_frame,
                                        text="📸 Screen Overlay",
                                        command=self.show_screen_overlay,
                                        bg="#4CAF50", fg="white",
                                        font=("Arial", 10, "bold"),
                                        height=1, cursor="hand2")
        self.overlay_button.pack(fill="x", pady=2)

        # Alternative methods - horizontal layout
        alt_frame = tk.Frame(pos_frame, bg="#f0f0f0")
        alt_frame.pack(pady=5, fill="x")

        tk.Button(alt_frame, text="Mouse Pos",
                  command=self.capture_mouse_position,
                  bg="#FFC107", font=("Arial", 8), width=10).pack(side=tk.LEFT, padx=2)

        tk.Button(alt_frame, text="Manual",
                  command=self.manual_position_entry,
                  bg="#2196F3", fg="white", font=("Arial", 8), width=10).pack(side=tk.LEFT, padx=2)

        self.test_button = tk.Button(alt_frame, text="🎯 Test",
                                     command=self.test_click,
                                     bg="#FF9800", fg="white",
                                     font=("Arial", 8), width=10,
                                     state="disabled")
        self.test_button.pack(side=tk.RIGHT, padx=2)

        # Compact position display
        self.position_label = tk.Label(pos_frame, text="❌ No position set",
                                       bg="#f0f0f0", fg="#f44336",
                                       font=("Arial", 9), wraplength=400)
        self.position_label.pack(pady=3)

    def create_time_scheduler(self):
        # Compact time scheduling frame
        time_frame = tk.LabelFrame(self.root, text="Schedule Time",
                                   font=("Arial", 10, "bold"), bg="#f0f0f0",
                                   padx=8, pady=8)
        time_frame.pack(pady=8, padx=15, fill="x")

        # Time input - more compact
        time_input_frame = tk.Frame(time_frame, bg="#f0f0f0")
        time_input_frame.pack(pady=5, fill="x")

        tk.Label(time_input_frame, text="Time (HH:MM:SS.mmm):",
                 bg="#f0f0f0", font=("Arial", 9)).pack()

        self.time_entry = tk.Entry(time_input_frame, font=("Arial", 12, "bold"),
                                   width=20, justify="center", relief="solid", bd=1)
        self.time_entry.pack(pady=3)
        self.time_entry.insert(0, "12:03:01.000")

        # Compact quick time buttons
        quick_frame = tk.Frame(time_frame, bg="#f0f0f0")
        quick_frame.pack(pady=5)

        tk.Label(quick_frame, text="Quick:",
                 bg="#f0f0f0", font=("Arial", 8)).pack()

        quick_buttons = tk.Frame(quick_frame, bg="#f0f0f0")
        quick_buttons.pack(pady=2)

        button_configs = [
            (5, "#E3F2FD", "+5s"),
            (10, "#BBDEFB", "+10s"),
            (30, "#90CAF9", "+30s"),
            (60, "#64B5F6", "+1m")
        ]

        for seconds, color, text in button_configs:
            tk.Button(quick_buttons, text=text,
                      command=lambda s=seconds: self.set_time_offset(s),
                      bg=color, font=("Arial", 8),
                      width=6, height=1).pack(side=tk.LEFT, padx=1)

        # Compact time confirmation
        self.confirm_time_button = tk.Button(time_frame, text="✓ Confirm Time",
                                             command=self.confirm_time,
                                             bg="#2196F3", fg="white",
                                             font=("Arial", 9, "bold"),
                                             height=1, cursor="hand2")
        self.confirm_time_button.pack(pady=5, fill="x")

        # Compact time preview
        self.time_preview_label = tk.Label(time_frame, text="",
                                           bg="#FFF3E0", fg="#E65100",
                                           font=("Arial", 8),
                                           relief="solid", bd=1, padx=5, pady=2,
                                           wraplength=400)
        # Don't pack initially

    def create_status_controls(self):
        # Compact status display
        self.status_label = tk.Label(self.root, text="Ready - Select position & confirm time",
                                     fg="#FF9800", font=("Arial", 9, "bold"),
                                     bg="#f0f0f0", wraplength=450)
        self.status_label.pack(pady=2)

        # Compact countdown display
        self.countdown_label = tk.Label(self.root, text="",
                                        font=("Arial", 16, "bold"),
                                        bg="#f0f0f0", fg="#f44336", height=1)
        self.countdown_label.pack(pady=2)

        # Control buttons - minimal gap
        control_frame = tk.Frame(self.root, bg="#f0f0f0")
        control_frame.pack(pady=2)

        self.schedule_button = tk.Button(control_frame, text="🚀 START",
                                         command=self.schedule_click,
                                         bg="#4CAF50", fg="white",
                                         font=("Arial", 12, "bold"),
                                         width=12, height=2,
                                         state="disabled", cursor="hand2")
        self.schedule_button.pack(side=tk.LEFT, padx=5)

        self.cancel_button = tk.Button(control_frame, text="❌ Cancel",
                                       command=self.cancel_schedule,
                                       bg="#f44336", fg="white",
                                       font=("Arial", 10, "bold"),
                                       width=8, height=2, cursor="hand2")
        self.cancel_button.pack(side=tk.LEFT, padx=5)

    def show_screen_overlay(self):
        try:
            # Take screenshot
            self.root.withdraw()  # Hide main window
            time.sleep(0.3)  # Give time for window to hide

            screenshot = pyautogui.screenshot()

            # Show overlay
            overlay = ScreenOverlay(self, screenshot)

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

    def set_click_position(self, position):
        self.click_position = position
        self.position_label.config(text=f"✅ Position set: ({position[0]}, {position[1]})",
                                   fg="#4CAF50")
        self.status_label.config(text="Ready to schedule click", fg="#4CAF50")
        self.schedule_button.config(state="normal")
        self.test_button.config(state="normal")

    def capture_mouse_position(self):
        x, y = pyautogui.position()
        self.set_click_position((x, y))

    def manual_position_entry(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Manual Position Entry")
        dialog.geometry("350x200")
        dialog.configure(bg="#f0f0f0")
        dialog.grab_set()  # Make dialog modal
        dialog.resizable(False, False)

        # Center the dialog
        dialog.transient(self.root)

        tk.Label(dialog, text="Enter click coordinates:",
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
                self.set_click_position((x, y))
                dialog.destroy()
            except ValueError:
                messagebox.showerror("Invalid Input",
                                     "Please enter valid integer coordinates",
                                     parent=dialog)

        button_frame = tk.Frame(dialog, bg="#f0f0f0")
        button_frame.pack(pady=20)

        tk.Button(button_frame, text="Set Position", command=set_position,
                  bg="#4CAF50", fg="white", font=("Arial", 11, "bold")).pack(side=tk.LEFT, padx=10)
        tk.Button(button_frame, text="Cancel", command=dialog.destroy,
                  bg="#f44336", fg="white", font=("Arial", 11)).pack(side=tk.LEFT, padx=10)

        # Focus on first entry
        x_entry.focus()

    def test_click(self):
        if not self.click_position:
            messagebox.showerror("No Position", "Please set a click position first!")
            return

        result = messagebox.askyesno("Test Click",
                                     f"Perform test click at position {self.click_position}?\n\n"
                                     f"This will immediately click at that location.")

        if result:
            try:
                pyautogui.click(self.click_position[0], self.click_position[1])
                messagebox.showinfo("Test Complete",
                                    f"Test click performed at {self.click_position}")
            except Exception as e:
                messagebox.showerror("Test Failed", f"Test click failed: {str(e)}")

    def update_displays(self):
        # Update current time
        current = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.current_time_label.config(text=f"Current Time: {current}")

        self.root.after(100, self.update_displays)

    def set_time_offset(self, seconds):
        future_time = datetime.datetime.now() + datetime.timedelta(seconds=seconds)
        time_str = future_time.strftime("%H:%M:%S.%f")[:-3]
        self.time_entry.delete(0, tk.END)
        self.time_entry.insert(0, time_str)

    def confirm_time(self):
        """Confirm and validate the selected time"""
        time_str = self.time_entry.get()
        try:
            # Parse time
            if "." in time_str:
                target_time = datetime.datetime.strptime(time_str, "%H:%M:%S.%f")
            else:
                target_time = datetime.datetime.strptime(time_str, "%H:%M:%S")

            # Add today's date
            today = datetime.datetime.now().date()
            target_time = datetime.datetime.combine(today, target_time.time())

            # If time is in the past, assume it's for tomorrow
            if target_time <= datetime.datetime.now():
                target_time += datetime.timedelta(days=1)
                tomorrow_text = " (tomorrow)"
            else:
                tomorrow_text = ""

            # Calculate time until click
            time_until = target_time - datetime.datetime.now()
            total_seconds = int(time_until.total_seconds())
            hours = total_seconds // 3600
            minutes = (total_seconds % 3600) // 60
            seconds = total_seconds % 60

            # Compact wait text
            if hours > 0:
                wait_text = f"{hours}h {minutes}m"
            elif minutes > 0:
                wait_text = f"{minutes}m {seconds}s"
            else:
                wait_text = f"{seconds}s"

            # Compact preview text
            preview_text = f"✅ {target_time.strftime('%H:%M:%S.%f')[:-3]}{tomorrow_text} (wait: {wait_text})"

            # Store confirmed time
            self.confirmed_time = target_time

            # Show compact preview
            self.time_preview_label.config(text=preview_text)
            self.time_preview_label.pack(pady=3)

            # Update status and enable start button
            if self.click_position:
                self.status_label.config(text="✅ Ready! Click START to begin countdown", fg="#4CAF50")
                self.schedule_button.config(state="normal")
            else:
                self.status_label.config(text="⚠️ Time set - need click position", fg="#FF9800")

        except ValueError:
            messagebox.showerror("Invalid Time",
                                 "Please enter time in HH:MM:SS or HH:MM:SS.mmm format")

    def schedule_click(self):
        if self.scheduled:
            messagebox.showwarning("Already Scheduled", "A click is already scheduled!")
            return

        if not self.click_position:
            messagebox.showerror("No Position Set", "Please set a click position first!")
            return

        if not self.confirmed_time:
            messagebox.showerror("Time Not Confirmed", "Please confirm your time selection first!")
            return

        # Final confirmation before starting countdown
        time_until = self.confirmed_time - datetime.datetime.now()
        wait_seconds = int(time_until.total_seconds())

        result = messagebox.askyesno("Final Confirmation",
                                     f"START COUNTDOWN NOW?\n\n"
                                     f"Click time: {self.confirmed_time.strftime('%H:%M:%S.%f')[:-3]}\n"
                                     f"Click position: {self.click_position}\n"
                                     f"Wait time: {wait_seconds} seconds\n\n"
                                     f"The countdown will start immediately!")

        if not result:
            return

        self.scheduled = True
        self.cancel_event.clear()
        self.schedule_button.config(state="disabled")
        self.overlay_button.config(state="disabled")
        self.test_button.config(state="disabled")
        self.confirm_time_button.config(state="disabled")

        # Start countdown thread
        threading.Thread(target=self.countdown_and_click,
                         args=(self.confirmed_time, self.click_position), daemon=True).start()

    def countdown_and_click(self, target_time, click_position):
        while datetime.datetime.now() < target_time:
            if self.cancel_event.is_set():
                self.reset_ui()
                return

            remaining = target_time - datetime.datetime.now()
            if remaining.total_seconds() <= 0:
                break

            # Update countdown display
            total_seconds = remaining.total_seconds()
            seconds = int(total_seconds)
            milliseconds = int((total_seconds - seconds) * 1000)

            if total_seconds > 60:
                minutes = int(total_seconds // 60)
                seconds = int(total_seconds % 60)
                self.countdown_label.config(text=f"⏰ Clicking in: {minutes:02d}:{seconds:02d}")
            else:
                self.countdown_label.config(text=f"⏰ Clicking in: {seconds:02d}.{milliseconds:03d}s")

            # Sleep with appropriate precision
            if remaining.total_seconds() > 1:
                time.sleep(0.1)
            else:
                time.sleep(0.001)  # 1ms precision for final second

        if not self.cancel_event.is_set():
            self.perform_click(click_position)

        self.reset_ui()

    def perform_click(self, position):
        try:
            # Perform the click
            pyautogui.click(position[0], position[1])

            # Update display
            click_time = datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]
            self.countdown_label.config(text=f"✅ Clicked at {click_time}!")
            self.status_label.config(text=f"Click performed at ({position[0]}, {position[1]})",
                                     fg="#4CAF50")

            print(f"Clicked at position {position} at {click_time}")

        except Exception as e:
            messagebox.showerror("Click Error", f"Failed to perform click: {str(e)}")

    def cancel_schedule(self):
        self.cancel_event.set()
        self.reset_ui()

    def reset_ui(self):
        self.scheduled = False
        self.schedule_button.config(state="normal" if (self.click_position and self.confirmed_time) else "disabled")
        self.overlay_button.config(state="normal")
        self.test_button.config(state="normal" if self.click_position else "disabled")
        self.confirm_time_button.config(state="normal")

        if self.click_position and self.confirmed_time:
            self.status_label.config(text="✅ Ready! Click START COUNTDOWN to begin", fg="#4CAF50")
        elif self.click_position:
            self.status_label.config(text="⚠️ Position set - confirm time to continue", fg="#FF9800")
        elif self.confirmed_time:
            self.status_label.config(text="⚠️ Time confirmed - still need click position", fg="#FF9800")
        else:
            self.status_label.config(text="Ready - Select click position and confirm time", fg="#FF9800")

        self.countdown_label.config(text="")


if __name__ == "__main__":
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
    app = UniversalClickTimer(root)
    root.mainloop()