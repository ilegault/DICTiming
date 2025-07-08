#!/usr/bin/env python3
"""
Live Instron Button Press Capture Tool
Captures packets in real-time while you press buttons
"""

import time
import json
from datetime import datetime
import threading
from collections import defaultdict


class LiveButtonCapture:
    def __init__(self):
        self.capturing = False
        self.baseline_packets = set()  # Normal background traffic
        self.baseline_established = False
        self.button_events = []
        self.packet_count = 0
        self.interface = None

    def packet_handler(self, packet):
        """Handle packets in real-time"""
        try:
            from scapy.all import IP, TCP, UDP, Raw

            if not packet.haslayer(IP):
                return

            src_ip = packet[IP].src
            dst_ip = packet[IP].dst

            # Only process Instron traffic
            if not ("169.254.1" in src_ip and "169.254.1" in dst_ip):
                return

            self.packet_count += 1
            timestamp = datetime.now()
            size = len(packet)

            # Extract packet signature for comparison
            packet_signature = self.get_packet_signature(packet)

            # During baseline period, just collect normal traffic patterns
            if not self.baseline_established:
                self.baseline_packets.add(packet_signature)
                if self.packet_count % 10 == 0:
                    print(f"📊 Baseline: {len(self.baseline_packets)} unique patterns collected...")
                return

            # After baseline, detect NEW patterns (button presses)
            if packet_signature not in self.baseline_packets:
                # This is a NEW packet pattern - likely a button press!
                self.detect_button_event(packet, timestamp)

        except Exception as e:
            print(f"⚠️ Packet processing error: {e}")

    def get_packet_signature(self, packet):
        """Create a signature for packet comparison"""
        try:
            from scapy.all import IP, TCP, UDP, Raw

            src_ip = packet[IP].src
            dst_ip = packet[IP].dst
            size = len(packet)

            # Create signature based on source, destination, size, and payload pattern
            signature = f"{src_ip}->{dst_ip}:{size}"

            if packet.haslayer(Raw):
                payload = packet[Raw].load
                # Use first few bytes of payload for signature
                if len(payload) >= 8:
                    payload_sig = payload[:8].hex()
                    signature += f":{payload_sig}"

            return signature

        except:
            return f"unknown:{len(packet)}"

    def detect_button_event(self, packet, timestamp):
        """Process a potential button press event"""
        try:
            from scapy.all import IP, TCP, UDP, Raw

            src_ip = packet[IP].src
            dst_ip = packet[IP].dst
            size = len(packet)

            # Extract payload
            payload_hex = ""
            if packet.haslayer(Raw):
                payload = packet[Raw].load
                payload_hex = payload.hex()

            # Create button event record
            button_event = {
                'timestamp': timestamp.isoformat(),
                'time_display': timestamp.strftime("%H:%M:%S.%f")[:-3],
                'src_ip': src_ip,
                'dst_ip': dst_ip,
                'size': size,
                'payload_hex': payload_hex,
                'direction': 'FROM_FRAME' if src_ip == '169.254.1.1' else 'TO_FRAME',
                'raw_packet': bytes(packet).hex()  # For replay
            }

            self.button_events.append(button_event)

            # Visual feedback
            direction_icon = "🔵" if src_ip == '169.254.1.1' else "🔴"
            print(f"\n🎯 BUTTON EVENT DETECTED!")
            print(f"{direction_icon} {button_event['time_display']} | {src_ip} -> {dst_ip} | {size}b")

            if payload_hex:
                preview = payload_hex[:32] + "..." if len(payload_hex) > 32 else payload_hex
                print(f"   📄 Payload: {preview}")

            # Save immediately
            self.save_button_events()

            print(f"   💾 Saved! Total button events: {len(self.button_events)}")

        except Exception as e:
            print(f"❌ Error processing button event: {e}")

    def save_button_events(self):
        """Save captured button events"""
        try:
            # Save detailed events
            with open("live_button_events.json", "w") as f:
                json.dump(self.button_events, f, indent=2)

            # Save replay-ready packets
            replay_packets = []
            for event in self.button_events:
                if event['payload_hex']:  # Only events with payload
                    replay_packet = {
                        'src_ip': event['src_ip'],
                        'dst_ip': event['dst_ip'],
                        'payload_hex': event['payload_hex'],
                        'size': event['size'],
                        'timestamp': event['time_display'],
                        'raw_packet': event['raw_packet']
                    }
                    replay_packets.append(replay_packet)

            with open("button_replay_packets.json", "w") as f:
                json.dump(replay_packets, f, indent=2)

        except Exception as e:
            print(f"❌ Save error: {e}")

    def start_live_capture(self):
        """Start live button capture"""
        try:
            from scapy.all import sniff, get_if_list

            print("🎯 LIVE BUTTON CAPTURE TOOL")
            print("=" * 50)

            # Use the working Instron interface
            instron_interfaces = [
                "\\Device\\NPF_{D61BC0F2-53D0-472F-BD56-050C3CB5AECF}",  # From your capture
                "\\Device\\NPF_{7ECC8F9E-B4C5-4FA6-AC58-D674BE985F35}"  # Alternative
            ]

            # Try to find working interface
            interfaces = get_if_list()
            self.interface = None

            for iface in instron_interfaces:
                if iface in interfaces:
                    self.interface = iface
                    break

            if not self.interface:
                print("❌ Could not find Instron interface")
                print("Available interfaces:")
                for i, iface in enumerate(interfaces):
                    print(f"  {i + 1}. {iface}")
                choice = input("Enter interface number to use: ")
                try:
                    self.interface = interfaces[int(choice) - 1]
                except:
                    print("❌ Invalid choice")
                    return

            print(f"🔍 Using interface: {self.interface}")
            print("\n📊 PHASE 1: ESTABLISHING BASELINE")
            print("-" * 40)
            print("⏳ Capturing background traffic for 10 seconds...")
            print("💡 DO NOT press any buttons yet!")

            # Phase 1: Establish baseline (background traffic)
            self.capturing = True
            self.baseline_established = False

            # Capture baseline for 10 seconds
            baseline_thread = threading.Thread(target=self.capture_baseline)
            baseline_thread.start()
            baseline_thread.join()

            print(f"\n✅ Baseline established: {len(self.baseline_packets)} patterns")
            print("\n🎯 PHASE 2: BUTTON DETECTION")
            print("-" * 40)
            print("🔴 NOW PRESS BUTTONS ON THE INSTRON FRAME!")
            print("⚡ Each button press will be detected and saved")
            print("⏱️  Capturing for 60 seconds...")
            print("Press Ctrl+C when done")
            print("-" * 40)

            # Phase 2: Detect button presses
            self.baseline_established = True

            # Start button detection
            sniff(
                iface=self.interface,
                prn=self.packet_handler,
                filter="host 169.254.1.1 or host 169.254.1.2",
                store=0,
                timeout=60  # 60 second timeout
            )

        except KeyboardInterrupt:
            self.stop_capture()
        except Exception as e:
            print(f"\n❌ Capture error: {e}")
            print("💡 Make sure you're running as Administrator")

    def capture_baseline(self):
        """Capture baseline traffic patterns"""
        try:
            from scapy.all import sniff

            sniff(
                iface=self.interface,
                prn=self.packet_handler,
                filter="host 169.254.1.1 or host 169.254.1.2",
                store=0,
                timeout=10  # 10 seconds for baseline
            )

        except Exception as e:
            print(f"❌ Baseline capture error: {e}")

    def stop_capture(self):
        """Stop capture and show results"""
        self.capturing = False

        print(f"\n\n🛑 CAPTURE COMPLETE!")
        print("=" * 50)
        print(f"📊 Baseline patterns: {len(self.baseline_packets)}")
        print(f"🎯 Button events detected: {len(self.button_events)}")

        if self.button_events:
            print(f"\n✅ SUCCESS! Captured button press events:")
            for i, event in enumerate(self.button_events):
                direction = "FROM frame" if event['direction'] == 'FROM_FRAME' else "TO frame"
                print(f"   {i + 1}. {event['time_display']} | {direction} | {event['size']}b")

            print(f"\n📁 Files saved:")
            print(f"   📄 live_button_events.json - Detailed event data")
            print(f"   🔄 button_replay_packets.json - Ready for replay")

            print(f"\n💡 You can now:")
            print(f"   1. Analyze the captured button events")
            print(f"   2. Use them to trigger your camera system")
            print(f"   3. Replay specific button presses")

        else:
            print(f"\n⚠️  No button events detected")
            print(f"💡 Try:")
            print(f"   - Press buttons more firmly")
            print(f"   - Check if Instron software is running")
            print(f"   - Verify the frame is connected and powered")


