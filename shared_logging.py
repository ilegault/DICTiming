"""
Shared Logging Utility for DIC Timing Project
Provides centralized log directory management and file operations
"""

import os
import csv
from pathlib import Path
from datetime import datetime


class SharedLogger:
    """Centralized logging utility for consistent file management across the project"""
    
    def __init__(self, app_name):
        """
        Initialize shared logger with centralized DIC Quality Control directory structure
        
        Args:
            app_name: Name of the application subfolder in DIC Quality Control
        """
        self.app_name = app_name
        self._setup_directories()
    
    def _setup_directories(self):
        """Setup centralized DIC Quality Control directory structure"""
        # Use Documents folder as the base
        documents_path = Path.home() / "Documents"
        
        # Create main DIC Quality Control directory
        self.main_dic_directory = documents_path / "DIC Quality Control"
        
        # Create app-specific directory within DIC Quality Control
        # The app folder IS the export directory (no subfolders)
        self.base_log_directory = self.main_dic_directory / self.app_name
        self.export_directory = self.base_log_directory  # Direct export to app folder
        
        # Create directories
        self.main_dic_directory.mkdir(parents=True, exist_ok=True)
        self.base_log_directory.mkdir(parents=True, exist_ok=True)
    
    def get_camera_log_directory(self):
        """Get the camera logs directory path as string"""
        return str(self.export_directory)
    
    def get_forwarder_log_directory(self):
        """Get the forwarder logs directory path as string"""
        return str(self.export_directory)
    
    def get_session_log_directory(self):
        """Get the session logs directory path as string"""
        return str(self.export_directory)
    
    def get_dic_quality_directory(self):
        """Get the DIC quality logs directory path as string"""
        return str(self.export_directory)
    
    def get_export_directory(self):
        """Get the exports directory path as string"""
        return str(self.export_directory)
    
    def get_receiver_log_directory(self):
        """Get the receiver logs directory path as string"""
        return str(self.export_directory)
    
    def get_base_directory(self):
        """Get the base log directory path as string"""
        return str(self.base_log_directory)
    
    def get_main_dic_directory(self):
        """Get the main DIC Quality Control directory path as string"""
        return str(self.main_dic_directory)
    
    def create_timestamped_filename(self, prefix, extension, include_microseconds=True):
        """
        Create a timestamped filename
        
        Args:
            prefix: Filename prefix (e.g., 'session', 'forwarder')
            extension: File extension (e.g., 'csv', 'txt')
            include_microseconds: Whether to include microseconds in timestamp
            
        Returns:
            Timestamped filename string
        """
        if include_microseconds:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]  # Remove last 3 digits for milliseconds
        else:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        return f"{prefix}_{timestamp}.{extension}"
    
    def get_log_file_path(self, directory_type, filename):
        """
        Get full path for a log file
        
        Args:
            directory_type: 'camera', 'forwarder', 'receiver', 'session', 'dic_quality', or 'export'
            filename: Name of the file
            
        Returns:
            Full file path as string
        """
        directory_map = {
            'camera': self.camera_log_directory or self.export_directory,
            'forwarder': self.forwarder_log_directory or self.export_directory,
            'receiver': self.receiver_log_directory or self.export_directory,
            'session': self.session_log_directory or self.export_directory,
            'dic_quality': self.dic_quality_directory or self.export_directory,
            'export': self.export_directory
        }
        
        if directory_type not in directory_map:
            raise ValueError(f"Unknown directory type: {directory_type}")
        
        return str(directory_map[directory_type] / filename)
    
    def write_csv_log(self, directory_type, filename, data, fieldnames=None):
        """
        Write data to a CSV log file
        
        Args:
            directory_type: 'camera', 'forwarder', 'receiver', 'session', 'dic_quality', or 'export'
            filename: Name of the CSV file
            data: List of dictionaries to write
            fieldnames: List of field names (auto-detected if None)
        """
        if not data:
            return
        
        if fieldnames is None and data:
            fieldnames = list(data[0].keys())
        
        filepath = self.get_log_file_path(directory_type, filename)
        
        with open(filepath, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(data)
        
        return filepath
    
    def append_csv_log(self, directory_type, filename, data, fieldnames=None):
        """
        Append data to a CSV log file
        
        Args:
            directory_type: 'camera', 'forwarder', 'receiver', 'session', 'dic_quality', or 'export'
            filename: Name of the CSV file
            data: Dictionary or list of dictionaries to append
            fieldnames: List of field names (required for new files)
        """
        filepath = self.get_log_file_path(directory_type, filename)
        
        # Convert single dict to list
        if isinstance(data, dict):
            data = [data]
        
        # Check if file exists
        file_exists = os.path.exists(filepath)
        
        with open(filepath, 'a', newline='', encoding='utf-8') as csvfile:
            if fieldnames is None and data:
                fieldnames = list(data[0].keys())
            
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            
            # Write header if file is new
            if not file_exists:
                writer.writeheader()
            
            writer.writerows(data)
        
        return filepath
    
    def write_text_log(self, directory_type, filename, content, mode='w'):
        """
        Write content to a text log file
        
        Args:
            directory_type: 'camera', 'forwarder', 'receiver', 'session', 'dic_quality', or 'export'
            filename: Name of the text file
            content: String content to write
            mode: File mode ('w' for write, 'a' for append)
        """
        filepath = self.get_log_file_path(directory_type, filename)
        
        with open(filepath, mode, encoding='utf-8') as f:
            f.write(content)
        
        return filepath
    
    def list_log_files(self, directory_type, pattern="*"):
        """
        List log files in a directory
        
        Args:
            directory_type: 'camera', 'forwarder', 'receiver', 'session', 'dic_quality', or 'export'
            pattern: File pattern to match (default: all files)
            
        Returns:
            List of file paths
        """
        directory_map = {
            'camera': self.camera_log_directory or self.export_directory,
            'forwarder': self.forwarder_log_directory or self.export_directory,
            'receiver': self.receiver_log_directory or self.export_directory,
            'session': self.session_log_directory or self.export_directory,
            'dic_quality': self.dic_quality_directory or self.export_directory,
            'export': self.export_directory
        }
        
        if directory_type not in directory_map:
            raise ValueError(f"Unknown directory type: {directory_type}")
        
        directory = directory_map[directory_type]
        return list(directory.glob(pattern))
    
    def get_directory_info(self):
        """Get information about all log directories"""
        info = {
            'base_directory': str(self.base_log_directory),
            'exports': str(self.export_directory)
        }
        
        # Add main DIC directory only if using centralized folder
        if self.main_dic_directory:
            info['main_dic_directory'] = str(self.main_dic_directory)
        
        # Add subdirectories only if they exist (for DICTiming)
        if self.camera_log_directory:
            info['camera_logs'] = str(self.camera_log_directory)
        if self.forwarder_log_directory:
            info['forwarder_logs'] = str(self.forwarder_log_directory)
        if self.receiver_log_directory:
            info['receiver_logs'] = str(self.receiver_log_directory)
        if self.session_log_directory:
            info['session_logs'] = str(self.session_log_directory)
        if self.dic_quality_directory:
            info['dic_quality_logs'] = str(self.dic_quality_directory)
            
        return info
    
    def print_directory_structure(self):
        """Print the directory structure for debugging"""
        if self.use_centralized_folder:
            print("📁 DIC Quality Control Directory Structure:")
            main_dir = self.main_dic_directory or "Not set"
            print(f"   📂 Main DIC Directory: {main_dir}")
            print(f"   📂 App Folder ({self.app_name}): {self.base_log_directory}")
            print("   📝 Files are saved directly to the app folder")
        else:
            print(f"📁 {self.app_name} Directory Structure:")
            print(f"   📂 App Base: {self.base_log_directory}")
            if self.camera_log_directory:
                print(f"   📂 Camera Logs: {self.camera_log_directory}")
            if self.forwarder_log_directory:
                print(f"   📂 Forwarder Logs: {self.forwarder_log_directory}")
            if self.receiver_log_directory:
                print(f"   📂 Receiver Logs: {self.receiver_log_directory}")
            if self.session_log_directory:
                print(f"   📂 Session Logs: {self.session_log_directory}")
            if self.dic_quality_directory:
                print(f"   📂 DIC Quality Logs: {self.dic_quality_directory}")
            print(f"   📂 Exports: {self.export_directory}")


# Create app-specific logger instances
def create_app_logger(app_name):
    """Create a SharedLogger instance for a specific app"""
    return SharedLogger(app_name)

# Create default instances for each app
timing_logger = SharedLogger("DICTiming")  # For your current timing app
forwarder_logger = SharedLogger("Forwarder")  # For frame forwarder
receiver_logger = SharedLogger("Receiver")  # For receiver app
dic_quality_logger = SharedLogger("DIC_Quality_Inspector")  # For DIC quality inspector

# Keep the original shared_logger for backward compatibility
shared_logger = timing_logger

# Convenience functions for easy use
def get_camera_log_dir():
    """Get camera log directory"""
    return shared_logger.get_camera_log_directory()

def get_forwarder_log_dir():
    """Get forwarder log directory"""
    return shared_logger.get_forwarder_log_directory()

def get_session_log_dir():
    """Get session log directory"""
    return shared_logger.get_session_log_directory()

def get_dic_quality_dir():
    """Get DIC quality log directory"""
    return shared_logger.get_dic_quality_directory()

def get_export_dir():
    """Get export directory"""
    return shared_logger.get_export_directory()

def get_receiver_log_dir():
    """Get receiver log directory"""
    return shared_logger.get_receiver_log_directory()

def create_timestamped_filename(prefix, extension, include_microseconds=True):
    """Create timestamped filename"""
    return shared_logger.create_timestamped_filename(prefix, extension, include_microseconds)

def write_csv_log(directory_type, filename, data, fieldnames=None):
    """Write CSV log"""
    return shared_logger.write_csv_log(directory_type, filename, data, fieldnames)

def append_csv_log(directory_type, filename, data, fieldnames=None):
    """Append to CSV log"""
    return shared_logger.append_csv_log(directory_type, filename, data, fieldnames)

def write_text_log(directory_type, filename, content, mode='w'):
    """Write text log"""
    return shared_logger.write_text_log(directory_type, filename, content, mode)

# Additional utility functions for continuous logging
def log_forwarder_event(event_data, filename=None):
    """Log forwarder events to a continuous CSV file"""
    if filename is None:
        filename = "forwarder_continuous.csv"
    return forwarder_logger.append_csv_log('export', filename, event_data)

def log_receiver_event(event_data, filename=None):
    """Log receiver events to a continuous CSV file"""
    if filename is None:
        filename = "receiver_continuous.csv"
    return receiver_logger.append_csv_log('export', filename, event_data)

def log_dic_quality_event(event_data, filename=None):
    """Log DIC quality events to a continuous CSV file"""
    if filename is None:
        filename = "dic_quality_continuous.csv"
    return dic_quality_logger.append_csv_log('export', filename, event_data)

def get_main_dic_control_directory():
    """Get the main DIC Quality Control directory path (returns None for DICTiming app)"""
    return shared_logger.get_main_dic_directory()