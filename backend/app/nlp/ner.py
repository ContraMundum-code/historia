"""人物识别推理入口。模型由惰性运行时加载。"""

from app.nlp.model_runtime import get_model_runtime


def extract_entities(text: str) -> list[dict]:
    """识别人物提及。

    返回 [{"name": str, "start": int, "end": int}, ...]，下标为左闭右开。
    """
    if not text or not text.strip():
        return []
    return get_model_runtime().predict_entities(text)
