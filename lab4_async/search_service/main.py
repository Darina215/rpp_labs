"""
Переключатель версий через переменную окружения SERVICE_VERSION.
  sync        — синхронная (Задача 3.3)
  naive_async — async def с блокирующим I/O (Задача 4.1)
  full_async  — полностью асинхронная (Задача 4.2)
"""
import os

version = os.getenv("SERVICE_VERSION", "sync")

if version == "sync":
    from main_sync import app
elif version == "naive_async":
    from main_naive_async import app
elif version == "full_async":
    from main_full_async import app
elif version == "fourth":
    from main_fourth import app
else:
    raise ValueError(f"Unknown SERVICE_VERSION: {version}")