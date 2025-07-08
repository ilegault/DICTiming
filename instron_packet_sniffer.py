#!/usr/bin/env python3
"""
Enhanced Instron Packet Sniffer with Debug Options
Includes better interface detection and capture options
"""

import time
import sys
import os
from datetime import datetime
import threading


class EnhancedPacketSniffer:
    def __init__(self):
        self.packet_count = 0
        self.instron_packets = 0
        self.running = False
        self.start_time = None
        self.log_file = "instron_capture.txt"

    def check_interfaces(self):
        """Check available network interfaces"""
        try:
            from scapy.all import get_if_list, get_if_addr, conf

            print("\n🔍 NETWORK INTERFACE ANALYSIS")
            print("=" * 50)

            interfaces = get_if_list()
            print(f"Available interfaces: {len(interfaces)}")

            for i, iface in enumerate(interfaces):
                try:
                    addr = get_if_addr(iface)
                    print(f"{i + 1}. {iface} - IP: {addr}")

                    # Highlight likely interfaces
                    if "169.254" in addr:
                        print(f"   🎯 INSTRON NETWORK DETECTED!")
                    elif "192.168" in addr or "10." in addr:
                        print(f"   🏠 Local network")
                    elif "127.0.0.1" in addr:
                        print(f"   🔄 Loopback")

                except:
                    print(f"{i + 1}. {iface} - (no IP)")

            print(f"\nCurrent default interface: {conf.iface}")
            return interfaces

        except Exception as e:
            print(f"❌ Interface check failed: {e}")
            return []

    def enhanced_packet_handler(self, packet):
        """Enhanced packet handler with more detailed logging"""
        self.packet_count += 1
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]

        try:
            from scapy.all import IP, TCP, UDP, Raw

            # Handle different packet types
            if packet.haslayer(IP):
                src_ip = packet[IP].src
                dst_ip = packet[IP].dst
                size = len(packet)

                # Check for Instron or local traffic
                is_instron = ("169.254.1" in src_ip or "169.254.1" in dst_ip)
                is_local = (src_ip.startswith("192.168") or src_ip.startswith("10.") or
                            dst_ip.startswith("192.168") or dst_ip.startswith("10."))
                is_loopback = ("127.0.0.1" in src_ip or "127.0.0.1" in dst_ip)

                # Log interesting traffic
                if is_instron or is_local or is_loopback:
                    self.instron_packets += 1

                    # Determine packet type
                    packet_type = "IP"
                    port_info = ""

                    if packet.haslayer(TCP):
                        packet_type = "TCP"
                        port_info = f":{packet[TCP].sport}→{packet[TCP].dport}"
                    elif packet.haslayer(UDP):
                        packet_type = "UDP"
                        port_info = f":{packet[UDP].sport}→{packet[UDP].dport}"

                    # Visual indicators
                    if is_instron:
                        icon = "🎯"
                    elif is_loopback:
                        icon = "🔄"
                    else:
                        icon = "🏠"

                    print(f"{icon} {timestamp} | {packet_type} | {src_ip}{port_info} -> {dst_ip} | {size}b")

                    # Check for small packets that might be commands
                    if size < 100 and not is_loopback:
                        print(f"   ⚡ SMALL PACKET - POTENTIAL COMMAND!")

                        # Try to extract payload
                        if packet.haslayer(Raw):
                            payload = packet[Raw].load
                            print(f"   📄 Payload: {payload[:50]}...")

                        # Log to file (fix encoding issues)
                        try:
                            with open(self.log_file, "a", encoding='utf-8') as f:
                                f.write(f"COMMAND: {timestamp} | {src_ip} -> {dst_ip} | {size}b | {packet_type}\n")
                                if packet.haslayer(Raw):
                                    # Convert payload to hex to avoid encoding issues
                                    payload_hex = payload.hex() if len(payload) < 100 else payload[:50].hex()
                                    f.write(f"PAYLOAD_HEX: {payload_hex}\n")
                                f.write("-" * 40 + "\n")
                        except Exception as e:
                            print(f"   ❌ Log error: {e}")

                # Show progress every 25 packets
                if self.packet_count % 25 == 0:
                    elapsed = time.time() - self.start_time
                    rate = self.packet_count / elapsed
                    print(f"📊 Total: {self.packet_count} | Interesting: {self.instron_packets} | Rate: {rate:.1f}/sec")

            else:
                # Non-IP packets
                if self.packet_count <= 10:  # Show first few non-IP packets
                    print(f"📦 #{self.packet_count}: Non-IP packet ({len(packet)}b)")

        except Exception as e:
            print(f"⚠️ Parse error: {e}")

    def start_capture_on_interface(self, interface=None):
        """Start capture on specific interface"""
        try:
            from scapy.all import sniff, conf

            if interface:
                print(f"🎯 Capturing on interface: {interface}")
                conf.iface = interface
            else:
                print(f"🎯 Capturing on default interface: {conf.iface}")

            print("\n🚀 ENHANCED PACKET CAPTURE")
            print("=" * 50)
            print("⚡ Capturing all local network traffic")
            print("🎯 Watching for Instron (169.254.1.x)")
            print("🏠 Watching for local network traffic")
            print("🔄 Watching for loopback traffic")
            print("⚡ Small packets highlighted as potential commands")
            print("\nPress Ctrl+C to stop")
            print("=" * 50)

            # Clear log file (fix encoding)
            with open(self.log_file, "w", encoding='utf-8') as f:
                f.write(f"INSTRON CAPTURE LOG - {datetime.now()}\n")
                f.write(f"Interface: {conf.iface}\n")
                f.write("=" * 50 + "\n")

            self.start_time = time.time()
            self.running = True

            # Start capture
            sniff(prn=self.enhanced_packet_handler,
                  store=0,
                  timeout=300,
                  iface=interface)

        except KeyboardInterrupt:
            self.stop_capture()
        except Exception as e:
            print(f"\n❌ Capture error: {e}")
            print("💡 Try running as Administrator")
            print("💡 Try different interface")

    def capture_loopback_only(self):
        """Capture only loopback traffic"""
        try:
            from scapy.all import sniff

            print("\n🔄 LOOPBACK TRAFFIC CAPTURE")
            print("=" * 40)
            print("Capturing localhost traffic only")
            print("This catches inter-process communication")
            print("Press Ctrl+C to stop")
            print("=" * 40)

            self.start_time = time.time()

            # Capture with loopback filter
            sniff(prn=self.enhanced_packet_handler,
                  store=0,
                  timeout=120,
                  filter="host 127.0.0.1")

        except KeyboardInterrupt:
            self.stop_capture()
        except Exception as e:
            print(f"❌ Loopback capture error: {e}")

    def stop_capture(self):
        """Stop capture and show summary"""
        self.running = False
        elapsed = time.time() - self.start_time if self.start_time else 1

        print(f"\n\n🛑 CAPTURE STOPPED")
        print("=" * 50)
        print(f"⏱️  Duration: {elapsed:.1f} seconds")
        print(f"📦 Total packets: {self.packet_count}")
        print(f"🎯 Interesting packets: {self.instron_packets}")
        print(f"📊 Average rate: {self.packet_count / elapsed:.1f} packets/sec")

        if self.instron_packets > 0:
            print(f"✅ Traffic detected!")
            print(f"📁 Logged to: {self.log_file}")
        else:
            print(f"❌ No relevant traffic detected")


