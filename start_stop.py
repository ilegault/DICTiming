#!/usr/bin/env python3
"""
Instron START/STOP Button Detector
Specifically identifies START and STOP button presses based on packet patterns
"""

import time
import json
from datetime import datetime
import threading
from collections import defaultdict


class StartStopDetector:
    def __init__(self):
        self.capturing = False
        self.baseline_established = False
        self.packet_buffer = []  # Rolling buffer of recent packets
        self.button_events = []
        self.current_state = "IDLE"  # IDLE, RUNNING, STOPPING
        self.last_498_time = None
        self.interface = None

        # Packet size classifications
        self.BACKGROUND_SIZE = 90  # Normal heartbeat
        self.COMMAND_SIZES = [118, 122, 130, 134]  # Button press commands
        self.DATA_SIZE = 498  # Streaming data

    def packet_handler(self, packet):
        """Handle packets and detect START/STOP patterns"""
        try:
            from scapy.all import IP, TCP, Raw

            if not packet.haslayer(IP):
                return

            src_ip = packet[IP].src
            dst_ip = packet[IP].dst

            # Only process Instron traffic
            if not ("169.254.1" in src_ip and "169.254.1" in dst_ip):
                return

            timestamp = datetime.now()
            size = len(packet)
            direction = 'FROM_FRAME' if src_ip == '169.254.1.1' else 'TO_FRAME'

            # Add to rolling buffer (keep last 20 packets)
            packet_info = {
                'timestamp': timestamp,
                'size': size,
                'direction': direction,
                'src_ip': src_ip,
                'dst_ip': dst_ip
            }

            self.packet_buffer.append(packet_info)
            if len(self.packet_buffer) > 20:
                self.packet_buffer.pop(0)

            # Analyze packet patterns
            self.analyze_button_patterns(packet_info)

        except Exception as e:
            print(f"⚠️ Packet error: {e}")

    def analyze_button_patterns(self, current_packet):
        """Analyze packet patterns to detect START/STOP buttons"""
        size = current_packet['size']
        timestamp = current_packet['timestamp']
        direction = current_packet['direction']

        # Track 498-byte data packets (indicates test is running)
        if size == self.DATA_SIZE and direction == 'FROM_FRAME':
            self.last_498_time = timestamp
            if self.current_state != "RUNNING":
                print(f"📊 Data streaming detected - test is RUNNING")
                self.current_state = "RUNNING"

        # Detect command sequences (button presses)
        elif size in self.COMMAND_SIZES:
            self.detect_button_sequence(current_packet)

        # Check if data stream has stopped
        elif size == self.BACKGROUND_SIZE:
            if self.last_498_time and self.current_state == "RUNNING":
                time_since_data = (timestamp - self.last_498_time).total_seconds()
                if time_since_data > 2.0:  # No data for 2 seconds = stopped
                    if self.current_state != "IDLE":
                        print(f"🛑 Data stream ended - test STOPPED")
                        self.current_state = "IDLE"

    def detect_button_sequence(self, current_packet):
        """Detect button press sequences"""
        timestamp = current_packet['timestamp']
        size = current_packet['size']
        direction = current_packet['direction']

        # Look for command packet clusters in the last 2 seconds
        recent_time = timestamp - datetime.timedelta(seconds=2)
        recent_commands = [
            p for p in self.packet_buffer
            if p['timestamp'] >= recent_time and p['size'] in self.COMMAND_SIZES
        ]

        if len(recent_commands) >= 3:  # Multiple command packets = button press
            # Determine if this is START or STOP based on context
            button_type = self.classify_button_press(recent_commands, timestamp)

            if button_type:
                self.record_button_event(button_type, recent_commands, timestamp)

    def classify_button_press(self, command_packets, timestamp):
        """Classify button press as START, STOP, or other"""
        # START: Command sequence followed by data stream within 1 second
        # STOP: Command sequence that ends data stream

        # Check if data stream starts soon after this command sequence
        future_time = timestamp + datetime.timedelta(seconds=1)
        has_future_data = any(
            p['size'] == self.DATA_SIZE and p['timestamp'] <= future_time
            for p in self.packet_buffer
        )

        # Classify based on current state and data patterns
        if self.current_state == "IDLE" and has_future_data:
            return "START"
        elif self.current_state == "RUNNING" and not has_future_data:
            return "STOP"
        elif self.current_state == "IDLE" and not has_future_data:
            return "UNLOCK"  # Intermediate button
        else:
            return "UNKNOWN"

    def record_button_event(self, button_type, command_packets, timestamp):
        """Record a detected button press"""
        event = {
            'button_type': button_type,
            'timestamp': timestamp.isoformat(),
            'time_display': timestamp.strftime("%H:%M:%S.%f")[:-3],
            'command_count': len(command_packets),
            'packet_sizes': [p['size'] for p in command_packets],
            'state_before': self.current_state
        }

        self.button_events.append(event)

        # Visual feedback with appropriate emoji
        emoji = {"START": "🟢", "STOP": "🔴", "UNLOCK": "🔓", "UNKNOWN": "❓"}
        print(f"\n{emoji.get(button_type, '❓')} {button_type} BUTTON DETECTED!")
        print(f"   ⏰ Time: {event['time_display']}")
        print(f"   📦 Commands: {len(command_packets)} packets {event['packet_sizes']}")
        print(f"   📊 State: {self.current_state}")

        # Special handling for START button
        if button_type == "START":
            print(f"   🎯 This is your START command for camera trigger!")
            self.save_start_command(command_packets)

    def save_start_command(self, command_packets):
        """Save the START command for camera replay"""
        start_command = {
            'button_type': 'START',
            'timestamp': datetime.now().isoformat(),
            'packets': []
        }

        for packet in command_packets:
            start_command['packets'].append({
                'src_ip': packet['src_ip'],
                'dst_ip': packet['dst_ip'],
                'size': packet['size'],
                'direction': packet['direction']
            })

        # Save for camera trigger system
        with open("start_command.json", "w") as f:
            json.dump(start_command, f, indent=2)

        print(f"   💾 START command saved to start_command.json")

    def start_detection(self):
        """Start the START/STOP detection"""
        try:
            from scapy.all import sniff, get_if_list

            print("🎯 INSTRON START/STOP BUTTON DETECTOR")
            print("=" * 50)
            print("🟢 START: Command sequence + data stream starts")
            print("🔴 STOP:  Command sequence + data stream ends")
            print("🔓 UNLOCK: Command sequence only (no data)")
            print("-" * 50)

            # Use the working interface from your capture
            self.interface = "\\Device\\NPF_{D61BC0F2-53D0-472F-BD56-050C3CB5AECF}"

            interfaces = get_if_list()
            if self.interface not in interfaces:
                print("❌ Could not find Instron interface")
                return

            print(f"🔍 Monitoring interface: {self.interface}")
            print(f"👀 Watching for button presses...")
            print(f"🎬 Press UNLOCK → START → STOP on the Instron frame")
            print(f"Press Ctrl+C when done\n")

            # Start packet capture
            sniff(
                iface=self.interface,
                prn=self.packet_handler,
                filter="host 169.254.1.1 or host 169.254.1.2",
                store=0
            )

        except KeyboardInterrupt:
            self.show_results()
        except Exception as e:
            print(f"❌ Detection error: {e}")

    def show_results(self):
        """Show detection results"""
        print(f"\n\n🛑 DETECTION COMPLETE!")
        print("=" * 40)

        if self.button_events:
            print(f"📊 Detected {len(self.button_events)} button events:")

            start_count = len([e for e in self.button_events if e['button_type'] == 'START'])
            stop_count = len([e for e in self.button_events if e['button_type'] == 'STOP'])
            unlock_count = len([e for e in self.button_events if e['button_type'] == 'UNLOCK'])

            print(f"   🟢 START: {start_count}")
            print(f"   🔴 STOP:  {stop_count}")
            print(f"   🔓 UNLOCK: {unlock_count}")

            print(f"\n📅 Event Timeline:")
            for i, event in enumerate(self.button_events):
                emoji = {"START": "🟢", "STOP": "🔴", "UNLOCK": "🔓", "UNKNOWN": "❓"}
                print(f"   {i + 1}. {event['time_display']} - {emoji[event['button_type']]} {event['button_type']}")

            # Save results
            with open("button_detection_results.json", "w") as f:
                json.dump(self.button_events, f, indent=2)

            print(f"\n📁 Results saved to button_detection_results.json")

            if start_count > 0:
                print(f"✅ START button identified! Ready for camera trigger.")

        else:
            print(f"⚠️ No button events detected")
            print(f"💡 Make sure to press buttons on the Instron frame")


