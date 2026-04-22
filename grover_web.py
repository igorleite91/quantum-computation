import random
import time
import threading
import math
from collections import defaultdict

import numpy as np
from flask import Flask, render_template
from flask_socketio import SocketIO, emit

from qiskit import QuantumCircuit, transpile
from qiskit_aer import Aer

app = Flask(__name__)
app.config["SECRET_KEY"] = "grover-quantum-secret"
socketio = SocketIO(app, cors_allowed_origins="*")


# =========================
# QUANTUM FUNCTIONS
# =========================
def oracle(qc, target):
    bin_target = format(target, '03b')
    for i, bit in enumerate(bin_target):
        if bit == '0':
            qc.x(i)
    qc.h(2)
    qc.ccx(0, 1, 2)
    qc.h(2)
    for i, bit in enumerate(bin_target):
        if bit == '0':
            qc.x(i)


def diffuser(qc):
    qc.h([0, 1, 2])
    qc.x([0, 1, 2])
    qc.h(2)
    qc.ccx(0, 1, 2)
    qc.h(2)
    qc.x([0, 1, 2])
    qc.h([0, 1, 2])


# =========================
# SIMULATION STATE
# =========================
class GroverState:
    def __init__(self):
        self.running = False
        self.paused = False
        self.thread = None
        self.simulator = Aer.get_backend('aer_simulator')
        self.reset()

    def reset(self):
        self.iteration = 0
        self.acertos_hist = []
        self.erros_hist = []
        self.all_counts_accumulated = defaultdict(int)
        self.recent_distributions = []
        self.RECENT_N = 20


state = GroverState()


def run_loop(duration_min, shots, interval):
    start_time = time.time()

    while state.running:
        if state.paused:
            time.sleep(0.2)
            continue

        elapsed = time.time() - start_time
        if elapsed >= duration_min * 60:
            state.running = False
            socketio.emit("finished", {
                "iteration": state.iteration,
                "elapsed": elapsed / 60,
                "taxa": state.acertos_hist[-1] / state.iteration * 100 if state.iteration else 0,
            })
            break

        state.iteration += 1
        target = random.randint(0, 7)

        qc = QuantumCircuit(3, 3)
        qc.h([0, 1, 2])
        oracle(qc, target)
        diffuser(qc)
        qc.measure([0, 1, 2], [0, 1, 2])

        qc_t = transpile(qc, state.simulator)
        result = state.simulator.run(qc_t, shots=shots).result()
        counts = result.get_counts()

        for k, v in counts.items():
            state.all_counts_accumulated[k] += v

        probs = [counts.get(format(i, '03b'), 0) / shots for i in range(8)]
        state.recent_distributions.append({
            'probs': probs, 'target': target, 'iter': state.iteration
        })
        if len(state.recent_distributions) > state.RECENT_N:
            state.recent_distributions.pop(0)

        guess = max(counts, key=counts.get)
        guess_int = int(guess, 2)
        acerto = guess_int == target

        prev_a = state.acertos_hist[-1] if state.acertos_hist else 0
        prev_e = state.erros_hist[-1] if state.erros_hist else 0
        state.acertos_hist.append(prev_a + (1 if acerto else 0))
        state.erros_hist.append(prev_e + (0 if acerto else 1))

        remaining = duration_min * 60 - elapsed
        taxa = state.acertos_hist[-1] / state.iteration * 100

        current_counts = [counts.get(format(i, '03b'), 0) for i in range(8)]
        accumulated = [state.all_counts_accumulated.get(format(i, '03b'), 0) for i in range(8)]

        socketio.emit("update", {
            "iteration": state.iteration,
            "target": target,
            "target_bin": format(target, '03b'),
            "guess": guess_int,
            "guess_bin": guess,
            "acerto": acerto,
            "acertos": state.acertos_hist[-1],
            "erros": state.erros_hist[-1],
            "taxa": round(taxa, 1),
            "elapsed": round(elapsed / 60, 1),
            "remaining": round(remaining / 60, 1),
            "current_counts": current_counts,
            "accumulated": accumulated,
            "probs": probs,
            "recent_distributions": state.recent_distributions[-state.RECENT_N:],
        })

        time.sleep(interval)


# =========================
# ROUTES
# =========================
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/walk")
def walk_page():
    return render_template("walk.html")


@app.route("/bell")
def bell_page():
    return render_template("bell.html")


@app.route("/teleport")
def teleport_page():
    return render_template("teleport.html")


