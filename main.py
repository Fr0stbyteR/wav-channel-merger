import sys
import os
import numpy as np
import soundfile as sf
import scipy.signal
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                               QHBoxLayout, QPushButton, QListWidget, QListWidgetItem, 
                               QLabel, QFileDialog, QComboBox, QProgressBar, QMessageBox, 
                               QAbstractItemView, QFrame, QSplitter)
from PySide6.QtCore import Qt, QThread, Signal, QSize, QMimeData
from PySide6.QtGui import QDrag, QIcon, QAction, QColor, QPalette

# --- Constants & Config ---
STYLESHEET = """
    QMainWindow { background-color: #2b2b2b; color: #e0e0e0; }
    QListWidget { 
        background-color: #1e1e1e; 
        border: 1px solid #3d3d3d; 
        color: #e0e0e0; 
        font-size: 13px;
        outline: none;
    }
    QListWidget::item { 
        background-color: #2d2d2d; 
        border-bottom: 1px solid #3d3d3d; 
        padding: 2px;
        margin: 2px;
        border-radius: 4px;
    }
    QListWidget::item:selected { 
        background-color: #404040; 
        border: 1px solid #5da5fb; 
    }
    QLabel { color: #aaaaaa; }
    QLabel#InfoLabel { font-weight: bold; color: #ffffff; }
    QGroupBox { border: 1px solid #3d3d3d; margin-top: 10px; }
    QPushButton { 
        background-color: #3d3d3d; 
        color: white; 
        border: none; 
        padding: 8px 16px; 
        border-radius: 4px; 
    }
    QPushButton:hover { background-color: #4d4d4d; }
    QPushButton#PrimaryBtn { background-color: #0078d7; font-weight: bold; }
    QPushButton#PrimaryBtn:hover { background-color: #198ae6; }
"""

# --- Data Structures ---

class ChannelSource:
    """Represents the source for a single output channel."""
    def __init__(self, file_path=None, source_channel_index=0, is_empty=False):
        self.file_path = file_path
        self.source_channel_index = source_channel_index # Which channel of the source file to use
        self.is_empty = is_empty # If True, this is a silence channel
        
        self.name = "Empty / Silence"
        self.sr = 0
        self.duration = 0.0
        self.total_samples = 0
        self.file_channels = 0
        
        if not is_empty and file_path:
            self._load_metadata()

    def _load_metadata(self):
        try:
            info = sf.info(self.file_path)
            self.name = os.path.basename(self.file_path) # type: ignore
            self.sr = info.samplerate
            self.duration = info.duration
            self.total_samples = info.frames
            self.file_channels = info.channels
        except Exception as e:
            print(f"Error reading metadata: {e}")
            self.name = "Error loading file"

# --- Worker Thread for Processing ---

