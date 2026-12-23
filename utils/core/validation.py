from functools import wraps
from typing import Any, Callable


def validate_skin_id(skin_id: Any) -> None:
    if not isinstance(skin_id, int):
        raise TypeError(f"skin_id must be an integer, got {type(skin_id).__name__}")
    if skin_id < 0:
        raise ValueError(f"skin_id must be non-negative, got {skin_id}")


def validate_skin_name(skin_name: Any) -> None:
    if not isinstance(skin_name, str):
        raise TypeError(f"skin_name must be a string, got {type(skin_name).__name__}")
    if not skin_name or not skin_name.strip():
        raise ValueError("skin_name cannot be empty or whitespace")


def validate_champion_id(champ_id: Any) -> None:
    if not isinstance(champ_id, int):
        raise TypeError(f"champion_id must be an integer, got {type(champ_id).__name__}")
    if champ_id <= 0:
        raise ValueError(f"champion_id must be positive, got {champ_id}")


def validate_positive_number(value: Any, name: str = "value") -> None:
    if not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number, got {type(value).__name__}")
    if value <= 0:
        raise ValueError(f"{name} must be positive, got {value}")


def require_non_empty_list(value: Any, name: str = "list") -> None:
    if not isinstance(value, list):
        raise TypeError(f"{name} must be a list, got {type(value).__name__}")
    if not value:
        raise ValueError(f"{name} cannot be empty")


def validated_method(func: Callable) -> Callable:
    @wraps(func)
    def wrapper(*args, **kwargs):
        return func(*args, **kwargs)
    return wrapper