# =========================
# SOCKET EVENTS
# =========================
@socketio.on("start")
def handle_start(data):
    if state.running:
        return
    state.reset()
    state.running = True
    state.paused = False
    duration = float(data.get("duration", 120))
    shots = int(data.get("shots", 1024))
    interval = float(data.get("interval", 0.3))
    state.thread = threading.Thread(target=run_loop, args=(duration, shots, interval), daemon=True)
    state.thread.start()
    emit("status", {"msg": "Rodando...", "running": True, "paused": False})


@socketio.on("pause")
def handle_pause():
    if not state.running:
        return
    state.paused = not state.paused
    msg = "Pausado." if state.paused else "Rodando..."
    emit("status", {"msg": msg, "running": True, "paused": state.paused})


@socketio.on("stop")
def handle_stop():
    state.running = False
    state.paused = False
    taxa = state.acertos_hist[-1] / state.iteration * 100 if state.iteration else 0
    emit("status", {
        "msg": f"Parado após {state.iteration} iterações — Taxa: {taxa:.1f}%",
        "running": False, "paused": False
    })


@socketio.on("reset")
def handle_reset():
    state.running = False
    state.paused = False
    state.reset()
    emit("status", {"msg": "Reset. Pronto.", "running": False, "paused": False})
    emit("clear")


# ================================================================
#  QUANTUM WALK
# ================================================================
class QWalkState:
    def __init__(self):
        self.running = False
        self.paused = False
        self.thread = None
        self.simulator = Aer.get_backend('aer_simulator')
        self.reset()

    def reset(self):
        self.step = 0
        self.history_quantum = []
        self.history_classical = []


qw_state = QWalkState()


def _build_quantum_walk_circuit(n_steps, n_positions, shots):
    """
    1-D discrete-time quantum walk on a line using a coin qubit.
    n_positions must be a power of 2 and >= 2*n_steps+1.
    """
    n_pos_qubits = int(math.ceil(math.log2(n_positions)))
    n_qubits = 1 + n_pos_qubits  # coin + position
    coin = 0
    pos_qubits = list(range(1, n_pos_qubits + 1))

    qc = QuantumCircuit(n_qubits, n_pos_qubits)

    # Start in the middle position
    mid = n_positions // 2
    mid_bin = format(mid, f'0{n_pos_qubits}b')
    for i, bit in enumerate(mid_bin):
        if bit == '1':
            qc.x(pos_qubits[i])

    for _ in range(n_steps):
        # Coin: Hadamard
        qc.h(coin)

        # Conditional shift: if coin=|0> move left, if coin=|1> move right
        # Increment (right): controlled on coin=1
        for i in range(n_pos_qubits - 1, 0, -1):
            ctrl_list = [coin] + pos_qubits[:i]
            qc.mcx(ctrl_list, pos_qubits[i])
        qc.cx(coin, pos_qubits[0])

        # Decrement (left): controlled on coin=0
        qc.x(coin)
        # Subtract 1 = invert then add 1 then invert on pos
        for q in pos_qubits:
            qc.x(q)
        for i in range(n_pos_qubits - 1, 0, -1):
            ctrl_list = [coin] + pos_qubits[:i]
            qc.mcx(ctrl_list, pos_qubits[i])
        qc.cx(coin, pos_qubits[0])
        for q in pos_qubits:
            qc.x(q)
        qc.x(coin)

    qc.measure(pos_qubits, list(range(n_pos_qubits)))
    return qc, n_pos_qubits, n_positions


def _classical_walk(n_steps, n_positions, n_walks=10000):
    """Simulate a classical random walk for comparison."""
    counts = defaultdict(int)
    mid = n_positions // 2
    for _ in range(n_walks):
        pos = mid
        for _ in range(n_steps):
            pos += random.choice([-1, 1])
            pos = max(0, min(n_positions - 1, pos))
        counts[pos] += 1
    probs = [counts.get(i, 0) / n_walks for i in range(n_positions)]
    return probs


