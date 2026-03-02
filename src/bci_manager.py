import time
import numpy as np

from brainflow.board_shim import (
    BoardShim,
    BrainFlowInputParams,
    BoardIds,
    BrainFlowError,
)
from brainflow.data_filter import DataFilter, DetrendOperations, FilterTypes
from brainflow.ml_model import MLModel, BrainFlowModelParams, BrainFlowMetrics, BrainFlowClassifiers

from sklearn.svm import SVC
from sklearn.preprocessing import StandardScaler
import warnings

warnings.filterwarnings("ignore", category=UserWarning, module="sklearn")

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
        
        # Continuous Variance Monitoring
        self.high_variance_start_time = None
        self.VARIANCE_THRESHOLD = 1000000
        self.High_VARIANCE_DURATION = 8.0
        
        # Initialize ML models for focus and relaxation
        self.focus_model = None
        self.relaxation_model = None
        
        # Initialize On-the-fly SVM models
        self.jaw_svm = None
        self.blink_svm = None
        self.scaler = None

    def start_stream(self):
        """Connects to the board and starts the background stream."""
        if self.is_streaming:
            return

        try:
            self.board.prepare_session()
            self.board.start_stream()
            self.is_streaming = True
            print(f"BCI: Streaming started on Board ID {self.board_id}")
            
            # Prepare ML models
            try:
                # Focus model (MINDFULNESS)
                focus_params = BrainFlowModelParams(
                    BrainFlowMetrics.MINDFULNESS.value,
                    BrainFlowClassifiers.DEFAULT_CLASSIFIER.value
                )
                self.focus_model = MLModel(focus_params)
                self.focus_model.prepare()
                
                # Relaxation model (RESTFULNESS)
                relaxation_params = BrainFlowModelParams(
                    BrainFlowMetrics.RESTFULNESS.value,
                    BrainFlowClassifiers.DEFAULT_CLASSIFIER.value
                )
                self.relaxation_model = MLModel(relaxation_params)
                self.relaxation_model.prepare()
                print("BCI: ML models initialized (Focus & Relaxation)")
            except BrainFlowError as ml_error:
                print(f"BCI Warning: Could not initialize ML models: {ml_error}")
                self.focus_model = None
                self.relaxation_model = None
            
            time.sleep(2)  # wait a moment for data to fill buffer

        except BrainFlowError as e:
            print(f"BCI Error: {e}")

    def stop_stream(self):
        # Release ML models
        if self.focus_model:
            try:
                self.focus_model.release()
            except Exception as e:
                print(f"Error releasing focus model: {e}")
            self.focus_model = None
            
        if self.relaxation_model:
            try:
                self.relaxation_model.release()
            except Exception as e:
                print(f"Error releasing relaxation model: {e}")
            self.relaxation_model = None
        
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
        Determines the current command based on recent BCI data.
        """
        if not self.board or not self.is_streaming:
            return "NEUTRAL"
            
        current_time = time.time()
        
        # --- CALIBRATION PHASE ---
        self._init_calibration_if_needed(current_time)
        
        if not self.is_calibrated:
            return self._handle_calibration(current_time)

        # --- NORMAL OPERATION ---
        n_samples = int(self.sampling_rate * 0.5)
        data = self.board.get_current_board_data(n_samples)
        
        if data.shape[1] < n_samples:
            return "JAW_CLENCH" if self.active_jaw else ("BLINK" if self.active_blink else "NEUTRAL")

        # Extract real-time features
        features = self._extract_separate_features(data)
        if features is None: # Safety catch
            return "JAW_CLENCH" if self.active_jaw else ("BLINK" if self.active_blink else "NEUTRAL")

        scaled_features = self.scaler_head.transform([features])

        # Evaluate SVM Models
        jaw_prob = self.jaw_svm.predict_proba(scaled_features)[0][1]
        blink_prob = self.blink_svm.predict_proba(scaled_features)[0][1]
        
        # --- CONTINUOUS VARIANCE MONITORING (Failsafe) ---
        var1 = self._get_variances(data)
        if self._check_high_variance(var1, current_time):
            return "NOISY"
            
        return self._evaluate_commands(jaw_prob, blink_prob)

    def _init_calibration_if_needed(self, current_time):
        if not hasattr(self, 'calibration_state'):
            self.calibration_state = "NEUTRAL"
            self.calibration_start_time = current_time
            self.calibration_features = {
                "NEUTRAL": [], 
                "JAW_CLENCH": [],
                "BLINK": [],
                "LEFT_CLENCH": [],
                "RIGHT_CLENCH": []
            }
            # Keep variances just for noisy check during neutral
            self.calibration_data = {
                "NEUTRAL": {1: []}
            }
            self.is_calibrated = False
            self.active_jaw = False
            self.active_blink = False
            
            # Head Models
            self.jaw_svm = None
            self.blink_svm = None
            self.scaler_head = None
            
            # Hand Models
            self.left_svm = None
            self.right_svm = None
            self.scaler_left = None
            self.scaler_right = None
            
            self.CALIBRATION_PHASE_DURATION = 5.0 # seconds per phase

    def _extract_emg_features(self, data, channel_index):
        if len(self.eeg_channels) <= channel_index:
            return None
        channel = self.eeg_channels[channel_index]
        signal = np.copy(data[channel])
        DataFilter.detrend(signal, DetrendOperations.CONSTANT.value)
        DataFilter.perform_bandpass(signal, self.sampling_rate, 
                                    10.0, 50.0, 
                                    2, FilterTypes.BUTTERWORTH.value, 0)
        var = np.var(signal)
        mav = np.mean(np.abs(signal))
        return [var, mav]

    def _extract_separate_features(self, data):
        """Extracts band powers from Channel 1"""
        try:
            ch1 = self.eeg_channels[0]
            bands = DataFilter.get_avg_band_powers(
                data, [ch1], self.sampling_rate, True
            )
            
            # 5-feature array from channel 1
            return bands[0]
        except BrainFlowError:
            return None

    def _handle_calibration(self, current_time):
        phase_elapsed = current_time - self.calibration_start_time
        
        n_samples = int(self.sampling_rate * 0.5)
        data = self.board.get_current_board_data(n_samples)
        
        # Get features if we have enough samples in buffer
        if data.shape[1] >= n_samples:
            head_f = self._extract_separate_features(data)
            left_f = self._extract_emg_features(data, 1)
            right_f = self._extract_emg_features(data, 2)
            if head_f is not None and left_f is not None and right_f is not None:
                self.calibration_features[self.calibration_state].append({
                    'head': head_f, 'left': left_f, 'right': right_f
                })
                
            if self.calibration_state == "NEUTRAL":
                var1 = self._get_variances(data)
                self.calibration_data["NEUTRAL"][1].append(var1)
        
        # Phase Transitions
        if phase_elapsed >= self.CALIBRATION_PHASE_DURATION:
            if self.calibration_state == "NEUTRAL":
                # Make sure signal isnt too noisy
                if self._check_noisy_baseline():
                    self.calibration_start_time = current_time
                    self.calibration_features = {"NEUTRAL": [], "JAW_CLENCH": [], "BLINK": [], "LEFT_CLENCH": [], "RIGHT_CLENCH": []}
                    self.calibration_data = {"NEUTRAL": {1: []}}
                    return "NOISY"
                self.calibration_state = "JAW_CLENCH"
                self.calibration_start_time = current_time
                
            elif self.calibration_state == "JAW_CLENCH":
                self.calibration_state = "BLINK"
                self.calibration_start_time = current_time
                
            elif self.calibration_state == "BLINK":
                self.calibration_state = "LEFT_CLENCH"
                self.calibration_start_time = current_time
                
            elif self.calibration_state == "LEFT_CLENCH":
                self.calibration_state = "RIGHT_CLENCH"
                self.calibration_start_time = current_time
                
            elif self.calibration_state == "RIGHT_CLENCH":
                self._train_svm_models()
                return "NEUTRAL"

        return f"CALIBRATING_{self.calibration_state}"

    def _check_noisy_baseline(self):
        """Checks if the baseline signal is too noisy during calibration"""
        base1 = np.mean(self.calibration_data["NEUTRAL"][1]) if self.calibration_data["NEUTRAL"][1] else 1000
        if base1 > self.VARIANCE_THRESHOLD:
            print(f"SIGNAL TOO NOISY! (v1={base1:.0f}) - RESTARTING CALIBRATION...")
            return True
        return False

    def _train_svm_models(self):
        print("\n--- Training SVM Models ---")
        X_head = []
        X_left = []
        X_right = []
        
        y_jaw = []
        y_blink = []
        y_left = []
        y_right = []
        
        for state, samples in self.calibration_features.items():
            for f in samples:
                X_head.append(f['head'])
                X_left.append(f['left'])
                X_right.append(f['right'])
                
                y_jaw.append(1 if state == "JAW_CLENCH" else 0)
                y_blink.append(1 if state == "BLINK" else 0)
                y_left.append(1 if state == "LEFT_CLENCH" else 0)
                y_right.append(1 if state == "RIGHT_CLENCH" else 0)
            
        X_head = np.array(X_head)
        X_left = np.array(X_left)
        X_right = np.array(X_right)
        
        # Check if we got enough features, if not fallback to empty init
        if len(X_head) < 10:
             print("Error: Not enough data points gathered to train SVM. Returning to Neutral calibration.")
             self.calibration_state = "NEUTRAL"
             self.calibration_start_time = time.time()
             return
        
        # Scale Features
        self.scaler_head = StandardScaler()
        self.scaler_left = StandardScaler()
        self.scaler_right = StandardScaler()
        
        X_head_scaled = self.scaler_head.fit_transform(X_head)
        X_left_scaled = self.scaler_left.fit_transform(X_left)
        X_right_scaled = self.scaler_right.fit_transform(X_right)
        
        # Train Jaw SVM
        self.jaw_svm = SVC(kernel='linear', probability=True, class_weight='balanced')
        self.jaw_svm.fit(X_head_scaled, y_jaw)
        
        # Train Blink SVM
        self.blink_svm = SVC(kernel='linear', probability=True, class_weight='balanced')
        self.blink_svm.fit(X_head_scaled, y_blink)
        
        # Train Left SVM
        self.left_svm = SVC(kernel='linear', probability=True, class_weight='balanced')
        self.left_svm.fit(X_left_scaled, y_left)
        
        # Train Right SVM
        self.right_svm = SVC(kernel='linear', probability=True, class_weight='balanced')
        self.right_svm.fit(X_right_scaled, y_right)

        self.is_calibrated = True
        print("SVM CALIBRATION COMPLETE.")

    def _get_variances(self, data):
        ch1 = data[self.eeg_channels[0]]

        # Detrend signal to remove DC offset
        DataFilter.detrend(ch1, DetrendOperations.CONSTANT.value)
        
        return np.var(ch1)

    def _check_high_variance(self, var1, current_time):
        """Constantly checks if the signal variance is too high, forces recalibration if needed"""
        if var1 > self.VARIANCE_THRESHOLD:
            if self.high_variance_start_time is None:
                self.high_variance_start_time = current_time
            elif current_time - self.high_variance_start_time > self.High_VARIANCE_DURATION:
                print(f"CRITICAL: High variance detected for > {self.High_VARIANCE_DURATION}s. Forcing recalibration.")
                self.is_calibrated = False
                self.high_variance_start_time = None
                delattr(self, 'calibration_state')
                return True
        else:
            self.high_variance_start_time = None
        return False

    def force_recalibration(self):
        """Manually forces the BCI back into the calibration state."""
        self.is_calibrated = False
        self.high_variance_start_time = None
        if hasattr(self, 'calibration_state'):
            delattr(self, 'calibration_state')
        print("BCI: Manual recalibration triggered.")

    def _evaluate_commands(self, jaw_prob, blink_prob):
        """Determines which command to send to game based on trained jaw and blink probabilities"""
        # 1. Jaw Logic.
        if not self.active_jaw:
            if jaw_prob > 0.8: # Threshold to trigger
                self.active_jaw = True
        else:
            if jaw_prob < 0.5: # Lower threshold to release
                self.active_jaw = False

        # 2. Blink Logic 
        if not self.active_blink:
            if not self.active_jaw and blink_prob > 0.75:
                self.active_blink = True
        else:
            if blink_prob < 0.4:
                self.active_blink = False
                
        if self.active_jaw:
            return "JAW_CLENCH"
        elif self.active_blink:
            return "BLINK"
            
        return "NEUTRAL"

    def check_hand_clench(self):
        """
        Analyzes the last ~0.5s of data to classify left or right hand clenches.
        Returns 'LEFT_CLENCH', 'RIGHT_CLENCH', or 'NEUTRAL'
        """
        if not self.board or not self.is_streaming or not self.is_calibrated:
            return "NEUTRAL"
            
        n_samples = int(self.sampling_rate * 0.5)
        
        data = self.board.get_current_board_data(n_samples)

        if data.shape[1] < n_samples:
            return "NEUTRAL"

        left_f = self._extract_emg_features(data, 1)
        right_f = self._extract_emg_features(data, 2)
        
        if left_f is None or right_f is None:
            return "NEUTRAL"
            
        scaled_left = self.scaler_left.transform([left_f])
        scaled_right = self.scaler_right.transform([right_f])

        left_prob = self.left_svm.predict_proba(scaled_left)[0][1]
        right_prob = self.right_svm.predict_proba(scaled_right)[0][1]

        # Basic thresholds
        if left_prob > 0.8:
            return "LEFT_CLENCH"
            
        elif right_prob > 0.8:
            return "RIGHT_CLENCH"

        return "NEUTRAL"

    def check_relaxation(self, silent=False):
        """
        Uses BrainFlow's built-in ML models to check focus and relaxation.
        Returns the focus score (float, typically 0.0–1.0). Returns 0.0 if unavailable.
        """
        if not self.is_streaming:
            return 0.0
        
        # Check if ML models are available
        if not self.focus_model or not self.relaxation_model:
            return 0.0

        # Get data window (3 seconds recommended for ML models)
        window_seconds = 3.0
        num_samples = int(window_seconds * self.sampling_rate)
        
        data = self.board.get_current_board_data(num_samples)
        
        if data.shape[1] < num_samples:
            return 0.0
        
        try:
            # Calculate average band powers across all EEG channels
            # This creates the feature vector needed for ML models
            bands = DataFilter.get_avg_band_powers(
                data, 
                self.eeg_channels, 
                self.sampling_rate, 
                True  # apply_filters=True
            )
            
            # Feature vector is concatenation of band powers and stddev
            # bands[0] = band powers, bands[1] = stddev
            feature_vector = np.concatenate((bands[0], bands[1]))
            
            # Predict focus and relaxation
            focus_score = self.focus_model.predict(feature_vector)
            relaxation_score = self.relaxation_model.predict(feature_vector)
            
            # ML models return arrays, get the first value
            if hasattr(focus_score, '__iter__') and len(focus_score) > 0:
                focus_score = float(focus_score[0])
            else:
                focus_score = float(focus_score)
                
            if hasattr(relaxation_score, '__iter__') and len(relaxation_score) > 0:
                relaxation_score = float(relaxation_score[0])
            else:
                relaxation_score = float(relaxation_score)
            
            if not silent:
                print(f"Focus: {focus_score:6.2f} | Relaxation: {relaxation_score:6.2f}")
            
            return focus_score
                
        except BrainFlowError as e:
            if not silent:
                print(f"BCI ML Error: {e}")
            return 0.0
        except Exception as e:
            if not silent:
                print(f"BCI Error in check_relaxation: {e}")
            return 0.0

# BCI logic test
if __name__ == "__main__":
    import sys
    print("Initializing BCI Logic Test...")
    bci = BCIManager(board_id=BoardIds.CYTON_BOARD.value, serial_port="/dev/cu.SLAB_USBtoUART")
    bci.start_stream()

    print("\n--- Starting Calibration Phase ---")
    print("Follow the prompts below.")
    current_calib_state = None

    try:
        while True:
            command = bci.get_current_command()
            
            if command.startswith("CALIBRATING_"):
                state = command.replace("CALIBRATING_", "")
                if state != current_calib_state:
                    print(f"\n>>> [CALIBRATION] Now calibrating: {state}")
                    if state == "NEUTRAL":
                        print("    -> Relax and hold still. Do not blink or clench.")
                    elif state == "JAW_CLENCH":
                        print("    -> CLENCH YOUR JAW!")
                    elif state == "BLINK":
                        print("    -> BLINK your eyes repeatedly!")
                    elif state == "LEFT_CLENCH":
                        print("    -> CLENCH YOUR LEFT HAND!")
                    elif state == "RIGHT_CLENCH":
                        print("    -> CLENCH YOUR RIGHT HAND!")
                    current_calib_state = state
            elif command == "NOISY":
                print("\n[WARNING] Signal too noisy. Restarting calibration...")
                current_calib_state = None
            else:
                if current_calib_state is not None:
                    print("\n--- Calibration Complete! ---")
                    print("Listening for commands (JAW_CLENCH, BLINK)...")
                    current_calib_state = None
                
                focus = bci.check_relaxation(silent=True)
                hand_cmd = bci.check_hand_clench()
                
                if command != "NEUTRAL":
                    print(f"\n*** COMMAND DETECTED: {command} *** (Focus: {focus:.2f})")
                elif hand_cmd != "NEUTRAL":
                    print(f"\n*** HAND CLENCH DETECTED: {hand_cmd} ***")
                else:
                    sys.stdout.write(f"\r[Listening] Focus: {focus:.2f} | SVM Cmd: {command} | Hand Cmd: {hand_cmd}    ")
                    sys.stdout.flush()
                
            time.sleep(0.1)
    except KeyboardInterrupt:
        print("\nStopping BCI Stream...")
        bci.stop_stream()