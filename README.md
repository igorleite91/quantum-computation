# ⚛️ Quantum Computation — Simulações Quânticas Interativas

Coleção de simulações de algoritmos e fenômenos da **computação quântica**, com visualizações em tempo real via interface web e desktop, construídas com [Qiskit](https://qiskit.org/) e Python.

---

## 🔬 Simulações Disponíveis

| Módulo | Descrição |
|--------|-----------|
| **Algoritmo de Grover** | Busca quântica com amplificação de amplitude — versão GUI e versão Web |
| **Estado de Bell** | Demonstração de emaranhamento quântico entre dois qubits |
| **Teletransporte Quântico** | Protocolo de teletransporte de estado quântico via canal clássico |
| **Quantum Walk** | Caminhada quântica em linha com distribuição de probabilidade em tempo real |

---

## 🚀 Como Executar

### Pré-requisitos

```bash
pip install qiskit qiskit-aer flask flask-socketio numpy matplotlib
```

### Interface Web (recomendado)

```bash
python grover_web.py
```

Acesse [http://localhost:5000](http://localhost:5000) no navegador.  
Navegue entre as simulações pelo menu de navegação no topo da página.

### Interface Desktop (Tkinter)

```bash
python grover_gui.py
```

---

## 🗂️ Estrutura do Projeto

```
quantum-computation/
│
├── grover_gui.py          # GUI desktop do Algoritmo de Grover (Tkinter + Matplotlib)
├── grover_web.py          # Servidor Flask + Socket.IO com todas as simulações
│
├── templates/
│   ├── index.html         # Dashboard principal — Algoritmo de Grover
│   ├── bell.html          # Teste de Bell — Emaranhamento Quântico
│   ├── teleport.html      # Teletransporte Quântico
│   └── walk.html          # Quantum Walk — Caminhada Quântica
│
├── quantum-texto.ipynb    # Notebook explicativo sobre computação quântica
└── script-grover.ipynb    # Notebook de prototipagem do Algoritmo de Grover
```

---

## 🧠 Conceitos Abordados

- **Superposição** e **emaranhamento** quântico
- **Algoritmo de Grover** — busca em banco de dados não estruturado em $O(\sqrt{N})$
- **Oráculo quântico** e **operador de difusão** (inversão sobre a média)
- **Estados de Bell** e correlações EPR
- **Protocolo de teletransporte** quântico com correção clássica
- **Caminhada quântica** e interferência quântica

---

## 🛠️ Tecnologias

- [Qiskit](https://qiskit.org/) + [Qiskit Aer](https://qiskit.org/ecosystem/aer/) — simulação de circuitos quânticos
- [Flask](https://flask.palletsprojects.com/) + [Flask-SocketIO](https://flask-socketio.readthedocs.io/) — backend web em tempo real
- [Plotly.js](https://plotly.com/javascript/) — gráficos interativos no navegador
- [Matplotlib](https://matplotlib.org/) — visualizações na interface desktop
- [Tkinter](https://docs.python.org/3/library/tkinter.html) — GUI desktop

---

## 📓 Notebooks

| Notebook | Conteúdo |
|----------|----------|
| `quantum-texto.ipynb` | Introdução teórica à computação quântica com exemplos práticos |
| `script-grover.ipynb` | Prototipagem e análise do Algoritmo de Grover passo a passo |

---

## 📄 Licença

Distribuído sob a licença MIT. Veja [LICENSE](LICENSE) para mais informações.