def run_walk_loop(max_steps, shots, interval):
    n_positions = 64  # power of 2, enough space
    n_pos_qubits = int(math.ceil(math.log2(n_positions)))

    for step in range(1, max_steps + 1):
        if not qw_state.running:
            break
        while qw_state.paused:
            time.sleep(0.2)
            if not qw_state.running:
                return

        qw_state.step = step

        # Quantum walk
        qc, n_pq, n_pos = _build_quantum_walk_circuit(step, n_positions, shots)
        qc_t = transpile(qc, qw_state.simulator)
        result = qw_state.simulator.run(qc_t, shots=shots).result()
        counts = result.get_counts()

        q_probs = []
        for i in range(n_positions):
            key = format(i, f'0{n_pq}b')
            q_probs.append(counts.get(key, 0) / shots)
        qw_state.history_quantum.append(q_probs)

        # Classical walk
        c_probs = _classical_walk(step, n_positions)
        qw_state.history_classical.append(c_probs)

        # Compute stats
        positions = list(range(n_positions))
        q_mean = sum(p * x for p, x in zip(q_probs, positions))
        q_var = sum(p * (x - q_mean) ** 2 for p, x in zip(q_probs, positions))
        c_mean = sum(p * x for p, x in zip(c_probs, positions))
        c_var = sum(p * (x - c_mean) ** 2 for p, x in zip(c_probs, positions))

        socketio.emit("walk_update", {
            "step": step,
            "max_steps": max_steps,
            "n_positions": n_positions,
            "q_probs": q_probs,
            "c_probs": c_probs,
            "q_mean": round(q_mean, 2),
            "q_std": round(math.sqrt(q_var), 2),
            "c_mean": round(c_mean, 2),
            "c_std": round(math.sqrt(c_var), 2),
            "history_quantum": qw_state.history_quantum,
            "history_classical": qw_state.history_classical,
        })

        time.sleep(interval)

    qw_state.running = False
    socketio.emit("walk_finished", {"steps": qw_state.step})


@socketio.on("walk_start")
def handle_walk_start(data):
    if qw_state.running:
        return
    qw_state.reset()
    qw_state.running = True
    qw_state.paused = False
    max_steps = int(data.get("steps", 20))
    shots = int(data.get("shots", 4096))
    interval = float(data.get("interval", 0.5))
    qw_state.thread = threading.Thread(
        target=run_walk_loop, args=(max_steps, shots, interval), daemon=True
    )
    qw_state.thread.start()
    emit("walk_status", {"msg": "Rodando...", "running": True, "paused": False})


@socketio.on("walk_pause")
def handle_walk_pause():
    if not qw_state.running:
        return
    qw_state.paused = not qw_state.paused
    msg = "Pausado." if qw_state.paused else "Rodando..."
    emit("walk_status", {"msg": msg, "running": True, "paused": qw_state.paused})


@socketio.on("walk_stop")
def handle_walk_stop():
    qw_state.running = False
    qw_state.paused = False
    emit("walk_status", {"msg": f"Parado no passo {qw_state.step}.", "running": False, "paused": False})


@socketio.on("walk_reset")
def handle_walk_reset():
    qw_state.running = False
    qw_state.paused = False
    qw_state.reset()
    emit("walk_status", {"msg": "Reset. Pronto.", "running": False, "paused": False})
    emit("walk_clear")


# ================================================================
#  BELL TEST — Violação da Desigualdade CHSH
# ================================================================
class BellState:
    def __init__(self):
        self.running = False
        self.paused = False
        self.thread = None
        self.simulator = Aer.get_backend('aer_simulator')
        self.reset()

    def reset(self):
        self.iteration = 0
        # Correlations at each angle pair
        self.angle_data = []         # list of {a, b, corr_q, corr_c}
        self.chsh_history = []       # CHSH value over iterations
        self.corr_curve_q = []       # quantum correlation vs angle diff
        self.corr_curve_c = []       # classical correlation vs angle diff
        self.total_agreements_q = 0
        self.total_shots_q = 0


bell_state = BellState()


def _bell_circuit(theta_a, theta_b, shots):
    """
    Create a Bell pair, then measure qubit A in basis rotated by theta_a
    and qubit B in basis rotated by theta_b.
    Returns (correlation, counts_dict).
    Correlation = P(same) - P(different).
    """
    qc = QuantumCircuit(2, 2)
    # Create Bell state |Φ+⟩ = (|00⟩+|11⟩)/√2
    qc.h(0)
    qc.cx(0, 1)
    # Rotate measurement bases
    qc.ry(-2 * theta_a, 0)
    qc.ry(-2 * theta_b, 1)
    qc.measure([0, 1], [0, 1])
    return qc


def _classical_correlation(theta_diff):
    """Classical (local hidden variable) correlation: linear bound."""
    # Optimal classical strategy: cos-like but bounded
    # For CHSH: classical correlation is limited.
    # Simple model: correlation = 1 - 2*|theta_diff|/pi
    a = abs(theta_diff) % math.pi
    if a > math.pi / 2:
        a = math.pi - a
    return 1.0 - (4.0 * a / math.pi)


