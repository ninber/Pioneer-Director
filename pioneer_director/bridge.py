"""Game-side boundary. No guessed Unreal symbols or simulated success."""
from typing import Protocol

from .scenario import DirectorError


class GameBridge(Protocol):
    def capabilities(self) -> frozenset[int]:
        """Return verified, currently available user-facing pose IDs."""
        ...

    def set_pose(self, pose: int) -> None:
        """Return only after a verified change; otherwise raise."""
        ...

    def cancel(self) -> None:
        """Invalidate pending commands for this take."""
        ...


def require_game_adapter() -> GameBridge:
    raise DirectorError(
        "Live game control is not implemented: M0 must verify the actual Photo Mode "
        "function, pose mapping and hidden-UI behavior. No commands were sent."
    )
