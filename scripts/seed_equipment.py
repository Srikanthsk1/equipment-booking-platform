"""Add or update a small local demo inventory."""

import logging

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from equipment_assistant.config import get_settings
from equipment_assistant.logging_config import configure_logging
from equipment_assistant.models import Equipment

logger = logging.getLogger(__name__)

SEED = [
    ("Canon EOS R6", "Camera", "Mirrorless camera body", "Media room"),
    ("Sony FE 24-70mm f/2.8", "Lens", "Standard zoom lens", "Media room"),
    ("Wireless microphone kit", "Audio", "Two transmitters and receiver", "AV cabinet"),
]

def main() -> None:
    """Insert the demo equipment records when they do not already exist."""
    configure_logging("equipment-seed")
    engine = create_engine(get_settings().migration_database_url, pool_pre_ping=True)
    with Session(engine) as session:
        for name, category, description, location in SEED:
            row = session.scalar(select(Equipment).where(Equipment.name == name))
            if row is None:
                session.add(Equipment(
                    name=name, category=category, description=description, location=location
                ))
        session.commit()
    engine.dispose()
    logger.info(
        "Demo inventory seed completed",
        extra={"event": "equipment.seed.completed", "count": len(SEED)},
    )


if __name__ == "__main__":
    main()