def _compute_chsh(e_ab, e_ab2, e_a2b, e_a2b2):
    """CHSH = |E(a,b) - E(a,b') + E(a',b) + E(a',b')|"""
    return abs(e_ab - e_ab2 + e_a2b + e_a2b2)


def run_bell_loop(n_angles, shots, interval):
    """
    Sweep measurement angles. For each pair (theta_a, theta_b),
    run a Bell circuit and compute quantum vs classical correlations.
    Then compute CHSH for optimal angles.
    """
    # CHSH optimal angles
    a1, a2 = 0, math.pi / 4
    b1, b2 = math.pi / 8, 3 * math.pi / 8

    # Sweep angle differences from 0 to pi
    angle_diffs = np.linspace(0, math.pi, n_angles)

    for idx, theta_diff in enumerate(angle_diffs):
        if not bell_state.running:
            break
        while bell_state.paused:
            time.sleep(0.2)
            if not bell_state.running:
                return

        bell_state.iteration = idx + 1
        theta_a = 0
        theta_b = theta_diff

        # Quantum
        qc = _bell_circuit(theta_a, theta_b, shots)
        qc_t = transpile(qc, bell_state.simulator)
        result = bell_state.simulator.run(qc_t, shots=shots).result()
        counts = result.get_counts()

        # Compute quantum correlation E = P(same) - P(diff)
        same = counts.get('00', 0) + counts.get('11', 0)
        diff = counts.get('01', 0) + counts.get('10', 0)
        total = same + diff
        corr_q = (same - diff) / total if total > 0 else 0

        # Classical correlation
        corr_c = _classical_correlation(theta_diff)

        # Theoretical quantum: cos(2 * theta_diff)
        corr_theory = math.cos(2 * theta_diff)

        bell_state.corr_curve_q.append(round(corr_q, 4))
        bell_state.corr_curve_c.append(round(corr_c, 4))

        bell_state.angle_data.append({
            'angle_diff': round(math.degrees(theta_diff), 1),
            'angle_rad': round(theta_diff, 4),
            'corr_q': round(corr_q, 4),
            'corr_c': round(corr_c, 4),
            'corr_theory': round(corr_theory, 4),
            'counts': {
                '00': counts.get('00', 0),
                '01': counts.get('01', 0),
                '10': counts.get('10', 0),
                '11': counts.get('11', 0)
            }
        })

        # Compute running CHSH with optimal angles
        # For each iteration, also run the 4 CHSH angle pairs
        chsh_val = None
        if idx >= 3:  # need at least a few points
            e_vals = {}
            for (ta, tb, label) in [(a1, b1, 'ab'), (a1, b2, 'ab2'), (a2, b1, 'a2b'), (a2, b2, 'a2b2')]:
                qc2 = _bell_circuit(ta, tb, shots)
                qc2_t = transpile(qc2, bell_state.simulator)
                r2 = bell_state.simulator.run(qc2_t, shots=shots).result()
                c2 = r2.get_counts()
                s2 = c2.get('00', 0) + c2.get('11', 0)
                d2 = c2.get('01', 0) + c2.get('10', 0)
                t2 = s2 + d2
                e_vals[label] = (s2 - d2) / t2 if t2 > 0 else 0
            chsh_val = round(_compute_chsh(e_vals['ab'], e_vals['ab2'], e_vals['a2b'], e_vals['a2b2']), 4)

        bell_state.chsh_history.append(chsh_val)

        # Angle labels for x axis
        angle_labels = [d['angle_diff'] for d in bell_state.angle_data]

        socketio.emit("bell_update", {
            "iteration": idx + 1,
            "total": n_angles,
            "angle_diff_deg": round(math.degrees(theta_diff), 1),
            "corr_q": round(corr_q, 4),
            "corr_c": round(corr_c, 4),
            "corr_theory": round(corr_theory, 4),
            "counts": {
                '00': counts.get('00', 0),
                '01': counts.get('01', 0),
                '10': counts.get('10', 0),
                '11': counts.get('11', 0)
            },
            "chsh_val": chsh_val,
            "angle_labels": angle_labels,
            "corr_curve_q": bell_state.corr_curve_q,
            "corr_curve_c": bell_state.corr_curve_c,
            "corr_curve_theory": [d['corr_theory'] for d in bell_state.angle_data],
            "chsh_history": bell_state.chsh_history,
            "all_data": bell_state.angle_data,
        })

        time.sleep(interval)

    bell_state.running = False
    socketio.emit("bell_finished", {"iterations": bell_state.iteration})


