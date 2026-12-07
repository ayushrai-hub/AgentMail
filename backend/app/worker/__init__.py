__all__ = ["process_once", "run_forever"]


def __getattr__(name: str):
    if name in {"process_once", "run_forever"}:
        from app.worker.loop import process_once, run_forever

        return {"process_once": process_once, "run_forever": run_forever}[name]
    raise AttributeError(name)

