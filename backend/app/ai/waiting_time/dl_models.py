"""
MedNexora Deep Learning Sequential Queue Prediction Pipeline.
Implements LSTM and GRU neural architectures for time-dependent queue delays,
cumulative interruptions, and multi-appointment sequential delay propagation.
"""
from typing import Dict, Any, List, Tuple, Optional
import os
import logging
from datetime import datetime, timezone
import numpy as np
import pandas as pd
try:
    import torch
    import torch.nn as nn
    from torch.utils.data import Dataset, DataLoader
    TORCH_AVAILABLE = True
except ImportError:
    torch = None  # type: ignore[assignment]
    nn = None  # type: ignore[assignment]
    Dataset = object  # type: ignore[assignment,misc]
    DataLoader = None  # type: ignore[assignment]
    TORCH_AVAILABLE = False

from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_absolute_error, root_mean_squared_error, r2_score
import joblib

from app.ai.waiting_time.synthetic_data_generator import SyntheticQueueDataGenerator

logger = logging.getLogger(__name__)

DL_MODELS_DIR = os.path.join(os.path.dirname(__file__), "saved_models")
os.makedirs(DL_MODELS_DIR, exist_ok=True)

SEQUENCE_FEATURES = [
    "patients_ahead",
    "doctor_delay_minutes",
    "recent_3_avg_duration",
    "is_doctor_emergency_duty",
    "emergency_cases_ahead",
    "hour_of_day",
    "doctor_workload_ratio",
]
TARGET_COL = "actual_wait_minutes"
SEQ_LENGTH = 5


if TORCH_AVAILABLE:
    class SequenceDataset(Dataset):
        def __init__(self, X_seq: np.ndarray, y: np.ndarray):
            self.X_seq = torch.tensor(X_seq, dtype=torch.float32)
            self.y = torch.tensor(y, dtype=torch.float32).unsqueeze(1)

        def __len__(self):
            return len(self.X_seq)

        def __getitem__(self, idx):
            return self.X_seq[idx], self.y[idx]


    class QueueLSTMModel(nn.Module):
        def __init__(self, input_dim: int, hidden_dim: int = 32, num_layers: int = 2, dropout: float = 0.1):
            super().__init__()
            self.lstm = nn.LSTM(input_dim, hidden_dim, num_layers=num_layers, batch_first=True, dropout=dropout if num_layers > 1 else 0.0)
            self.fc = nn.Sequential(
                nn.Linear(hidden_dim, 16),
                nn.ReLU(),
                nn.Linear(16, 1)
            )

        def forward(self, x):
            out, _ = self.lstm(x)
            last_hidden = out[:, -1, :]
            return self.fc(last_hidden)


    class QueueGRUModel(nn.Module):
        def __init__(self, input_dim: int, hidden_dim: int = 32, num_layers: int = 2, dropout: float = 0.1):
            super().__init__()
            self.gru = nn.GRU(input_dim, hidden_dim, num_layers=num_layers, batch_first=True, dropout=dropout if num_layers > 1 else 0.0)
            self.fc = nn.Sequential(
                nn.Linear(hidden_dim, 16),
                nn.ReLU(),
                nn.Linear(16, 1)
            )

        def forward(self, x):
            out, _ = self.gru(x)
            last_hidden = out[:, -1, :]
            return self.fc(last_hidden)
else:
    SequenceDataset = None  # type: ignore[assignment,misc]
    QueueLSTMModel = None  # type: ignore[assignment,misc]
    QueueGRUModel = None  # type: ignore[assignment,misc]