class MergeWorker(QThread):
    progress = Signal(int)
    status = Signal(str)
    done = Signal()
    error = Signal(str)

    def __init__(self, sources, output_path, target_sr, target_subtype):
        super().__init__()
        self.sources = sources
        self.output_path = output_path
        self.target_sr = target_sr
        self.target_subtype = target_subtype

    def run(self):
        try:
            if not self.sources:
                self.error.emit("No channels configured.")
                return

            num_channels = len(self.sources)
            
            # 1. Calculate max duration (in samples at target rate)
            max_duration_seconds = 0.0
            valid_sources = [s for s in self.sources if not s.is_empty]
            
            if not valid_sources:
                 # Create 1 second of silence if all are empty
                max_duration_seconds = 1.0
            else:
                for s in valid_sources:
                    if s.duration > max_duration_seconds:
                        max_duration_seconds = s.duration

            target_length = int(np.ceil(max_duration_seconds * self.target_sr))
            
            self.status.emit(f"Allocating memory: {num_channels} ch x {target_length} samples...")
            
            # Initialize output array (Time, Channels)
            # Using float32 for processing headroom
            output_data = np.zeros((target_length, num_channels), dtype=np.float32)

            for i, source in enumerate(self.sources):
                if source.is_empty:
                    continue
                
                self.status.emit(f"Processing Channel {i+1}: {source.name}...")
                
                # Load audio
                # sf.read returns (frames, channels)
                data, sr = sf.read(source.file_path, always_2d=True, dtype='float32')
                
                # Extract specific channel
                if source.source_channel_index < data.shape[1]:
                    mono_data = data[:, source.source_channel_index]
                else:
                    # Fallback if channel doesn't exist
                    mono_data = np.zeros(data.shape[0], dtype=np.float32)

                # Resample if necessary
                if sr != self.target_sr:
                    num_out_samples = int(len(mono_data) * self.target_sr / sr)
                    mono_data = scipy.signal.resample(mono_data, num_out_samples)
                
                # Copy to output array (truncate if source is longer than max calculated, usually precision error)
                copy_len = min(len(mono_data), target_length)
                output_data[:copy_len, i] = mono_data[:copy_len] # type: ignore
                
                # Update progress
                progress_val = int(((i + 1) / num_channels) * 80)
                self.progress.emit(progress_val)

            # Write to disk
            self.status.emit(f"Writing file to disk ({self.target_subtype})...")
            sf.write(self.output_path, output_data, self.target_sr, subtype=self.target_subtype)
            
            self.progress.emit(100)
            self.status.emit("Done!")
            self.done.emit()

        except Exception as e:
            import traceback
            traceback.print_exc()
            self.error.emit(str(e))

# --- UI Components ---

class ChannelListWidget(QListWidget):
    """Custom ListWidget supporting external file drops and internal reordering."""
    
    files_dropped = Signal(list) # Emits list of file paths

    def __init__(self):
        super().__init__()
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setAcceptDrops(True)
        self.setAlternatingRowColors(False)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.accept()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.accept()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            event.accept()
            files = [u.toLocalFile() for u in event.mimeData().urls() if os.path.isfile(u.toLocalFile())]
            # Filter for wav/audio roughly
            valid_exts = ['.wav', '.aif', '.aiff', '.flac', '.ogg', '.mp3']
            audio_files = [f for f in files if os.path.splitext(f)[1].lower() in valid_exts]
            
            if audio_files:
                self.files_dropped.emit(audio_files)
        else:
            super().dropEvent(event)
            # Re-index happens in parent via model/view update logic usually, 
            # but here we just let visual reorder happen and parent reads items in order.

