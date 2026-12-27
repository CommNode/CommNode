# Contributing to CommNode 1.0.0

Thank you for considering contributing to CommNode! This project is built with care by the community.

## Ways to Contribute

- **Report bugs** — open an issue with a clear title, reproduction steps and environment
- **Report security issues privately** — follow [SECURITY.md](SECURITY.md), never open a public issue
- **Fix bugs** — submit focused pull requests with regression tests
- **Implement features** — open an issue first to discuss the design
- **Improve documentation** — README, [docs/PROTOCOL.md](docs/PROTOCOL.md) and translations
- **Test the project** — run the suite on your platform and report results

## Development Setup

```bash
git checkout master
python -m venv .venv
```

Activate the environment:

| Platform | Command |
| --- | --- |
| macOS / Linux | `source .venv/bin/activate` |
| Windows PowerShell | `.venv\Scripts\Activate.ps1` |
| Windows CMD | `.venv\Scripts\activate.bat` |

Then install the dependencies and start the application:

```bash
pip install -r requirements.txt
python main.py
```

Run all tests before and after your changes:

```bash
python -m unittest discover -s test -p 'test_*.py' -v
```

Tests use temporary SQLite databases and Ed25519 identity keys via `COMMNODE_DB_PATH` and `COMMNODE_SERVER_KEY_PATH`; they never touch your real data. GUI tests need an interactive desktop session on Windows/macOS and a display (`DISPLAY=:0` or Xvfb) on Linux.

## Project Layers

| Layer | Responsibility |
| --- | --- |
| `Core/` | Configuration, cryptographic primitives, JSON protocol, server identity and sessions |
| `DB/` | SQLite schema/migrations, Argon2id authentication, lockouts, audit logging |
| `Server/` | Threaded TCP relay, signed handshake, JSON UDP discovery |
| `Client/` | Discovery, fingerprint trust verification, encrypted channel |
| `GUI/` | CustomTkinter theme, reusable components, auth/chat/admin windows |
| `test/` | Unit, loopback integration, GUI functional and end-to-end tests |

When adding a message type or changing a payload, update `Core/protocol.py`, both network peers, `docs/PROTOCOL.md` and the tests in the same pull request.

## Development Process

1. Fork the repository and create a branch from `master` (`git checkout -b feature/my-feature`).
2. Keep changes minimal and focused; write tests for every new behaviour.
3. Follow PEP 8, use type hints and document public functions/classes.
4. Never introduce custom cryptography; use `cryptography` and `argon2-cffi`.
5. Do not commit persistent databases (`*.sqlite`), identity keys (`*.key`), `.env` or editor artifacts.
6. Commit with clear conventional messages (`feat(core): ...`, `fix(gui): ...`, `test(db): ...`).
7. Ensure the full test suite passes, then open a Pull Request describing the change and test evidence.

## Pull Request Checklist

- [ ] All 93+ tests pass locally
- [ ] New code has tests and type hints
- [ ] Protocol/docs updated if wire format changed
- [ ] No secrets, databases or keys committed
- [ ] Security implications considered (see [SECURITY.md](SECURITY.md))

## Recognition

Contributors are credited in the release notes and project documentation.

## Questions

Open an issue for general questions, or contact the maintainers privately for security matters.