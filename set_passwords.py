"""Retire the original unscoped password reset command."""

if __name__ == "__main__":
    raise SystemExit(
        "Bulk password resets are disabled. An administrator can set a new password "
        "for one named account from the Users screen."
    )
