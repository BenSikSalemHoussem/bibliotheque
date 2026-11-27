"""Journal d'audit des actions sensibles (qui a fait quoi, quand)."""

from sqlalchemy.orm import Session

from app.models import JournalAudit


def journaliser(
    db: Session,
    action: str,
    utilisateur_id: int | None = None,
    cible: str | None = None,
    details: str | None = None,
    ip: str | None = None,
) -> JournalAudit:
    """Ajoute une ligne au journal. Le commit est fait par l'appelant,
    dans la même transaction que l'action journalisée."""
    entree = JournalAudit(
        action=action, utilisateur_id=utilisateur_id, cible=cible, details=details, ip=ip
    )
    db.add(entree)
    return entree