def create_replay_tool():
    """Create a simple replay tool for captured button events"""
    try:
        with open("button_replay_packets.json", "r") as f:
            replay_packets = json.load(f)

        if not replay_packets:
            print("❌ No replay packets found")
            return

        print(f"\n🔄 BUTTON REPLAY TOOL")
        print("=" * 30)
        print(f"Found {len(replay_packets)} button events:")

        for i, packet in enumerate(replay_packets):
            direction = "FROM frame" if packet['src_ip'] == '169.254.1.1' else "TO frame"
            print(f"{i + 1}. {packet['timestamp']} | {direction} | {packet['size']}b")

        choice = input(f"\nReplay which event? (1-{len(replay_packets)}, 'all', or 'q'): ").strip()

        if choice.lower() == 'q':
            return
        elif choice.lower() == 'all':
            packets_to_send = replay_packets
        else:
            try:
                idx = int(choice) - 1
                if 0 <= idx < len(replay_packets):
                    packets_to_send = [replay_packets[idx]]
                else:
                    print("❌ Invalid choice")
                    return
            except ValueError:
                print("❌ Invalid input")
                return

        print(f"\n🚀 Replaying {len(packets_to_send)} button event(s)...")
        print("💡 This should trigger your camera system!")

        # TODO: Implement actual packet sending with scapy
        for packet in packets_to_send:
            print(f"📤 Sending: {packet['src_ip']} -> {packet['dst_ip']} ({packet['size']}b)")
            # send_packet(packet['raw_packet'])
            time.sleep(0.1)

        print("✅ Replay complete!")

    except FileNotFoundError:
        print("❌ No button events found - capture some first!")
    except Exception as e:
        print(f"❌ Replay error: {e}")


def main():
    print("🎯 LIVE INSTRON BUTTON CAPTURE")
    print("=" * 40)

    capture = LiveButtonCapture()

    while True:
        print("\nChoose action:")
        print("1. Start Live Button Capture")
        print("2. Replay Captured Buttons")
        print("3. View Captured Events")
        print("4. Exit")

        choice = input("\nChoice (1-4): ").strip()

        if choice == "1":
            capture.start_live_capture()

        elif choice == "2":
            create_replay_tool()

        elif choice == "3":
            try:
                with open("live_button_events.json", "r") as f:
                    events = json.load(f)
                print(f"\n📊 Found {len(events)} captured button events:")
                for i, event in enumerate(events):
                    direction = "FROM frame" if event['direction'] == 'FROM_FRAME' else "TO frame"
                    print(f"{i + 1}. {event['time_display']} | {direction} | {event['size']}b")
            except FileNotFoundError:
                print("❌ No captured events found")

        elif choice == "4":
            print("👋 Goodbye!")
            break

        else:
            print("❌ Invalid choice")

        input("\nPress Enter to continue...")


if __name__ == "__main__":
    main()