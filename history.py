import json
import os

HISTORY_FILE = "history.json"


def load_history():
    """读取历史消息；没有文件就返回空列表"""
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def save_history(messages):
    """把消息列表存成 JSON"""
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(messages, f, ensure_ascii=False, indent=2)