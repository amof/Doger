import logging

logger = logging.getLogger("doger.setup")


def announce(code):
    """Print the setup code where the person installing Doger will look: the container logs."""
    logger.warning(
        "\n\n  Doger is not set up yet. Open it in your browser and enter this setup code:\n\n"
        "      %s\n\n"
        "  (A new code: docker compose exec doger python manage.py setup_code)\n",
        code,
    )
