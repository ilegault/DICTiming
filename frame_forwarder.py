#!/usr/bin/env python3
"""
Instron Frame Computer - UDP Forwarder
Lightweight packet sniffer that forwards START/STOP events via UDP
Install on the computer connected to the Instron frame
Icon: play.ico (play button icon for forwarder functionality)
"""

import time
import socket
import threading
import os
from datetime import datetime
from collections import deque


class InstronUDPForwarder:
    def __init__(self):
        self.capturing = False
        self.packet_buffer = deque(maxlen=10)  # Small rolling buffer
        self.current_state = "IDLE"
        self.last_data_time = None
        self.stats_thread = None
        self.sniff_stop_event = threading.Event()

        # UDP settings - direct to camera computer
        self.camera_ip = "192.168.1.1"  # Your camera computer IP
        self.camera_port = 9999
        self.udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # No broadcast needed for direct targeting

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

    def optimized_packet_handler(self, packet):
        """Ultra-fast packet handler with minimal processing"""
        try:
            # Check if we should stop
            if not self.capturing:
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
        """Send UDP trigger to camera computer"""
        try:
            # Minimal payload for speed
            trigger_data = f"{event_type}:{timestamp.strftime('%H:%M:%S.%f')[:-3]}"

            # Direct UDP to camera computer
            self.udp_socket.sendto(
                trigger_data.encode('utf-8'),
                (self.camera_ip, self.camera_port)
            )

            self.events_forwarded += 1

            # Console feedback
            emoji = "🟢" if event_type == "START" else "🔴"
            time_str = timestamp.strftime('%H:%M:%S.%f')[:-3]
            print(f"{emoji} {event_type} → UDP broadcast at {time_str}")

        except Exception as e:
            print(f"❌ UDP send error: {e}")

    def start_forwarding(self):
        """Start the UDP forwarder"""
        try:
            from scapy.all import sniff, AsyncSniffer

            if not self.interface:
                print("❌ No suitable network interface found")
                return

            print("🚀 INSTRON UDP FORWARDER")
            print("=" * 40)
            print(f"📡 Interface: {self.interface}")
            print(f"📤 Sending to Camera: {self.camera_ip}:{self.camera_port}")
            print(f"🎯 Watching for Instron button events...")
            print(f"🟢 START events → UDP broadcast")
            print(f"🔴 STOP events → UDP broadcast")
            print("Press Ctrl+C to stop")
            print("=" * 40)

            self.capturing = True
            self.start_time = time.time()
            self.sniff_stop_event.clear()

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

            # Wait for Ctrl+C
            try:
                while self.capturing:
                    time.sleep(0.1)
            except KeyboardInterrupt:
                pass

            self.stop_forwarding()

        except KeyboardInterrupt:
            self.stop_forwarding()
        except Exception as e:
            print(f"❌ Forwarding error: {e}")
            print("💡 Make sure you're running as Administrator")
            self.stop_forwarding()

    def stats_monitor(self):
        """Monitor and display statistics"""
        while self.capturing:
            time.sleep(10)  # Update every 10 seconds

            if self.start_time:
                elapsed = time.time() - self.start_time
                rate = self.packets_processed / elapsed if elapsed > 0 else 0

                print(f"📊 Stats: {self.packets_processed} packets, "
                      f"{self.events_forwarded} events, "
                      f"{rate:.1f} pkt/sec, "
                      f"State: {self.current_state}")

    def stop_forwarding(self):
        """Stop forwarding and show final stats"""
        self.capturing = False

        print(f"\n🛑 FORWARDER STOPPED")
        print("=" * 30)

        if self.start_time:
            elapsed = time.time() - self.start_time
            rate = self.packets_processed / elapsed if elapsed > 0 else 0

            print(f"⏱️  Runtime: {elapsed:.1f} seconds")
            print(f"📦 Packets processed: {self.packets_processed}")
            print(f"🎯 Events forwarded: {self.events_forwarded}")
            print(f"📊 Average rate: {rate:.1f} packets/sec")

        self.udp_socket.close()

    def test_udp_broadcast(self):
        """Test UDP broadcasting"""
        print("🧪 TESTING UDP BROADCAST")
        print("-" * 25)

        test_events = ["START", "STOP"]

        for event in test_events:
            timestamp = datetime.now()
            self.send_trigger(event, timestamp)
            print(f"✅ Sent test {event} event")
            time.sleep(1)

        print("🧪 UDP test complete")
        print("📡 Check camera computer for received messages")

    def manual_trigger(self):
        """Manually send triggers for testing"""
        while True:
            print("\n🎮 MANUAL TRIGGER MODE")
            print("1. Send START")
            print("2. Send STOP")
            print("3. Return to main menu")

            choice = input("Choice (1-3): ").strip()

            if choice == "1":
                self.send_trigger("START", datetime.now())
            elif choice == "2":
                self.send_trigger("STOP", datetime.now())
            elif choice == "3":
                break
            else:
                print("❌ Invalid choice")


def main():
    # Set console window icon and title for Windows
    try:
        import ctypes
        if hasattr(ctypes, 'windll'):
            # Set console window title
            ctypes.windll.kernel32.SetConsoleTitleW("Instron UDP Forwarder")

            # Try to set console icon (requires play.ico in same directory)
            try:
                import os
                if os.path.exists("play.ico"):
                    # This sets the taskbar icon for the console window
                    import win32gui
                    import win32con
                    hwnd = win32gui.GetForegroundWindow()
                    icon = win32gui.LoadImage(None, "play.ico", win32con.IMAGE_ICON, 0, 0, win32con.LR_LOADFROMFILE)
                    win32gui.SendMessage(hwnd, win32con.WM_SETICON, win32con.ICON_SMALL, icon)
                    win32gui.SendMessage(hwnd, win32con.WM_SETICON, win32con.ICON_BIG, icon)
            except ImportError:
                pass  # win32gui not available, skip icon setting
            except Exception:
                pass  # Icon file not found or other error, continue without icon

    except Exception:
        pass  # Not Windows or other error, continue normally

    print("🚀 INSTRON UDP FORWARDER")
    print("=" * 30)
    print("📡 Play Icon: Forwards Instron button events via UDP")
    print("🎯 Install this on the Frame Computer")
    if os.path.exists("play.ico"):
        print("▶️  Icon: play.ico loaded")
    print()

    forwarder = InstronUDPForwarder()

    while True:
        print("\nChoose action:")
        print("▶️  1. Start UDP Forwarding")
        print("🧪 2. Test UDP Broadcast")
        print("🎮 3. Manual Trigger Mode")
        print("🔍 4. Check Network Interface")
        print("❌ 5. Exit")

        choice = input("\nChoice (1-5): ").strip()

        if choice == "1":
            forwarder.start_forwarding()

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
            print("👋 Goodbye!")
            break

        else:
            print("❌ Invalid choice")

        input("\nPress Enter to continue...")


if __name__ == "__main__":
    main()