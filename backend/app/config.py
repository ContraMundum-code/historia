"""配置。数据库连接串从环境变量读，不写死在代码里。"""

import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class Config:
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "mysql+pymysql://root@localhost:3306/historia?charset=utf8mb4"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JSON_AS_ASCII = False
    MODEL_INFERENCE_ENABLED = os.environ.get("MODEL_INFERENCE_ENABLED", "true").lower() in {
        "1", "true", "yes", "on"
    }
    MODEL_DEVICE = os.environ.get("MODEL_DEVICE", "auto")
    MODEL_MANIFEST = os.environ.get(
        "MODEL_MANIFEST", str(ROOT / "backend/model_artifacts/current/manifest.json")
    )
    MODEL_HF_CACHE = os.environ.get("HF_HOME", "/tmp/historia_hf")
    RELATION_CONFIDENCE_THRESHOLD = float(
        os.environ.get("RELATION_CONFIDENCE_THRESHOLD", "0.0")
    )
