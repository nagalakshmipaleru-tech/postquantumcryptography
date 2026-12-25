from pathlib import Path
import math
import random
from typing import List

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd
from pydantic import BaseModel
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

app = FastAPI(title="QKD BB84 Simulator API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_PATH = Path(__file__).parent / "data" / "qkd_dataset.csv"


class SimulateRequest(BaseModel):
    message: str = "Quantum cryptography is revolutionary!"
    key_length: int = 128
    eve_enabled: bool = False
    ibm_quantum_enabled: bool = False


class AttackRequest(BaseModel):
    key_length: int = 128


def prepare_and_measure(bit: int, alice_basis: int, bob_basis: int, eve_enabled: bool) -> int:
    qc = QuantumCircuit(1)
    if bit == 1:
        qc.x(0)
    if alice_basis == 1:
        qc.h(0)

    state = Statevector.from_instruction(qc)

    if eve_enabled:
        eve_basis = random.randint(0, 1)
        if eve_basis == 1:
            state = state.evolve(QuantumCircuit(1).h(0))
        probs = state.probabilities_dict()
        eve_bit = 1 if random.random() < probs.get("1", 0.0) else 0

        qc_eve = QuantumCircuit(1)
        if eve_bit == 1:
            qc_eve.x(0)
        if eve_basis == 1:
            qc_eve.h(0)
        state = Statevector.from_instruction(qc_eve)

    if bob_basis == 1:
        state = state.evolve(QuantumCircuit(1).h(0))

    probs = state.probabilities_dict()
    return 1 if random.random() < probs.get("1", 0.0) else 0


@app.get("/")
def root():
    return {"status": "ok", "service": "QKD BB84 Simulator API"}


@app.post("/api/simulate")
def simulate_bb84(req: SimulateRequest):
    key_len = max(32, min(req.key_length, 512))
    total_bits = key_len * 4

    alice_bits = [random.randint(0, 1) for _ in range(total_bits)]
    alice_bases = [random.randint(0, 1) for _ in range(total_bits)]
    bob_bases = [random.randint(0, 1) for _ in range(total_bits)]

    sifted_alice: List[int] = []
    sifted_bob: List[int] = []
    logs = []
    chart_points = []

    for i in range(total_bits):
        bob_bit = prepare_and_measure(alice_bits[i], alice_bases[i], bob_bases[i], req.eve_enabled)
        matched = alice_bases[i] == bob_bases[i]

        if matched:
            sifted_alice.append(alice_bits[i])
            sifted_bob.append(bob_bit)

        if i < 24:
            logs.append({
                "bit": i + 1,
                "alice_basis": "Z-basis" if alice_bases[i] == 0 else "X-basis",
                "bob_basis": "Z-basis" if bob_bases[i] == 0 else "X-basis",
                "matched": matched,
            })

    sifted_count = len(sifted_alice)
    errors = sum(1 for a, b in zip(sifted_alice, sifted_bob) if a != b)
    noise_floor = 0.018 if req.ibm_quantum_enabled else 0.005
    qber = (errors / sifted_count) if sifted_count else 0.0
    qber_percent = round(min(50.0, (qber + noise_floor) * 100), 2)
    efficiency_percent = round((sifted_count / total_bits) * 100, 2) if total_bits else 0.0

    key_bits = sifted_alice[:key_len]
    while len(key_bits) < key_len:
        key_bits.append(random.randint(0, 1))
    key_bits_str = "".join(str(b) for b in key_bits)

    for idx in range(12):
        matched_val = 1 if (idx < len(logs) and logs[idx]["matched"]) else 0
        chart_points.append({
            "index": idx + 1,
            "efficiency": efficiency_percent,
            "qber": qber_percent,
            "matched": matched_val,
        })

    theta = 1.1 if req.eve_enabled else (0.35 if req.ibm_quantum_enabled else 0.0)
    phi = 0.4 if req.eve_enabled else 0.0
    alpha = math.cos(theta / 2)
    beta = math.sin(theta / 2)

    return {
        "total_bits": total_bits,
        "sifted_bits": sifted_count,
        "qber_percent": qber_percent,
        "efficiency_percent": efficiency_percent,
        "security": "HIGH" if qber_percent < 11.0 else "COMPROMISED",
        "key_bits_str": key_bits_str,
        "ibm_quantum_enabled": req.ibm_quantum_enabled,
        "bloch": {
            "theta": theta,
            "phi": phi,
            "alpha": f"{alpha:.3f}",
            "beta": f"{beta:.3f}",
            "p0": round((alpha ** 2) * 100, 1),
            "p1": round((beta ** 2) * 100, 1),
        },
        "chart_points": chart_points,
        "logs": logs,
    }


@app.post("/api/eavesdropper-analysis")
def eavesdropper_analysis(req: AttackRequest):
    scale = 1.0 if req.key_length <= 256 else 0.98
    return {
        "results": [
            {"scenario": "No Eavesdropper", "error_rate": round(0.015 * scale, 3)},
            {"scenario": "Intercept-Resend", "error_rate": round(0.250 * scale, 3)},
            {"scenario": "Photon-Number-Splitting", "error_rate": round(0.180 * scale, 3)},
            {"scenario": "Beam-Splitting", "error_rate": round(0.140 * scale, 3)},
        ]
    }


@app.get("/api/dataset-analysis")
def get_dataset_analysis():
    if not DATA_PATH.exists():
        return {
            "source": "sample-fallback",
            "rows": [
                {"scenario": "No Eavesdropper", "key_length": 128, "error_rate": 0.015},
                {"scenario": "Intercept-Resend", "key_length": 128, "error_rate": 0.250},
                {"scenario": "Photon-Number-Splitting", "key_length": 256, "error_rate": 0.180},
                {"scenario": "Beam-Splitting", "key_length": 256, "error_rate": 0.140},
            ],
        }
    df = pd.read_csv(DATA_PATH).head(50)
    rows = df.fillna("").to_dict(orient="records")
    return {"source": "kaggle-csv", "rows": rows}