@socketio.on("bell_start")
def handle_bell_start(data):
    if bell_state.running:
        return
    bell_state.reset()
    bell_state.running = True
    bell_state.paused = False
    n_angles = int(data.get("angles", 36))
    shots = int(data.get("shots", 4096))
    interval = float(data.get("interval", 0.4))
    bell_state.thread = threading.Thread(
        target=run_bell_loop, args=(n_angles, shots, interval), daemon=True
    )
    bell_state.thread.start()
    emit("bell_status", {"msg": "Rodando...", "running": True, "paused": False})


@socketio.on("bell_pause")
def handle_bell_pause():
    if not bell_state.running:
        return
    bell_state.paused = not bell_state.paused
    msg = "Pausado." if bell_state.paused else "Rodando..."
    emit("bell_status", {"msg": msg, "running": True, "paused": bell_state.paused})


@socketio.on("bell_stop")
def handle_bell_stop():
    bell_state.running = False
    bell_state.paused = False
    emit("bell_status", {"msg": f"Parado na iteração {bell_state.iteration}.", "running": False, "paused": False})


@socketio.on("bell_reset")
def handle_bell_reset():
    bell_state.running = False
    bell_state.paused = False
    bell_state.reset()
    emit("bell_status", {"msg": "Reset. Pronto.", "running": False, "paused": False})
    emit("bell_clear")


# ================================================================
#  QUANTUM TELEPORTATION
# ================================================================
class TeleportState:
    def __init__(self):
        self.running = False
        self.paused = False
        self.thread = None
        self.simulator = Aer.get_backend('aer_simulator')
        self.reset()

    def reset(self):
        self.iteration = 0
        self.fidelities = []
        self.theta_history = []
        self.phi_history = []
        self.bloch_history = []


teleport_state = TeleportState()


def _teleport_circuit(theta, phi, shots):
    """
    Teleport state |ψ⟩ = cos(θ/2)|0⟩ + e^(iφ)sin(θ/2)|1⟩ from qubit 0 to qubit 2.
    Uses standard teleportation protocol:
    1. Create Bell pair between qubits 1,2
    2. Prepare |ψ⟩ on qubit 0
    3. Bell measurement on qubits 0,1
    4. Conditional corrections on qubit 2
    5. Verify by measuring qubit 2
    """
    qc = QuantumCircuit(3, 3)

    # Prepare state to teleport on qubit 0
    qc.ry(theta, 0)
    qc.rz(phi, 0)

    # Create Bell pair (qubits 1, 2)
    qc.h(1)
    qc.cx(1, 2)

    # Bell measurement on qubits 0, 1
    qc.cx(0, 1)
    qc.h(0)
    qc.measure(0, 0)
    qc.measure(1, 1)

    # Conditional corrections on qubit 2
    with qc.if_test((1, 1)):
        qc.x(2)
    with qc.if_test((0, 1)):
        qc.z(2)

    # Measure teleported qubit
    qc.measure(2, 2)

    return qc


def _expected_probs(theta, phi):
    """Expected |0⟩ and |1⟩ probabilities for state Ry(theta)Rz(phi)|0⟩."""
    p0 = math.cos(theta / 2) ** 2
    p1 = math.sin(theta / 2) ** 2
    return p0, p1


def _bloch_coords(theta, phi):
    """Bloch sphere coordinates."""
    x = math.sin(theta) * math.cos(phi)
    y = math.sin(theta) * math.sin(phi)
    z = math.cos(theta)
    return round(x, 4), round(y, 4), round(z, 4)