class DLModelManager:
    """
    Constructs sequence windows, trains LSTM and GRU regressors,
    evaluates on chronological holdouts, and provides inference.
    """

    @classmethod
    def prepare_sequences(
        cls,
        df: pd.DataFrame,
        seq_length: int = SEQ_LENGTH,
        scaler: Optional[StandardScaler] = None
    ) -> Tuple[np.ndarray, np.ndarray, StandardScaler]:
        """
        Builds sequential snapshots (samples, seq_length, num_features).
        """
        features_data = df[SEQUENCE_FEATURES].values
        targets = df[TARGET_COL].values

        if scaler is None:
            scaler = StandardScaler()
            scaled_features = scaler.fit_transform(features_data)
        else:
            scaled_features = scaler.transform(features_data)

        X_seqs = []
        y_seqs = []

        for i in range(len(scaled_features) - seq_length + 1):
            X_seqs.append(scaled_features[i:i + seq_length])
            y_seqs.append(targets[i + seq_length - 1])

        return np.array(X_seqs), np.array(y_seqs), scaler

    @classmethod
    def train_and_evaluate_dl(
        cls,
        df: Optional[pd.DataFrame] = None,
        epochs: int = 25,
        save_artifacts: bool = True
    ) -> Dict[str, Any]:
        """
        Trains and compares LSTM and GRU sequence models chronologically.
        """
        if not TORCH_AVAILABLE:
            raise RuntimeError("PyTorch is not installed; LSTM/GRU models are unavailable in this lightweight deployment.")
        if df is None or len(df) < 100:
            df = SyntheticQueueDataGenerator.generate_chronological_dataset()

        # Chronological split
        n = len(df)
        train_idx = int(n * 0.70)
        val_idx = int(n * 0.85)

        train_raw = df.iloc[:train_idx]
        val_raw = df.iloc[train_idx:val_idx]
        test_raw = df.iloc[val_idx:]

        # Fit scaler ONLY on training split to prevent leakage
        scaler = StandardScaler()
        scaler.fit(train_raw[SEQUENCE_FEATURES].values)

        if save_artifacts:
            scaler_path = os.path.join(DL_MODELS_DIR, "dl_scaler.joblib")
            joblib.dump(scaler, scaler_path)

        X_train, y_train, _ = cls.prepare_sequences(train_raw, SEQ_LENGTH, scaler)
        X_val, y_val, _ = cls.prepare_sequences(val_raw, SEQ_LENGTH, scaler)
        X_test, y_test, _ = cls.prepare_sequences(test_raw, SEQ_LENGTH, scaler)

        train_loader = DataLoader(SequenceDataset(X_train, y_train), batch_size=32, shuffle=False)
        val_loader = DataLoader(SequenceDataset(X_val, y_val), batch_size=32, shuffle=False)

        input_dim = len(SEQUENCE_FEATURES)
        models = {
            "LSTM": QueueLSTMModel(input_dim),
            "GRU": QueueGRUModel(input_dim),
        }

        results = {}
        criterion = nn.MSELoss()

        for name, model in models.items():
            optimizer = torch.optim.Adam(model.parameters(), lr=0.005, weight_decay=1e-4)
            best_val_loss = float("inf")
            best_weights = None

            # Train with early stopping
            for epoch in range(epochs):
                model.train()
                for batch_x, batch_y in train_loader:
                    optimizer.zero_grad()
                    preds = model(batch_x)
                    loss = criterion(preds, batch_y)
                    loss.backward()
                    optimizer.step()

                # Validation
                model.eval()
                val_loss = 0.0
                with torch.no_grad():
                    for batch_x, batch_y in val_loader:
                        p = model(batch_x)
                        val_loss += criterion(p, batch_y).item() * len(batch_x)
                val_loss /= len(X_val)

                if val_loss < best_val_loss:
                    best_val_loss = val_loss
                    best_weights = model.state_dict().copy()

            if best_weights:
                model.load_state_dict(best_weights)

            # Evaluate on chronological holdout test set
            model.eval()
            with torch.no_grad():
                test_preds_tensor = model(torch.tensor(X_test, dtype=torch.float32))
                test_preds = np.clip(test_preds_tensor.squeeze().numpy(), 0, None)

            mae = float(mean_absolute_error(y_test, test_preds))
            rmse = float(root_mean_squared_error(y_test, test_preds))
            r2 = float(r2_score(y_test, test_preds))

            # Save PyTorch model state dict
            artifact_path = os.path.join(DL_MODELS_DIR, f"{name.lower()}_model_v1.pt")
            if save_artifacts:
                torch.save(model.state_dict(), artifact_path)

            results[name] = {
                "model_name": name,
                "version": "v1.0-sequence",
                "mae": round(mae, 2),
                "rmse": round(rmse, 2),
                "r2": round(r2, 4),
                "training_samples": int(len(X_train)),
                "test_samples": int(len(X_test)),
                "artifact_path": artifact_path,
                "trained_at": datetime.now(timezone.utc).isoformat(),
                "is_synthetic_training": True
            }

        return {
            "results": results,
            "sequence_features": SEQUENCE_FEATURES,
            "seq_length": SEQ_LENGTH
        }

    @classmethod
    def predict_sequence(
        cls,
        model_name: str,
        sequence_vector: List[List[float]]
    ) -> float:
        """
        Runs sequence inference for a series of recent queue snapshots.
        """
        if not TORCH_AVAILABLE:
            raise RuntimeError("PyTorch is not installed; LSTM/GRU models are unavailable in this lightweight deployment.")
        scaler_path = os.path.join(DL_MODELS_DIR, "dl_scaler.joblib")
        weights_path = os.path.join(DL_MODELS_DIR, f"{model_name.lower()}_model_v1.pt")

        if not os.path.exists(weights_path) or not os.path.exists(scaler_path):
            cls.train_and_evaluate_dl()

        scaler = joblib.load(scaler_path)
        input_dim = len(SEQUENCE_FEATURES)

        model = QueueLSTMModel(input_dim) if model_name.upper() == "LSTM" else QueueGRUModel(input_dim)
        model.load_state_dict(torch.load(weights_path, weights_only=True))
        model.eval()

        # If sequence is shorter than SEQ_LENGTH, pad with the first entry
        padded = list(sequence_vector)
        while len(padded) < SEQ_LENGTH:
            padded.insert(0, padded[0] if padded else [0.0] * input_dim)
        padded = padded[-SEQ_LENGTH:]

        scaled = scaler.transform(np.array(padded))
        x_tensor = torch.tensor(scaled, dtype=torch.float32).unsqueeze(0)

        with torch.no_grad():
            pred = model(x_tensor).item()

        return float(max(0.0, round(pred, 1)))
