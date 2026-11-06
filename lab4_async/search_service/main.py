"""
Переключатель версий через переменную окружения SERVICE_VERSION.
  sync        — синхронная (Задача 3.3)
  naive_async — async def с блокирующим I/O (Задача 4.1)
  full_async  — полностью асинхронная (Задача 4.2)
"""
import os

VERSION = os.getenv("SERVICE_VERSION", "sync").lower()

if VERSION == "sync":
    from main_sync import app  # noqa: F401
elif VERSION == "naive_async":
    from main_naive_async import app  # noqa: F401
elif VERSION == "full_async":
    from main_full_async import app  # noqa: F401
else:
    raise ValueError(f"Unknown SERVICE_VERSION={VERSION!r}")