def run_teleport_loop(n_states, shots, interval):
    for idx in range(n_states):
        if not teleport_state.running:
            break
        while teleport_state.paused:
            time.sleep(0.2)
            if not teleport_state.running:
                return

        teleport_state.iteration = idx + 1

        # Random state on Bloch sphere
        theta = random.uniform(0, math.pi)
        phi = random.uniform(0, 2 * math.pi)

        teleport_state.theta_history.append(round(theta, 4))
        teleport_state.phi_history.append(round(phi, 4))

        bx, by, bz = _bloch_coords(theta, phi)
        teleport_state.bloch_history.append({'x': bx, 'y': by, 'z': bz, 'iter': idx + 1})

        # Run teleportation circuit
        qc = _teleport_circuit(theta, phi, shots)
        qc_t = transpile(qc, teleport_state.simulator)
        result = teleport_state.simulator.run(qc_t, shots=shots).result()
        counts = result.get_counts()

        # Extract teleported qubit statistics (bit index 0 = qubit 2)
        teleported_0 = 0
        teleported_1 = 0
        for bitstring, count in counts.items():
            bits = bitstring.replace(' ', '')
            # In Qiskit, bit order is reversed: bits[-1] is qubit 0
            # qubit 2 is measured to classical bit 2 => bits[0] (leftmost)
            teleported_bit = int(bits[0]) if len(bits) >= 3 else 0
            if teleported_bit == 0:
                teleported_0 += count
            else:
                teleported_1 += count

        total = teleported_0 + teleported_1
        meas_p0 = teleported_0 / total if total > 0 else 0
        meas_p1 = teleported_1 / total if total > 0 else 0

        # Expected probabilities
        exp_p0, exp_p1 = _expected_probs(theta, phi)

        # Fidelity = overlap between expected and measured distributions
        fidelity = (math.sqrt(meas_p0 * exp_p0) + math.sqrt(meas_p1 * exp_p1)) ** 2
        fidelity = min(fidelity, 1.0)
        teleport_state.fidelities.append(round(fidelity, 4))

        avg_fidelity = sum(teleport_state.fidelities) / len(teleport_state.fidelities)

        # Bell measurement outcomes
        bell_outcomes = {'00': 0, '01': 0, '10': 0, '11': 0}
        for bitstring, count in counts.items():
            bits = bitstring.replace(' ', '')
            if len(bits) >= 3:
                bell_bits = bits[1] + bits[2]  # qubits 0,1 classical bits
                bell_outcomes[bell_bits] = bell_outcomes.get(bell_bits, 0) + count

        socketio.emit("teleport_update", {
            "iteration": idx + 1,
            "total": n_states,
            "theta": round(theta, 4),
            "phi": round(phi, 4),
            "theta_deg": round(math.degrees(theta), 1),
            "phi_deg": round(math.degrees(phi), 1),
            "bloch": {'x': bx, 'y': by, 'z': bz},
            "exp_p0": round(exp_p0, 4),
            "exp_p1": round(exp_p1, 4),
            "meas_p0": round(meas_p0, 4),
            "meas_p1": round(meas_p1, 4),
            "fidelity": round(fidelity, 4),
            "avg_fidelity": round(avg_fidelity, 4),
            "fidelities": teleport_state.fidelities,
            "bell_outcomes": bell_outcomes,
            "bloch_history": teleport_state.bloch_history,
        })

        time.sleep(interval)

    teleport_state.running = False
    socketio.emit("teleport_finished", {
        "iterations": teleport_state.iteration,
        "avg_fidelity": round(sum(teleport_state.fidelities) / len(teleport_state.fidelities), 4) if teleport_state.fidelities else 0
    })


@socketio.on("teleport_start")
def handle_teleport_start(data):
    if teleport_state.running:
        return
    teleport_state.reset()
    teleport_state.running = True
    teleport_state.paused = False
    n_states = int(data.get("states", 50))
    shots = int(data.get("shots", 4096))
    interval = float(data.get("interval", 0.4))
    teleport_state.thread = threading.Thread(
        target=run_teleport_loop, args=(n_states, shots, interval), daemon=True
    )
    teleport_state.thread.start()
    emit("teleport_status", {"msg": "Teleportando...", "running": True, "paused": False})


@socketio.on("teleport_pause")
def handle_teleport_pause():
    if not teleport_state.running:
        return
    teleport_state.paused = not teleport_state.paused
    msg = "Pausado." if teleport_state.paused else "Teleportando..."
    emit("teleport_status", {"msg": msg, "running": True, "paused": teleport_state.paused})


@socketio.on("teleport_stop")
def handle_teleport_stop():
    teleport_state.running = False
    teleport_state.paused = False
    emit("teleport_status", {"msg": f"Parado na iteração {teleport_state.iteration}.", "running": False, "paused": False})


@socketio.on("teleport_reset")
def handle_teleport_reset():
    teleport_state.running = False
    teleport_state.paused = False
    teleport_state.reset()
    emit("teleport_status", {"msg": "Reset. Pronto.", "running": False, "paused": False})
    emit("teleport_clear")


if __name__ == "__main__":
    print("\n  Grover Quântico Web → http://localhost:5000\n")
    socketio.run(app, host="0.0.0.0", port=5000, debug=False, allow_unsafe_werkzeug=True)