def check_admin_privileges():
    """Check if running with admin privileges"""
    try:
        import ctypes
        if os.name == 'nt':  # Windows
            return ctypes.windll.shell32.IsUserAnAdmin()
        else:  # Linux/Mac
            return os.geteuid() == 0
    except:
        return False


def main():
    print("🚀 ENHANCED INSTRON PACKET SNIFFER")
    print("=" * 40)

    # Check admin privileges
    if not check_admin_privileges():
        print("⚠️  WARNING: Not running as Administrator")
        print("💡 For best results, run as Administrator")
        print()

    sniffer = EnhancedPacketSniffer()

    while True:
        print("\nChoose capture mode:")
        print("1. Check Network Interfaces")
        print("2. Auto-detect Best Interface")
        print("3. Capture Loopback Traffic Only")
        print("4. Capture on Specific Interface")
        print("5. Exit")

        choice = input("\nChoice (1-5): ").strip()

        if choice == "1":
            interfaces = sniffer.check_interfaces()

        elif choice == "2":
            print("🔍 Starting auto-detection capture...")
            sniffer.start_capture_on_interface()

        elif choice == "3":
            print("🔄 Capturing loopback traffic...")
            sniffer.capture_loopback_only()

        elif choice == "4":
            interfaces = sniffer.check_interfaces()
            if interfaces:
                print(f"\nSelect interface (1-{len(interfaces)}):")
                try:
                    idx = int(input("Interface number: ")) - 1
                    if 0 <= idx < len(interfaces):
                        sniffer.start_capture_on_interface(interfaces[idx])
                    else:
                        print("❌ Invalid interface number")
                except ValueError:
                    print("❌ Invalid input")

        elif choice == "5":
            print("👋 Goodbye!")
            break

        else:
            print("❌ Invalid choice")

        input("\nPress Enter to continue...")


if __name__ == "__main__":
    main()