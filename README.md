# WAV Channel Merger

A desktop application for merging multiple audio files into a single multi-channel WAV file. Built with Python, PySide6, and audio processing libraries.

## Features

- **Drag-and-drop interface** - Easy file loading with drag-and-drop support
- **Multi-channel merging** - Combine audio files into a single multi-channel output
- **Flexible channel assignment** - Choose which audio channel to extract from each source file
- **Audio resampling** - Automatically resample audio to target sample rate
- **Format support** - Works with WAV, AIFF, FLAC, OGG, and MP3 files
- **Configurable output** - Set target sample rate and bit depth (subtype)
- **Progress tracking** - Real-time progress updates during processing
- **Dark theme UI** - Modern, easy-on-the-eyes interface

## Requirements

- Python 3.8 or higher
- Dependencies (see [requirements.txt](requirements.txt)):
  - numpy
  - PySide6
  - scipy
  - soundfile

## Installation

1. Clone or download this repository
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

Run the application:
```bash
python main.py
```

### How to Use

1. **Add Audio Files**: Click "Add Files" or drag audio files directly into the channel list
2. **Select Output Channels**: The files will appear in the list. Each represents one output channel
3. **Configure Channel Source**: For each channel, you may select which channel from a multi-channel source file to use
4. **Set Output Options**:
   - Choose target sample rate (e.g., 44100, 48000 Hz)
   - Select output bit depth (e.g., PCM_16, PCM_24, PCM_32)
5. **Merge Files**: Click "Merge Channels" and select an output location
6. **Monitor Progress**: Watch the progress bar and status messages

### Features

- **Reorder Channels**: Drag and drop to reorder channels in the output file
- **Remove Channels**: Select and delete unwanted channels
- **Add Silence**: Insert silent channels into your output
- **Auto-resampling**: Audio is automatically resampled to match target sample rate

## Output Format

The application creates a standard multi-channel WAV file with:
- Configurable sample rate
- Configurable bit depth
- As many channels as files/silence tracks you've added

## Troubleshooting

- **"Error reading metadata"**: Ensure the audio file is valid and supported
- **Resampling errors**: Check that the target sample rate is reasonable (typically 8000-192000 Hz)
- **File write errors**: Ensure you have write permissions to the output directory

## License

This project is provided as-is for personal use.
