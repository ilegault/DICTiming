#!/usr/bin/env python3
"""
Instron Frame Computer - UDP Forwarder with Enhanced Logging AND CLOCK SYNC
Lightweight packet sniffer that forwards START/STOP events via UDP
Install on the computer connected to the Instron frame
Icon: play.ico (play button icon for forwarder functionality)
"""

import time
import socket
import threading
import os
import csv
import signal
import sys
import json
import statistics
from tkinter import messagebox
import tkinter as tk
from collections import deque
from pathlib import Path
import ctypes
import time
import platform
from datetime import datetime, timedelta
from shared_logging import shared_logger


class ClockSyncManager:
    def __init__(self, is_forwarder=False):
        self.is_forwarder = is_forwarder
        self.time_offset = 0.0  # Time difference in seconds (positive means remote is ahead)
        self.sync_accuracy = None  # Standard deviation of measurements
        self.last_sync_time = None
        self.sync_measurements = []

        # Network settings
        self.sync_port = 9998  # Different from main UDP port
        self.sync_socket = None
        self.sync_listening = False

        # Sync statistics
        self.round_trip_times = []
        self.time_differences = []

        # Enhanced sync settings
        self.max_measurements = 50  # Keep more measurements for better accuracy
        self.min_measurements_for_sync = 5  # Require more measurements before updating
        self.outlier_threshold = 2.0  # More aggressive outlier removal
        self.force_sync_samples = 10  # Take multiple samples during force sync

    def start_sync_service(self):
        """Start the clock sync service"""
        try:
            self.sync_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sync_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sync_socket.bind(('', self.sync_port))
            self.sync_socket.settimeout(1.0)
            self.sync_listening = True

            sync_thread = threading.Thread(target=self._sync_listener, daemon=True)
            sync_thread.start()

            print(f"✓ Clock sync service started on port {self.sync_port}")
            return True

        except Exception as e:
            print(f"✗ Clock sync service failed to start: {e}")
            return False

    def stop_sync_service(self):
        """Stop the clock sync service"""
        self.sync_listening = False
        if self.sync_socket:
            self.sync_socket.close()
            self.sync_socket = None

    def _sync_listener(self):
        """Listen for sync requests/responses"""
        while self.sync_listening:
            try:
                data, addr = self.sync_socket.recvfrom(1024)
                self._handle_sync_message(data, addr)
            except socket.timeout:
                continue
            except Exception as e:
                if self.sync_listening:
                    print(f"⚠ Sync listener error: {e}")
                break

    def _handle_sync_message(self, data, addr):
        """Handle incoming sync messages with improved timing"""
        try:
            # Capture receive timestamp immediately
            receive_time = time.time()

            message = json.loads(data.decode('utf-8'))

            if message['type'] == 'sync_request':
                # Respond with our timestamp immediately
                response_time = time.time()
                response = {
                    'type': 'sync_response',
                    'original_timestamp': message['timestamp'],
                    'response_timestamp': response_time,
                    'receive_timestamp': receive_time,  # When we received the request
                    'responder': 'forwarder' if self.is_forwarder else 'clicker'
                }

                self.sync_socket.sendto(
                    json.dumps(response).encode('utf-8'),
                    addr
                )

            elif message['type'] == 'sync_response':
                # Calculate time difference with improved algorithm
                current_time = time.time()

                # Calculate round trip time
                round_trip = current_time - message['original_timestamp']

                # Use receive timestamp if available for better accuracy
                if 'receive_timestamp' in message:
                    # More accurate: use actual receive time at remote
                    processing_delay = message['response_timestamp'] - message['receive_timestamp']
                    one_way_trip = (round_trip - processing_delay) / 2
                    remote_time_when_received = message['receive_timestamp']
                    our_time_when_remote_received = message['original_timestamp'] + one_way_trip
                    time_diff = remote_time_when_received - our_time_when_remote_received
                else:
                    # Fallback to simple method
                    estimated_one_way = round_trip / 2
                    remote_time_at_response = message['response_timestamp']
                    our_time_at_remote_response = current_time - estimated_one_way
                    time_diff = remote_time_at_response - our_time_at_remote_response

                # Only accept measurements with reasonable round trip times
                if round_trip < 0.1:  # Less than 100ms round trip
                    self.round_trip_times.append(round_trip)
                    self.time_differences.append(time_diff)

                    # Keep only recent measurements
                    if len(self.time_differences) > self.max_measurements:
                        self.time_differences.pop(0)
                        self.round_trip_times.pop(0)

                    # Update offset with improved filtering
                    if len(self.time_differences) >= self.min_measurements_for_sync:
                        self._update_time_offset()

                    self.last_sync_time = datetime.now()

                    print(f"🕐 Sync measurement: offset={time_diff * 1000:+.1f}ms, rtt={round_trip * 1000:.1f}ms")
                else:
                    print(f"⚠ Discarded sync measurement: RTT too high ({round_trip * 1000:.1f}ms)")

        except Exception as e:
            print(f"⚠ Sync message handling error: {e}")

    def _update_time_offset(self):
        """Update time offset with improved filtering"""
        if len(self.time_differences) < self.min_measurements_for_sync:
            return

        # Use multiple filtering techniques
        filtered_diffs = self._advanced_filter_outliers(self.time_differences)

        if len(filtered_diffs) >= 3:
            # Use median for robustness against outliers
            old_offset = self.time_offset
            self.time_offset = statistics.median(filtered_diffs)
            self.sync_accuracy = statistics.stdev(filtered_diffs) if len(filtered_diffs) > 1 else 0

            offset_change = abs(self.time_offset - old_offset) * 1000
            if offset_change > 10:  # Significant change
                print(
                    f"🔄 Clock offset updated: {old_offset * 1000:+.1f}ms → {self.time_offset * 1000:+.1f}ms (change: {offset_change:.1f}ms)")

    def _advanced_filter_outliers(self, values):
        """Advanced outlier filtering using multiple methods"""
        if len(values) < 4:
            return values

        # Method 1: IQR filtering
        sorted_values = sorted(values)
        q1 = sorted_values[len(values) // 4]
        q3 = sorted_values[3 * len(values) // 4]
        iqr = q3 - q1

        lower_bound = q1 - self.outlier_threshold * iqr
        upper_bound = q3 + self.outlier_threshold * iqr

        iqr_filtered = [v for v in values if lower_bound <= v <= upper_bound]

        # Method 2: Standard deviation filtering
        if len(iqr_filtered) > 3:
            mean_val = statistics.mean(iqr_filtered)
            std_val = statistics.stdev(iqr_filtered)

            # Keep values within 2 standard deviations
            std_filtered = [v for v in iqr_filtered if abs(v - mean_val) <= 2 * std_val]

            return std_filtered if len(std_filtered) >= 3 else iqr_filtered

        return iqr_filtered

    def force_sync_with_multiple_samples(self, remote_ip, samples=None):
        """Force sync with multiple rapid samples for better accuracy"""
        if not self.sync_socket:
            return False

        samples = samples or self.force_sync_samples
        print(f"🔄 Starting force sync with {samples} samples...")

        successful_samples = 0
        start_time = time.time()

        for i in range(samples):
            try:
                # Send sync request
                request = {
                    'type': 'sync_request',
                    'timestamp': time.time(),
                    'sender': 'forwarder' if self.is_forwarder else 'clicker',
                    'sample_number': i + 1,
                    'total_samples': samples
                }

                self.sync_socket.sendto(
                    json.dumps(request).encode('utf-8'),
                    (remote_ip, self.sync_port)
                )

                successful_samples += 1

                # Small delay between samples to avoid overwhelming
                if i < samples - 1:
                    time.sleep(0.1)

            except Exception as e:
                print(f"⚠ Force sync sample {i + 1} failed: {e}")

        # Wait a bit for responses to come back
        time.sleep(1.0)

        elapsed = time.time() - start_time
        print(f"✓ Force sync completed: {successful_samples}/{samples} samples sent in {elapsed:.1f}s")

        return successful_samples > 0

    def sync_with_remote(self, remote_ip):
        """Regular sync with remote computer (single sample)"""
        if not self.sync_socket:
            return False

        try:
            # Send sync request
            request = {
                'type': 'sync_request',
                'timestamp': time.time(),
                'sender': 'forwarder' if self.is_forwarder else 'clicker'
            }

            self.sync_socket.sendto(
                json.dumps(request).encode('utf-8'),
                (remote_ip, self.sync_port)
            )

            return True

        except Exception as e:
            print(f"⚠ Sync request failed: {e}")
            return False

    def get_synchronized_timestamp(self):
        """Get timestamp adjusted for remote computer's clock"""
        local_time = time.time()
        return local_time + self.time_offset

    def get_sync_info(self):
        """Get current synchronization information"""
        return {
            'time_offset_ms': self.time_offset * 1000,
            'sync_accuracy_ms': self.sync_accuracy * 1000 if self.sync_accuracy else None,
            'last_sync': self.last_sync_time.isoformat() if self.last_sync_time else None,
            'round_trip_avg_ms': statistics.mean(self.round_trip_times) * 1000 if self.round_trip_times else None,
            'round_trip_min_ms': min(self.round_trip_times) * 1000 if self.round_trip_times else None,
            'round_trip_max_ms': max(self.round_trip_times) * 1000 if self.round_trip_times else None,
            'measurements_count': len(self.time_differences),
            'measurements_filtered': len(
                self._advanced_filter_outliers(self.time_differences)) if self.time_differences else 0
        }

    def format_sync_status(self):
        """Format sync status for display"""
        if not self.last_sync_time:
            return "⚠ No sync data available"

        age = (datetime.now() - self.last_sync_time).total_seconds()
        offset_ms = self.time_offset * 1000
        accuracy_ms = self.sync_accuracy * 1000 if self.sync_accuracy else 0

        status_emoji = "✅" if abs(offset_ms) < 50 and accuracy_ms < 10 else "⚠" if abs(offset_ms) < 100 else "❌"

        return f"""{status_emoji} Clock Sync Status:
   Offset: {offset_ms:+.1f}ms (remote vs local)
   Accuracy: ±{accuracy_ms:.1f}ms
   Last sync: {age:.0f}s ago
   Measurements: {len(self.time_differences)} ({len(self._advanced_filter_outliers(self.time_differences))} filtered)"""

    def reset_sync_data(self):
        """Reset all sync measurements and start fresh"""
        print("🔄 Resetting all sync data...")
        self.time_offset = 0.0
        self.sync_accuracy = None
        self.last_sync_time = None
        self.round_trip_times.clear()
        self.time_differences.clear()
        print("✓ Sync data reset - ready for fresh measurements")

    def get_detailed_sync_stats(self):
        """Get detailed statistics for troubleshooting"""
        if not self.time_differences:
            return "No sync data available"

        stats = []
        stats.append(f"📊 DETAILED SYNC STATISTICS")
        stats.append(f"{'=' * 40}")
        stats.append(f"Total measurements: {len(self.time_differences)}")
        stats.append(f"Filtered measurements: {len(self._advanced_filter_outliers(self.time_differences))}")
        stats.append(f"Current offset: {self.time_offset * 1000:+.2f}ms")

        if self.sync_accuracy:
            stats.append(f"Accuracy (std dev): ±{self.sync_accuracy * 1000:.2f}ms")

        if self.round_trip_times:
            rtt_ms = [rtt * 1000 for rtt in self.round_trip_times]
            stats.append(f"Round trip times (ms):")
            stats.append(f"  Min: {min(rtt_ms):.2f}")
            stats.append(f"  Max: {max(rtt_ms):.2f}")
            stats.append(f"  Avg: {statistics.mean(rtt_ms):.2f}")
            stats.append(f"  Med: {statistics.median(rtt_ms):.2f}")

        if self.time_differences:
            offset_ms = [diff * 1000 for diff in self.time_differences]
            filtered_ms = [diff * 1000 for diff in self._advanced_filter_outliers(self.time_differences)]

            stats.append(f"Time differences (all, ms):")
            stats.append(f"  Min: {min(offset_ms):+.2f}")
            stats.append(f"  Max: {max(offset_ms):+.2f}")
            stats.append(f"  Avg: {statistics.mean(offset_ms):+.2f}")
            stats.append(f"  Med: {statistics.median(offset_ms):+.2f}")

            if filtered_ms:
                stats.append(f"Time differences (filtered, ms):")
                stats.append(f"  Min: {min(filtered_ms):+.2f}")
                stats.append(f"  Max: {max(filtered_ms):+.2f}")
                stats.append(f"  Avg: {statistics.mean(filtered_ms):+.2f}")
                stats.append(f"  Med: {statistics.median(filtered_ms):+.2f}")

        return "\n".join(stats)


class SyncStatusWindow:
    """Separate window to show sync status without crowding terminal"""

    def __init__(self, forwarder):
        self.forwarder = forwarder
        self.window = None
        self.running = False
        self.update_thread = None

    def create_window(self):
        """Create the sync status window"""
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return

        self.window = tk.Tk()
        self.window.title("Instron Forwarder - Sync Status")
        self.window.geometry("400x300")
        self.window.configure(bg="#1e1e1e")

        # Make it stay on top but not steal focus
        self.window.attributes('-topmost', True)
        self.window.focus_force()
        self.window.after(100, lambda: self.window.attributes('-topmost', False))

        # Title
        title_label = tk.Label(
            self.window,
            text="🕐 Clock Sync Status",
            font=("Consolas", 14, "bold"),
            bg="#1e1e1e",
            fg="#00ff00"
        )
        title_label.pack(pady=10)

        # Status display
        self.status_text = tk.Text(
            self.window,
            font=("Consolas", 10),
            bg="#000000",
            fg="#00ff00",
            height=12,
            width=50,
            state=tk.DISABLED,
            wrap=tk.WORD
        )
        self.status_text.pack(pady=10, padx=10, fill="both", expand=True)

        # Control buttons
        button_frame = tk.Frame(self.window, bg="#1e1e1e")
        button_frame.pack(pady=5)

        tk.Button(
            button_frame,
            text="🔄 Force Sync",
            command=self.force_sync,
            bg="#4CAF50",
            fg="white",
            font=("Arial", 9)
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            button_frame,
            text="📊 Stats",
            command=self.show_stats,
            bg="#2196F3",
            fg="white",
            font=("Arial", 9)
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            button_frame,
            text="❌ Close",
            command=self.close_window,
            bg="#f44336",
            fg="white",
            font=("Arial", 9)
        ).pack(side=tk.LEFT, padx=5)

        # Handle window close
        self.window.protocol("WM_DELETE_WINDOW", self.close_window)

        # Start updating
        self.running = True
        self.update_display()

    def update_display(self):
        """Update the sync status display"""
        if not self.running or not self.window or not self.window.winfo_exists():
            return

        try:
            # Get sync info
            sync_info = self.forwarder.sync_manager.get_sync_info()
            sync_status = self.forwarder.sync_manager.format_sync_status()

            # Get forwarder stats
            current_time = datetime.now().strftime("%H:%M:%S")

            # Build status text
            status_content = f"""🕐 SYNC STATUS - {current_time}
{'=' * 40}

{sync_status}

📊 FORWARDER STATUS:
   State: {self.forwarder.current_state}
   Packets Processed: {self.forwarder.packets_processed:,}
   Events Forwarded: {self.forwarder.events_forwarded}
   Target: {self.forwarder.camera_ip}:{self.forwarder.camera_port}

🔧 SYNC DETAILS:
   Offset: {sync_info['time_offset_ms']:+.2f} ms
   Measurements: {sync_info['measurements_count']}"""

            if sync_info['sync_accuracy_ms']:
                status_content += f"\n   Accuracy: ±{sync_info['sync_accuracy_ms']:.2f} ms"

            if sync_info['round_trip_avg_ms']:
                status_content += f"\n   Avg RTT: {sync_info['round_trip_avg_ms']:.2f} ms"

            # Update display
            self.status_text.config(state=tk.NORMAL)
            self.status_text.delete(1.0, tk.END)
            self.status_text.insert(tk.END, status_content)
            self.status_text.config(state=tk.DISABLED)

            # Schedule next update
            self.window.after(5000, self.update_display)  # Update every 5 seconds

        except Exception as e:
            print(f"⚠ Sync window update error: {e}")

    def force_sync(self):
        """Force sync from window"""
        self.forwarder.force_sync_update()

    def show_stats(self):
        """Show detailed stats"""
        self.forwarder.show_sync_statistics()

    def close_window(self):
        """Close the sync status window"""
        self.running = False
        if self.window:
            self.window.destroy()
            self.window = None


class SystemClockAdjuster:
    """Handle system clock adjustments for both Windows and Linux"""

    @staticmethod
    def can_adjust_clock():
        """Check if we have permission to adjust system clock"""
        try:
            if platform.system() == "Windows":
                return ctypes.windll.shell32.IsUserAnAdmin()
            else:
                return os.geteuid() == 0
        except:
            return False

    @staticmethod
    def adjust_system_clock(offset_seconds):
        """Adjust system clock by offset_seconds"""
        try:
            if platform.system() == "Windows":
                return SystemClockAdjuster._adjust_windows_clock(offset_seconds)
            else:
                return SystemClockAdjuster._adjust_linux_clock(offset_seconds)
        except Exception as e:
            print(f"⚠ Clock adjustment failed: {e}")
            return False

    @staticmethod
    def _adjust_windows_clock(offset_seconds):
        """Adjust Windows system clock"""
        try:
            import ctypes
            from ctypes import wintypes

            # Get current system time
            class SYSTEMTIME(ctypes.Structure):
                _fields_ = [
                    ('wYear', wintypes.WORD),
                    ('wMonth', wintypes.WORD),
                    ('wDayOfWeek', wintypes.WORD),
                    ('wDay', wintypes.WORD),
                    ('wHour', wintypes.WORD),
                    ('wMinute', wintypes.WORD),
                    ('wSecond', wintypes.WORD),
                    ('wMilliseconds', wintypes.WORD),
                ]

            # Calculate new time
            current_time = datetime.now()
            new_time = current_time + timedelta(seconds=offset_seconds)

            # Set up SYSTEMTIME structure
            st = SYSTEMTIME()
            st.wYear = new_time.year
            st.wMonth = new_time.month
            st.wDay = new_time.day
            st.wHour = new_time.hour
            st.wMinute = new_time.minute
            st.wSecond = new_time.second
            st.wMilliseconds = new_time.microsecond // 1000
            st.wDayOfWeek = new_time.weekday()

            # Set system time
            result = ctypes.windll.kernel32.SetSystemTime(ctypes.byref(st))

            if result:
                print(f"✅ Windows clock adjusted by {offset_seconds * 1000:+.1f}ms")
                return True
            else:
                print(f"❌ Windows clock adjustment failed")
                return False

        except Exception as e:
            print(f"⚠ Windows clock adjustment error: {e}")
            return False

    @staticmethod
    def _adjust_linux_clock(offset_seconds):
        """Adjust Linux system clock"""
        try:
            import subprocess

            # Calculate new time
            current_time = datetime.now()
            new_time = current_time + timedelta(seconds=offset_seconds)

            # Format for date command
            time_string = new_time.strftime("%Y-%m-%d %H:%M:%S")

            # Use date command to set system time
            result = subprocess.run(['sudo', 'date', '-s', time_string],
                                    capture_output=True, text=True)

            if result.returncode == 0:
                print(f"✅ Linux clock adjusted by {offset_seconds * 1000:+.1f}ms")
                return True
            else:
                print(f"❌ Linux clock adjustment failed: {result.stderr}")
                return False

        except Exception as e:
            print(f"⚠ Linux clock adjustment error: {e}")
            return False


class InstronUDPForwarder:
    def __init__(self):
        self.capturing = False
        self.packet_buffer = deque(maxlen=10)  # Small rolling buffer
        self.current_state = "IDLE"
        self.last_data_time = None
        self.stats_thread = None
        self.sniff_stop_event = threading.Event()
        self.sniffer = None

        # Enhanced shutdown handling - separate forwarding vs app shutdown
        self.forwarding_interrupted = False
        self.app_shutdown_requested = False

        # UDP settings - direct to camera computer
        self.camera_ip = "192.168.1.1"  # Your camera computer IP
        self.camera_port = 9999
        self.udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

        # CLOCK SYNC - NEW FUNCTIONALITY FOR FORWARDER
        self.sync_manager = ClockSyncManager(is_forwarder=True)
        self.sync_thread = None

        # Instron interface - auto-detect or use known working one
        self.interface = self.find_instron_interface()

        # Packet classification
        self.BACKGROUND_SIZE = 90
        self.COMMAND_SIZES = [118, 122, 130, 134]
        self.DATA_SIZE = 498

        # Statistics
        self.packets_processed = 0
        self.events_forwarded = 0
        self.start_time = None
        self.session_start_time = None

        # LOGGING FUNCTIONALITY - Enhanced with sync
        self.log_directory = shared_logger.get_forwarder_log_directory()
        self.session_logs = []
        self.current_session = None
        self.ensure_log_directory()

        # Start clock sync service
        self.start_clock_sync()

    def start_clock_sync(self):
        """Start clock synchronization service - QUIET VERSION"""
        if self.sync_manager.start_sync_service():
            # Start quiet continuous sync
            self.sync_thread = threading.Thread(target=self.continuous_sync_quiet, daemon=True)
            self.sync_thread.start()
            print(f"✓ Clock sync initialized, will sync quietly with camera at {self.camera_ip}")
            print(f"💡 Use menu option 9 to show sync status window")
        else:
            print("⚠ Clock sync failed to start - continuing without sync")

    def continuous_sync_quiet(self):
        """Continuously sync with camera computer - QUIET VERSION"""
        sync_window = None

        while True:
            try:
                # Perform sync silently
                self.sync_manager.sync_with_remote(self.camera_ip)

                # Only print sync info if no GUI window is open
                if not hasattr(self, 'sync_status_window') or not self.sync_status_window.running:
                    offset_ms = self.sync_manager.time_offset * 1000
                    if abs(offset_ms) > 100:  # Only show if offset is significant
                        print(f"🕐 Sync: {offset_ms:+.1f}ms offset")

                time.sleep(30)  # Sync every 30 seconds

            except Exception as e:
                print(f"⚠ Continuous sync error: {e}")
                time.sleep(60)  # Wait longer on error

    def show_sync_status_window(self):
        """Show sync status in separate window"""
        if not hasattr(self, 'sync_status_window'):
            self.sync_status_window = SyncStatusWindow(self)

        # Run in separate thread to avoid blocking
        def create_window():
            self.sync_status_window.create_window()
            self.sync_status_window.window.mainloop()

        window_thread = threading.Thread(target=create_window, daemon=True)
        window_thread.start()


    def setup_signal_handlers(self):
        """Setup signal handlers that only stop forwarding, not the entire app"""

        def forwarding_signal_handler(signum, frame):
            if self.capturing:
                print(f"\n🛑 Ctrl+C detected - stopping forwarding and returning to menu...")
                self.forwarding_interrupted = True
                self.stop_forwarding()
            else:
                # If not currently forwarding, then shut down the app
                print(f"\n🔄 Shutting down application...")
                self.app_shutdown_requested = True
                self.show_final_log_locations()
                sys.exit(0)

        # Handle Ctrl+C and other termination signals
        signal.signal(signal.SIGINT, forwarding_signal_handler)
        if hasattr(signal, 'SIGTERM'):
            signal.signal(signal.SIGTERM, forwarding_signal_handler)

    def ensure_log_directory(self):
        """Create log directory if it doesn't exist"""
        try:
            # Directory is already created by shared_logger, just print info
            print(f"📁 Forwarder log directory: {self.log_directory}")
            shared_logger.print_directory_structure()
        except Exception as e:
            print(f"⚠ Error with log directory: {e}")

    def find_instron_interface(self):
        """Auto-detect Instron interface"""
        try:
            from scapy.all import get_if_list, get_if_addr

            # Known working interface from your setup
            known_interface = "\\Device\\NPF_{D61BC0F2-53D0-472F-BD56-050C3CB5AECF}"

            interfaces = get_if_list()

            # Try known interface first
            if known_interface in interfaces:
                return known_interface

            # Look for interface with 169.254.1.x IP
            for iface in interfaces:
                try:
                    addr = get_if_addr(iface)
                    if "169.254.1" in addr:
                        print(f"🔍 Found Instron interface: {iface} ({addr})")
                        return iface
                except:
                    continue

            # Fallback to first available
            return interfaces[0] if interfaces else None

        except Exception as e:
            print(f"⚠ Interface detection error: {e}")
            return None

    def start_new_forwarding_session(self):
        """Start a new forwarding session with logging and sync data - FIXED"""
        # FIX: Use datetime instead of datetime.datetime
        self.session_start_time = datetime.now()
        self.current_session = {
            'session_id': len(self.session_logs) + 1,
            'start_time': self.session_start_time,
            'start_timestamp_str': self.session_start_time.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3],
            'interface': self.interface,
            'camera_target': f"{self.camera_ip}:{self.camera_port}",
            'events_sent': [],
            'packets_processed': 0,
            'events_forwarded': 0,
            # Enhanced with sync data
            'start_local_timestamp': time.time(),
            'start_sync_timestamp': time.time() + self.sync_manager.time_offset,
            'sync_offset_at_start_ms': self.sync_manager.time_offset * 1000,
            'sync_accuracy_at_start_ms': self.sync_manager.sync_accuracy * 1000 if self.sync_manager.sync_accuracy else None
        }

        print(
            f"🚀 Started forwarding session #{self.current_session['session_id']} at {self.current_session['start_timestamp_str']}")
        print(f"   Clock sync offset: {self.current_session['sync_offset_at_start_ms']:+.1f}ms")

    def end_forwarding_session(self):
        """End current forwarding session and log results with sync data - FIXED"""
        if not self.current_session:
            return

        # FIX: Use datetime instead of datetime.datetime
        end_time = datetime.now()
        self.current_session['end_time'] = end_time
        self.current_session['end_timestamp_str'] = end_time.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]

        # Enhanced with sync data
        local_time = time.time()
        self.current_session['end_local_timestamp'] = local_time
        self.current_session['end_sync_timestamp'] = local_time + self.sync_manager.time_offset
        self.current_session['sync_offset_at_end_ms'] = self.sync_manager.time_offset * 1000
        self.current_session[
            'sync_accuracy_at_end_ms'] = self.sync_manager.sync_accuracy * 1000 if self.sync_manager.sync_accuracy else None

        # Calculate duration with high precision (both local and sync)
        duration = end_time - self.current_session['start_time']
        self.current_session['duration_seconds'] = duration.total_seconds()
        self.current_session['duration_formatted'] = self.format_duration(duration.total_seconds())

        # Sync-based duration
        sync_duration = self.current_session['end_sync_timestamp'] - self.current_session['start_sync_timestamp']
        self.current_session['sync_duration_seconds'] = sync_duration
        self.current_session['sync_duration_formatted'] = self.format_duration(sync_duration)

        # Final statistics
        self.current_session['final_packets_processed'] = self.packets_processed
        self.current_session['final_events_forwarded'] = self.events_forwarded

        # Calculate rates
        if self.current_session['duration_seconds'] > 0:
            self.current_session['packets_per_second'] = self.packets_processed / self.current_session[
                'duration_seconds']
            self.current_session['events_per_minute'] = (self.events_forwarded / self.current_session[
                'duration_seconds']) * 60
        else:
            self.current_session['packets_per_second'] = 0
            self.current_session['events_per_minute'] = 0

        # Add to session logs
        self.session_logs.append(self.current_session.copy())

        print(f"🏁 Ended forwarding session #{self.current_session['session_id']}")
        print(
            f"   Duration: {self.current_session['duration_formatted']} (sync: {self.current_session['sync_duration_formatted']})")
        print(f"   Packets: {self.packets_processed}, Events: {self.events_forwarded}")

        # Auto-save session log
        self.auto_save_session_log()

        # Clear current session
        self.current_session = None

    def format_duration(self, seconds):
        """Format duration in seconds to readable format"""
        if seconds < 60:
            return f"{seconds:.1f}s"
        elif seconds < 3600:
            minutes = int(seconds // 60)
            remaining_seconds = seconds % 60
            return f"{minutes}m {remaining_seconds:.0f}s"
        else:
            hours = int(seconds // 3600)
            minutes = int((seconds % 3600) // 60)
            remaining_seconds = seconds % 60
            return f"{hours}h {minutes}m {remaining_seconds:.0f}s"

    def log_event_sent(self, event_type, timestamp, success=True):
        """Log each event that was sent with microsecond precision and sync data"""
        if not self.current_session:
            return

        # Enhanced with sync data
        local_time = time.time()
        sync_time = local_time + self.sync_manager.time_offset

        event_log = {
            'timestamp': timestamp.strftime('%Y-%m-%d %H:%M:%S.%f'),  # Full microsecond precision
            'event_type': event_type,
            'success': success,
            'camera_target': f"{self.camera_ip}:{self.camera_port}",
            'instron_state': self.current_state,
            # Enhanced with sync data
            'local_timestamp': local_time,
            'sync_timestamp': sync_time,
            'sync_offset_ms': self.sync_manager.time_offset * 1000,
            'sync_accuracy_ms': self.sync_manager.sync_accuracy * 1000 if self.sync_manager.sync_accuracy else None
        }

        self.current_session['events_sent'].append(event_log)

    def optimized_packet_handler(self, packet):
        """Ultra-fast packet handler with minimal processing"""
        try:
            # Check if we should stop
            if not self.capturing or self.forwarding_interrupted:
                return

            from scapy.all import IP

            # Fast path - check IP layer only
            if not packet.haslayer(IP):
                return

            ip = packet[IP]

            # Quick Instron traffic check
            src_ip = ip.src
            if not (src_ip.startswith("169.254.1")):
                return

            self.packets_processed += 1

            # Fast packet classification
            size = len(packet)
            timestamp = datetime.now()
            direction = 'FROM_FRAME' if src_ip == '169.254.1.1' else 'TO_FRAME'

            # Minimal packet info for analysis
            packet_info = (timestamp, size, direction)
            self.packet_buffer.append(packet_info)

            # Fast pattern detection
            self.fast_button_detection(packet_info)

        except Exception:
            # Silently ignore errors for speed
            pass

    def fast_button_detection(self, packet_info):
        """Optimized button detection with minimal overhead"""
        timestamp, size, direction = packet_info

        # Track data stream (498-byte packets indicate test running)
        if size == self.DATA_SIZE and direction == 'FROM_FRAME':
            self.last_data_time = timestamp
            if self.current_state != "RUNNING":
                self.current_state = "RUNNING"
                self.send_trigger("START", timestamp)

        # Check for test stop (no data for 2+ seconds)
        elif self.current_state == "RUNNING" and self.last_data_time:
            time_since_data = (timestamp - self.last_data_time).total_seconds()
            if time_since_data > 2.0:
                self.current_state = "IDLE"
                self.send_trigger("STOP", timestamp)

    def send_trigger(self, event_type, timestamp):
        """Send UDP trigger to camera computer with enhanced sync data"""
        success = False
        try:
            # Enhanced payload with sync data
            local_time = time.time()
            sync_time = local_time + self.sync_manager.time_offset

            trigger_data = {
                'event': event_type,
                'local_ts': local_time,
                'sync_ts': sync_time,
                'offset_ms': self.sync_manager.time_offset * 1000,
                'accuracy_ms': self.sync_manager.sync_accuracy * 1000 if self.sync_manager.sync_accuracy else None,
                'timestamp_str': timestamp.strftime('%H:%M:%S.%f')[:-3]
            }

            # Send enhanced JSON data
            self.udp_socket.sendto(
                json.dumps(trigger_data).encode('utf-8'),
                (self.camera_ip, self.camera_port)
            )

            self.events_forwarded += 1
            success = True

            # Console feedback with sync info
            emoji = "🎬" if event_type == "START" else "🛑"
            time_str = timestamp.strftime('%H:%M:%S.%f')[:-3]
            offset_ms = self.sync_manager.time_offset * 1000
            print(
                f"{emoji} {event_type} → UDP sent to {self.camera_ip}:{self.camera_port} at {time_str} (sync: {offset_ms:+.1f}ms)")

        except Exception as e:
            print(f"⚠ UDP send error: {e}")

        # Log the event attempt with sync data
        self.log_event_sent(event_type, timestamp, success)

    def start_forwarding(self):
        """Start the UDP forwarder with enhanced shutdown handling"""
        try:
            from scapy.all import sniff, AsyncSniffer

            if not self.interface:
                print("⚠ No suitable network interface found")
                return

            print("🎯 INSTRON UDP FORWARDER WITH LOGGING & CLOCK SYNC")
            print("=" * 55)
            print(f"🔌 Interface: {self.interface}")
            print(f"📡 Sending to Camera: {self.camera_ip}:{self.camera_port}")
            print(f"🕐 Clock Sync: {self.sync_manager.format_sync_status()}")
            print(f"👀 Watching for Instron button events...")
            print(f"🎬 START events → Enhanced UDP broadcast with sync")
            print(f"🛑 STOP events → Enhanced UDP broadcast with sync")
            print(f"📊 Session logging enabled")
            print("Press Ctrl+C to stop forwarding and return to menu")
            print("=" * 55)

            # Start new session
            self.start_new_forwarding_session()

            self.capturing = True
            self.start_time = time.time()
            self.sniff_stop_event.clear()
            self.forwarding_interrupted = False

            # Reset counters
            self.packets_processed = 0
            self.events_forwarded = 0

            # Start statistics thread
            self.stats_thread = threading.Thread(target=self.stats_monitor, daemon=True)
            self.stats_thread.start()

            # Use AsyncSniffer for better control
            self.sniffer = AsyncSniffer(
                iface=self.interface,
                prn=self.optimized_packet_handler,
                filter="host 169.254.1.1 or host 169.254.1.2",
                store=0
            )

            self.sniffer.start()

            # Main loop with proper interruption handling
            try:
                while self.capturing and not self.forwarding_interrupted:
                    time.sleep(0.1)
            except KeyboardInterrupt:
                print("\n🛑 Ctrl+C detected, stopping forwarding...")
                self.forwarding_interrupted = True

            # Ensure clean shutdown of forwarding only
            self.stop_forwarding()

            if self.forwarding_interrupted:
                print("📋 Forwarding stopped - returning to main menu")

        except KeyboardInterrupt:
            print("\n🛑 Keyboard interrupt, stopping forwarding...")
            self.forwarding_interrupted = True
            self.stop_forwarding()
        except Exception as e:
            print(f"⚠ Forwarding error: {e}")
            print("💡 Make sure you're running as Administrator")
            self.stop_forwarding()

    def stats_monitor(self):
        """Monitor and display statistics with sync info"""
        while self.capturing and not self.forwarding_interrupted:
            time.sleep(10)  # Update every 10 seconds

            if self.start_time and not self.forwarding_interrupted:
                elapsed = time.time() - self.start_time
                rate = self.packets_processed / elapsed if elapsed > 0 else 0
                offset_ms = self.sync_manager.time_offset * 1000

                print(f"📊 Stats: {self.packets_processed} packets, "
                      f"{self.events_forwarded} events, "
                      f"{rate:.1f} pkt/sec, "
                      f"State: {self.current_state}, "
                      f"Sync: {offset_ms:+.1f}ms")

    def stop_forwarding(self):
        """Stop forwarding with enhanced cleanup - only stops forwarding, not app"""
        print(f"\n🔄 STOPPING FORWARDER...")

        # Set flags to stop forwarding operations
        self.capturing = False

        # Stop the sniffer properly
        if self.sniffer:
            try:
                self.sniffer.stop()
                print("✓ Packet sniffer stopped")
            except Exception as e:
                print(f"⚠ Sniffer stop error: {e}")

        # End current session
        self.end_forwarding_session()

        print(f"\n✅ FORWARDER STOPPED")
        print("=" * 30)

        if self.start_time:
            elapsed = time.time() - self.start_time
            rate = self.packets_processed / elapsed if elapsed > 0 else 0

            print(f"⏱ Runtime: {elapsed:.1f} seconds")
            print(f"📦 Packets processed: {self.packets_processed}")
            print(f"📡 Events forwarded: {self.events_forwarded}")
            print(f"⚡ Average rate: {rate:.1f} packets/sec")

        print("📋 Forwarding session ended - returning to menu")

    def show_final_log_locations(self):
        """Show log file locations when app is shutting down"""
        print(f"\n📁 LOG FILE LOCATIONS:")
        print("=" * 40)
        print(f"📂 Log Directory: {self.log_directory}")

        if self.session_logs:
            print(f"📊 Total Sessions Recorded: {len(self.session_logs)}")

            # Show recent log files
            try:
                log_files = []
                for file in os.listdir(self.log_directory):
                    if file.startswith("instron_") and (file.endswith(".csv") or file.endswith(".txt")):
                        log_files.append(file)

                if log_files:
                    print(f"📄 Recent Log Files:")
                    for log_file in sorted(log_files)[-5:]:  # Show last 5 files
                        file_path = os.path.join(self.log_directory, log_file)
                        file_size = os.path.getsize(file_path)
                        print(f"   • {log_file} ({file_size:,} bytes)")
                else:
                    print(f"📝 No log files found")

            except Exception as e:
                print(f"⚠ Error listing log files: {e}")
        else:
            print(f"📝 No sessions recorded in this run")

        print("=" * 40)
        print("👋 Goodbye!")
        print("💾 All log files saved in the directory above")

    def force_sync_update(self):
        """Force an immediate sync update"""
        if self.sync_manager.sync_with_remote(self.camera_ip):
            print(f"🔄 Sync update requested with camera at {self.camera_ip}")
            return True
        else:
            print(f"⚠ Sync update failed")
            return False

    def show_sync_statistics(self):
        """Show detailed sync statistics"""
        sync_info = self.sync_manager.get_sync_info()

        print("\n🕐 CLOCK SYNCHRONIZATION STATISTICS")
        print("=" * 50)
        print(f"Current Status: {self.sync_manager.format_sync_status()}")
        print(f"\nDetailed Information:")
        print(f"  Time Offset: {sync_info['time_offset_ms']:+.2f} ms")
        if sync_info['sync_accuracy_ms'] is not None:
            print(f"  Sync Accuracy: ±{sync_info['sync_accuracy_ms']:.2f} ms")
        else:
            print(f"  Sync Accuracy: Not available")
        print(f"  Last Sync: {sync_info['last_sync'] or 'Never'}")
        print(f"  Measurements: {sync_info['measurements_count']}")
        if sync_info['round_trip_avg_ms'] is not None:
            print(f"  Avg Round Trip: {sync_info['round_trip_avg_ms']:.2f} ms")
        else:
            print(f"  Avg Round Trip: Not available")

        print(f"\nCamera IP: {self.camera_ip}")
        print(f"Sync Port: {self.sync_manager.sync_port}")

        print(f"\nRecent Time Differences (ms):")
        if self.sync_manager.time_differences:
            recent_diffs = [f"{diff * 1000:+.2f}" for diff in self.sync_manager.time_differences[-10:]]
            print(f"  {recent_diffs}")
        else:
            print(f"  No measurements yet")

        print(f"\nRecent Round Trip Times (ms):")
        if self.sync_manager.round_trip_times:
            recent_rtts = [f"{rtt * 1000:.2f}" for rtt in self.sync_manager.round_trip_times[-10:]]
            print(f"  {recent_rtts}")
        else:
            print(f"  No measurements yet")

        print(f"\nNetwork Quality Assessment:")
        if sync_info['time_offset_ms'] is not None:
            offset_abs = abs(sync_info['time_offset_ms'])
            if offset_abs < 10:
                print(f"  ✅ Excellent (<10ms offset)")
            elif offset_abs < 50:
                print(f"  ⚠ Good (<50ms offset)")
            else:
                print(f"  ❌ Poor (>50ms offset)")
        else:
            print(f"  ⚠ No sync data available")

    def auto_save_session_log(self):
        """Automatically save session log with microsecond timestamps and sync data"""
        try:
            timestamp = datetime.now().strftime('%Y%m%d')
            filename = f"instron_forwarder_sessions_with_sync_{timestamp}.csv"
            filepath = shared_logger.get_log_file_path('forwarder', filename)

            # Append to daily log file
            file_exists = os.path.exists(filepath)

            with open(filepath, 'a', newline='', encoding='utf-8') as csvfile:
                fieldnames = ['session_id', 'start_timestamp_microseconds', 'end_timestamp_microseconds',
                              'start_timestamp_sync', 'end_timestamp_sync', 'duration_seconds_local',
                              'duration_seconds_sync', 'duration_formatted', 'interface', 'camera_target',
                              'packets_processed', 'events_forwarded', 'packets_per_second', 'events_per_minute',
                              'total_events_detail', 'sync_offset_start_ms', 'sync_offset_end_ms',
                              'sync_accuracy_start_ms', 'sync_accuracy_end_ms']
                writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

                # Write header only if file is new
                if not file_exists:
                    writer.writeheader()

                # Write the most recent session
                if self.session_logs:
                    latest_session = self.session_logs[-1]

                    # Create summary of events sent
                    events_detail = f"{len([e for e in latest_session['events_sent'] if e['event_type'] == 'START'])} START, " \
                                    f"{len([e for e in latest_session['events_sent'] if e['event_type'] == 'STOP'])} STOP"

                    # Use full microsecond timestamps for both local and sync
                    start_microsec = latest_session['start_time'].strftime('%Y-%m-%d %H:%M:%S.%f')
                    end_microsec = latest_session.get('end_time', datetime.now()).strftime('%Y-%m-%d %H:%M:%S.%f')

                    start_sync = datetime.fromtimestamp(latest_session['start_sync_timestamp']).strftime(
                        '%Y-%m-%d %H:%M:%S.%f')
                    end_sync = datetime.fromtimestamp(latest_session.get('end_sync_timestamp', time.time())).strftime(
                        '%Y-%m-%d %H:%M:%S.%f')

                    writer.writerow({
                        'session_id': latest_session['session_id'],
                        'start_timestamp_microseconds': start_microsec,
                        'end_timestamp_microseconds': end_microsec,
                        'start_timestamp_sync': start_sync,
                        'end_timestamp_sync': end_sync,
                        'duration_seconds_local': latest_session.get('duration_seconds', 0),
                        'duration_seconds_sync': latest_session.get('sync_duration_seconds', 0),
                        'duration_formatted': latest_session.get('duration_formatted', ''),
                        'interface': latest_session['interface'],
                        'camera_target': latest_session['camera_target'],
                        'packets_processed': latest_session.get('final_packets_processed', 0),
                        'events_forwarded': latest_session.get('final_events_forwarded', 0),
                        'packets_per_second': round(latest_session.get('packets_per_second', 0), 2),
                        'events_per_minute': round(latest_session.get('events_per_minute', 0), 2),
                        'total_events_detail': events_detail,
                        'sync_offset_start_ms': latest_session.get('sync_offset_at_start_ms', 0),
                        'sync_offset_end_ms': latest_session.get('sync_offset_at_end_ms', 0),
                        'sync_accuracy_start_ms': latest_session.get('sync_accuracy_at_start_ms', 0),
                        'sync_accuracy_end_ms': latest_session.get('sync_accuracy_at_end_ms', 0)
                    })

            print(f"💾 Session auto-saved with sync data to: {filepath}")

        except Exception as e:
            print(f"⚠ Auto-save failed: {e}")

    def export_detailed_logs(self):
        """Export detailed event logs with format choice and sync data"""
        if not self.session_logs:
            print("📝 No sessions to export!")
            return

        # Ask user for format preference
        print("\n📊 EXPORT FORMAT OPTIONS:")
        print("1. CSV files (Excel compatible)")
        print("2. TXT files (human readable)")
        print("3. Both CSV and TXT")

        format_choice = input("Choose format (1-3): ").strip()

        if format_choice not in ['1', '2', '3']:
            print("⚠ Invalid choice")
            return

        try:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

            # Export based on user choice
            if format_choice in ['1', '3']:  # CSV
                self._export_csv_logs(timestamp)

            if format_choice in ['2', '3']:  # TXT
                self._export_txt_logs(timestamp)

        except Exception as e:
            print(f"⚠ Export failed: {e}")

    def _export_csv_logs(self, timestamp):
        """Export CSV logs with microsecond timestamps and sync data"""
        # Export session summary with sync data
        session_file = f"instron_sessions_with_sync_export_{timestamp}.csv"
        session_path = shared_logger.get_log_file_path('export', session_file)

        with open(session_path, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = ['session_id', 'start_timestamp_microseconds', 'end_timestamp_microseconds',
                          'start_timestamp_sync', 'end_timestamp_sync', 'duration_seconds_local',
                          'duration_seconds_sync', 'duration_formatted', 'interface', 'camera_target',
                          'packets_processed', 'events_forwarded', 'packets_per_second', 'events_per_minute',
                          'sync_offset_start_ms', 'sync_offset_end_ms', 'sync_accuracy_start_ms',
                          'sync_accuracy_end_ms']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()

            for session in self.session_logs:
                start_microsec = session['start_time'].strftime('%Y-%m-%d %H:%M:%S.%f')
                end_microsec = session.get('end_time', datetime.now()).strftime('%Y-%m-%d %H:%M:%S.%f')

                start_sync = datetime.fromtimestamp(session['start_sync_timestamp']).strftime('%Y-%m-%d %H:%M:%S.%f')
                end_sync = datetime.fromtimestamp(session.get('end_sync_timestamp', time.time())).strftime(
                    '%Y-%m-%d %H:%M:%S.%f')

                writer.writerow({
                    'session_id': session['session_id'],
                    'start_timestamp_microseconds': start_microsec,
                    'end_timestamp_microseconds': end_microsec,
                    'start_timestamp_sync': start_sync,
                    'end_timestamp_sync': end_sync,
                    'duration_seconds_local': session.get('duration_seconds', 0),
                    'duration_seconds_sync': session.get('sync_duration_seconds', 0),
                    'duration_formatted': session.get('duration_formatted', ''),
                    'interface': session['interface'],
                    'camera_target': session['camera_target'],
                    'packets_processed': session.get('final_packets_processed', 0),
                    'events_forwarded': session.get('final_events_forwarded', 0),
                    'packets_per_second': round(session.get('packets_per_second', 0), 2),
                    'events_per_minute': round(session.get('events_per_minute', 0), 2),
                    'sync_offset_start_ms': session.get('sync_offset_at_start_ms', 0),
                    'sync_offset_end_ms': session.get('sync_offset_at_end_ms', 0),
                    'sync_accuracy_start_ms': session.get('sync_accuracy_at_start_ms', 0),
                    'sync_accuracy_end_ms': session.get('sync_accuracy_at_end_ms', 0)
                })

        # Export detailed event logs with sync data
        event_file = f"instron_events_with_sync_export_{timestamp}.csv"
        event_path = shared_logger.get_log_file_path('export', event_file)

        with open(event_path, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = ['session_id', 'event_timestamp_microseconds', 'event_timestamp_sync',
                          'event_type', 'success', 'camera_target', 'instron_state',
                          'sync_offset_ms', 'sync_accuracy_ms']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()

            for session in self.session_logs:
                for event in session['events_sent']:
                    # Convert timestamp string back to datetime for microsecond formatting
                    event_dt = datetime.strptime(event['timestamp'], '%Y-%m-%d %H:%M:%S.%f')
                    event_microsec = event_dt.strftime('%Y-%m-%d %H:%M:%S.%f')

                    # Sync timestamp
                    event_sync = datetime.fromtimestamp(
                        event.get('sync_timestamp', event.get('local_timestamp', time.time()))).strftime(
                        '%Y-%m-%d %H:%M:%S.%f')

                    writer.writerow({
                        'session_id': session['session_id'],
                        'event_timestamp_microseconds': event_microsec,
                        'event_timestamp_sync': event_sync,
                        'event_type': event['event_type'],
                        'success': event['success'],
                        'camera_target': event['camera_target'],
                        'instron_state': event['instron_state'],
                        'sync_offset_ms': event.get('sync_offset_ms', 0),
                        'sync_accuracy_ms': event.get('sync_accuracy_ms', 0)
                    })

        print(f"📊 CSV Sessions with sync data exported to: {session_path}")
        print(f"📊 CSV Events with sync data exported to: {event_path}")

    def _export_txt_logs(self, timestamp):
        """Export human-readable TXT logs with sync data"""
        # Export session summary as TXT with sync data
        session_file = f"instron_sessions_with_sync_export_{timestamp}.txt"
        session_path = shared_logger.get_log_file_path('export', session_file)

        with open(session_path, 'w', encoding='utf-8') as txtfile:
            txtfile.write("INSTRON FORWARDER SESSION SUMMARY WITH CLOCK SYNC\n")
            txtfile.write("=" * 60 + "\n")
            txtfile.write(f"Export Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')}\n")
            txtfile.write(f"Total Sessions: {len(self.session_logs)}\n")
            txtfile.write(f"Clock Sync Status: {self.sync_manager.format_sync_status()}\n\n")

            for session in self.session_logs:
                start_microsec = session['start_time'].strftime('%Y-%m-%d %H:%M:%S.%f')
                end_microsec = session.get('end_time', datetime.now()).strftime('%Y-%m-%d %H:%M:%S.%f')

                start_sync = datetime.fromtimestamp(session['start_sync_timestamp']).strftime('%Y-%m-%d %H:%M:%S.%f')
                end_sync = datetime.fromtimestamp(session.get('end_sync_timestamp', time.time())).strftime(
                    '%Y-%m-%d %H:%M:%S.%f')

                txtfile.write(f"Session #{session['session_id']}:\n")
                txtfile.write(f"  Start (Local): {start_microsec}\n")
                txtfile.write(
                    f"  Start (Sync):  {start_sync} (offset: {session.get('sync_offset_at_start_ms', 0):+.1f}ms)\n")
                txtfile.write(f"  End (Local):   {end_microsec}\n")
                txtfile.write(
                    f"  End (Sync):    {end_sync} (offset: {session.get('sync_offset_at_end_ms', 0):+.1f}ms)\n")
                txtfile.write(
                    f"  Duration (Local): {session.get('duration_formatted', 'N/A')} ({session.get('duration_seconds', 0):.6f} seconds)\n")
                txtfile.write(
                    f"  Duration (Sync):  {session.get('sync_duration_formatted', 'N/A')} ({session.get('sync_duration_seconds', 0):.6f} seconds)\n")
                txtfile.write(f"  Interface: {session['interface']}\n")
                txtfile.write(f"  Camera Target: {session['camera_target']}\n")
                txtfile.write(f"  Packets Processed: {session.get('final_packets_processed', 0):,}\n")
                txtfile.write(f"  Events Forwarded: {session.get('final_events_forwarded', 0)}\n")
                txtfile.write(
                    f"  Performance: {session.get('packets_per_second', 0):.2f} pkt/sec, {session.get('events_per_minute', 0):.2f} events/min\n")
                txtfile.write(f"  Sync Accuracy: ±{session.get('sync_accuracy_at_start_ms', 0):.1f}ms\n")
                txtfile.write("-" * 60 + "\n")

        # Export detailed event logs as TXT with sync data
        event_file = f"instron_events_with_sync_export_{timestamp}.txt"
        event_path = shared_logger.get_log_file_path('export', event_file)

        with open(event_path, 'w', encoding='utf-8') as txtfile:
            txtfile.write("INSTRON FORWARDER DETAILED EVENT LOG WITH CLOCK SYNC\n")
            txtfile.write("=" * 60 + "\n")
            txtfile.write(f"Export Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')}\n\n")

            for session in self.session_logs:
                txtfile.write(f"SESSION #{session['session_id']} EVENTS:\n")
                txtfile.write(f"Session Start: {session['start_time'].strftime('%Y-%m-%d %H:%M:%S.%f')}\n")
                txtfile.write("-" * 30 + "\n")

                if not session['events_sent']:
                    txtfile.write("  No events sent in this session\n")
                else:
                    for i, event in enumerate(session['events_sent'], 1):
                        # Convert timestamp string back to datetime for microsecond formatting
                        event_dt = datetime.strptime(event['timestamp'], '%Y-%m-%d %H:%M:%S.%f')
                        event_microsec = event_dt.strftime('%Y-%m-%d %H:%M:%S.%f')

                        # Sync timestamp
                        event_sync = datetime.fromtimestamp(
                            event.get('sync_timestamp', event.get('local_timestamp', time.time()))).strftime(
                            '%Y-%m-%d %H:%M:%S.%f')

                        status = "✅ SUCCESS" if event['success'] else "❌ FAILED"
                        emoji = "🎬" if event['event_type'] == "START" else "🛑"

                        txtfile.write(f"  Event {i:2d}: {emoji} {event['event_type']} at {event_microsec}\n")
                        txtfile.write(
                            f"           Sync Time: {event_sync} (offset: {event.get('sync_offset_ms', 0):+.1f}ms)\n")
                        txtfile.write(f"           Status: {status}\n")
                        txtfile.write(f"           Target: {event['camera_target']}\n")
                        txtfile.write(f"           Instron State: {event['instron_state']}\n")
                        txtfile.write(f"           Sync Accuracy: ±{event.get('sync_accuracy_ms', 0):.1f}ms\n")
                        txtfile.write("\n")

                txtfile.write("=" * 60 + "\n")

        print(f"📄 TXT Sessions with sync data exported to: {session_path}")
        print(f"📄 TXT Events with sync data exported to: {event_path}")

    def show_session_statistics(self):
        """Show detailed session statistics with sync data"""
        if not self.session_logs:
            print("📝 No sessions recorded yet!")
            return

        print("\n📊 FORWARDER SESSION STATISTICS WITH CLOCK SYNC")
        print("=" * 55)

        total_sessions = len(self.session_logs)
        total_duration = sum(s.get('duration_seconds', 0) for s in self.session_logs)
        total_packets = sum(s.get('final_packets_processed', 0) for s in self.session_logs)
        total_events = sum(s.get('final_events_forwarded', 0) for s in self.session_logs)

        print(f"📈 Summary:")
        print(f"   Total Sessions: {total_sessions}")
        print(f"   Total Runtime: {self.format_duration(total_duration)}")
        print(f"   Total Packets: {total_packets:,}")
        print(f"   Total Events: {total_events}")
        print(f"   Current Sync Status: {self.sync_manager.format_sync_status()}")

        if total_duration > 0:
            print(f"   Avg Packets/sec: {total_packets / total_duration:.1f}")
            print(f"   Avg Events/min: {(total_events / total_duration) * 60:.1f}")

        print(f"\n📋 Recent Sessions:")
        print(f"{'ID':<4} {'Start Time':<20} {'Duration':<12} {'Packets':<8} {'Events':<8} {'Sync Offset':<12}")
        print("-" * 75)

        for session in self.session_logs[-10:]:  # Show last 10 sessions
            start_time = session['start_timestamp_str'].split()[1][:8]  # Just time part
            duration = session.get('duration_formatted', 'N/A')
            packets = session.get('final_packets_processed', 0)
            events = session.get('final_events_forwarded', 0)
            sync_offset = session.get('sync_offset_at_start_ms', 0)

            print(
                f"{session['session_id']:<4} {start_time:<20} {duration:<12} {packets:<8} {events:<8} {sync_offset:+.1f}ms")

    def test_udp_broadcast(self):
        """Test UDP broadcasting with logging and sync data"""
        print("🧪 TESTING UDP BROADCAST WITH LOGGING & SYNC")
        print("-" * 45)

        # Start a test session
        if not self.current_session:
            self.start_new_forwarding_session()

        test_events = ["START", "STOP"]

        for event in test_events:
            timestamp = datetime.now()
            self.send_trigger(event, timestamp)
            print(f"📡 Sent test {event} event with sync data")
            time.sleep(1)

        print("✅ UDP test complete")
        print("📞 Check camera computer for received messages with sync data")
        print("📝 Events logged in current session")

    def manual_trigger(self):
        """Manually send triggers for testing with logging and sync data"""
        # Start a session if none exists
        if not self.current_session:
            self.start_new_forwarding_session()

        while True:
            print("\n🎮 MANUAL TRIGGER MODE (with logging & sync)")
            print("1. Send START")
            print("2. Send STOP")
            print("3. View current session")
            print("4. Force sync update")
            print("5. View sync statistics")
            print("6. Return to main menu")

            choice = input("Choice (1-6): ").strip()

            if choice == "1":
                self.send_trigger("START", datetime.now())
            elif choice == "2":
                self.send_trigger("STOP", datetime.now())
            elif choice == "3":
                if self.current_session:
                    print(f"\n📊 Current Session #{self.current_session['session_id']}:")
                    print(f"   Started: {self.current_session['start_timestamp_str']}")
                    print(f"   Events sent: {len(self.current_session['events_sent'])}")
                    print(f"   Target: {self.current_session['camera_target']}")
                    print(f"   Sync offset at start: {self.current_session.get('sync_offset_at_start_ms', 0):+.1f}ms")
                else:
                    print("📝 No active session")
            elif choice == "4":
                self.force_sync_update()
            elif choice == "5":
                self.show_sync_statistics()
            elif choice == "6":
                if self.current_session:
                    self.end_forwarding_session()
                break
            else:
                print("⚠ Invalid choice")


def main():
    # Set console window icon and title for Windows
    try:
        import ctypes
        if hasattr(ctypes, 'windll'):
            # Set console window title
            ctypes.windll.kernel32.SetConsoleTitleW("Instron UDP Forwarder with Logging & Clock Sync")

            # Try to set console icon
            try:
                import os
                if os.path.exists("play.ico"):
                    import win32gui
                    import win32con
                    hwnd = win32gui.GetForegroundWindow()
                    icon = win32gui.LoadImage(None, "play.ico", win32con.IMAGE_ICON, 0, 0, win32con.LR_LOADFROMFILE)
                    win32gui.SendMessage(hwnd, win32con.WM_SETICON, win32con.ICON_SMALL, icon)
                    win32gui.SendMessage(hwnd, win32con.WM_SETICON, win32con.ICON_BIG, icon)
            except ImportError:
                pass
            except Exception:
                pass

    except Exception:
        pass

    print("🎯 INSTRON UDP FORWARDER WITH ENHANCED LOGGING & CLOCK SYNC")
    print("=" * 65)
    print("🎬 Play Icon: Forwards Instron button events via UDP")
    print("📊 Enhanced with session logging, statistics & clock synchronization")
    print("🕐 Automatic clock sync with camera computer")
    print("🔄 Ctrl+C in forwarding mode returns to menu")
    print("🔄 Ctrl+C in menu shuts down app (shows log locations)")
    print("💻 Install this on the Frame Computer")
    if os.path.exists("play.ico"):
        print("🎨 Icon: play.ico loaded")
    print()

    forwarder = InstronUDPForwarder()

    # Setup signal handlers after creating forwarder
    forwarder.setup_signal_handlers()

    try:
        while not forwarder.app_shutdown_requested:
            print("\nChoose action:")
            print("  1. Start UDP Forwarding (Ctrl+C returns to menu)")
            print("🧪 2. Test UDP Broadcast")
            print("🎮 3. Manual Trigger Mode")
            print("🔌 4. Check Network Interface")
            print("📊 5. View Session Statistics")
            print("📁 6. Export Detailed Logs")
            print("🕐 7. Force Sync Update")
            print("📈 8. View Sync Statistics")
            print("🪟 9. Show Sync Status Window")  # NEW OPTION
            print("🚪 0. Exit (shows log file locations)")

            choice = input("\nChoice (0-9): ").strip()

            if choice == "1":
                forwarder.start_forwarding()
                forwarder.forwarding_interrupted = False

            elif choice == "2":
                forwarder.test_udp_broadcast()

            elif choice == "3":
                forwarder.manual_trigger()

            elif choice == "4":
                interface = forwarder.find_instron_interface()
                if interface:
                    print(f"✅ Found interface: {interface}")
                else:
                    print("⚠ No Instron interface detected")

            elif choice == "5":
                forwarder.show_session_statistics()

            elif choice == "6":
                forwarder.export_detailed_logs()

            elif choice == "7":
                forwarder.force_sync_update()

            elif choice == "8":
                forwarder.show_sync_statistics()

            elif choice == "9":  # NEW: Show sync status window
                print("🪟 Opening sync status window...")
                forwarder.show_sync_status_window()

            elif choice == "0":
                print("🔄 Exiting application...")
                forwarder.show_final_log_locations()
                break

            else:
                print("⚠ Invalid choice")

            if not forwarder.app_shutdown_requested and not forwarder.forwarding_interrupted:
                input("\nPress Enter to continue...")

    except KeyboardInterrupt:
        print("\n🔄 Exiting application...")
        forwarder.show_final_log_locations()
    except Exception as e:
        print(f"⚠ Application error: {e}")
        forwarder.show_final_log_locations()


if __name__ == "__main__":
    main()