class ChannelWidget(QWidget):
    """The visual representation of a row in the list."""
    def __init__(self, index, source: ChannelSource):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Channel Index Label (e.g., "CH 1")
        self.lbl_idx = QLabel(f"CH {index+1}")
        self.lbl_idx.setFixedWidth(50)
        self.lbl_idx.setStyleSheet("font-weight: bold; color: #5da5fb;")
        
        # File Info
        info_layout = QVBoxLayout()
        name_txt = source.name
        if not source.is_empty:
             # Indicate which channel of the source file is being used (e.g. File.wav [L])
             name_txt += f" [Source Ch: {source.source_channel_index + 1}]"
        
        self.lbl_name = QLabel(name_txt)
        self.lbl_name.setObjectName("InfoLabel")
        
        if source.is_empty:
            meta_txt = "Silence"
        else:
            meta_txt = f"{source.sr} Hz | {source.duration:.2f}s | {source.total_samples} samples"
            
        self.lbl_meta = QLabel(meta_txt)
        self.lbl_meta.setStyleSheet("font-size: 11px; color: #888;")
        
        info_layout.addWidget(self.lbl_name)
        info_layout.addWidget(self.lbl_meta)
        
        layout.addWidget(self.lbl_idx)
        layout.addLayout(info_layout)
        layout.addStretch()

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PySide6 Multi-Channel WAV Merger")
        self.resize(700, 600)
        self.setStyleSheet(STYLESHEET)
        
        # Main Layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        # --- Header ---
        header = QLabel("Drop files to build a multi-channel WAV. Drag rows to reorder.")
        header.setStyleSheet("padding: 5px;")
        main_layout.addWidget(header)

        # --- List Area ---
        self.channel_list = ChannelListWidget()
        self.channel_list.files_dropped.connect(self.add_files)
        # Hook into internal move to update channel indices
        self.channel_list.model().rowsMoved.connect(self.refresh_indices)
        main_layout.addWidget(self.channel_list)

        # --- List Controls ---
        btn_layout = QHBoxLayout()
        btn_add_empty = QPushButton("Append Empty/Silence Channel")
        btn_add_empty.clicked.connect(self.add_empty_channel)
        btn_clear = QPushButton("Clear List")
        btn_clear.clicked.connect(self.channel_list.clear)
        btn_remove = QPushButton("Remove Selected")
        btn_remove.clicked.connect(self.remove_selected)
        
        btn_layout.addWidget(btn_add_empty)
        btn_layout.addWidget(btn_remove)
        btn_layout.addWidget(btn_clear)
        btn_layout.addStretch()
        main_layout.addLayout(btn_layout)

        # --- Configuration Area ---
        config_frame = QFrame()
        config_frame.setStyleSheet("background-color: #252525; border-radius: 5px; padding: 10px;")
        config_layout = QVBoxLayout(config_frame)
        
        # File Path
        path_layout = QHBoxLayout()
        self.lbl_path = QLabel("Output: (Not Selected)")
        btn_browse = QPushButton("Browse...")
        btn_browse.clicked.connect(self.browse_output)
        path_layout.addWidget(self.lbl_path)
        path_layout.addWidget(btn_browse)
        config_layout.addLayout(path_layout)
        
        # Audio Settings
        settings_layout = QHBoxLayout()
        
        self.combo_sr = QComboBox()
        self.combo_sr.addItems(["Match First File", "44100", "48000", "88200", "96000"])
        
        self.combo_fmt = QComboBox()
        self.combo_fmt.addItems(["PCM_16 (CD Standard)", "PCM_24 (High Res)", "PCM_32 (High Res)", "FLOAT (Best for DAW)"])
        self.combo_fmt.setCurrentIndex(1) # Default to 24 bit

        settings_layout.addWidget(QLabel("Sample Rate:"))
        settings_layout.addWidget(self.combo_sr)
        settings_layout.addSpacing(20)
        settings_layout.addWidget(QLabel("Bit Depth:"))
        settings_layout.addWidget(self.combo_fmt)
        settings_layout.addStretch()
        config_layout.addLayout(settings_layout)
        
        main_layout.addWidget(config_frame)

        # --- Footer ---
        footer_layout = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.status_label = QLabel("Ready")
        
        self.btn_merge = QPushButton("Merge Audio Files")
        self.btn_merge.setObjectName("PrimaryBtn")
        self.btn_merge.setMinimumHeight(40)
        self.btn_merge.clicked.connect(self.start_merge)

        footer_layout.addWidget(self.status_label)
        footer_layout.addWidget(self.progress_bar)
        footer_layout.addWidget(self.btn_merge)
        main_layout.addLayout(footer_layout)

        self.output_file_path = ""

    def add_files(self, file_paths):
        for path in file_paths:
            try:
                info = sf.info(path)
                # If file is Stereo (or more), add a row for EACH channel
                # This splits the input file into separate output channels
                for ch in range(info.channels):
                    source = ChannelSource(path, source_channel_index=ch)
                    self._add_row(source)
            except Exception as e:
                print(f"Failed to load {path}: {e}")
        self.refresh_indices()

    def add_empty_channel(self):
        source = ChannelSource(is_empty=True)
        current_row = self.channel_list.currentRow()
        if current_row >= 0:
            # Insert after current selection
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, source)
            self.channel_list.insertItem(current_row + 1, item)
            
            widget = ChannelWidget(current_row + 1, source)
            item.setSizeHint(widget.sizeHint())
            self.channel_list.setItemWidget(item, widget)
        else:
            # No current selection, append
            self._add_row(source)
        self.refresh_indices()

    def _add_row(self, source):
        item = QListWidgetItem(self.channel_list)
        # Store the source object in the item data
        item.setData(Qt.ItemDataRole.UserRole, source)
        
        # Create visual widget
        idx = self.channel_list.count() - 1
        widget = ChannelWidget(idx, source)
        
        item.setSizeHint(widget.sizeHint())
        self.channel_list.setItemWidget(item, widget)

    def remove_selected(self):
        for item in self.channel_list.selectedItems():
            self.channel_list.takeItem(self.channel_list.row(item))
        self.refresh_indices()

    def refresh_indices(self):
        """Updates the CH X label when rows are reordered."""
        for i in range(self.channel_list.count()):
            item = self.channel_list.item(i)
            widget: ChannelWidget = self.channel_list.itemWidget(item) # type: ignore
            if widget:
                widget.lbl_idx.setText(f"CH {i+1}")
        
        # Also auto-update sample rate combo if set to "Match First"
        if self.combo_sr.currentIndex() == 0 and self.channel_list.count() > 0:
            first_item = self.channel_list.item(0)
            source = first_item.data(Qt.ItemDataRole.UserRole)
            if not source.is_empty:
                self.combo_sr.setItemText(0, f"Match First File ({source.sr} Hz)")

    def browse_output(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save Multi-Channel Wav", "", "WAV Files (*.wav)")
        if path:
            if not path.lower().endswith(".wav"):
                path += ".wav"
            self.output_file_path = path
            self.lbl_path.setText(path)

    def start_merge(self):
        if self.channel_list.count() == 0:
            QMessageBox.warning(self, "Error", "List is empty.")
            return
        if not self.output_file_path:
            QMessageBox.warning(self, "Error", "Please select an output file path.")
            return

        # Disable UI
        self.btn_merge.setEnabled(False)
        self.channel_list.setEnabled(False)

        # Gather Sources
        sources = []
        for i in range(self.channel_list.count()):
            item = self.channel_list.item(i)
            sources.append(item.data(Qt.ItemDataRole.UserRole))

        # Determine Format
        fmt_text = self.combo_fmt.currentText()
        if "PCM_16" in fmt_text: subtype = "PCM_16"
        elif "PCM_24" in fmt_text: subtype = "PCM_24"
        elif "PCM_32" in fmt_text: subtype = "PCM_32"
        else: subtype = "FLOAT"

        # Determine Sample Rate
        sr_text = self.combo_sr.currentText()
        if "Match" in sr_text:
            # Find first non-empty source
            target_sr = 44100 # Default fallback
            for s in sources:
                if not s.is_empty:
                    target_sr = s.sr
                    break
        else:
            target_sr = int(sr_text)

        # Start Thread
        self.worker = MergeWorker(sources, self.output_file_path, target_sr, subtype)
        self.worker.progress.connect(self.progress_bar.setValue)
        self.worker.status.connect(self.status_label.setText)
        self.worker.done.connect(self.on_merge_finished)
        self.worker.error.connect(self.on_merge_error)
        self.worker.start()

    def on_merge_finished(self):
        self.status_label.setText("Merge Complete!")
        self.btn_merge.setEnabled(True)
        self.channel_list.setEnabled(True)
        QMessageBox.information(self, "Success", f"File saved to:\n{self.output_file_path}")

    def on_merge_error(self, err_msg):
        self.status_label.setText("Error occurred.")
        self.btn_merge.setEnabled(True)
        self.channel_list.setEnabled(True)
        QMessageBox.critical(self, "Processing Error", err_msg)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())