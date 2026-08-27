from __future__ import annotations

from sqlalchemy.orm import Session

from app.ingestion.base import BaseAdapter, IngestionReport


class LicenceRequiredError(PermissionError):
    """Raised when a proprietary/licensed source is requested without a licence."""


class TherapeuticGuidelinesAdapter(BaseAdapter):
    """
    Placeholder for Therapeutic Guidelines (Australia).

    Therapeutic Guidelines content requires an appropriate commercial licence.
    This adapter intentionally does not scrape or ingest content automatically.
    """

    source_id = "therapeutic_guidelines"

    def ingest(self, session: Session, **options) -> IngestionReport:
        raise LicenceRequiredError(
            "Therapeutic Guidelines ingestion requires a valid licence. "
            "Contact Therapeutic Guidelines Pty Ltd for authorised access."
        )


class AMHAdapter(BaseAdapter):
    """
    Placeholder for Australian Medicines Handbook (AMH).

    AMH is proprietary. Provide licensed exports through a supported integration
    rather than automated scraping.
    """

    source_id = "amh"

    def ingest(self, session: Session, **options) -> IngestionReport:
        raise LicenceRequiredError(
            "AMH ingestion requires a valid AMH licence. "
            "Use authorised AMH data feeds or licensed exports."
        )


class NICEAdapter(BaseAdapter):
    """
    Placeholder for NICE guidance syndication.

    NICE content may require syndication licensing depending on use case.
    """

    source_id = "nice"

    def ingest(self, session: Session, **options) -> IngestionReport:
        raise LicenceRequiredError(
            "NICE ingestion requires appropriate syndication licensing. "
            "See https://www.nice.org.uk/about/what-we-do/licensing"
        )


LICENSED_ADAPTERS: dict[str, BaseAdapter] = {
    "therapeutic_guidelines": TherapeuticGuidelinesAdapter(),
    "amh": AMHAdapter(),
    "nice": NICEAdapter(),
}
