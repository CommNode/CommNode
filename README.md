<div align="center">

# CommNode

**A threaded TCP client-server chat application in Python, with a Tkinter GUI, role-based authentication and an SQLite-backed user database.**

![Python](https://img.shields.io/badge/Python-3.x-3776AB?logo=python&logoColor=white)
![GUI](https://img.shields.io/badge/GUI-Tkinter-informational)
![Database](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white)
![Protocol](https://img.shields.io/badge/Protocol-TCP%2FIP-blue)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)
![License](https://img.shields.io/badge/License-See%20LICENSE-green)

</div>

---

## Table of Contents

- [Overview](#overview)
- [Key Features](#key-features)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Technical Specifications](#technical-specifications)
- [Getting Started](#getting-started)
- [Usage](#usage)
- [Authentication and Roles](#authentication-and-roles)
- [Testing](#testing)
- [Contributing](#contributing)
- [Security](#security)
- [License](#license)

---

## Overview

CommNode is a lightweight real-time communication tool built on Python's standard `socket` and `threading` modules. A multi-threaded server accepts any number of concurrent clients and relays their messages to everyone connected, while a Tkinter graphical interface provides login, registration, a chat window for users and a control dashboard for administrators.

The project is intentionally dependency-light and modular: networking, graphical interface and persistence live in separate packages, so each layer can be extended or replaced independently.

## Key Features

- **Concurrent connections**: one thread per client, so the server handles many users at the same time.
- **Broadcast messaging**: messages sent by one client are delivered to all connected clients.
- **Graphical interface**: dedicated Tkinter windows for clients and for the server, built from reusable widgets.
- **Authentication**: login and registration backed by a local SQLite database.
- **Role-based access**: `client` and `admin` roles, each routed to its own interface after login.
- **Admin dashboard**: server control panel with logs and connection status, plus user management.
- **Theming**: centralized style configuration with light and dark themes.
- **Automatic IP detection**: the local IP address is resolved the same way on every operating system.
- **Cross-platform**: runs on Windows, Linux and macOS.

## Architecture

```
          ┌──────────────┐        TCP/IP        ┌──────────────────┐        
          │  Client GUI  │ ◄──────────────────► │  Server (threads)│ 
          │  (Tkinter)   │                      │  one per client  │
          └──────┬───────┘                      └─────────┬────────┘
                 │                                        │
          ┌──────▼───────┐                      ┌─────────▼────────┐
          │ Client logic │                      │   Server GUI     │
          └──────────────┘                      │ (admin dashboard)│
                                                └─────────┬────────┘
                                                          │
                                                ┌─────────▼────────┐
                                                │  SQLite (users)  │
                                                └──────────────────┘
```

## Project Structure

```text
CommNode/
├── Client/                  # Client package
│   ├── __init__.py
│   ├── Client.py            # Client class: connection and message handling
│   └── Get_IP_Address.py    # OS-independent local IP detection
│
├── DB/                      # Persistence layer
│   ├── connection.py        # SQLite connection and database initialization
│   └── schema.sql           # Database schema
│
├── GUI/                     # Graphical interface
│   ├── Components/
│   │   ├── style.py         # Centralized theme configuration (light/dark)
│   │   └── widgets.py       # Reusable widgets (buttons, status indicators, chat box)
│   ├── Client_GUI.py        # Main window and controls for the client
│   └── Server_GUI.py        # Control panel, logs and status for the server
│
├── Server/                  # Server package
│   ├── __init__.py
│   └── Server.py            # Server class: connections and broadcasting
│
├── test/                    # Client-server functionality tests
│   ├── Test_Client.py
│   └── Test_Server.py
│
├── main.py                  # Official entry point (login and registration)
├── dockerfile
├── pyproject.toml
├── requirements.txt
├── README.md
├── LICENSE
├── CODE_OF_CONDUCT.md
├── CONTRIBUTING.md
└── SECURITY.md
```

> The SQLite file `Dati_Accesso.sqlite` is created automatically on first launch and is excluded from version control through `.gitignore`.

## Technical Specifications

| Aspect         | Details                                          |
| -------------- | ------------------------------------------------ |
| Language       | Python 3.x                                       |
| Protocol       | TCP/IP sockets                                   |
| Architecture   | Multi-threaded client-server model               |
| GUI toolkit    | Tkinter                                          |
| Database       | SQLite (created at first launch)                 |
| Encoding       | UTF-8 with error handling                        |
| Default port   | 5000 (configurable)                              |

## Getting Started

### Prerequisites

- Python 3.x
- Tkinter (bundled with Python on Windows and macOS; on Linux install it with your package manager)

```bash
# Debian / Ubuntu
sudo apt install python3-tk

# Fedora
sudo dnf install python3-tkinter
```

### Installation

```bash
# Clone the repository
git clone https://github.com/ciprianos-oss/CommNode.git
cd CommNode

# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Usage

Start the application from the single entry point:

```bash
python main.py
```

1. **Register** a new account, or **log in** with an existing one.
2. Depending on your role, CommNode opens:
   - the **Server dashboard** for administrators, where the server can be started and monitored;
   - the **Client window** for regular users, where you connect to the server and chat.
3. Use the **log out** button to return to the login screen at any time.

## Authentication and Roles

| Role     | Access after login                                   |
| -------- | ---------------------------------------------------- |
| `client` | Chat interface (`Client_GUI`)                        |
| `admin`  | Server control panel and user management (`Server_GUI`) |

At most **two administrators** can exist at any time. When an administrator leaves, the remaining one removes them from the management panel, which frees a slot for a new administrator to register.

## Testing

The `test/` directory contains tests that verify the client-server communication, covering both `Client` and `Server` behavior.

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow and guidelines, and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) for the standards expected from every participant.

## Security

If you discover a vulnerability, please follow the reporting procedure described in [SECURITY.md](SECURITY.md) rather than opening a public issue.

## License

Distributed under the terms described in [LICENSE](LICENSE).