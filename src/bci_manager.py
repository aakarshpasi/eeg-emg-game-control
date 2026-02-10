import time
import numpy as np

from brainflow.board_shim import (
    BoardShim,
    BrainFlowInputParams,
    BoardIds,
    BrainFlowError,
)
from brainflow.data_filter import DataFilter, FilterTypes, DetrendOperations


class BCIManager:
    def __init__(self, board_id=BoardIds.SYNTHETIC_BOARD.value, serial_port=None):
        """
        Initialize the BCI Manager.

        Args:
            board_id (int): BoardIds.SYNTHETIC_BOARD (default) or BoardIds.CYTON_BOARD
            serial_port (str): e.g., 'COM3' on Windows or '/dev/cu.usbserial...' on Mac
        """
        self.board_id = board_id
        self.params = BrainFlowInputParams()
        if serial_port:
            self.params.serial_port = serial_port

        # initialize BoardShim
        BoardShim.enable_dev_board_logger()  # prints hardware debug info to console
        self.board = BoardShim(self.board_id, self.params)
        self.eeg_channels = BoardShim.get_eeg_channels(
            self.board_id
        )  # master list of EEG channels
        self.sampling_rate = BoardShim.get_sampling_rate(self.board_id)
        self.is_streaming = False
        
        # State for logic filter
        self.left_clench_start_time = None
        self.right_clench_start_time = None
        self.jaw_clench_start_time = None

    def start_stream(self):
        """Connects to the board and starts the background stream."""
        if self.is_streaming:
            return

        try:
            self.board.prepare_session()
            self.board.start_stream()
            self.is_streaming = True
            print(f"BCI: Streaming started on Board ID {self.board_id}")
            time.sleep(2)  # wait a moment for data to fill buffer

        except BrainFlowError as e:
            print(f"BCI Error: {e}")

    def stop_stream(self):
        # stop the data flow (only if it was actually running)
        if self.is_streaming:
            print("BCI: Stopping data stream...")
            try:
                self.board.stop_stream()
            except Exception as e:
                print(f"Error stopping stream: {e}")
            self.is_streaming = False

        # unlock the hardware
        if self.board.is_prepared():
            print("BCI: Releasing session...")
            self.board.release_session()

    def get_current_command(self):
        """
        Analyzes the last ~0.1s of data to classify signal artifacts.
        """
        window_size = 25 # 0.1s
        
        data = self.board.get_current_board_data(window_size)

        if data.shape[1] < window_size:
            return "NEUTRAL"

        # take note of which channel we are using
        left_channel = self.eeg_channels[0]
        right_channel = self.eeg_channels[1]
        jaw_channel = self.eeg_channels[2] 

        left_signal = data[left_channel]
        right_signal = data[right_channel]
        jaw_signal = data[jaw_channel]

        # 1. Detrend to remove DC offset
        DataFilter.detrend(left_signal, DetrendOperations.CONSTANT.value)
        DataFilter.detrend(right_signal, DetrendOperations.CONSTANT.value)
        DataFilter.detrend(jaw_signal, DetrendOperations.CONSTANT.value)

        # 2. Apply Bandpass Filter (5Hz - 50Hz)
        DataFilter.perform_bandpass(left_signal, self.sampling_rate, 
                                    10.0, 50.0, 
                                    2, FilterTypes.BUTTERWORTH.value, 0)
        DataFilter.perform_bandpass(right_signal, self.sampling_rate, 
                                    10.0, 50.0, 
                                    2, FilterTypes.BUTTERWORTH.value, 0)
        DataFilter.perform_bandpass(jaw_signal, self.sampling_rate, 
                                    10.0, 50.0, 
                                    2, FilterTypes.BUTTERWORTH.value, 0)

        # Calculate variance on the filtered chunk
        left_variance = np.var(left_signal)
        right_variance = np.var(right_signal)
        jaw_variance = np.var(jaw_signal)
        print(f"Left Variance: {left_variance:.2f}")
        print(f"Right Variance: {right_variance:.2f}")
        print(f"Jaw Variance: {jaw_variance:.2f}")

        # Threshold logic: need to determine experimentally, will need to calibrate b/c varies by person
        LEFT_THRESHOLD = 12000
        RIGHT_THRESHOLD = 3000
        JAW_THRESHOLD = 3000
        
        # Logic Filter: Require sustained duration to confirm a clench
        # This filters out single-frame spikes (like heartbeat) regardless of FPS
        DURATION_REQUIRED = 0.1 # seconds
        
        current_time = time.time()
        
        # Check LEFT
        if left_variance > LEFT_THRESHOLD:
            if self.left_clench_start_time is None:
                self.left_clench_start_time = current_time
        else:
            self.left_clench_start_time = None
            
        # Check RIGHT
        if right_variance > RIGHT_THRESHOLD:
            if self.right_clench_start_time is None:
                self.right_clench_start_time = current_time
        else:
            self.right_clench_start_time = None

        # Check JAW
        if jaw_variance > JAW_THRESHOLD:
            return "JAW"
            
        # Return detected hand clench only if persistence check passes
        if self.left_clench_start_time and (current_time - self.left_clench_start_time >= DURATION_REQUIRED):
            return "LEFT CLENCH"
        elif self.right_clench_start_time and (current_time - self.right_clench_start_time >= DURATION_REQUIRED):
            return "RIGHT CLENCH"
        else:
            return "NEUTRAL"

# BCI logic test
if __name__ == "__main__":
    bci = BCIManager(board_id=BoardIds.CYTON_BOARD.value, serial_port="/dev/cu.usbserial-DP05IPBZ")
    bci.start_stream()

    try:
        while True:
            command = bci.get_current_command()
            
            if command != "NEUTRAL":
                print(f"Detected Command: {command}")
                
            time.sleep(0.1)
    except KeyboardInterrupt:
        bci.stop_stream()