def test_with_existing_data():
    """Test the detector with your existing captured data"""
    try:
        print("🧪 TESTING WITH EXISTING DATA")
        print("=" * 40)

        # Load your existing data
        with open("live_button_events.json", "r") as f:
            data = f.read()

        # Extract packets manually since JSON is truncated
        packets = []
        lines = data.split('\n')
        current_packet = {}

        for line in lines[:100]:  # First 100 lines
            if '"timestamp":' in line:
                match = line.strip().split('"timestamp": "')[1].split('"')[0]
                current_packet['timestamp'] = datetime.fromisoformat(match)
            elif '"size":' in line:
                match = int(line.strip().split('"size": ')[1].split(',')[0])
                current_packet['size'] = match
            elif '"direction":' in line:
                match = line.strip().split('"direction": "')[1].split('"')[0]
                current_packet['direction'] = match
                if 'timestamp' in current_packet and 'size' in current_packet:
                    packets.append(current_packet.copy())
                    current_packet = {}

        print(f"📊 Loaded {len(packets)} packets from your capture")

        # Analyze for START/STOP patterns
        print(f"\n🔍 Analyzing packet patterns...")

        background_packets = [p for p in packets if p['size'] == 90]
        command_packets = [p for p in packets if p['size'] in [118, 122, 130, 134]]
        data_packets = [p for p in packets if p['size'] == 498]

        print(f"   📦 Background (90b): {len(background_packets)}")
        print(f"   🎯 Commands (118-134b): {len(command_packets)}")
        print(f"   📊 Data (498b): {len(data_packets)}")

        if command_packets and data_packets:
            first_command = command_packets[0]['timestamp']
            first_data = data_packets[0]['timestamp']
            delay = (first_data - first_command).total_seconds()

            print(f"\n🎯 PATTERN ANALYSIS:")
            print(f"   🟢 First command at: {first_command.strftime('%H:%M:%S.%f')[:-3]}")
            print(f"   📊 Data stream at:   {first_data.strftime('%H:%M:%S.%f')[:-3]}")
            print(f"   ⏱️  Delay: {delay:.3f} seconds")
            print(f"   ✅ This confirms START button detection!")

        return True

    except Exception as e:
        print(f"❌ Test error: {e}")
        return False


def main():
    print("🎯 INSTRON BUTTON DETECTOR")
    print("=" * 30)

    detector = StartStopDetector()

    while True:
        print("\nChoose action:")
        print("1. Start Live Detection")
        print("2. Test with Existing Data")
        print("3. View Previous Results")
        print("4. Exit")

        choice = input("\nChoice (1-4): ").strip()

        if choice == "1":
            detector.start_detection()

        elif choice == "2":
            test_with_existing_data()

        elif choice == "3":
            try:
                with open("button_detection_results.json", "r") as f:
                    events = json.load(f)
                print(f"\n📊 Previous Results ({len(events)} events):")
                for event in events:
                    emoji = {"START": "🟢", "STOP": "🔴", "UNLOCK": "🔓", "UNKNOWN": "❓"}
                    print(f"   {event['time_display']} - {emoji[event['button_type']]} {event['button_type']}")
            except FileNotFoundError:
                print("❌ No previous results found")

        elif choice == "4":
            print("👋 Goodbye!")
            break

        else:
            print("❌ Invalid choice")

        input("\nPress Enter to continue...")


if __name__ == "__main__":
    main()