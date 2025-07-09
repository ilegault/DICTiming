#!/usr/bin/env python3
"""
Instron Frame Computer - UDP Forwarder with Enhanced Logging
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
from datetime import datetime
from collections import deque
from pathlib import Path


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

        # LOGGING FUNCTIONALITY - NEW
        self.log_directory = str(Path.home() / "Instron_Forwarder_Logs")
        self.session_logs = []
        self.current_session = None
        self.ensure_log_directory()

    def setup_signal_handlers(self):
        """Setup signal handlers that only stop forwarding, not the entire app"""

        def forwarding_signal_handler(signum, frame):
            if self.capturing:
                print(f"\n🛑 Ctrl+C detected - stopping forwarding and returning to menu...")
                self.forwarding_interrupted = True
                self.stop_forwarding()
            else:
                # If not currently forwarding, then shut down the app
                print(f"\n🛑 Shutting down application...")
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
            os.makedirs(self.log_directory, exist_ok=True)
            print(f"📁 Forwarder log directory: {self.log_directory}")
        except Exception as e:
            print(f"❌ Error creating log directory: {e}")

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
                        print(f"🎯 Found Instron interface: {iface} ({addr})")
                        return iface
                except:
                    continue

            # Fallback to first available
            return interfaces[0] if interfaces else None

        except Exception as e:
            print(f"⚠️ Interface detection error: {e}")
            return None

    def start_new_forwarding_session(self):
        """Start a new forwarding session with logging"""
        self.session_start_time = datetime.now()
        self.current_session = {
            'session_id': len(self.session_logs) + 1,
            'start_time': self.session_start_time,
            'start_timestamp_str': self.session_start_time.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3],
            'interface': self.interface,
            'camera_target': f"{self.camera_ip}:{self.camera_port}",
            'events_sent': [],
            'packets_processed': 0,
            'events_forwarded': 0
        }

        print(
            f"📊 Started forwarding session #{self.current_session['session_id']} at {self.current_session['start_timestamp_str']}")

    def end_forwarding_session(self):
        """End current forwarding session and log results"""
        if not self.current_session:
            return

        end_time = datetime.now()
        self.current_session['end_time'] = end_time
        self.current_session['end_timestamp_str'] = end_time.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]

        # Calculate session duration
        duration = end_time - self.current_session['start_time']
        self.current_session['duration_seconds'] = duration.total_seconds()
        self.current_session['duration_formatted'] = self.format_duration(duration.total_seconds())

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

        print(f"📊 Ended forwarding session #{self.current_session['session_id']}")
        print(f"   Duration: {self.current_session['duration_formatted']}")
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
        """Log each event that was sent with microsecond precision"""
        if not self.current_session:
            return

        event_log = {
            'timestamp': timestamp.strftime('%Y-%m-%d %H:%M:%S.%f'),  # Full microsecond precision
            'event_type': event_type,
            'success': success,
            'camera_target': f"{self.camera_ip}:{self.camera_port}",
            'instron_state': self.current_state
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
        """Send UDP trigger to camera computer with logging"""
        success = False
        try:
            # Minimal payload for speed
            trigger_data = f"{event_type}:{timestamp.strftime('%H:%M:%S.%f')[:-3]}"

            # Direct UDP to camera computer
            self.udp_socket.sendto(
                trigger_data.encode('utf-8'),
                (self.camera_ip, self.camera_port)
            )

            self.events_forwarded += 1
            success = True

            # Console feedback
            emoji = "🟢" if event_type == "START" else "🔴"
            time_str = timestamp.strftime('%H:%M:%S.%f')[:-3]
            print(f"{emoji} {event_type} → UDP sent to {self.camera_ip}:{self.camera_port} at {time_str}")

        except Exception as e:
            print(f"❌ UDP send error: {e}")

        # Log the event attempt
        self.log_event_sent(event_type, timestamp, success)

    def start_forwarding(self):
        """Start the UDP forwarder with enhanced shutdown handling"""
        try:
            from scapy.all import sniff, AsyncSniffer

            if not self.interface:
                print("❌ No suitable network interface found")
                return

            print("🚀 INSTRON UDP FORWARDER WITH LOGGING")
            print("=" * 45)
            print(f"📡 Interface: {self.interface}")
            print(f"📤 Sending to Camera: {self.camera_ip}:{self.camera_port}")
            print(f"🎯 Watching for Instron button events...")
            print(f"🟢 START events → UDP broadcast")
            print(f"🔴 STOP events → UDP broadcast")
            print(f"📊 Session logging enabled")
            print("Press Ctrl+C to stop forwarding and return to menu")
            print("=" * 45)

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
                print("✅ Forwarding stopped - returning to main menu")

        except KeyboardInterrupt:
            print("\n🛑 Keyboard interrupt, stopping forwarding...")
            self.forwarding_interrupted = True
            self.stop_forwarding()
        except Exception as e:
            print(f"❌ Forwarding error: {e}")
            print("💡 Make sure you're running as Administrator")
            self.stop_forwarding()

    def stats_monitor(self):
        """Monitor and display statistics"""
        while self.capturing and not self.forwarding_interrupted:
            time.sleep(10)  # Update every 10 seconds

            if self.start_time and not self.forwarding_interrupted:
                elapsed = time.time() - self.start_time
                rate = self.packets_processed / elapsed if elapsed > 0 else 0

                print(f"📊 Stats: {self.packets_processed} packets, "
                      f"{self.events_forwarded} events, "
                      f"{rate:.1f} pkt/sec, "
                      f"State: {self.current_state}")

    def stop_forwarding(self):
        """Stop forwarding with enhanced cleanup - only stops forwarding, not app"""
        print(f"\n🛑 STOPPING FORWARDER...")

        # Set flags to stop forwarding operations
        self.capturing = False

        # Stop the sniffer properly
        if self.sniffer:
            try:
                self.sniffer.stop()
                print("✅ Packet sniffer stopped")
            except Exception as e:
                print(f"⚠️ Sniffer stop error: {e}")

        # End current session
        self.end_forwarding_session()

        print(f"\n🛑 FORWARDER STOPPED")
        print("=" * 30)

        if self.start_time:
            elapsed = time.time() - self.start_time
            rate = self.packets_processed / elapsed if elapsed > 0 else 0

            print(f"⏱️  Runtime: {elapsed:.1f} seconds")
            print(f"📦 Packets processed: {self.packets_processed}")
            print(f"🎯 Events forwarded: {self.events_forwarded}")
            print(f"📊 Average rate: {rate:.1f} packets/sec")

        print("✅ Forwarding session ended - returning to menu")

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
                    print(f"📄 No log files found")

            except Exception as e:
                print(f"⚠️ Error listing log files: {e}")
        else:
            print(f"📄 No sessions recorded in this run")

        print("=" * 40)
        print("👋 Goodbye!")
        print("📁 All log files saved in the directory above")

    def auto_save_session_log(self):
        """Automatically save session log with microsecond timestamps"""
        try:
            timestamp = datetime.now().strftime('%Y%m%d')
            filename = f"instron_forwarder_sessions_{timestamp}.csv"
            filepath = os.path.join(self.log_directory, filename)

            # Append to daily log file
            file_exists = os.path.exists(filepath)

            with open(filepath, 'a', newline='', encoding='utf-8') as csvfile:
                fieldnames = ['session_id', 'start_timestamp_microseconds', 'end_timestamp_microseconds',
                              'duration_seconds',
                              'duration_formatted', 'interface', 'camera_target', 'packets_processed',
                              'events_forwarded', 'packets_per_second', 'events_per_minute', 'total_events_detail']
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

                    # Use full microsecond timestamps
                    start_microsec = latest_session['start_time'].strftime('%Y-%m-%d %H:%M:%S.%f')
                    end_microsec = latest_session.get('end_time', datetime.now()).strftime('%Y-%m-%d %H:%M:%S.%f')

                    writer.writerow({
                        'session_id': latest_session['session_id'],
                        'start_timestamp_microseconds': start_microsec,
                        'end_timestamp_microseconds': end_microsec,
                        'duration_seconds': latest_session.get('duration_seconds', 0),
                        'duration_formatted': latest_session.get('duration_formatted', ''),
                        'interface': latest_session['interface'],
                        'camera_target': latest_session['camera_target'],
                        'packets_processed': latest_session.get('final_packets_processed', 0),
                        'events_forwarded': latest_session.get('final_events_forwarded', 0),
                        'packets_per_second': round(latest_session.get('packets_per_second', 0), 2),
                        'events_per_minute': round(latest_session.get('events_per_minute', 0), 2),
                        'total_events_detail': events_detail
                    })

            print(f"💾 Session auto-saved to: {filepath}")

        except Exception as e:
            print(f"❌ Auto-save failed: {e}")

    def export_detailed_logs(self):
        """Export detailed event logs with format choice"""
        if not self.session_logs:
            print("❌ No sessions to export!")
            return

        # Ask user for format preference
        print("\n📁 EXPORT FORMAT OPTIONS:")
        print("1. CSV files (Excel compatible)")
        print("2. TXT files (human readable)")
        print("3. Both CSV and TXT")

        format_choice = input("Choose format (1-3): ").strip()

        if format_choice not in ['1', '2', '3']:
            print("❌ Invalid choice")
            return

        try:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

            # Export based on user choice
            if format_choice in ['1', '3']:  # CSV
                self._export_csv_logs(timestamp)

            if format_choice in ['2', '3']:  # TXT
                self._export_txt_logs(timestamp)

        except Exception as e:
            print(f"❌ Export failed: {e}")

    def _export_csv_logs(self, timestamp):
        """Export CSV logs with microsecond timestamps"""
        # Export session summary
        session_file = f"instron_sessions_export_{timestamp}.csv"
        session_path = os.path.join(self.log_directory, session_file)

        with open(session_path, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = ['session_id', 'start_timestamp_microseconds', 'end_timestamp_microseconds',
                          'duration_seconds',
                          'duration_formatted', 'interface', 'camera_target', 'packets_processed',
                          'events_forwarded', 'packets_per_second', 'events_per_minute']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()

            for session in self.session_logs:
                start_microsec = session['start_time'].strftime('%Y-%m-%d %H:%M:%S.%f')
                end_microsec = session.get('end_time', datetime.now()).strftime('%Y-%m-%d %H:%M:%S.%f')

                writer.writerow({
                    'session_id': session['session_id'],
                    'start_timestamp_microseconds': start_microsec,
                    'end_timestamp_microseconds': end_microsec,
                    'duration_seconds': session.get('duration_seconds', 0),
                    'duration_formatted': session.get('duration_formatted', ''),
                    'interface': session['interface'],
                    'camera_target': session['camera_target'],
                    'packets_processed': session.get('final_packets_processed', 0),
                    'events_forwarded': session.get('final_events_forwarded', 0),
                    'packets_per_second': round(session.get('packets_per_second', 0), 2),
                    'events_per_minute': round(session.get('events_per_minute', 0), 2)
                })

        # Export detailed event logs
        event_file = f"instron_events_export_{timestamp}.csv"
        event_path = os.path.join(self.log_directory, event_file)

        with open(event_path, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = ['session_id', 'event_timestamp_microseconds', 'event_type', 'success',
                          'camera_target', 'instron_state']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()

            for session in self.session_logs:
                for event in session['events_sent']:
                    # Convert timestamp string back to datetime for microsecond formatting
                    event_dt = datetime.strptime(event['timestamp'], '%Y-%m-%d %H:%M:%S.%f')
                    event_microsec = event_dt.strftime('%Y-%m-%d %H:%M:%S.%f')

                    writer.writerow({
                        'session_id': session['session_id'],
                        'event_timestamp_microseconds': event_microsec,
                        'event_type': event['event_type'],
                        'success': event['success'],
                        'camera_target': event['camera_target'],
                        'instron_state': event['instron_state']
                    })

        print(f"✅ CSV Sessions exported to: {session_path}")
        print(f"✅ CSV Events exported to: {event_path}")

    def _export_txt_logs(self, timestamp):
        """Export human-readable TXT logs"""
        # Export session summary as TXT
        session_file = f"instron_sessions_export_{timestamp}.txt"
        session_path = os.path.join(self.log_directory, session_file)

        with open(session_path, 'w', encoding='utf-8') as txtfile:
            txtfile.write("INSTRON FORWARDER SESSION SUMMARY\n")
            txtfile.write("=" * 50 + "\n")
            txtfile.write(f"Export Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')}\n")
            txtfile.write(f"Total Sessions: {len(self.session_logs)}\n\n")

            for session in self.session_logs:
                start_microsec = session['start_time'].strftime('%Y-%m-%d %H:%M:%S.%f')
                end_microsec = session.get('end_time', datetime.now()).strftime('%Y-%m-%d %H:%M:%S.%f')

                txtfile.write(f"Session #{session['session_id']}:\n")
                txtfile.write(f"  Start: {start_microsec}\n")
                txtfile.write(f"  End:   {end_microsec}\n")
                txtfile.write(
                    f"  Duration: {session.get('duration_formatted', 'N/A')} ({session.get('duration_seconds', 0):.6f} seconds)\n")
                txtfile.write(f"  Interface: {session['interface']}\n")
                txtfile.write(f"  Camera Target: {session['camera_target']}\n")
                txtfile.write(f"  Packets Processed: {session.get('final_packets_processed', 0):,}\n")
                txtfile.write(f"  Events Forwarded: {session.get('final_events_forwarded', 0)}\n")
                txtfile.write(
                    f"  Performance: {session.get('packets_per_second', 0):.2f} pkt/sec, {session.get('events_per_minute', 0):.2f} events/min\n")
                txtfile.write("-" * 50 + "\n")

        # Export detailed event logs as TXT
        event_file = f"instron_events_export_{timestamp}.txt"
        event_path = os.path.join(self.log_directory, event_file)

        with open(event_path, 'w', encoding='utf-8') as txtfile:
            txtfile.write("INSTRON FORWARDER DETAILED EVENT LOG\n")
            txtfile.write("=" * 50 + "\n")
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

                        status = "✅ SUCCESS" if event['success'] else "❌ FAILED"
                        emoji = "🟢" if event['event_type'] == "START" else "🔴"

                        txtfile.write(f"  Event {i:2d}: {emoji} {event['event_type']} at {event_microsec}\n")
                        txtfile.write(f"           Status: {status}\n")
                        txtfile.write(f"           Target: {event['camera_target']}\n")
                        txtfile.write(f"           Instron State: {event['instron_state']}\n")
                        txtfile.write("\n")

                txtfile.write("=" * 50 + "\n")

        print(f"✅ TXT Sessions exported to: {session_path}")
        print(f"✅ TXT Events exported to: {event_path}")

    def show_session_statistics(self):
        """Show detailed session statistics"""
        if not self.session_logs:
            print("❌ No sessions recorded yet!")
            return

        print("\n📊 FORWARDER SESSION STATISTICS")
        print("=" * 45)

        total_sessions = len(self.session_logs)
        total_duration = sum(s.get('duration_seconds', 0) for s in self.session_logs)
        total_packets = sum(s.get('final_packets_processed', 0) for s in self.session_logs)
        total_events = sum(s.get('final_events_forwarded', 0) for s in self.session_logs)

        print(f"📈 Summary:")
        print(f"   Total Sessions: {total_sessions}")
        print(f"   Total Runtime: {self.format_duration(total_duration)}")
        print(f"   Total Packets: {total_packets:,}")
        print(f"   Total Events: {total_events}")

        if total_duration > 0:
            print(f"   Avg Packets/sec: {total_packets / total_duration:.1f}")
            print(f"   Avg Events/min: {(total_events / total_duration) * 60:.1f}")

        print(f"\n📋 Recent Sessions:")
        print(f"{'ID':<4} {'Start Time':<20} {'Duration':<12} {'Packets':<8} {'Events':<8}")
        print("-" * 65)

        for session in self.session_logs[-10:]:  # Show last 10 sessions
            start_time = session['start_timestamp_str'].split()[1][:8]  # Just time part
            duration = session.get('duration_formatted', 'N/A')
            packets = session.get('final_packets_processed', 0)
            events = session.get('final_events_forwarded', 0)

            print(f"{session['session_id']:<4} {start_time:<20} {duration:<12} {packets:<8} {events:<8}")

    def test_udp_broadcast(self):
        """Test UDP broadcasting with logging"""
        print("🧪 TESTING UDP BROADCAST WITH LOGGING")
        print("-" * 40)

        # Start a test session
        if not self.current_session:
            self.start_new_forwarding_session()

        test_events = ["START", "STOP"]

        for event in test_events:
            timestamp = datetime.now()
            self.send_trigger(event, timestamp)
            print(f"✅ Sent test {event} event")
            time.sleep(1)

        print("🧪 UDP test complete")
        print("📡 Check camera computer for received messages")
        print("📊 Events logged in current session")

    def manual_trigger(self):
        """Manually send triggers for testing with logging"""
        # Start a session if none exists
        if not self.current_session:
            self.start_new_forwarding_session()

        while True:
            print("\n🎮 MANUAL TRIGGER MODE (with logging)")
            print("1. Send START")
            print("2. Send STOP")
            print("3. View current session")
            print("4. Return to main menu")

            choice = input("Choice (1-4): ").strip()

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
                else:
                    print("❌ No active session")
            elif choice == "4":
                if self.current_session:
                    self.end_forwarding_session()
                break
            else:
                print("❌ Invalid choice")


def main():
    # Set console window icon and title for Windows
    try:
        import ctypes
        if hasattr(ctypes, 'windll'):
            # Set console window title
            ctypes.windll.kernel32.SetConsoleTitleW("Instron UDP Forwarder with Logging")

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

    print("🚀 INSTRON UDP FORWARDER WITH ENHANCED LOGGING")
    print("=" * 50)
    print("📡 Play Icon: Forwards Instron button events via UDP")
    print("📊 Enhanced with session logging and statistics")
    print("🔄 Ctrl+C in forwarding mode returns to menu")
    print("🛑 Ctrl+C in menu shuts down app (shows log locations)")
    print("🎯 Install this on the Frame Computer")
    if os.path.exists("play.ico"):
        print("▶️  Icon: play.ico loaded")
    print()

    forwarder = InstronUDPForwarder()

    # Setup signal handlers after creating forwarder
    forwarder.setup_signal_handlers()

    try:
        while not forwarder.app_shutdown_requested:
            print("\nChoose action:")
            print("▶️  1. Start UDP Forwarding (Ctrl+C returns to menu)")
            print("🧪 2. Test UDP Broadcast")
            print("🎮 3. Manual Trigger Mode")
            print("🔍 4. Check Network Interface")
            print("📊 5. View Session Statistics")
            print("📁 6. Export Detailed Logs")
            print("❌ 7. Exit (shows log file locations)")

            choice = input("\nChoice (1-7): ").strip()

            if choice == "1":
                forwarder.start_forwarding()
                # After forwarding ends, reset the interrupt flag and continue menu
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
                    print("❌ No Instron interface detected")

            elif choice == "5":
                forwarder.show_session_statistics()

            elif choice == "6":
                forwarder.export_detailed_logs()

            elif choice == "7":
                print("🛑 Exiting application...")
                forwarder.show_final_log_locations()
                break

            else:
                print("❌ Invalid choice")

            if not forwarder.app_shutdown_requested and not forwarder.forwarding_interrupted:
                input("\nPress Enter to continue...")

    except KeyboardInterrupt:
        print("\n🛑 Exiting application...")
        forwarder.show_final_log_locations()
    except Exception as e:
        print(f"❌ Application error: {e}")
        forwarder.show_final_log_locations()


if __name__ == "__main__":
    main()