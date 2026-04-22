import tkinter as tk
from tkinter import ttk
import random
import time
import threading
from collections import defaultdict

import numpy as np
import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib.gridspec as gridspec

from qiskit import QuantumCircuit, transpile
from qiskit_aer import Aer


# =========================
# ORÁCULO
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


# =========================
# DIFUSOR
# =========================
def diffuser(qc):
    qc.h([0, 1, 2])
    qc.x([0, 1, 2])
    qc.h(2)
    qc.ccx(0, 1, 2)
    qc.h(2)
    qc.x([0, 1, 2])
    qc.h([0, 1, 2])


class GroverGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Grover Quântico — GUI")
        self.root.state("zoomed")

        # --- Estado ---
        self.running = False
        self.paused = False
        self.iteration = 0
        self.acertos_hist = []
        self.erros_hist = []
        self.iteracoes = []
        self.all_counts_accumulated = defaultdict(int)
        self.targets_used = []
        self.recent_distributions = []
        self.RECENT_N = 15
        self.SHOTS = 1024
        self.start_time = None
        self.last_counts = {}
        self.last_target = 0
        self.last_guess_int = 0
        self.last_guess = ""
        self.last_acerto = False
        self.simulator = Aer.get_backend('aer_simulator')

        # --- Controles ---
        ctrl_frame = ttk.Frame(root, padding=10)
        ctrl_frame.pack(side=tk.TOP, fill=tk.X)

        ttk.Label(ctrl_frame, text="Duração (min):").pack(side=tk.LEFT, padx=(0, 4))
        self.duration_var = tk.StringVar(value="120")
        self.duration_entry = ttk.Entry(ctrl_frame, textvariable=self.duration_var, width=6)
        self.duration_entry.pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(ctrl_frame, text="Shots:").pack(side=tk.LEFT, padx=(0, 4))
        self.shots_var = tk.StringVar(value="1024")
        self.shots_entry = ttk.Entry(ctrl_frame, textvariable=self.shots_var, width=8)
        self.shots_entry.pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(ctrl_frame, text="Intervalo (s):").pack(side=tk.LEFT, padx=(0, 4))
        self.interval_var = tk.StringVar(value="0.3")
        self.interval_entry = ttk.Entry(ctrl_frame, textvariable=self.interval_var, width=6)
        self.interval_entry.pack(side=tk.LEFT, padx=(0, 20))

        self.start_btn = ttk.Button(ctrl_frame, text="▶ Iniciar", command=self.start)
        self.start_btn.pack(side=tk.LEFT, padx=4)

        self.pause_btn = ttk.Button(ctrl_frame, text="⏸ Pausar", command=self.toggle_pause, state=tk.DISABLED)
        self.pause_btn.pack(side=tk.LEFT, padx=4)

        self.stop_btn = ttk.Button(ctrl_frame, text="⏹ Parar", command=self.stop, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=4)

        self.reset_btn = ttk.Button(ctrl_frame, text="🔄 Reset", command=self.reset)
        self.reset_btn.pack(side=tk.LEFT, padx=4)

        # --- Status bar ---
        self.status_var = tk.StringVar(value="Pronto. Configure e clique em Iniciar.")
        status_bar = ttk.Label(root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W, padding=4)
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)

        # --- Matplotlib figure ---
        self.fig = plt.Figure(figsize=(18, 13), dpi=90)
        self.canvas = FigureCanvasTkAgg(self.fig, master=root)
        self.canvas.get_tk_widget().pack(side=tk.TOP, fill=tk.BOTH, expand=True)

    # ==========================
    # Controles
    # ==========================
    def start(self):
        if self.running:
            return
        try:
            self.duration_min = float(self.duration_var.get())
            self.SHOTS = int(self.shots_var.get())
            self.interval = float(self.interval_var.get())
        except ValueError:
            self.status_var.set("Erro: valores inválidos nos campos.")
            return

        self.running = True
        self.paused = False
        self.start_time = time.time()

        self.start_btn.config(state=tk.DISABLED)
        self.pause_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.NORMAL)
        self.duration_entry.config(state=tk.DISABLED)
        self.shots_entry.config(state=tk.DISABLED)

        self.status_var.set("Rodando...")
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def toggle_pause(self):
        if not self.running:
            return
        self.paused = not self.paused
        if self.paused:
            self.pause_btn.config(text="▶ Continuar")
            self.status_var.set("Pausado.")
        else:
            self.pause_btn.config(text="⏸ Pausar")
            self.status_var.set("Rodando...")

    def stop(self):
        self.running = False
        self.paused = False
        self.start_btn.config(state=tk.NORMAL)
        self.pause_btn.config(state=tk.DISABLED, text="⏸ Pausar")
        self.stop_btn.config(state=tk.DISABLED)
        self.duration_entry.config(state=tk.NORMAL)
        self.shots_entry.config(state=tk.NORMAL)
        if self.iteration > 0:
            taxa = self.acertos_hist[-1] / self.iteration * 100
            self.status_var.set(
                f"Parado após {self.iteration} iterações. Taxa de acertos: {taxa:.1f}%"
            )
        else:
            self.status_var.set("Parado.")

    def reset(self):
        self.stop()
        self.iteration = 0
        self.acertos_hist.clear()
        self.erros_hist.clear()
        self.iteracoes.clear()
        self.all_counts_accumulated.clear()
        self.targets_used.clear()
        self.recent_distributions.clear()
        self.last_counts = {}
        self.fig.clear()
        self.canvas.draw_idle()
        self.status_var.set("Reset. Pronto para iniciar.")

    # ==========================
    # Loop principal (thread)
    # ==========================
    def _loop(self):
        while self.running:
            if self.paused:
                time.sleep(0.2)
                continue

            elapsed = time.time() - self.start_time
            if elapsed >= self.duration_min * 60:
                self.root.after(0, self.stop)
                break

            self.iteration += 1
            target = random.randint(0, 7)
            self.targets_used.append(target)
            self.last_target = target

            qc = QuantumCircuit(3, 3)
            qc.h([0, 1, 2])
            oracle(qc, target)
            diffuser(qc)
            qc.measure([0, 1, 2], [0, 1, 2])

            qc_t = transpile(qc, self.simulator)
            result = self.simulator.run(qc_t, shots=self.SHOTS).result()
            counts = result.get_counts()
            self.last_counts = counts

            for k, v in counts.items():
                self.all_counts_accumulated[k] += v

            probs = [counts.get(format(i, '03b'), 0) / self.SHOTS for i in range(8)]
            self.recent_distributions.append({'probs': probs, 'target': target, 'iter': self.iteration})
            if len(self.recent_distributions) > self.RECENT_N:
                self.recent_distributions.pop(0)

            guess = max(counts, key=counts.get)
            guess_int = int(guess, 2)
            self.last_guess = guess
            self.last_guess_int = guess_int
            acerto = (guess_int == target)
            self.last_acerto = acerto

            prev_acertos = self.acertos_hist[-1] if self.acertos_hist else 0
            prev_erros = self.erros_hist[-1] if self.erros_hist else 0
            self.acertos_hist.append(prev_acertos + (1 if acerto else 0))
            self.erros_hist.append(prev_erros + (0 if acerto else 1))
            self.iteracoes.append(self.iteration)

            # Atualiza gráfico na thread principal
            self.root.after(0, self._draw)

            time.sleep(self.interval)

    # ==========================
    # Desenho
    # ==========================
    def _draw(self):
        if not self.iteracoes:
            return

        elapsed = time.time() - self.start_time
        remaining = self.duration_min * 60 - elapsed
        taxa = self.acertos_hist[-1] / self.iteration * 100
        target = self.last_target
        counts = self.last_counts

        self.fig.clear()
        self.fig.suptitle(
            f"Grover Quântico — Iteração {self.iteration} | "
            f"{elapsed/60:.1f} min decorridos | {remaining/60:.1f} min restantes",
            fontsize=13, fontweight='bold'
        )

        gs = gridspec.GridSpec(3, 3, figure=self.fig, hspace=0.5, wspace=0.35,
                               height_ratios=[1, 1, 1.2])

        # --- 1. Acertos vs Erros ---
        ax1 = self.fig.add_subplot(gs[0, :2])
        ax1.plot(self.iteracoes, self.acertos_hist, color='#2ecc71', linewidth=2, label='Acertos')
        ax1.plot(self.iteracoes, self.erros_hist, color='#e74c3c', linewidth=2, label='Erros')
        ax1.fill_between(self.iteracoes, self.acertos_hist, alpha=0.15, color='#2ecc71')
        ax1.fill_between(self.iteracoes, self.erros_hist, alpha=0.15, color='#e74c3c')
        ax1.set_title('Acertos vs Erros Acumulados')
        ax1.set_xlabel('Iteração')
        ax1.set_ylabel('Quantidade')
        ax1.legend()
        ax1.grid(True, alpha=0.3)

        # --- 2. Pizza ---
        ax2 = self.fig.add_subplot(gs[0, 2])
        sizes = [self.acertos_hist[-1], self.erros_hist[-1]]
        if sum(sizes) > 0:
            ax2.pie(sizes, labels=['Acertos', 'Erros'], colors=['#2ecc71', '#e74c3c'],
                    explode=(0.05, 0.05), autopct='%1.1f%%', startangle=90,
                    textprops={'fontsize': 10})
        ax2.set_title(f'Taxa: {taxa:.1f}%')

        # --- 3. Histograma acumulado ---
        ax3 = self.fig.add_subplot(gs[1, :2])
        labels_hist = [format(i, '03b') for i in range(8)]
        values_hist = [self.all_counts_accumulated.get(l, 0) for l in labels_hist]
        bar_colors = ['#f39c12' if int(l, 2) == target else '#3498db' for l in labels_hist]
        bars = ax3.bar(labels_hist, values_hist, color=bar_colors, edgecolor='black', linewidth=0.5)
        ax3.set_title('Distribuição Acumulada (laranja = último target)')
        ax3.set_xlabel('Estado')
        ax3.set_ylabel('Contagem total')
        for bar, val in zip(bars, values_hist):
            ax3.text(bar.get_x() + bar.get_width()/2, bar.get_height() + max(values_hist)*0.01,
                     str(val), ha='center', va='bottom', fontsize=8)
        ax3.grid(True, axis='y', alpha=0.3)

        # --- 4. Barras iteração atual ---
        ax4 = self.fig.add_subplot(gs[1, 2])
        labels_curr = [format(i, '03b') for i in range(8)]
        values_curr = [counts.get(l, 0) for l in labels_curr]
        colors_curr = ['#e74c3c' if int(l, 2) == target else '#9b59b6' for l in labels_curr]
        ax4.bar(labels_curr, values_curr, color=colors_curr, edgecolor='black', linewidth=0.5)
        ax4.set_title(f'Iteração atual | Target: {target} ({format(target,"03b")})')
        ax4.set_xlabel('Estado')
        ax4.set_ylabel('Contagem')
        ax4.grid(True, axis='y', alpha=0.3)

        # --- 5. Plot 3D ---
        ax5 = self.fig.add_subplot(gs[2, :], projection='3d')
        state_labels = [format(i, '03b') for i in range(8)]
        x_positions = np.arange(8)
        bar_width = 0.6
        bar_depth = 0.5

        for idx, dist in enumerate(self.recent_distributions):
            y_pos = np.full(8, idx)
            z_pos = np.zeros(8)
            dz = dist['probs']
            bar_colors_3d = []
            for s in range(8):
                if s == dist['target']:
                    bar_colors_3d.append('#e74c3c')
                else:
                    bar_colors_3d.append('#3498db80')
            ax5.bar3d(x_positions, y_pos, z_pos, bar_width, bar_depth, dz,
                      color=bar_colors_3d, edgecolor='gray', linewidth=0.3, alpha=0.85)

        ax5.set_xlabel('Estado quântico', fontsize=9, labelpad=8)
        ax5.set_ylabel('Iteração (recente)', fontsize=9, labelpad=8)
        ax5.set_zlabel('Probabilidade', fontsize=9, labelpad=8)
        ax5.set_title('Cascata 3D — Evolução das Probabilidades', fontsize=11)
        ax5.set_xticks(x_positions + bar_width/2)
        ax5.set_xticklabels(state_labels, fontsize=8)
        if self.recent_distributions:
            y_ticks = range(len(self.recent_distributions))
            y_labels = [str(d['iter']) for d in self.recent_distributions]
            ax5.set_yticks(list(y_ticks))
            ax5.set_yticklabels(y_labels, fontsize=7)
        ax5.set_zlim(0, 1.0)
        ax5.view_init(elev=25, azim=-50)

        # --- Rodapé ---
        resultado = "ACERTO" if self.last_acerto else "ERRO"
        self.fig.text(
            0.5, 0.01,
            f"Target={target} ({format(target,'03b')}) | Grover: {self.last_guess_int} ({self.last_guess}) | "
            f"{resultado} | Rodadas: {self.iteration} | Acertos: {self.acertos_hist[-1]} | Erros: {self.erros_hist[-1]}",
            ha='center', fontsize=10, style='italic',
            bbox=dict(facecolor='lightyellow', alpha=0.6, boxstyle='round')
        )

        self.canvas.draw_idle()

        # Atualiza status bar
        self.status_var.set(
            f"Iteração {self.iteration} | Taxa: {taxa:.1f}% | "
            f"{elapsed/60:.1f} min decorridos | {remaining/60:.1f} min restantes"
        )


if __name__ == "__main__":
    root = tk.Tk()
    app = GroverGUI(root)
    root.mainloop()
