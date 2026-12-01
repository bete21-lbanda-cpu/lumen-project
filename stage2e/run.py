"""Use the OCR interpreter plus the installed LUMEN web dependencies."""
import os
import site
from pathlib import Path


def load_web_packages():
    backend = Path(os.environ.get("LUMEN_BACKEND", Path(__file__).resolve().parents[2] /
                                  "Load_Forecast_FYP_v2.0/backend"))
    site.addsitedir(str(backend / ".venv-stage2b/Lib/site-packages"))


if __name__ == "__main__":
    load_web_packages()
    from provision import CAMERA, literal
    header = CAMERA / "camera_config.h"
    if header.is_file():
        local = header.read_text(encoding="utf-8")
        for variable, macro in (("LUMEN_CAMERA_ID", "CAMERA_ID"), ("LUMEN_CAMERA_KEY", "CAMERA_KEY")):
            if variable not in os.environ:
                os.environ[variable] = literal(local, macro)[1:-1]
    import uvicorn
    uvicorn.run("receiver:configured_app", factory=True, host="0.0.0.0", port=8002,
                workers=1, limit_concurrency=12)
