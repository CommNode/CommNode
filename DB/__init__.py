"""Persistence package for CommNode."""

from DB.connection import (
    init_db,
    get_connection,
    registra_utente,
    verifica_login,
    verifica_token_sessione,
    imposta_ban,
    elimina_utente,
    ottieni_tutti_gli_utenti,
    ottieni_log_accessi,
    conta_amministratori,
    admin_registrabile,
    esiste_amministratore,
)

__all__ = [
    "init_db", "get_connection", "registra_utente", "verifica_login",
    "verifica_token_sessione", "imposta_ban", "elimina_utente",
    "ottieni_tutti_gli_utenti", "ottieni_log_accessi", "conta_amministratori",
    "admin_registrabile", "esiste_amministratore",
]
